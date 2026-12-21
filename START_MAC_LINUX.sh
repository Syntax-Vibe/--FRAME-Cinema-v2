#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
python3 -m pip install -r requirements.txt
python3 -m uvicorn web.server:app --host 127.0.0.1 --port 8000
