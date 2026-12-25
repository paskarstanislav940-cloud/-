#!/usr/bin/env python3
"""Сайт поверх vacancy_parser.py. Работает только на этом компьютере: http://127.0.0.1:8765"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import socket
import sys
import threading
import time
import webbrowser
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit

import requests
from dotenv import load_dotenv, set_key
from flask import Flask, abort, jsonify, request, send_file

import vacancy_parser as vp

BASE_DIR = vp.BASE_DIR
MARKS = ("new", "saved", "applied", "hidden")
KEYS = ("ANTHROPIC_API_KEY", "FREELANCEHUNT_TOKEN")
APP_ID = "vacancy-parser"
INTERVALS = (30, 60, 120, 240, 720)  # минуты; чаще незачем и невежливо к сайтам
MONITOR = {"enabled": False, "minutes": 60, "min_score": 60, "use_ai": False, "telegram": False}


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

    def start(self, cfg: dict, no_ai: bool, rescore: bool, on_new=None) -> bool:
        """on_new получает вакансии, которых до этого поиска не было."""
        with self.lock:
            if self.running:
                return False
            self.running, self.error = True, ""
        self.tail.lines.clear()
        threading.Thread(target=self._work, args=(cfg, no_ai, rescore, on_new), daemon=True).start()
        return True

    def _work(self, cfg: dict, no_ai: bool, rescore: bool, on_new) -> None:
        try:
            store = open_store(self.base_dir)
            # Пустой сайт при непустой истории: раньше запускали версию без сайта.
            known = {r["id"] for r in store.results()}
            if rescore or not known:
                store.forget_seen()
            store.close()
            vp.run(cfg, no_ai=no_ai, base_dir=self.base_dir, site=True)
            if on_new:
                store = open_store(self.base_dir)
                rows = [r for r in store.results() if r["id"] not in known]
                store.close()
                on_new(rows)
        except (Exception, SystemExit) as exc:
            vp.log.exception("Поиск остановился")
            self.error = str(exc) or type(exc).__name__
        finally:
            self.running = False


class Monitor:
    """Повторяет поиск по расписанию и сообщает только о новых вакансиях."""

    def __init__(self, base_dir: Path, config: Path, job: Job):
        self.base_dir, self.config, self.job = base_dir, config, job
        self.next_at: float | None = None
        self.batch, self.fresh, self.last, self.unsent, self.error = 0, [], [], [], ""

    def settings(self) -> dict:
        return {**MONITOR, **(read_overlay(self.base_dir).get("monitor") or {})}

    def tick(self, now: float) -> None:
        options = self.settings()
        if not options["enabled"]:
            self.next_at = None
            return
        if self.next_at is None or now >= self.next_at:
            cfg = vp.load_config(self.config, self.base_dir)
            if self.job.start(cfg, no_ai=not options["use_ai"], rescore=False, on_new=self.found):
                self.next_at = now + options["minutes"] * 60

    def found(self, rows: list[dict]) -> None:
        options = self.settings()
        rows = [r for r in rows if r["ai_fit_score"] >= options["min_score"]]
        if rows:
            self.last = [r["title"] for r in rows]
            self.fresh = [r["id"] for r in rows] + self.fresh
            self.batch += 1
            vp.log.info("Мониторинг: новых вакансий %d", len(rows))
        if not options["telegram"]:
            self.unsent, self.error = [], ""
            return
        self.unsent = rows + self.unsent  # не дошло в прошлый раз, уйдёт сейчас
        if not self.unsent:
            return
        try:
            vp.telegram_api(os.getenv("TELEGRAM_BOT_TOKEN", ""), "sendMessage", chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
                            text=vp.digest_text(self.unsent), parse_mode="HTML", link_preview_options={"is_disabled": True})
            self.unsent, self.error = [], ""
        except RuntimeError as exc:
            self.error = str(exc)
            vp.log.error("Уведомление не отправлено: %s", exc)

    def state(self) -> dict:
        return {"enabled": self.settings()["enabled"], "next_at": self.next_at, "batch": self.batch,
                "fresh": self.fresh, "last": self.last, "error": self.error}

    def loop(self) -> None:
        # Сверяемся с часами, а не спим весь интервал: после сна компьютера проверка начнётся сразу.
        while True:
            time.sleep(5)
            try:
                self.tick(time.time())
            except (Exception, SystemExit) as exc:
                vp.log.error("Мониторинг: %s", exc)
                time.sleep(60)


def open_store(base_dir: Path) -> vp.SeenStore:
    return vp.SeenStore(base_dir / "data" / "seen.sqlite")


def str_list(value) -> list[str]:
    if not isinstance(value, list):
        abort(400, "ожидался список")
    return list(dict.fromkeys(str(x).strip() for x in value if str(x).strip()))


def read_overlay(base_dir: Path) -> dict:
    path = base_dir / "data" / "settings.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write_overlay(base_dir: Path, overlay: dict) -> None:
    path = base_dir / "data" / "settings.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(overlay, ensure_ascii=False, indent=2), encoding="utf-8")


def site_url(value) -> str:
    """Адрес из поля ввода: @канал, t.me/канал, example.com/jobs или полный адрес."""
    url = str(value or "").strip()
    if url.startswith("@"):
        url = "t.me/" + url[1:]
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or "." not in host or host.replace(".", "").isdigit() or " " in url:
        abort(400, "Не похоже на адрес сайта. Пример: https://example.com/jobs или @канал")
    return url


def public_settings(cfg: dict) -> dict:
    sources, ai = cfg.get("sources") or {}, cfg.get("ai") or {}
    return {
        "profile": {k: (cfg.get("profile") or {}).get(k) or "" for k in ("name", "about", "portfolio_url")},
        "languages": cfg.get("languages", []), "exclude": cfg.get("exclude", []),
        "exclude_words": cfg.get("exclude_words", []), "max_age_days": cfg.get("max_age_days", 14),
        "max_per_run": ai.get("max_per_run", 40), "any_country": bool(cfg.get("any_country", True)),
        "my_regions": cfg.get("my_regions", []), "sites": (sources.get("custom") or {}).get("sites") or [],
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
            "any_country": bool(data.get("any_country")), "my_regions": str_list(data.get("my_regions")),
            "exclude_words": str_list(data.get("exclude_words")), "max_age_days": age,
            "ai": {"max_per_run": limit}, "sources": sources}


def create_app(base_dir: Path = BASE_DIR, config: Path | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    config = config or base_dir / "config.yaml"
    job = Job(base_dir)
    monitor = app.extensions["monitor"] = Monitor(base_dir, config, job)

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
        return jsonify(running=job.running, error=job.error, log=list(job.tail.lines), monitor=monitor.state())

    @app.post("/api/run")
    def run_start():
        data = request.get_json()
        cfg = vp.load_config(config, base_dir)
        if not job.start(cfg, no_ai=not data.get("use_ai"), rescore=bool(data.get("rescore"))):
            abort(409, "Поиск уже идёт")
        if monitor.next_at:
            monitor.next_at = time.time() + monitor.settings()["minutes"] * 60
        return jsonify(ok=True)

    def monitor_page():
        return jsonify(**monitor.settings(), connected=bool(os.getenv("TELEGRAM_BOT_TOKEN", "").strip() and
                                                            os.getenv("TELEGRAM_CHAT_ID", "").strip()),
                       has_key=bool(os.getenv("ANTHROPIC_API_KEY", "").strip()), error=monitor.error)

    @app.get("/api/monitor")
    def monitor_get():
        return monitor_page()

    @app.post("/api/monitor")
    def monitor_save():
        data = request.get_json()
        if data.get("minutes") not in INTERVALS or data.get("min_score") not in (60, 75, 90):
            abort(400, "неверное значение")
        old, new = monitor.settings(), {k: data[k] if k in ("minutes", "min_score") else bool(data.get(k)) for k in MONITOR}
        write_overlay(base_dir, {**read_overlay(base_dir), "monitor": new})
        if old["minutes"] != new["minutes"] and monitor.next_at:
            monitor.next_at = time.time() + new["minutes"] * 60
        return monitor_page()

    @app.post("/api/monitor/telegram")
    def monitor_telegram():
        """Находит чат человека, который написал боту, и шлёт туда проверочное сообщение."""
        token = str(request.get_json().get("token") or "").strip() or os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        if not re.fullmatch(r"\d+:[\w-]{30,}", token, re.A):
            abort(400, "Это не похоже на токен бота. Скопируйте его из ответа @BotFather целиком")
        try:
            bot = vp.telegram_api(token, "getMe")["username"]
            chats = [m["chat"] for u in vp.telegram_api(token, "getUpdates")
                     if (m := u.get("message")) and m["chat"]["type"] == "private"]
            if not chats:
                abort(400, f"Откройте в Telegram бота @{bot}, нажмите «Старт» и попробуйте ещё раз")
            chat = chats[-1]
            vp.telegram_api(token, "sendMessage", chat_id=chat["id"], text="Готово! Сюда будут приходить новые вакансии.")
        except RuntimeError as exc:
            abort(400, str(exc))
        for name, value in (("TELEGRAM_BOT_TOKEN", token), ("TELEGRAM_CHAT_ID", str(chat["id"]))):
            set_key(base_dir / ".env", name, value)
            os.environ[name] = value
        return jsonify(name=chat.get("first_name") or chat.get("username") or "", bot=bot)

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
        overlay["sources"]["custom"]["sites"] = current_sites()
        overlay["monitor"] = monitor.settings()
        write_overlay(base_dir, overlay)
        for name, value in keys.items():
            set_key(base_dir / ".env", name, value)
            os.environ[name] = value
        return jsonify(public_settings(vp.load_config(config, base_dir)))

    def current_sites() -> list[dict]:
        cfg = vp.load_config(config, base_dir)
        return ((cfg.get("sources") or {}).get("custom") or {}).get("sites") or []

    def save_sites(sites: list[dict]):
        overlay = read_overlay(base_dir)
        overlay.setdefault("sources", {}).setdefault("custom", {}).update(enabled=True, sites=sites)
        write_overlay(base_dir, overlay)
        return jsonify(sites=sites)

    @app.post("/api/sites/check")
    def check_site():
        url = site_url(request.get_json().get("url"))
        http = vp.Http({"delay_seconds": [0.5, 1], "timeout": 20, "retries": 1})
        try:
            found = vp.read_site(http, url, urlsplit(url).netloc)
        except (vp.SourceBlocked, requests.RequestException, ValueError, RuntimeError) as exc:
            abort(400, f"Не получилось прочитать сайт: {exc}")
        if not found:
            abort(400, "Списка вакансий на этой странице не видно. Откройте на сайте раздел или поиск, где вакансии идут "
                       "списком, и вставьте адрес оттуда")
        return jsonify(url=url, count=len(found), titles=[v.title for v in found[:6]])

    @app.post("/api/sites")
    def add_site():
        data = request.get_json()
        url = site_url(data.get("url"))
        sites = [s for s in current_sites() if s["url"] != url]
        name = str(data.get("name") or "").strip()[:60] or urlsplit(url).netloc.removeprefix("www.")
        return save_sites([*sites, {"name": name, "url": url, "remote": bool(data.get("remote"))}])

    @app.post("/api/sites/delete")
    def delete_site():
        url = request.get_json().get("url")
        return save_sites([s for s in current_sites() if s["url"] != url])

    def find_vacancy(item_id) -> tuple[dict, vp.Vacancy]:
        store = open_store(base_dir)
        try:
            row = next((r for r in store.results() if r["id"] == item_id), None)
        finally:
            store.close()
        if not row:
            abort(404, "вакансия не найдена")
        return row, vp.Vacancy(row["title"], row["url"], row["source"], row["description"] or "", row["company"] or "",
                               row["budget_or_salary"] or "")

    @app.post("/api/prompt")
    def prompt():
        _, v = find_vacancy(request.get_json().get("id"))
        return jsonify(text=vp.chat_prompt(v, vp.load_config(config, base_dir).get("profile")))

    @app.post("/api/draft")
    def draft():
        data = request.get_json()
        row, v = find_vacancy(data.get("id"))
        if not os.getenv("ANTHROPIC_API_KEY", "").strip():
            abort(400, "Сначала добавьте ключ Claude API в настройках")
        cfg = vp.load_config(config, base_dir)
        try:
            text = vp.ClaudeScorer(cfg.get("ai") or {}, cfg.get("profile")).rewrite(
                v, str(data.get("draft") or row["proposal_draft"] or ""), str(data.get("wish") or "").strip()[:500])
        except vp.AIUnavailable as exc:
            abort(400, f"Claude API: {exc}")
        if not text:
            abort(400, "Claude не ответил. Попробуйте ещё раз")
        store = open_store(base_dir)
        try:
            store.update_result(row["id"], "proposal_draft", text)
        finally:
            store.close()
        return jsonify(text=text)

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
    threading.Thread(target=app.extensions["monitor"].loop, daemon=True).start()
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
