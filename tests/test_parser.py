import json
import sys
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import vacancy_parser as p

CFG = {"exclude": ["voice_calls", "office", "physical", "dating"], "languages": ["RU", "UA", "EN"], "max_age_days": 14}


def vac(title="Копирайтер", desc="Нужны статьи для блога", **kw):
    kw.setdefault("remote", True)
    return p.Vacancy(title, kw.pop("url", "https://example.com/1"), kw.pop("source", "Djinni"), desc, **kw)


@pytest.mark.parametrize("title,desc", [
    ("Копирайтер", "Статьи, без звонков и офиса"), ("Копирайтер", "Работа не в офисе, удалённо"),
    ("Копірайтер", "Без дзвінків, віддалено"), ("Chat support", "No phone calls, Microsoft Office needed"),
    ("SEO copywriter", "Strong call to action, back office"), ("Python-разработчик", "Опыт с AI приветствуется"),
    ("Перекладач з англійської", "Тексти для сайту"), ("Верстальщик HTML/CSS", "Верстка лендинга"),
    ("Бот для Kleinanzeigen", "Нужен бот"), ("Сюжет для хоррор-игры", "Нужен автор"),
    ("Python developer", "You make architecture calls and technical calls"),
    ("Технический писатель, копирайтер", "Работа в офисных программах"),
    ("Content manager", "Fully Remote or Hybrid work format"),
    ("Контент-менеджер", "Можливість працювати в гібридному форматі або віддалено")])
def test_kept(title, desc):
    assert p.rejection_reason(vac(title, desc), CFG) is None


@pytest.mark.parametrize("title,desc,why", [
    ("Копирайтер", "Нужны холодные звонки", "voice_calls"), ("Менеджер чата", "Нужно звонить клиентам", "voice_calls"),
    ("Chat support", "You will take inbound calls", "voice_calls"), ("Перекладач", "Робота в офісі", "office"),
    ("Python developer", "This is a hybrid role in Kyiv", "office"), ("Копирайтер", "Личные встречи", "physical"),
    ("Copywriter", "No AI content please", "ИИ"), ("Копірайтер", "Не приймаємо тексти, написані ШІ", "ИИ"),
    ("Чат-менеджер", "Підтримка діалогів у dating-компанії", "dating"),
    ("Оператор чату", "Вміє підтримати чат навіть з мовчазним співрозмовником", "dating"),
    ("Бухгалтер", "Ведение учёта", "категория")])
def test_rejected(title, desc, why):
    assert why in p.rejection_reason(vac(title, desc), CFG)


def test_old_language_remote_and_seekers():
    old = datetime.now(timezone.utc) - timedelta(days=30)
    assert p.rejection_reason(vac(published=old), CFG) == "старая"
    assert p.rejection_reason(vac("Copywriter", "blog"), {**CFG, "languages": ["UA"]}) == "другой язык"
    assert p.rejection_reason(vac(remote=False), CFG) == "нет признаков удалёнки"
    assert p.rejection_reason(vac("Копирайтер", "Ищу работу удалённо", source="Telegram @x"), CFG) == "не вакансия"


def test_rule_score_statuses():
    good = p.rule_score(vac(desc="Есть подробное ТЗ, разовый проект. " + "Статьи для блога. " * 20), {})
    assert p.status_for(good.ai_fit_score) == "AI-ONLY"
    tracked = p.rule_score(vac(desc="Работа с тайм-трекером Hubstaff. " + "Статьи. " * 40), {})
    assert p.status_for(tracked.ai_fit_score) == "SKIP"
    assert [p.status_for(n) for n in (90, 89, 60, 59)] == ["AI-ONLY", "HYBRID", "HYBRID", "SKIP"]


class FakeHttp:
    delay = [0, 0]

    def __init__(self, page): self.page = page
    def soup(self, url, **kw): return p.BeautifulSoup(self.page, "lxml")


def test_run_exports_once(tmp_path, monkeypatch):
    items = [vac("=cmd|Копирайтер", "Статьи для блога. " * 30), vac("Бухгалтер", url="https://example.com/2")]
    monkeypatch.setitem(p.SOURCES, "djinni", lambda http, cfg: iter(items))
    cfg = {**CFG, "sources": {"djinni": {"enabled": True}}, "output": {"excel": True, "csv": True}}
    files = p.run(cfg, no_ai=True, base_dir=tmp_path, http=object())
    assert {f.suffix for f in files} == {".xlsx", ".csv"}
    ws = openpyxl.load_workbook(next(f for f in files if f.suffix == ".xlsx")).active
    assert [c.value for c in ws[1]] == p.COLUMNS and ws.max_row == 2
    assert ws["C2"].value.startswith("'=")
    assert p.run(cfg, no_ai=True, base_dir=tmp_path, http=object()) == []


def test_one_broken_source_does_not_stop_others(monkeypatch):
    def boom(http, cfg):
        yield vac()
        raise ValueError("вёрстка изменилась")
    monkeypatch.setitem(p.SOURCES, "djinni", boom)
    monkeypatch.setitem(p.SOURCES, "remotive", lambda h, c: iter([vac(url="https://example.com/9")]))
    assert len(p.collect(object(), {"sources": {"djinni": {"enabled": True}, "remotive": {"enabled": True}}}, None)) == 2


def test_telegram_title_skips_hashtags():
    page = ('<div class="tgme_widget_message" data-post="c/5"><div class="tgme_widget_message_text">#удаленка #тексты<br>'
            'Ищем копирайтера в блог<br>Оплата за статью, пишите в личные сообщения автору</div>'
            '<time datetime="2026-12-20T10:00:00+00:00"></time></div>')
    v = next(iter(p.fetch_telegram(FakeHttp(page), {"channels": ["@c"]})))
    assert v.title == "Ищем копирайтера в блог" and v.url == "https://t.me/c/5" and v.published


@pytest.fixture
def api(monkeypatch):
    state = {"requests": [], "status": 200, "score": 93, "stop": "end_turn"}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            state["requests"].append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            answer = {"ai_fit_score": state["score"], "what_claude_does": "Пишет", "what_i_do": "Проверяю",
                      "proposal_draft": "Здравствуйте!"}
            body = {"id": "m", "type": "message", "role": "assistant", "model": "x", "stop_reason": state["stop"],
                    "content": [{"type": "text", "text": json.dumps(answer)}],
                    "usage": {"input_tokens": 1, "output_tokens": 1}}
            if state["status"] != 200:
                body = {"type": "error", "error": {"type": "authentication_error", "message": "bad key"}}
            raw = json.dumps(body).encode()
            self.send_response(state["status"])
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *a): pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield state
    server.shutdown()


def test_claude_request_and_clamping(api):
    scorer = p.ClaudeScorer({"model": "claude-opus-5-6", "effort": "low"}, {})
    api["score"] = 140
    assert scorer.score(vac()).ai_fit_score == 100
    sent = api["requests"][0]
    assert sent["output_config"]["effort"] == "low" and sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["fallbacks"] == "default" and "<vacancy>" in sent["messages"][0]["content"]
    api["stop"] = "refusal"
    assert scorer.score(vac()) is None


def test_bad_key_falls_back_to_rules(api, tmp_path, monkeypatch):
    api["status"] = 401
    monkeypatch.setitem(p.SOURCES, "djinni", lambda h, c: iter([vac(desc="Статьи для блога. " * 30)]))
    files = p.run({**CFG, "sources": {"djinni": {"enabled": True}}}, base_dir=tmp_path, http=object())
    assert len(files) == 1 and len(api["requests"]) == 1


@pytest.mark.parametrize("title,desc,budget", [
    ("Редактор", "З/п: 120 000 – 150 000 ₽", "120 000 – 150 000 ₽"), ("Python", "ЗП: от 4 000 $", "от 4 000 $"),
    ("SMM | 35 000 ₽ | удалённо", "", "35 000 ₽"), ("Writer", "Salary: $20/hour", "$20/hour"),
    ("Writer", "We raised $50 million", "")])
def test_find_budget(title, desc, budget):
    assert p.find_budget(vac(title, desc)) == budget


def test_telegram_hashtags_labels_and_paging():
    def post(n, text):
        return (f'<div class="tgme_widget_message" data-post="c/{n}"><div class="tgme_widget_message_text">{text}</div>'
                '<time datetime="2099-01-01T10:00:00+00:00"></time></div>')
    pages = {None: post(9, "✓ АКТУАЛЬНО · Boosta<br>Оператор чату підтримки<br>Формат: віддалено, вимоги: уважність, "
                           "грамотність<br>#операторколлцентру"),
             "9": post(1, "Віддалено<br>Копірайтер у блог<br>Шукаємо автора статей, оплата за статтю, пишіть нам")}

    class Http:
        def soup(self, url, params=None): return p.BeautifulSoup(pages[(params or {}).get("before")], "lxml")
    found = list(p.fetch_telegram(Http(), {"channels": ["c"], "pages": 5}))
    assert [v.title for v in found] == ["Оператор чату підтримки", "Копірайтер у блог"]
    assert [p.rejection_reason(v, CFG) for v in found] == [None, None]


def test_open_result_falls_back_to_last_table(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(p.sys, "platform", "linux")
    monkeypatch.setattr(p.subprocess, "run", lambda cmd, check: opened.append(cmd))
    p.open_result([], tmp_path)
    assert not opened
    for day in ("01", "02"):
        (tmp_path / f"vacancies_2026-01-{day}_10-00-00.xlsx").touch()
    p.open_result([], tmp_path)
    assert opened == [["xdg-open", str(tmp_path / "vacancies_2026-01-02_10-00-00.xlsx")]]


def test_freelancehunt_uses_rss_or_api(monkeypatch):
    monkeypatch.setenv("FREELANCEHUNT_TOKEN", "")
    feed = ("<rss><channel><item><title>Тексты</title><link>https://freelancehunt.com/project/1.html</link>"
            "<description>Блог</description><pubDate>Wed, 23 Dec 2026 19:24:35 +0200</pubDate></item></channel></rss>")

    class Feed:
        def get(self, url, params, headers): return type("R", (), {"content": feed.encode()})()
    v = p.collect(Feed(), {"sources": {"freelancehunt": {"enabled": True}}}, None)[0]
    assert v.title == "Тексты" and v.published and v.remote

    class Http:
        def get(self, url, params, headers):
            assert headers["Authorization"] == "Bearer t"
            data = [{"attributes": {"name": "Тексты", "description": "Блог", "budget": {"amount": 900, "currency": "UAH"},
                                    "employer": {"login": "ann"}, "published_at": "2026-12-20T10:00:00+02:00"},
                     "links": {"self": {"web": "https://freelancehunt.com/project/1.html"}}}]
            return type("R", (), {"json": lambda self: {"data": data}})()
    monkeypatch.setenv("FREELANCEHUNT_TOKEN", "t")
    v = p.collect(Http(), {"sources": {"freelancehunt": {"enabled": True, "pages": 1}}}, None)[0]
    assert (v.budget, v.company, v.remote) == ("900 UAH", "ann", True)


@pytest.mark.parametrize("location,text,locked", [
    ("USA Only", "", True), ("Worldwide", "", False), ("Europe", "", False), ("", "US only please", True),
    ("Anywhere in PT, MT in the United States", "", True), ("Anywhere in the World", "", False), ("Київ", "", False),
    ("", "You must be located in the United States", True), ("", "Только граждане РФ", True), ("", "Клиенты из США", False),
    ("Remote", "", False), ("Time zone: CET (+/- 3 hours)", "", False)])
def test_country_locked(location, text, locked):
    assert p.country_locked(vac("Copywriter", text, location=location), ["Ukraine", "Europe"]) is locked


def test_live_interpreting_is_a_call():
    v = vac("Переводчик с испанского", "Для проведения встречи с партнёрами нужен переводчик")
    assert "voice_calls" in p.rejection_reason(v, CFG)


LISTING = "<html><body><nav>" + "".join(f'<a href="/section-{c}">Раздел номер {c}</a>' for c in "abcdefgh") + "</nav><ul>" + "".join(
    f'<li class="card"><h3><a href="/companies/{c}/vacancies/{n}?from=hot">Копірайтер у команду {n}</a></h3>'
    f'<p>Віддалено, оплата {n} грн</p></li>' for n, c in enumerate(["ab", "cd", "ef", "gh", "ij", "kl"], 1000)) + "</ul></body></html>"


def test_parse_unknown_site():
    found = p.parse_listing(LISTING, "https://jobs.example.com/all", "Мой", False)
    assert len(found) == 6 and found[0].title == "Копірайтер у команду 1000"
    assert "оплата 1000 грн" in found[0].description and "1001" not in found[0].description
    assert found[0].key == "https://jobs.example.com/companies/ab/vacancies/1000"


def test_vacancy_id_in_query_is_kept():
    a, b = vac(url="https://e.com/view?id=1&utm_source=x"), vac(url="https://e.com/view?id=2")
    assert a.key == "https://e.com/view?id=1" and a.key != b.key


def test_read_site_formats(monkeypatch):
    pages = {"https://e.com/robots.txt": b"User-agent: *\nDisallow: /private", "https://e.com/api":
             b'{"meta": {}, "jobs": [{"jobTitle": "Copywriter", "url": "/j/1", "companyName": "A", "jobGeo": "USA"}]}',
             "https://e.com/feed": b'<?xml version="1.0"?><feed><entry><title>Writer</title><link href="https://e.com/j/2"/></entry></feed>',
             "https://e.com/list": LISTING.encode()}

    class Http:
        def get(self, url, **kw):
            body = pages[url]
            return type("R", (), {"content": body, "text": body.decode(), "json": lambda self: json.loads(body)})()
    api = p.read_site(Http(), "https://e.com/api", "E")[0]
    assert (api.title, api.url, api.company, api.location) == ("Copywriter", "https://e.com/j/1", "A", "USA")
    assert p.read_site(Http(), "https://e.com/feed", "E")[0].url == "https://e.com/j/2"
    assert len(p.read_site(Http(), "https://e.com/list", "E")) == 6
    with pytest.raises(p.SourceBlocked):
        p.read_site(Http(), "https://e.com/private/jobs", "E")


def test_drafts_differ_and_use_details():
    a = p.rule_score(vac("Парсер OLX - 1000UAH", "Нужно собрать объявления о квартирах в Google Sheets.", source="Freelancehunt"), {})
    b = p.rule_score(vac("Корректор", "Нужно вычитать учебник по биологии для школ.", source="Freelancehunt"), {"name": "Анна"})
    assert "Google Sheets" in a.proposal_draft and "1000UAH" not in a.proposal_draft
    assert "учебник по биологии" in b.proposal_draft and "перевед" not in b.proposal_draft and b.proposal_draft.endswith("Анна")


def test_foreign_natives_and_video_editors_skipped():
    for title, text in [("Proofreader", "Native Argentine Spanish. Requirements: edit texts"), ("Ищут монтажера", "Сценарий и посты готовы, удалённо")]:
        assert p.rule_score(vac(title, text, source="Telegram @x"), {}).ai_fit_score < 70


def test_draft_ignores_contact_networks_and_emoji():
    d = p.rule_score(vac("💬 Копирайтер, SEO | удалёнка | зп", "Пишите в Telegram. WordPress, Wordpress.", source="Telegram @x"), {}).proposal_draft
    assert "«Копирайтер, SEO»" in d and "вокруг WordPress." in d
