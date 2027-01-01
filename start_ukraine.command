#!/bin/bash
# macOS: двойной клик; Linux: ./start.command
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null; then
    echo "Python 3 не найден: установите с https://www.python.org/downloads/ и запустите снова."
    read -r -p "Enter - закрыть"
    exit 1
fi
if ! .venv/bin/python -c "import requests" 2>/dev/null; then
    echo "Первый запуск: устанавливаю библиотеку requests..."
    python3 -m venv .venv && .venv/bin/python -m pip install -q -r requirements.txt || {
        echo "Установка не удалась."; read -r -p "Enter - закрыть"; exit 1; }
fi
.venv/bin/python youtube_scraper.py --ua
read -r -p "Enter - закрыть"
