#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH" PYTHONPATH="$PWD" OPENBLAS_NUM_THREADS=1
export STATE_DIR="${STATE_DIR:-$PWD/runtime}"
if [ -f .env ]; then set -a; source .env; set +a; fi
trap 'kill $(jobs -pr) 2>/dev/null || true' EXIT
python -m uvicorn app.main:app --app-dir task1-knowledge-brain --port 8101 --no-access-log &
python -m uvicorn app.main:app --app-dir task3-meeting-scope --port 8103 --no-access-log &
for port in 8101 8103; do
 for i in {1..100}; do curl -fs "http://127.0.0.1:$port/health" >/dev/null && break; sleep .3; done
 curl -fs "http://127.0.0.1:$port/health" || exit 1
done
(cd task2-inbox-agent && exec node dist/src/server.js) &
wait -n
