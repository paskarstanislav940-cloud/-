#!/usr/bin/env python3
"""Сайт поверх vacancy_parser.py. Работает только на этом компьютере: http://127.0.0.1:8765"""
from __future__ import annotations

import argparse
import json
import logging
import os
import socket
import sys
import threading
import webbrowser
from collections import deque
from pathlib import Path

import requests
from dotenv import load_dotenv, set_key
from flask import Flask, abort, jsonify, request, send_file

import vacancy_parser as vp

BASE_DIR = vp.BASE_DIR
MARKS = ("new", "saved", "applied", "hidden")
KEYS = ("ANTHROPIC_API_KEY", "FREELANCEHUNT_TOKEN")
APP_ID = "vacancy-parser"


class LogTail(logging.Handler):
    """Последние строки журнала для показа на странице."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.lines: deque[str] = deque(maxlen=300)

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(record.getMessage())


class Job:
    """Один поиск за раз, в фоновом потоке."""

    def __init__(self, base_dir: Path):
        self.base_dir, self.lock, self.running, self.error = base_dir, threading.Lock(), False, ""
        self.tail = LogTail()
        vp.log.addHandler(self.tail)

    def start(self, cfg: dict, no_ai: bool, rescore: bool) -> bool:
        with self.lock:
            if self.running:
                return False
            self.running, self.error = True, ""
        self.tail.lines.clear()
        threading.Thread(target=self._work, args=(cfg, no_ai, rescore), daemon=True).start()
        return True

    def _work(self, cfg: dict, no_ai: bool, rescore: bool) -> None:
        try:
            store = open_store(self.base_dir)
            # Пустой сайт при непустой истории: раньше запускали версию без сайта.
            if rescore or not store.results():
                store.forget_seen()
            store.close()
            vp.run(cfg, no_ai=no_ai, base_dir=self.base_dir, site=True)
        except (Exception, SystemExit) as exc:
            vp.log.exception("Поиск остановился")
            self.error = str(exc) or type(exc).__name__
        finally:
            self.running = False


def open_store(base_dir: Path) -> vp.SeenStore:
    return vp.SeenStore(base_dir / "data" / "seen.sqlite")


def str_list(value) -> list[str]:
    if not isinstance(value, list):
        abort(400, "ожидался список")
    return list(dict.fromkeys(str(x).strip() for x in value if str(x).strip()))


def public_settings(cfg: dict) -> dict:
    sources, ai = cfg.get("sources") or {}, cfg.get("ai") or {}
    return {
        "profile": {k: (cfg.get("profile") or {}).get(k) or "" for k in ("name", "about", "portfolio_url")},
        "languages": cfg.get("languages", []), "exclude": cfg.get("exclude", []),
        "exclude_words": cfg.get("exclude_words", []), "max_age_days": cfg.get("max_age_days", 14),
        "max_per_run": ai.get("max_per_run", 40),
        "sources": {name: bool((sources.get(name) or {}).get("enabled")) for name in vp.SOURCES},
        "channels": (sources.get("telegram") or {}).get("channels", []),
        "djinni": (sources.get("djinni") or {}).get("keywords", []),
        "workua": (sources.get("workua") or {}).get("queries", []),
        # Сами ключи на страницу не отдаём, только признак, что они есть.
        "keys": {k: bool(os.getenv(k, "").strip()) for k in KEYS}}


def settings_overlay(data: dict) -> dict:
    """Проверяет форму настроек и переводит её в структуру config.yaml."""
    profile, enabled = data.get("profile") or {}, data.get("sources") or {}
    try:
        age, limit = int(data["max_age_days"]), int(data["max_per_run"])
    except (KeyError, TypeError, ValueError):
        abort(400, "Срок и лимит должны быть числами")
    if not 1 <= age <= 365 or not 1 <= limit <= 500:
        abort(400, "Срок: от 1 до 365 дней, лимит: от 1 до 500 вакансий")
    languages = [x for x in str_list(data.get("languages")) if x in ("RU", "UA", "EN")]
    if not languages:
        abort(400, "Выберите хотя бы один язык")
    sources = {name: {"enabled": bool(enabled.get(name))} for name in vp.SOURCES}
    sources["telegram"]["channels"] = str_list(data.get("channels"))
    sources["djinni"]["keywords"] = str_list(data.get("djinni"))
    sources["workua"]["queries"] = str_list(data.get("workua"))
    return {"profile": {k: str(profile.get(k) or "").strip() for k in ("name", "about", "portfolio_url")},
            "languages": languages, "exclude": [x for x in str_list(data.get("exclude")) if x in vp.EXCLUDE],
            "exclude_words": str_list(data.get("exclude_words")), "max_age_days": age,
            "ai": {"max_per_run": limit}, "sources": sources}


def create_app(base_dir: Path = BASE_DIR, config: Path | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    config = config or base_dir / "config.yaml"
    job = Job(base_dir)

    @app.before_request
    def only_this_page():
        # Чужой сайт, открытый в том же браузере, не должен управлять парсером.
        if request.host.rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
            abort(403)
        if request.method == "POST" and request.headers.get("X-Vacancy-Parser") != "1":
            abort(403)

    @app.after_request
    def headers(resp):
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        return resp

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(409)
    def as_json(exc):
        return jsonify(error=exc.description), exc.code

    @app.get("/")
    def index():
        return send_file(Path(__file__).resolve().parent / "web" / "index.html")

    @app.get("/api/ping")
    def ping():
        return jsonify(app=APP_ID)

    @app.get("/api/vacancies")
    def vacancies():
        store = open_store(base_dir)
        try:
            return jsonify(store.results())
        finally:
            store.close()

    @app.post("/api/vacancies")
    def update():
        data = request.get_json()
        field, value = data.get("field"), data.get("value")
        if field not in ("mark", "proposal_draft") or not isinstance(value, str) or \
                field == "mark" and value not in MARKS:
            abort(400, "неверное значение")
        store = open_store(base_dir)
        try:
            if not store.update_result(str(data.get("id")), field, value):
                abort(404, "вакансия не найдена")
        finally:
            store.close()
        return jsonify(ok=True)

    @app.get("/api/run")
    def run_status():
        return jsonify(running=job.running, error=job.error, log=list(job.tail.lines))

    @app.post("/api/run")
    def run_start():
        data = request.get_json()
        cfg = vp.load_config(config, base_dir)
        if not job.start(cfg, no_ai=not data.get("use_ai"), rescore=bool(data.get("rescore"))):
            abort(409, "Поиск уже идёт")
        return jsonify(ok=True)

    @app.get("/api/settings")
    def settings():
        return jsonify(public_settings(vp.load_config(config, base_dir)))

    @app.post("/api/settings")
    def save_settings():
        data = request.get_json()
        overlay = settings_overlay(data)
        keys = {k: str(v).strip() for k, v in (data.get("keys") or {}).items() if k in KEYS and str(v).strip()}
        if any(not v.isascii() or not v.isprintable() or " " in v for v in keys.values()):
            abort(400, "В ключе лишние символы. Скопируйте его ещё раз целиком")
        path = base_dir / "data" / "settings.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(overlay, ensure_ascii=False, indent=2), encoding="utf-8")
        for name, value in keys.items():
            set_key(base_dir / ".env", name, value)
            os.environ[name] = value
        return jsonify(public_settings(vp.load_config(config, base_dir)))

    @app.get("/export.xlsx")
    def export():
        mark = request.args.get("mark", "new")
        store = open_store(base_dir)
        try:
            rows = [r for r in store.results() if r["mark"] == mark]
        finally:
            store.close()
        path = vp.export_files(rows, {"excel": True}, base_dir / "output")[0]
        return send_file(path.resolve(), as_attachment=True, download_name=path.name)

    return app


def pick_port(first: int) -> tuple[int, bool]:
    """Свободный порт и признак, что сайт уже запущен на нём."""
    for port in range(first, first + 20):
        with socket.socket() as probe:
            probe.settimeout(0.5)
            if probe.connect_ex(("127.0.0.1", port)):
                return port, False
        try:
            with requests.Session() as session:
                session.trust_env = False  # системный прокси до этого компьютера не нужен
                if session.get(f"http://127.0.0.1:{port}/api/ping", timeout=2).json().get("app") == APP_ID:
                    return port, True
        except (requests.RequestException, ValueError, AttributeError):
            pass
    raise SystemExit("Не нашлось свободного порта. Перезагрузите компьютер и попробуйте снова")


def main() -> int:
    ap = argparse.ArgumentParser(description="Сайт для просмотра вакансий на этом компьютере")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="не открывать браузер")
    args = ap.parse_args()
    vp.setup_logging(False)
    load_dotenv(BASE_DIR / ".env")
    port, already = pick_port(args.port)
    url = f"http://127.0.0.1:{port}"
    if already:
        print(f"Сайт уже запущен: {url}")
        webbrowser.open(url)
        return 0
    app = create_app()
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    print(f"\nСайт открыт: {url}\nНе закрывайте это окно, пока пользуетесь сайтом.\n", flush=True)
    if not args.no_browser:
        threading.Timer(1, webbrowser.open, [url]).start()
    try:
        app.run(host="127.0.0.1", port=port, threaded=True)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
