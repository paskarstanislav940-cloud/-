import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "web"))
import pytest
from texts import message, short_name


@pytest.mark.parametrize("name,short", [
    ("Клінінгова компанія Чистий Кит", "Чистий Кит"), ("Масаж для жінок", ""), ("Студия Ногтевой Эстетики", ""),
    ("Стоматологія", ""), ("Dino Tattoo | Львів", "Dino Tattoo"), ("ремонт одягу", ""), ("🙂", ""),
    ("Авторська велика кондитерська \"Dream\" by Uliana", "Dream"),
])
def test_short_name(name, short):
    assert short_name(name, False) == short


def test_unverified_lead_is_asked_not_told():
    for i in range(40):
        lead = {"id": f"{i * 7919:x}", "name": "Мальва", "niche": "Цветы", "conf": "low", "address": "вулиця Миру, 1",
                "pain": "Сайт не найден: клиенты из поиска уходят"}
        text = message(lead)
        assert "?" in text and "{" not in text
        assert any(x in text for x in ("правильно?", "є сайт?", "погано шукаю"))
