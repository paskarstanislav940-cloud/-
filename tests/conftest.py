import pytest

from leadgen.config import Settings
from leadgen.context import Context, Geo
from leadgen.http import HttpClient
from leadgen.store import Store


@pytest.fixture
def ctx(tmp_path):
    settings = Settings(city="Warszawa", country="PL", langs=["pl"], msg_lang="pl", booking_sites=["booksy.com"],
                        db_path=str(tmp_path / "db.sqlite"), output_dir=str(tmp_path / "out"))
    geo = Geo(bbox=[52.1, 20.85, 52.37, 21.27], osm_area=None,
              names={"pl": "Warszawa", "en": "Warsaw", "ru": "Варшава"})
    return Context(settings, Store(settings.db_path, settings.monthly_limits),
                   HttpClient("test", retries=2, sleep=lambda _: None), geo)
