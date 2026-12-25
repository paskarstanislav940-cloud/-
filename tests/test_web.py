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
