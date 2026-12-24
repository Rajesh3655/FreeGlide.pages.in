#!/bin/sh
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || python3 -m venv .venv || exit 1
.venv/bin/python -m pip install --disable-pip-version-check --quiet -r requirements.txt || exit 1
exec .venv/bin/python freeglide.py
