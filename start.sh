#!/usr/bin/env bash
# Start BikeFit Assistant on Linux/macOS. Everything is installed on the first start.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Creating Python environment ..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r backend/requirements.txt
fi
exec .venv/bin/python run.py "$@"
