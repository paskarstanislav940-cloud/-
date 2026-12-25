import shutil
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import vacancy_parser as p
import web

H = {"X-Vacancy-Parser": "1"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    shutil.copy(ROOT / "config.yaml", tmp_path)
    for key in web.KEYS:
        monkeypatch.setenv(key, "")
    for name in p.SOURCES:
        monkeypatch.setitem(p.SOURCES, name, lambda http, cfg: iter([]))
    items = [p.Vacancy("Копирайтер", "https://example.com/1", "Djinni", "Статьи для блога. " * 30, remote=True)]
    monkeypatch.setitem(p.SOURCES, "djinni", lambda http, cfg: iter(items))
    c = web.create_app(tmp_path).test_client()
    c.base = tmp_path
    return c


def search(c, **body):
    assert c.post("/api/run", json=body, headers=H, base_url="http://127.0.0.1:8765").status_code == 200
    for _ in range(100):
        state = get(c, "/api/run").json
        if not state["running"]:
            assert not state["error"]
            return
        time.sleep(0.05)
    raise AssertionError("поиск не закончился")


def get(c, path): return c.get(path, base_url="http://127.0.0.1:8765")
def post(c, path, body): return c.post(path, json=body, headers=H, base_url="http://127.0.0.1:8765")


def test_search_mark_and_rescore_keep_user_work(client):
    search(client)
    row = get(client, "/api/vacancies").json[0]
    assert row["mark"] == "new" and row["scored_by"] == "rules" and row["description"]
    assert post(client, "/api/vacancies", {"id": row["id"], "field": "mark", "value": "saved"}).status_code == 200
    post(client, "/api/vacancies", {"id": row["id"], "field": "proposal_draft", "value": "Мой текст"})
    search(client, rescore=True)
    rows = get(client, "/api/vacancies").json
    assert len(rows) == 1 and rows[0]["mark"] == "saved" and rows[0]["proposal_draft"] == "Мой текст"
    assert get(client, "/export.xlsx?mark=saved").data[:2] == b"PK"
    assert not list((client.base / "output").glob("*.csv"))


def test_foreign_sites_are_refused(client):
    assert client.get("/api/vacancies", base_url="http://evil.example").status_code == 403
    assert client.post("/api/run", json={}, base_url="http://127.0.0.1:8765").status_code == 403
    assert post(client, "/api/vacancies", {"id": "x", "field": "title", "value": "y"}).status_code == 400
    assert post(client, "/api/vacancies", {"id": "x", "field": "mark", "value": "new"}).status_code == 404


def test_settings_saved_without_leaking_keys(client):
    data = get(client, "/api/settings").json
    data.update(channels=["a", "a", " b "], max_age_days=7, keys={"ANTHROPIC_API_KEY": "sk-secret"})
    resp = post(client, "/api/settings", data)
    assert resp.json["channels"] == ["a", "b"] and resp.json["keys"]["ANTHROPIC_API_KEY"] is True
    assert "sk-secret" not in resp.text and "sk-secret" in (client.base / ".env").read_text()
    cfg = p.load_config(client.base / "config.yaml", client.base)
    assert cfg["max_age_days"] == 7 and cfg["sources"]["telegram"]["pages"] == 3
    assert post(client, "/api/settings", {**data, "languages": []}).status_code == 400
    assert post(client, "/api/settings", {**data, "max_per_run": "x"}).status_code == 400


def test_custom_sites_survive_settings(client, monkeypatch):
    monkeypatch.setattr(p, "read_site", lambda http, url, name: [p.Vacancy("Автор", url + "/1", name)])
    assert post(client, "/api/sites/check", {"url": "example.com/jobs"}).json["count"] == 1
    assert post(client, "/api/sites/check", {"url": "127.0.0.1/x"}).status_code == 400
    assert post(client, "/api/sites/check", {"url": "javascript:alert(1)"}).status_code == 400
    post(client, "/api/sites", {"url": "example.com/jobs", "remote": True})
    post(client, "/api/sites", {"url": "@channel", "name": "Канал"})
    data = get(client, "/api/settings").json
    assert [s["url"] for s in data["sites"]] == ["https://example.com/jobs", "https://t.me/channel"]
    assert data["sites"][0]["name"] == "example.com"
    assert len(post(client, "/api/settings", data).json["sites"]) == 2
    assert len(post(client, "/api/sites/delete", {"url": "https://t.me/channel"}).json["sites"]) == 1


def test_prompt_and_rewrite(client, monkeypatch):
    search(client)
    row = get(client, "/api/vacancies").json[0]
    assert "Статьи для блога" in post(client, "/api/prompt", {"id": row["id"]}).json["text"]
    assert post(client, "/api/draft", {"id": row["id"]}).status_code == 400
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(p.ClaudeScorer, "_ask", lambda self, system, prompt, schema, title: schema(proposal_draft="Живой " + title))
    assert post(client, "/api/draft", {"id": row["id"], "wish": "короче"}).json["text"] == "Живой Копирайтер"
    assert get(client, "/api/vacancies").json[0]["proposal_draft"] == "Живой Копирайтер"


def wait(c):
    for _ in range(100):
        if not get(c, "/api/run").json["running"]:
            return get(c, "/api/run").json
        time.sleep(0.05)
    raise AssertionError


def test_monitor_reports_only_new(client, monkeypatch):
    calls, items = [], [p.Vacancy("Копирайтер", "https://example.com/1", "Djinni", "Статьи для блога. " * 30, remote=True)]
    monkeypatch.setitem(p.SOURCES, "djinni", lambda http, cfg: iter(items))
    monkeypatch.setattr(p, "telegram_api", lambda token, method, **kw: calls.append(kw["text"]))
    monitor = client.application.extensions["monitor"]
    monitor.tick(1000)
    assert not get(client, "/api/run").json["running"] and monitor.next_at is None
    on = {"enabled": True, "minutes": 60, "min_score": 60, "telegram": True}
    assert post(client, "/api/monitor", {**on, "minutes": 1}).status_code == 400
    assert post(client, "/api/monitor", on).json["enabled"]
    monitor.tick(1000)
    assert wait(client)["monitor"]["batch"] == 1 and len(calls) == 1
    items.append(p.Vacancy("Корректор <книг>", "https://example.com/2", "Djinni", "Вычитка текста. " * 30, remote=True))
    monitor.tick(2000)
    assert wait(client)["monitor"]["batch"] == 1
    monitor.tick(1000 + 3600)
    state = wait(client)["monitor"]
    assert state["last"] == ["Корректор <книг>"] and "Корректор &lt;книг&gt;" in calls[1] and "Копирайтер" not in calls[1]
    monitor.tick(1000 + 7200)
    assert wait(client)["monitor"]["batch"] == 2 and len(calls) == 2
    post(client, "/api/settings", get(client, "/api/settings").json)
    assert get(client, "/api/monitor").json["enabled"]


def test_unsent_notification_is_retried(client, monkeypatch):
    post(client, "/api/monitor", {"enabled": True, "minutes": 60, "min_score": 60, "telegram": True})
    monitor, sent = client.application.extensions["monitor"], []

    def fail(*a, **kw): raise RuntimeError("Telegram не ответил")
    monkeypatch.setattr(p, "telegram_api", fail)
    row = {"id": "1", "title": "Автор", "url": "https://e.com", "company": "", "budget_or_salary": "", "source": "X", "ai_fit_score": 80}
    monitor.found([row])
    assert monitor.error
    monkeypatch.setattr(p, "telegram_api", lambda *a, **kw: sent.append(kw["text"]))
    monitor.found([])
    assert len(sent) == 1 and not monitor.error


def test_connect_telegram(client, monkeypatch):
    for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.setenv(key, "")
    updates = []
    monkeypatch.setattr(p, "telegram_api", lambda token, method, **kw: {"getMe": {"username": "my_bot"}, "getUpdates": updates}.get(method))
    token = "123456:" + "a" * 35
    assert post(client, "/api/monitor/telegram", {"token": "мусор"}).status_code == 400
    assert "@my_bot" in post(client, "/api/monitor/telegram", {"token": token}).json["error"]
    updates.append({"message": {"chat": {"id": 77, "type": "private", "first_name": "Анна"}}})
    assert post(client, "/api/monitor/telegram", {"token": token}).json["name"] == "Анна"
    assert get(client, "/api/monitor").json["connected"] and "77" in (client.base / ".env").read_text()


def test_telegram_error_hides_token(monkeypatch):
    def boom(url, **kw): raise p.requests.ConnectionError(url)
    monkeypatch.setattr(p.requests, "post", boom)
    with pytest.raises(RuntimeError) as err:
        p.telegram_api("123:secret", "getMe")
    assert "secret" not in str(err.value)
