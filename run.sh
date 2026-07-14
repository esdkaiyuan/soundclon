#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt
echo "启动中... 打开 http://127.0.0.1:8000"
uvicorn app.main:app --host 127.0.0.1 --port 8000
