"""Запуск: python run.py [--port 8787] [--no-browser]"""
import argparse
import threading
import time
import urllib.request
import webbrowser


def is_ours(url: str) -> bool:
    try:
        # мимо системного прокси: адрес локальный
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=1) as r:
            return "<title>Нарезка 9:16</title>" in r.read(2000).decode("utf-8", "replace")
    except OSError:
        return False


def open_when_ready(url: str) -> None:
    for _ in range(300):
        if is_ours(url):
            webbrowser.open(url)
            return
        time.sleep(0.1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    url = f"http://127.0.0.1:{a.port}"
    if is_ours(url):
        print(f"Уже запущено: {url}")
        if not a.no_browser:
            webbrowser.open(url)
        raise SystemExit

    import uvicorn

    if not a.no_browser:
        threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()
    print(f"Интерфейс: {url}  (остановить: Ctrl+C или закрыть окно)")
    uvicorn.run("app.main:app", host="127.0.0.1", port=a.port, log_level="warning")
