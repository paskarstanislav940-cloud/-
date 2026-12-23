import csv

from openpyxl import load_workbook

from leadgen import pipeline
from leadgen.export import write_csv, write_xlsx, COLUMNS
from leadgen.links import write_links
from leadgen.models import Audit


def test_full_run(ctx, monkeypatch):
    s = ctx.settings
    s.google_key, s.serper_key, s.format, s.pages = "g", "s", "both", 1
    s.sources = ["google_maps", "osm", "instagram", "booking"]

    def api(method, url, json=None, **kw):
        if "places.googleapis" in url:
            def p(i, name, site=None):
                return {"id": i, "displayName": {"text": name}, "types": ["barber_shop"], "formattedAddress": f"Złota {i}",
                        "location": {"latitude": 52.2 + int(i) / 100, "longitude": 21.0}, "rating": 4.9,
                        "userRatingCount": 200, **({"websiteUri": site} if site else {})}
            return {"places": [p("1", "Brodacz Barber"), p("2", "Ostry Barber", "https://ostry.pl/"),
                               p("3", "Stalowy Barber"), p("4", "Zepsuty Barber", "https://zepsuty.pl/")]}
        if "overpass" in url:
            return {"elements": [{"type": "node", "id": 9, "lat": 52.21, "lon": 21.0,
                                  "tags": {"shop": "hairdresser", "name": "Brodacz Barber"}}]}
        q = json["q"]
        if "site:instagram" in q:
            return {"organic": [{"link": "https://www.instagram.com/brodacz_barber/", "title": "Brodacz (@brodacz_barber)",
                                 "snippet": "Barber Warszawa"}]}
        if q.startswith("Stalowy"):
            return {"organic": [{"link": "https://stalowy.pl/", "title": "Stalowy Barber", "snippet": "Barber Warszawa"},
                                {"link": "https://stalowy-huta.pl/", "title": "Huta", "snippet": "stal"}]}
        return {"organic": []}

    def audit(url, slow):
        if "zepsuty" in url:
            return Audit(url, state="down", error="HTTP 500")
        return Audit(url, final_url=url, http_status=200, ssl_ok=True, viewport=True, booking="yes", load_seconds=1.0)

    monkeypatch.setattr(ctx.http, "json", api)
    monkeypatch.setattr(pipeline, "audit_site", audit)
    paths = pipeline.finish(s, pipeline.run_city(ctx, []), s.job)
    assert [p.suffix for p in paths] == [".csv", ".xlsx"]
    rows = {r["name"]: r for r in csv.DictReader(paths[0].open(encoding="utf-8-sig"))}
    assert len(rows) == 4
    brodacz = rows["Brodacz Barber"]
    assert (brodacz["priority"], brodacz["confidence"]) == ("HOT", "high")
    assert brodacz["contact_url"] == "https://ig.me/m/brodacz_barber" and brodacz["sources"].count(",") == 2
    assert rows["Stalowy Barber"]["website"] == "https://stalowy.pl/"  # сайт нашла перепроверка
    assert rows["Stalowy Barber"]["priority"] == "COLD" and rows["Zepsuty Barber"]["priority"] == "WARM"

    # Повторный запуск не тратит ни одного запроса.
    monkeypatch.setattr(ctx.http, "json", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(pipeline, "audit_site", lambda *a: 1 / 0)
    assert len(pipeline.process(ctx)) == 4
    pipeline.collect(ctx)


def test_formula_injection(tmp_path):
    row = {c: None for c in COLUMNS} | {"priority": "HOT", "name": '=HYPERLINK("x")', "phone": "+48500100200"}
    write_csv([row], tmp_path / "a.csv")
    [saved] = csv.DictReader((tmp_path / "a.csv").open(encoding="utf-8-sig"))
    assert saved["name"].startswith("'=") and saved["phone"] == "+48500100200"
    write_xlsx([row], tmp_path / "a.xlsx")
    sheet = load_workbook(tmp_path / "a.xlsx").active
    assert sheet["E2"].data_type == "s"


def test_links_page(ctx):
    html = write_links(ctx).read_text(encoding="utf-8")
    assert "site%3Ainstagram.com" in html and "maps/search" in html
