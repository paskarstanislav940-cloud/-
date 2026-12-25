from dataclasses import replace

from leadgen import niches
from leadgen.config import Settings
from leadgen.context import Context, Geo
from leadgen.http import HttpClient
from leadgen.models import Lead
from leadgen.store import Store


def make(leads):
    store = Store(":memory:")
    ctx = Context(replace(Settings(), city="Львів", country="UA", msg_lang="uk"), store, HttpClient("test"),
                  Geo(bbox=[49, 23, 50, 25]))
    for label, items in leads.items():
        store.save_leads(niches.job("Львів", niches.BY_LABEL[label]), items)
    return ctx


def lead(i, name, **kw):
    return Lead("google_maps", str(i), name, phones=[f"+38067000{i:04d}"], site_known=True, **kw)


def test_same_place_in_two_niches_is_listed_once():
    ctx = make({"Салоны красоты": [lead(1, "Мальва")], "Маникюр": [lead(1, "Мальва")]})
    rows = niches.process({"Львів": ctx}, set())
    assert [(r["name"], r["niche"]) for r in rows] == [("Мальва", "Салоны красоты")]


def test_known_leads_state_places_and_chains_are_skipped():
    chain = [lead(10 + i, "Lviv Croissants", address=f"вулиця Тестова, {i}") for i in range(5)]
    plain = [lead(30 + i, "Кав'ярня", address=f"вулиця Інша, {i}") for i in range(5)]
    ctx = make({"Кофейни и кафе": chain + plain, "Клиники и врачи": [lead(50, "КНП Міська лікарня")],
                "Тату": [lead(60, "Уже есть")]})
    names = [r["name"] for r in niches.process({"Львів": ctx}, {"tel:+380670000060"})]
    assert names == ["Кав'ярня"] * 5


def test_instagram_instead_of_site_is_a_confident_hot_lead():
    ctx = make({"Тату": [lead(1, "Ink", links=["https://www.instagram.com/ink_lviv/"]), lead(2, "Без посилань")]})
    rows = {r["name"]: r for r in niches.process({"Львів": ctx}, set())}
    assert (rows["Ink"]["priority"], rows["Ink"]["confidence"]) == ("HOT", "high")
    assert rows["Без посилань"]["confidence"] == "medium"


def test_specific_tag_wins():
    assert niches.niche_of({"shop": "beauty", "beauty": "nails"}).label == "Маникюр"
    assert niches.niche_of({"shop": "supermarket"}) is None
