import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests

from leadgen import audit as a
from leadgen.config import QUERIES
from leadgen.messages import BODY, PAIN_POINTS, first_message, pain_point
from leadgen.models import Audit, Company
from leadgen.scoring import PAINS, judge

GOOD = """<html><head><title>Ostry Barber Warszawa</title><meta name="viewport" content="width=device-width">
<meta name="description" content="Barber w centrum Warszawy, rezerwacja online i cennik"></head><body><h1>Ostry</h1>
%s</body></html>"""
PAGES = {
    "/good": (200, GOOD % '<a href="https://booksy.com/pl-pl/1_x">Umów wizytę</a><a href="https://instagram.com/ostry">I</a>'),
    "/phone": (200, GOOD % '<a href="tel:+48500100200">Zarezerwuj</a>' + "<p>Cennik i usługi</p>" * 30),
    "/old": (200, "<html><title>Old</title><body>" + "Strzyżenie " * 60 + "</body></html>"),
    "/js": (200, '<html><head><meta name="viewport" content="width=device-width"></head><body><div id=root></div>'
                 "<script>" + "x=1;" * 100 + "</script></body></html>"),
    "/404": (404, "no"),
    "/": (404, "no"),
    "/403": (403, "no"),
    "/parked": (200, "<title>x</title>This domain is for sale"),
    "/meta": (200, '<meta http-equiv="refresh" content="0; url=https://linktr.ee/ostry">'),
}


@pytest.fixture(scope="module")
def server():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            status, body = PAGES[self.path]
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


@pytest.mark.parametrize("path,state,booking", [
    ("/good", "ok", "yes"), ("/phone", "ok", "no"), ("/old", "ok", "no"), ("/js", "ok", "unknown"),
    ("/404", "blocked", "unknown"), ("/", "down", "unknown"), ("/403", "blocked", "unknown"), ("/parked", "parked", "unknown"),
    ("/meta", "redirect", "unknown"),
])
def test_audit(server, path, state, booking):
    result = a.audit_site(server + path)
    assert (result.state, result.booking) == (state, booking)


def test_audit_details(server):
    good = a.audit_site(server + "/good")
    assert good.viewport and good.ssl_ok is False and good.booking_via == "booksy.com"
    assert "https://www.instagram.com/ostry/" in good.links
    assert a.audit_site(server + "/old").viewport is False


def test_our_network_failure_is_not_a_dead_site(monkeypatch):
    monkeypatch.setattr(a, "_get", lambda *x, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    monkeypatch.setattr(a, "online", lambda: False)
    with pytest.raises(a.LocalNetworkError):
        a.audit_site("https://ostry.pl")
    monkeypatch.setattr(a, "online", lambda: True)
    assert a.audit_site("https://ostry.pl").state == "down"


def test_ssl_verdicts():
    assert a._ssl_verdict(Exception("certificate has expired"))[0] is False
    assert a._ssl_verdict(Exception("unable to get local issuer certificate"))[0] is None


def ok_audit(**kw):
    return Audit("https://ostry.pl", **{"ssl_ok": True, "viewport": True, "booking": "yes", "load_seconds": 1.0, **kw})


@pytest.mark.parametrize("company,audit,pain,priority", [
    (Company(), None, "no_site", "HOT"),
    (Company(instagram="x"), None, "social_only", "HOT"),
    (Company(instagram="x", linkhubs=["l"]), None, "linkhub_only", "HOT"),
    (Company(instagram="x", booking=["b"]), None, "booking_only", "WARM"),
    (Company(website="w"), ok_audit(state="redirect", redirect_kind="linkhub"), "linkhub_only", "HOT"),
    (Company(website="w"), ok_audit(state="down"), "site_down", "WARM"),
    (Company(website="w"), ok_audit(state="blocked"), "unchecked", "COLD"),
    (Company(website="w"), ok_audit(viewport=False), "no_mobile", "WARM"),
    (Company(website="w"), ok_audit(booking="no"), "no_booking", "WARM"),
    (Company(website="w"), ok_audit(load_seconds=9), "slow", "WARM"),
    (Company(website="w"), ok_audit(), "ok", "COLD"),
])
def test_judge(company, audit, pain, priority):
    verdict = judge(company, audit, checked=True)
    assert (verdict.pain, verdict.priority) == (pain, priority)


def test_every_pain_has_text_in_every_language():
    assert set(PAIN_POINTS) == set(PAINS) and set(BODY) == set(QUERIES)
    company = Company(name="Ostry {x}", website="https://ostry.pl", rating=4.9, reviews=100)
    audit = ok_audit(load_seconds=6)
    for lang, body in BODY.items():
        assert set(body) == set(PAINS)
        for pain in body:
            verdict = judge(company, audit, True)
            verdict.pain = pain
            text = first_message(company, verdict, audit, lang, "Alex")
            assert "Ostry {x}" in text and "{site}" not in text and "Alex" in text and len(text) < 600


def test_unverified_claim_is_marked():
    assert "не перепроверено" in pain_point(judge(Company(), None, checked=False), None)
    assert "не перепроверено" not in pain_point(judge(Company(), None, checked=True), None)


@pytest.mark.parametrize("missing", [True, False])
def test_dead_domain_behind_proxy(monkeypatch, missing):
    monkeypatch.setattr(a, "_get", lambda *x, **k: (_ for _ in ()).throw(requests.exceptions.ProxyError("502")))
    monkeypatch.setattr(a, "domain_missing", lambda host: missing)
    monkeypatch.setattr(a, "online", lambda: True)
    if missing:
        assert a.audit_site("https://ostry.pl").state == "down"
    else:
        with pytest.raises(a.LocalNetworkError):
            a.audit_site("https://ostry.pl")


@pytest.mark.parametrize("missing,state", [(True, "down"), (False, "blocked")])
def test_dns_failure_is_double_checked(monkeypatch, missing, state):
    monkeypatch.setattr(a, "_get", lambda *x, **k: (_ for _ in ()).throw(requests.ConnectionError("Failed to resolve")))
    monkeypatch.setattr(a, "domain_missing", lambda host: missing)
    monkeypatch.setattr(a, "online", lambda: True)
    assert a.audit_site("https://ostry.pl").state == state
