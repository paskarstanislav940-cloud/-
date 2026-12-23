import json

import pytest

from leadgen.collectors import base, booking, google_maps, importer, instagram, osm, twogis, web
from leadgen.context import Geo
from leadgen.http import ApiError
from leadgen.search import Hit, search
from leadgen.store import BudgetExceeded


def test_instagram_parse(ctx):
    lead = instagram.parse(ctx, Hit(
        "https://www.instagram.com/brodacz.waw/?hl=pl", "Brodacz (@brodacz.waw) • Instagram photos and videos",
        "12.5K Followers, 100 Following - Barber w Warszawie. tel. 500 100 200 taplink.cc/brodacz"))
    assert (lead.name, lead.followers, lead.phones) == ("Brodacz", 12500, ["+48500100200"])
    assert "https://taplink.cc/brodacz" in lead.links and lead.note == ""
    assert instagram.parse(ctx, Hit("https://www.instagram.com/cats/", "Cats (@cats)", "koty")) is None
    assert instagram.followers("1,234 Followers") == 1234
    assert instagram.followers("1 234 подписчика") == 1234


def test_city_not_confirmed(ctx):
    assert instagram.parse(ctx, Hit("https://www.instagram.com/xx_barber/", "Barber Berlin")).note == base.CITY_NOTE


def test_booking_and_web_parse(ctx):
    lead = booking.parse(ctx, Hit("https://booksy.com/pl-pl/55_ostry-barber_barber-shop_3_warszawa",
                                  "Ostry Barber - Warszawa - Cennik", ""))
    assert (lead.source_id, lead.name) == ("booksy:55", "Ostry Barber")
    assert web.parse(ctx, Hit("https://x.pl/", "10 najlepszych barberów w Warszawie", "")) is None
    assert web.parse(ctx, Hit("https://ostry-barber.pl/cennik", "Ostry | Barber Warszawa", "")).links == ["https://ostry-barber.pl/"]
    assert web.parse(ctx, Hit("https://portal.pl/firmy/ostry", "Ostry | Barber Warszawa", "")) is None
    assert web.parse(ctx, Hit("https://ostry.pl/", "Ostry | Barber Warszawa", "")) is not None


def test_osm_parse(ctx):
    base_tags = {"shop": "hairdresser", "name": "Ostry"}
    element = {"type": "way", "id": 1, "center": {"lat": 52.2, "lon": 21.0}}
    assert osm.parse(ctx, {**element, "tags": base_tags}) is None
    lead = osm.parse(ctx, {**element, "tags": {**base_tags, "hairdresser": "barber", "contact:instagram": "@ostry",
                                               "phone": "+48 500 100 200; 22 621 00 00"}})
    assert lead.links == ["https://www.instagram.com/ostry"] and len(lead.phones) == 2 and lead.lat == 52.2


def test_osm_falls_back_to_second_server(ctx, monkeypatch):
    calls = []

    def fake(method, url, **kw):
        calls.append(url)
        if len(calls) == 1:
            raise ApiError("406", 406)
        return {"elements": [{"type": "node", "id": 5, "lat": 52.2, "lon": 21, "tags": {"shop": "barber", "name": "A"}}]}

    monkeypatch.setattr(ctx.http, "json", fake)
    osm.run(ctx)
    osm.run(ctx)  # второй запуск берёт готовое
    assert calls == osm.SERVERS and len(ctx.store.leads(ctx.settings.job)) == 1


def place(i):
    return {"id": f"p{i}", "displayName": {"text": f"Barber {i}"}, "types": ["barber_shop"],
            "location": {"latitude": 52.2, "longitude": 21.0}, "internationalPhoneNumber": "+48 500 100 200"}


def test_places_paging_split_and_resume(ctx, monkeypatch):
    ctx.settings.google_key = "k"
    ctx.settings.queries["pl"] = ["barber"]
    calls = []

    def fake(method, url, json=None, **kw):
        calls.append(json.copy())
        full = json["locationRestriction"]["rectangle"]["low"] == {"latitude": 52.1, "longitude": 20.85} and \
            json["locationRestriction"]["rectangle"]["high"] == {"latitude": 52.37, "longitude": 21.27}
        if len(calls) == 5:
            raise ApiError("сбой", 500)
        page = int(json.get("pageToken", 0))
        data = {"places": [place(page * 20 + i) for i in range(20 if full else 3)]}
        return {**data, "nextPageToken": str(page + 1)} if full and page < 2 else data

    monkeypatch.setattr(ctx.http, "json", fake)
    with pytest.raises(ApiError):
        google_maps.run(ctx)
    assert len(ctx.store.leads(ctx.settings.job)) == 60  # собранное до сбоя на месте
    google_maps.run(ctx)
    # 3 страницы города, квадрат 1, сбой на квадрате 2, затем только квадраты 2-4
    assert len(calls) == 8


def test_budget(ctx, monkeypatch):
    ctx.settings.google_key = "k"
    ctx.store.limits["google"] = 1
    monkeypatch.setattr(ctx.http, "json", lambda *a, **k: {"places": []})
    with pytest.raises(BudgetExceeded):
        google_maps.run(ctx)
    assert ctx.store.used("google") == 1


def test_serper_maps_drops_neighbour_city(ctx):
    item = {"title": "Ostry Barber", "cid": "1", "latitude": 52.2, "longitude": 21.0, "website": "https://ostry.pl"}
    assert google_maps.parse_serper(ctx, item).site_known
    assert google_maps.parse_serper(ctx, {**item, "latitude": 50.0}) is None


def test_serper_free_plan_fallback_and_cache(ctx, monkeypatch):
    ctx.settings.serper_key = "k"
    sent = []

    def fake(method, url, json=None, **kw):
        sent.append(json["q"])
        if "site:" in json["q"]:
            raise ApiError("HTTP 400", 400, '{"message":"Query pattern not allowed for free accounts."}')
        return {"organic": [{"link": "https://www.instagram.com/a/", "title": "A"}]}

    monkeypatch.setattr(ctx.http, "json", fake)
    for _ in range(2):
        assert len(search(ctx, "site:instagram.com barber Warszawa", "pl")) == 1
    assert sent == ["site:instagram.com barber Warszawa", "barber Warszawa instagram"]


def test_twogis(ctx, monkeypatch):
    item = {"id": "700_hash", "name": "Ostry", "rubrics": [{"name": "Барбершопы"}], "contact_groups": [{"contacts": [
        {"type": "phone", "value": "+48500100200"}, {"type": "website", "value": "http://link.2gis.com/1", "text": "ostry.pl"},
        {"type": "instagram", "value": "https://instagram.com/ostry"}]}],
        "reviews": {"general_rating": "4.8", "general_review_count": 10}}
    lead = twogis.parse(ctx, item)
    assert lead.source_id == "700" and lead.links[0] == "https://ostry.pl" and lead.rating == 4.8
    ctx.settings.twogis_key, ctx.settings.langs = "k", ["ru"]
    monkeypatch.setattr(ctx.http, "json", lambda *a, **k: {"meta": {"code": 403, "error": {"message": "no"}}})
    with pytest.raises(ApiError):
        twogis.run(ctx)


def test_import_files(ctx, tmp_path):
    csv = tmp_path / "maps.csv"
    csv.write_text("Название;Адрес;Телефон;Сайт;Рейтинг;Отзывы\nBrodacz;Złota 5;500 100 200;;4,9;1 200\n", "utf-8")
    [lead] = importer.load(ctx, csv)
    assert (lead.name, lead.phones, lead.rating, lead.reviews) == ("Brodacz", ["+48500100200"], 4.9, 1200)

    apify = tmp_path / "ig.json"
    apify.write_text(json.dumps([{"username": "brodacz", "fullName": "Brodacz", "externalUrl": "https://linktr.ee/b",
                                  "followersCount": 900}]), "utf-8")
    [lead] = importer.load(ctx, apify)
    assert lead.links == ["https://www.instagram.com/brodacz/", "https://linktr.ee/b"] and lead.followers == 900

    txt = tmp_path / "links.txt"
    txt.write_text("@one_barber\nhttps://www.instagram.com/two/\nhttps://www.instagram.com/p/XYZ/\n", "utf-8")
    assert {x.source_id for x in importer.load(ctx, txt)} == {"one_barber", "two"}

    page = tmp_path / "serp.html"
    page.write_text('<meta charset=utf-8><a href="/url?q=x">x</a><a href="https://www.instagram.com/ostry/">'
                    '<h3>Ostry (@ostry) Barber Warszawa</h3></a><a href="https://policies.google.com">P</a>', "utf-8")
    assert [x.name for x in importer.load(ctx, page)] == ["Ostry"]
    assert importer.run(ctx, [str(csv), str(txt)]) == 3


def test_geo_area_query(ctx):
    ctx.geo = Geo(osm_area=3600336075)
    assert "area(3600336075)" in osm.build_query(ctx)


def test_osm_nominatim_fallback_is_retried_later(ctx, monkeypatch):
    def fake(method, url, **kw):
        if "nominatim" not in url:
            raise ApiError("HTTP 504", 504)
        return [{"category": "shop", "type": "hairdresser", "osm_type": "node", "osm_id": 5, "lat": "52.2", "lon": "21.0",
                 "namedetails": {"name": "Ostry Barber"}, "extratags": {"phone": "+48500100200"},
                 "address": {"road": "Złota", "house_number": "5"}},
                {"category": "highway", "type": "residential", "osm_type": "way", "osm_id": 6, "lat": "1", "lon": "1"}]

    monkeypatch.setattr(ctx.http, "json", fake)
    osm.run(ctx)
    [lead] = ctx.store.leads(ctx.settings.job)
    assert (lead.source_id, lead.address, lead.phones) == ("node/5", "Złota 5", ["+48500100200"])
    assert ctx.store.task_result(ctx.settings.job, "osm") is None


def test_live_serper_quirks():
    from leadgen.normalize import booking_key, classify_url
    from leadgen.search import real_url
    goto = "https://www.google.com/goto?url=CAES"
    assert real_url(goto, "M15 (@m15barbershop)", "Підписників: понад 440", "site:instagram.com x").endswith("/m15barbershop/")
    assert real_url(goto, "Ostry", "https://ostry.ua › price", "x") == "https://ostry.ua"
    assert real_url(goto, "Ostry", "", "x") == ""
    assert instagram.followers("Підписників: понад 440") == 440
    assert instagram.followers("Підписників: понад 10,2 тис.") == 10200
    url = "https://w.wlaunch.net/i/a8dc8ba7-1ed0-11ed/b/x"
    assert classify_url(url) == "booking" and booking_key(url) == "wlaunch:a8dc8ba7-1ed0-11ed"


def test_networks_across_cities():
    from leadgen.pipeline import mark_networks
    rows = [{"city": c, "website": "https://a.ua/" + c, "instagram": "", "phone": "", "notes": ""} for c in ("X", "Y")]
    mark_networks(rows)
    assert rows[0]["notes"] == "сеть, есть также: Y"


def test_serper_maps_splits_full_tile(ctx, monkeypatch):
    ctx.settings.serper_key, ctx.settings.serper_maps_grid = "k", 1
    ctx.settings.queries["pl"] = ["barber", "fryzjer"]
    zooms = []

    def fake(method, url, json=None, **kw):
        zoom = json["ll"].split(",")[-1]
        zooms.append((json["q"].split()[0], zoom))
        return {"places": [{}] * (20 if zoom == "13z" else 5)}

    monkeypatch.setattr(ctx.http, "json", fake)
    google_maps.run(ctx)
    assert zooms.count(("barber", "14z")) == 4 and ("fryzjer", "14z") not in zooms
    assert ctx.store.used("serper") == 3 * (3 + 3 + 4)


def test_phone_is_not_followers():
    assert instagram.followers("запис 0966880697 Followers") is None
    assert instagram.followers("Підписників: понад 72 тис.") == 72000


@pytest.mark.parametrize("url,key", [
    ("https://bookon.ua/cb/kyiv/barbershop", ""),
    ("https://bookon.ua/ru/m/barbershop/bravers-115", "bookon:bravers-115"),
    ("https://bookon.ua/s/CRAFT", "bookon:craft"),
    ("https://easyweek.com.ua/barbershop272?x=1", "easyweek:barbershop272"),
    ("https://barbershop272.easyweek.com.ua/", "easyweek:barbershop272"),
    ("https://booking.mysprava.app/YEHOR", "mysprava.app/yehor"),
])
def test_ukrainian_booking_sites(url, key):
    from leadgen.normalize import booking_key
    assert booking_key(url) == key


def test_city_is_not_a_street_name(ctx):
    ctx.geo.names = {"ru": "Киев"}
    ctx.settings.city = "Київ"
    assert ctx.mentions_city("Барбершоп в Киеве") and not ctx.mentions_city("Советский, Киевская улица, 28")


def test_verify_rejects_directory_pages(ctx):
    from leadgen.verify import matches
    title, text = "Trimmo Barbershop - Warszawa", "Barber Warszawa"
    assert not matches(ctx, "trimmo", Hit("https://katalog-miasta.pl/salons/trimmo-barbershop", title, text))
    assert matches(ctx, "trimmo", Hit("https://trimmo.pl/cennik", title, text))
    assert matches(ctx, "trimmo", Hit("https://innydomen.pl/", title, text))
