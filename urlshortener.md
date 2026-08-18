# URL Shortener

A small but complete URL-shortening service built with **FastAPI** and **plain SQLite** — no ORM, no external services. It creates short links (random or custom aliases), redirects them, and tracks click analytics per link.

A beginner-friendly project demonstrating that FastAPI works perfectly well with the Python standard-library `sqlite3` module and hand-written SQL.

## Features

- 🔗 **Shorten URLs** — auto-generated cryptographically-random 6-character base62 codes
- ✏️ **Custom aliases** — pick your own slug (`3–20` chars: `A–Z a–z 0–9 _ -`)
- ⏳ **Optional expiry** — links can auto-expire after 1–3650 days (expired links return `410 Gone`)
- ↪️ **Redirects** — `307 Temporary Redirect` preserves the original HTTP method
- 📊 **Click analytics** — total clicks, last-clicked timestamp, and per-day counts for the last 7 days
- 🏆 **Leaderboard** — top-N most-clicked links
- 🗑️ **Delete links** — click history is removed automatically via a foreign-key cascade
- 📖 **Auto-generated docs** — Swagger UI at `/docs`, ReDoc at `/redoc`

## Tech Stack

| Component  | Choice                                  |
| ---------- | --------------------------------------- |
| Language   | Python ≥ 3.12                           |
| Framework  | FastAPI (≥ 0.110) + Uvicorn             |
| Validation | Pydantic v2 (`AnyHttpUrl`, field rules) |
| Storage    | SQLite via stdlib `sqlite3` (no ORM)    |
| Tooling    | [uv](https://docs.astral.sh/uv/) (`uv.lock`, `uv_build`) |

## Project Structure

```
.
├── pyproject.toml            # Project metadata & dependencies
├── uv.lock                   # Locked dependency versions (uv)
├── .python-version           # 3.12
├── shortener.db              # SQLite database (created on first run if missing)
└── src/
    ├── app/
    │   ├── __init__.py
    │   ├── main.py           # FastAPI app: routes, code generation, click tracking
    │   ├── db.py             # SQLite schema, connection helper (no ORM)
    │   └── schemas.py        # Pydantic request/response models
    └── url_shortener/
        └── __init__.py       # Packaging stub (uv scaffold)
```

## Getting Started

### Prerequisites

- Python **3.12+**
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (recommended) — or plain `pip`

### Install

```bash
git clone https://github.com/anuj2731997/url_shortener.git
cd url_shortener
uv sync
```

<details>
<summary>Using pip instead of uv</summary>

```bash
python -m venv .venv && source .venv/bin/activate
pip install "fastapi[standard]" uvicorn pydantic
```

</details>

### Run

> ⚠️ **Layout note:** the app lives under `src/`, so `uvicorn app.main:app` fails from the repo root
> (`ModuleNotFoundError: No module named 'app'`). Run it from `src/` or put `src/` on `PYTHONPATH`:

```bash
# Option A — from the repo root
PYTHONPATH=src uv run uvicorn app.main:app --reload

# Option B — from inside src/
cd src
uv run --project .. uvicorn app.main:app --reload
```

Then open:

- **API:** http://127.0.0.1:8000
- **Swagger UI (try the endpoints interactively):** http://127.0.0.1:8000/docs
- **ReDoc:** http://127.0.0.1:8000/redoc

The SQLite database (`shortener.db`) and its tables are created automatically on startup.

## API Reference

| Method   | Endpoint          | Description                                   | Success            |
| -------- | ----------------- | --------------------------------------------- | ------------------ |
| `POST`   | `/shorten`        | Create a short link                           | `201 Created`      |
| `GET`    | `/{code}`         | Redirect to the long URL (counts a click)     | `307 Redirect`     |
| `GET`    | `/{code}/stats`   | Analytics for one link                        | `200 OK`           |
| `GET`    | `/stats/top`      | Top links by clicks (`limit` 1–100, default 10) | `200 OK`         |
| `DELETE` | `/{code}`         | Delete a link and its click history           | `204 No Content`   |
| `GET`    | `/health`         | Health check                                  | `200 OK`           |

Error responses: `404` (unknown code) · `409` (alias taken) · `410` (link expired) · `422` (invalid payload) · `503` (code generation exhausted retries)

### Shorten a URL

```bash
curl -X POST http://127.0.0.1:8000/shorten \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.example.com/some/very/long/page"}'
```

```json
{
  "short_code": "KEC5lr",
  "short_url": "http://localhost:8000/KEC5lr",
  "long_url": "https://www.example.com/some/very/long/page",
  "expires_at": null
}
```

### Custom alias with expiry

```bash
curl -X POST http://127.0.0.1:8000/shorten \
  -H "Content-Type: application/json" \
  -d '{"url": "https://fastapi.tiangolo.com", "custom_alias": "fapi", "expires_in_days": 7}'
```

- `custom_alias` must match `^[A-Za-z0-9_-]{3,20}$`; a taken alias returns `409 Conflict`.
- `expires_in_days` must be between `1` and `3650`.

### Use the short link

```bash
curl -i http://127.0.0.1:8000/fapi
# HTTP/1.1 307 Temporary Redirect
# location: https://fastapi.tiangolo.com
```

Each hit increments the click counter and records a timestamped row for analytics. After expiry, the same request returns `410 Gone`.

### Per-link analytics

```bash
curl http://127.0.0.1:8000/fapi/stats
```

```json
{
  "short_code": "fapi",
  "long_url": "https://fastapi.tiangolo.com/",
  "created_at": "2026-08-18T16:01:15Z",
  "expires_at": "2026-08-25T16:01:15Z",
  "total_clicks": 2,
  "last_clicked_at": "2026-08-18T16:01:15Z",
  "clicks_by_day": { "2026-08-18": 2 }
}
```

### Top links & housekeeping

```bash
curl "http://127.0.0.1:8000/stats/top?limit=5"   # limit clamped to 1–100
curl -X DELETE http://127.0.0.1:8000/fapi         # 204; further lookups return 404
curl http://127.0.0.1:8000/health                 # {"status": "ok"}
```

## How It Works

**Short-code generation** — 6 characters drawn from a 62-symbol alphabet (`a–z A–Z 0–9`) using `secrets.choice` (CSPRNG), giving ~56.8 billion possible codes. On an (unlikely) database collision it retries up to 10 times before returning `503`.

**Storage** — two tables, managed with plain SQL (see `src/app/db.py`):

```sql
links  (code TEXT PRIMARY KEY, url TEXT NOT NULL, created_at INTEGER NOT NULL,
        expires_at INTEGER, clicks INTEGER NOT NULL DEFAULT 0, last_clicked_at INTEGER)

clicks (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL,
        clicked_at INTEGER NOT NULL,
        FOREIGN KEY (code) REFERENCES links(code) ON DELETE CASCADE)
```

- `PRAGMA foreign_keys = ON` plus `ON DELETE CASCADE` means deleting a link also wipes its click history.
- Timestamps are Unix epoch seconds, rendered as UTC datetimes in responses.
- `check_same_thread=False` allows FastAPI's threadpool to share connections safely; `row_factory = sqlite3.Row` makes rows dict-like.

**Click tracking** — every redirect transactionally increments `links.clicks`, updates `last_clicked_at`, and inserts a row into `clicks` (the per-day analytics are `GROUP BY` queries over that table).

## Configuration

| Environment variable | Default        | Purpose                |
| -------------------- | -------------- | ---------------------- |
| `SHORTENER_DB`       | `shortener.db` | Path to the SQLite file |

Example: `SHORTENER_DB=/tmp/test.db uvicorn app.main:app`

## Notes & Limitations

- **`short_url` base is hardcoded** to `http://localhost:8000` in `POST /shorten` responses — make it configurable if you deploy behind a real domain.
- `shortener.db` is committed to the repo; you'll likely want to add it to `.gitignore`.
- `src/url_shortener/__init__.py` is leftover `uv init` scaffolding (`url-shortener` console script prints "Hello from url-shortener!"); the real app is the `app` package.
- Single-node by design: SQLite is fine for a demo/learning project, but horizontal scaling would need a shared database (e.g., PostgreSQL) and atomic counter updates.
- No authentication — anyone who can reach the service can create or delete links.

## License

No license specified yet — add one (e.g., MIT) if you plan to share the project.
