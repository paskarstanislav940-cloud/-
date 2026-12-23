#!/usr/bin/env bash
# Первый запуск создаёт .venv и ставит зависимости, дальше просто открывает интерфейс.
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
exec .venv/bin/python run.py "$@"
