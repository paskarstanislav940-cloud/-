#!/bin/bash
# Запуск двойным щелчком на macOS (на Linux: ./START.command)
cd "$(dirname "$0")" || exit 1
fail() { echo; echo "Не получилось. Причина выше, подробности в logs/parser.log"; read -rp "Нажмите Enter..."; exit 1; }

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    echo "Нужен Python 3.10 или новее: https://www.python.org/downloads/"
    echo "Установите его и запустите этот файл ещё раз."
    read -rp "Нажмите Enter..."; exit 1
fi
if [ ! -x .venv/bin/python ]; then
    echo "Первый запуск: подготовка займёт несколько минут..."
    python3 -m venv .venv || fail
fi
if ! cmp -s requirements.txt .venv/installed.txt; then
    echo "Устанавливаю библиотеки..."
    .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt || fail
    cp requirements.txt .venv/installed.txt
fi
[ -f .env ] || cp .env.example .env
.venv/bin/python vacancy_parser.py --open || fail
