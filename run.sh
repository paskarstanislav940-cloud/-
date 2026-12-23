#!/usr/bin/env bash
# Первый запуск ставит зависимости, дальше pip вызывается, только если изменился requirements.txt.
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
if ! cmp -s requirements.txt .venv/installed.txt; then
  echo "Ставлю пакеты, это один раз..."
  .venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
  cp requirements.txt .venv/installed.txt
fi
exec .venv/bin/python run.py "$@"
