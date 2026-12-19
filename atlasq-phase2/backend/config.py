"""Environment-driven configuration with safe defaults for ATLAS-Q Phase-2."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent
MODELS_DIR = BACKEND_DIR / "models"
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = BACKEND_DIR / "data"

MODELS_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Optional lightweight .env loader (no external dependency required)
def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    try:
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


_load_dotenv(BASE_DIR / ".env")

APP_NAME = "ATLAS-Q Phase-2"
TEAM_NAME = "Team Quantum Leapers"
TEAM_ID = "HWA26-UTXR"
KAKINADA_LAT = 16.9891
KAKINADA_LON = 82.2475

DB_PATH = Path(os.environ.get("ATLASQ_DB_PATH", str(DATA_DIR / "atlasq_phase2.db")))
SECRET_KEY = os.environ.get("ATLASQ_SECRET_KEY") or secrets.token_hex(32)
TOKEN_TTL_SECONDS = int(os.environ.get("TOKEN_TTL_SECONDS", "28800"))
RATE_LIMIT_PER_MIN = int(os.environ.get("RATE_LIMIT_PER_MIN", "60"))
NOWCAST_CACHE_SECONDS = int(os.environ.get("NOWCAST_CACHE_SECONDS", "1800"))

INDIAN_WEATHER_API_KEY = os.environ.get("INDIAN_WEATHER_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

HTTP_TIMEOUT_SECONDS = float(os.environ.get("HTTP_TIMEOUT_SECONDS", "3.0"))

# Demo credentials seeded ONLY as PBKDF2-SHA256 hashes in SQLite.
SEED_ACCOUNTS = (
    ("analyst_kkd", "Analyst@123", "analyst", "Kakinada Weather Analyst"),
    ("officer_kkd", "Officer@123", "district_officer", "Kakinada District Officer"),
    ("admin_kkd", "Admin@123", "admin", "ATLAS-Q System Admin"),
)


def redact_secrets(text: str) -> str:
    """Mask any configured secret values from log/response strings."""
    result = str(text)
    for secret in (SECRET_KEY, INDIAN_WEATHER_API_KEY, TELEGRAM_BOT_TOKEN):
        if secret and len(secret) >= 6:
            result = result.replace(secret, "[REDACTED]")
    return result
