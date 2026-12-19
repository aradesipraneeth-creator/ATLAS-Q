# ATLAS-Q Phase-2

Standalone, CPU-fast, Render-deployable multi-hazard platform for **Kakinada (`16.9891°N, 82.2475°E`)** built by **Team Quantum Leapers (`HWA26-UTXR`)** for **HackWithAditya 2026**.

## Architecture

```text
+-------------------------------------------------------------------+
|  Browser (360px Mobile-First Twisty UI · EN / TE / HI · Speech)   |
|  Leaflet Map  |  R2 Flood/QUBO  |  R3 Wards/PDF  |  R4 Audit Log  |
+------------------------------+------------------------------------+
                               | HTTP / Bearer HMAC Token
+------------------------------v------------------------------------+
|  FastAPI Single Web Service (uvicorn backend.main:app)            |
|  [Rate Limit 429] -> [Pydantic 422] -> [PBKDF2 + RBAC 403]        |
+-------+--------------------+--------------------+-----------------+
        |                    |                    |
        v                    v                    v
  R1 Nowcast Engine    R2 Flood + QUBO      R3 Alerts & Export
  Open-Meteo/Fallback  Vectorized NumPy 2D  6 Kakinada Wards
  HistGradBoost CPU    SA vs Greedy Base    GeoJSON + ReportLab PDF
        \                    |                    /
         +-------------------v-------------------+
                    SQLite (users, subs, audit_log)
```

## Demo Accounts (Seeded as PBKDF2-SHA256 Hashes)

| Username | Password | Role | Access |
| --- | --- | --- | --- |
| `analyst_kkd` | `Analyst@123` | `analyst` | View & Export (`403` on Dispatch & Audit) |
| `officer_kkd` | `Officer@123` | `district_officer` | View, Export & Dispatch (`403` on Audit) |
| `admin_kkd` | `Admin@123` | `admin` | Full access including `GET /api/r4/audit` |

## Environment Variables

Copy `.env.example` to `.env` (never commit `.env`):
- `ATLASQ_SECRET_KEY` — HMAC signing secret
- `RATE_LIMIT_PER_MIN` — Sliding-window API limit per IP (default `60`)
- `NOWCAST_CACHE_SECONDS` — R1 cache TTL (default `1800`)
- `INDIAN_WEATHER_API_KEY` — Optional IMD/weather overlay
- `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` — Optional Telegram sandbox dispatch

## Local Quick Start

```bash
cd atlasq-phase2
bash start.sh
```

Or with Docker Compose:

```bash
docker compose up
```

## Render Deployment

1. Push `atlasq-phase2/` to GitHub.
2. Create a Render Web Service using `render.yaml` (`rootDir: atlasq-phase2`).
3. Health check path is `/health`.

## API Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | Public | Health check |
| `POST` | `/api/auth/login` | Public | Issue HMAC bearer token |
| `GET` | `/api/r1/nowcast` | Public | 30-min cached 0–3h Kakinada nowcast |
| `POST` | `/api/r1/refresh` | Public | Force R1 refresh |
| `GET` | `/api/r1/skill` | Public | POD, FAR, CSI & confusion matrix |
| `POST` | `/api/r2/simulate` | Public | 24h flood sim + QUBO/SA vs greedy |
| `GET` | `/api/r3/scenarios` | Public | 6 wards across 50/100/150 mm |
| `GET` | `/api/r3/export/geojson` | Auth | Download GeoJSON bulletin |
| `GET` | `/api/r3/export/pdf` | Auth | Download 1-page ReportLab PDF + PNG |
| `POST` | `/api/r3/dispatch` | Officer/Admin | Sandbox dispatch receipt |
| `GET/POST` | `/api/r3/subscriptions` | Auth | Manage alert subscriptions |
| `GET` | `/api/r4/audit` | Admin | View SQLite `audit_log` |

## Tests & Performance Check

```bash
python3 perf_check.py
pytest --cov=backend --cov-report=term-missing
```
