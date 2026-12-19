#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
python3 -m pip install -r requirements.txt
python3 -c "from backend import db, r1_nowcast; db.init_db(); r1_nowcast.train_and_persist_model(force=False)"
python3 perf_check.py
pytest
exec uvicorn backend.main:app --host 0.0.0.0 --port "${PORT:-8000}"
