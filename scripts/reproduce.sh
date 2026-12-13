#!/usr/bin/env bash
# One-command reproduction: install pinned clients, run the full version matrix,
# render the HTML report and run the test suite.
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-python3}"
if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null 2>&1; then uv venv -q .venv --python "$PY"; else "$PY" -m venv .venv; fi
fi
if command -v uv >/dev/null 2>&1; then
  uv pip install -q --python .venv/bin/python -r requirements-dev.lock
else
  .venv/bin/pip install -q -r requirements-dev.lock
fi

.venv/bin/python -m arl install --matrix
.venv/bin/python -m arl run --matrix --jobs "${JOBS:-8}"
.venv/bin/python scripts/verify_results.py --matrix
.venv/bin/python -m arl report
# The tests compare this fresh run with the newest committed snapshot and the packaged evidence.
.venv/bin/python -m pytest -q
.venv/bin/python scripts/validate_corpus.py --check
echo "Report: report/index.html"
