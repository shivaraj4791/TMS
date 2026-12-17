#!/bin/sh
# MARKANDEYA TAILORS shop app - start on Linux/macOS. First run installs (needs internet once).
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt || exit 1
fi
exec .venv/bin/python run.py "$@"
