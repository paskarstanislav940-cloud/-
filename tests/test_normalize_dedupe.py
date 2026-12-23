import pytest

from leadgen import normalize as n
from leadgen.dedupe import dedupe
from leadgen.models import Lead

CITY = frozenset({"warszawa", "warsaw"})


@pytest.mark.parametrize("url,kind", [
    ("https://www.instagram.com/oldboy/", "instagram"),
    ("https://n123.yclients.com/", "booking"),
    ("https://booksy.com/pl-pl/123_x", "booking"),
    ("taplink.cc/barber", "linkhub"),
    ("https://t.me/barber", "messenger"),
    ("https://oldboy.pl", "site"),
    ("https://maxx.com", "site"),  # не x.com
    ("https://www.google.com/url?q=https://oldboy.pl/&sa=U", "site"),
    ("tel:+48123", ""),
    ("http://[bad", ""),
])
def test_classify(url, kind):
    assert n.classify_url(url) == kind


def test_url_keys():
    assert n.instagram_handle("https://instagram.com/Old.Boy/p/Abc/?hl=pl") == "old.boy"
    assert n.instagram_handle("https://instagram.com/p/Abc/") == ""
    assert n.booking_key("https://booksy.com/pl-pl/123_old_barber_3_warszawa") == "booksy:123"
    assert n.booking_key("https://booksy.com/pl-pl/s/barber-shop/3_warszawa") == ""
    assert n.facebook_key("https://facebook.com/Old-Boy-100012345678") == "id:100012345678"
    assert n.facebook_key("https://facebook.com/profile.php?id=100012345678") == "id:100012345678"
    assert n.facebook_key("https://facebook.com/groups/1") == ""


def test_names_and_addresses():
    assert n.name_key("Олдбой Барбершоп") == n.name_key("OLDBOI barber")
    assert n.name_key("Barber Shop Warszawa", CITY) == ""
    assert n.address_key("ul. Marszałkowska 10/16, 00-590 Warszawa") == ("marszalkowska", "10")
    assert n.address_key("Marszałkowska 10") == ("marszalkowska", "10")
    assert n.address_key("ул. Абая, 10") == ("abaya", "10")
    assert n.normalize_phone("22 621 00 00", "PL") == "+48226210000"
    assert n.normalize_phone("123", "PL") == ""


def test_merge_across_sources():
    leads = [
        Lead("google_maps", "g1", "Brodacz Barbershop", "ul. Złota 5, Warszawa", 52.23, 21.0,
             phones=["+48500100200"], rating=4.9, reviews=120, site_known=True),
        Lead("osm", "node/1", "Brodacz", "", 52.2301, 21.0001),
        Lead("instagram", "brodacz_warszawa", "Brodacz", links=["https://www.instagram.com/brodacz_warszawa/"]),
        Lead("booking", "booksy:7", "Inna nazwa", phones=["+48500100200"], links=["https://booksy.com/pl-pl/7_x"]),
    ]
    [company] = dedupe(leads, CITY)
    assert company.name == "Brodacz Barbershop" and company.reviews == 120
    assert company.instagram and company.booking and len(company.sources) == 4


def test_no_false_merges():
    leads = [
        # Общее название без адреса
        Lead("instagram", "a_shop", "Barber Shop", links=["https://www.instagram.com/a_shop/"]),
        Lead("instagram", "b_shop", "Barber Shop", links=["https://www.instagram.com/b_shop/"]),
        # Одинаковое редкое название, но разные аккаунты
        Lead("google_maps", "1", "Brodacz", "Złota 5", 52.23, 21.0, links=["https://www.instagram.com/brodacz1/"]),
        Lead("instagram", "brodacz2", "Brodacz", links=["https://www.instagram.com/brodacz2/"]),
        # Соседи в одном доме
        Lead("osm", "2", "Sharp", "Złota 5", 52.23, 21.0),
    ]
    assert len(dedupe(leads, CITY)) == 5


def test_chain_is_one_lead():
    leads = [Lead("google_maps", str(i), "Chop Chop", f"Ulica {s} {i}", 52.2 + i / 100, 21.0,
                  links=["https://chopchop.example/"]) for i, s in enumerate(["Jasna", "Prosta"], 1)]
    [company] = dedupe(leads)
    assert company.locations == 2
