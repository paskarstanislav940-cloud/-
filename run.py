"""Запуск: python run.py [--port 8787] [--no-browser]"""
import argparse
import threading
import webbrowser

import uvicorn

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    url = f"http://127.0.0.1:{a.port}"
    if not a.no_browser:
        threading.Timer(1.5, webbrowser.open, (url,)).start()
    print(f"Интерфейс: {url}  (остановить — Ctrl+C)")
    uvicorn.run("app.main:app", host="127.0.0.1", port=a.port, log_level="warning")
