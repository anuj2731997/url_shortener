"""URL Shortener — entry point.

Run:  uvicorn app.main:app --reload
Docs: http://127.0.0.1:8000/docs
"""
import secrets
import string
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import RedirectResponse

from . import db
from .schemas import ShortenRequest, ShortenResponse, StatsResponse, TopLink

ALPHABET = string.ascii_letters + string.digits  # base62
CODE_LENGTH = 6


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(
    title="URL Shortener",
    description="Beginner FastAPI project: plain SQLite (no ORM), redirects, and click analytics.",
    version="1.0.0",
    lifespan=lifespan,
)


def generate_code() -> str:
    """Cryptographically random base62 code, retried on collision."""
    for _ in range(10):
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        with db.get_conn() as conn:
            if conn.execute("SELECT 1 FROM links WHERE code = ?", (code,)).fetchone() is None:
                return code
    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Could not generate a unique code")


# ---------------------------------------------------------------- API


@app.post("/shorten", response_model=ShortenResponse, status_code=status.HTTP_201_CREATED)
def shorten(payload: ShortenRequest):
    code = payload.custom_alias
    if code is not None:
        with db.get_conn() as conn:
            if conn.execute("SELECT 1 FROM links WHERE code = ?", (code,)).fetchone():
                raise HTTPException(status.HTTP_409_CONFLICT, "Alias already taken")
    else:
        code = generate_code()

    now = time.time()
    expires_at = (
        now + payload.expires_in_days * 86400 if payload.expires_in_days else None
    )
    with db.get_conn() as conn:
        conn.execute(
            "INSERT INTO links (code, url, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (code, str(payload.url), int(now), int(expires_at) if expires_at else None),
        )

    expires_dt = (
        datetime.fromtimestamp(expires_at, tz=timezone.utc) if expires_at else None
    )
    return ShortenResponse(
        short_code=code,
        short_url=f"http://localhost:8000/{code}",
        long_url=str(payload.url),
        expires_at=expires_dt,
    )


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok"}


@app.get("/stats/top", response_model=list[TopLink], tags=["Stats"])
def top_links(limit: int = 10):
    limit = max(1, min(limit, 100))
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT code, url, clicks FROM links ORDER BY clicks DESC LIMIT ?", (limit,)
        ).fetchall()
    return [TopLink(short_code=r["code"], long_url=r["url"], clicks=r["clicks"]) for r in rows]


@app.get("/{code}/stats", response_model=StatsResponse, tags=["Stats"])
def link_stats(code: str):
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
        daily = conn.execute(
            """
            SELECT strftime('%Y-%m-%d', clicked_at, 'unixepoch') AS day, COUNT(*) AS n
            FROM clicks WHERE code = ?
            GROUP BY day ORDER BY day DESC LIMIT 7
            """,
            (code,),
        ).fetchall()

    def _dt(ts):
        return datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None

    return StatsResponse(
        short_code=row["code"],
        long_url=row["url"],
        created_at=_dt(row["created_at"]),
        expires_at=_dt(row["expires_at"]),
        total_clicks=row["clicks"],
        last_clicked_at=_dt(row["last_clicked_at"]),
        clicks_by_day={r["day"]: r["n"] for r in daily},
    )


@app.delete("/{code}", status_code=status.HTTP_204_NO_CONTENT, tags=["Shorten"])
def delete_link(code: str):
    with db.get_conn() as conn:
        cur = conn.execute("DELETE FROM links WHERE code = ?", (code,))
    if cur.rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")


@app.get("/{code}", tags=["Redirect"])
def redirect(code: str):
    """Resolve a short code. 307 preserves the HTTP method and is the
    conventional status for temporary redirects."""
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
        if row["expires_at"] and row["expires_at"] < time.time():
            raise HTTPException(status.HTTP_410_GONE, "This link has expired")
        now = int(time.time())
        conn.execute(
            "UPDATE links SET clicks = clicks + 1, last_clicked_at = ? WHERE code = ?",
            (now, code),
        )
        conn.execute("INSERT INTO clicks (code, clicked_at) VALUES (?, ?)", (code, now))
    return RedirectResponse(row["url"], status_code=status.HTTP_307_TEMPORARY_REDIRECT)
