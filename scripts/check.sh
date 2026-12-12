#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH" OPENBLAS_NUM_THREADS=1
ruff check --exclude .venv common task1-knowledge-brain task3-meeting-scope scripts
for d in task1-knowledge-brain task3-meeting-scope; do
 PYTHONPATH=".:$d" mypy common "$d/app" $(if [ -d "$d/agents" ]; then echo "$d/agents"; fi)
 PYTHONPATH=".:$d" pytest -q "$d"
done
(cd task2-inbox-agent && npm run lint && npm run check && npm run build && npm test)
