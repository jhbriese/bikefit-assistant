#!/usr/bin/env bash
# BikeFit Assistant unter Linux/macOS starten. Beim ersten Start wird alles installiert.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Erstelle Python-Umgebung ..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r backend/requirements.txt
fi
exec .venv/bin/python run.py "$@"
