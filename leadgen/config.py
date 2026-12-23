"""Настройки: значения по умолчанию <- config.yaml <- аргументы командной строки."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml
from dotenv import load_dotenv

LANG_ALIASES = {"ua": "uk", "ukr": "uk", "rus": "ru", "eng": "en", "pol": "pl"}

QUERIES = {
    "ru": ["барбершоп", "мужская парикмахерская"],
    "uk": ["барбершоп", "чоловіча перукарня"],
    "en": ["barbershop", "barber"],
    "pl": ["barber shop", "fryzjer męski"],
}

# Площадки записи, которые реально распространены в стране.
BOOKING_SITES = {
    "PL": ["booksy.com", "fresha.com"],
    "UA": ["bookon.ua", "easyweek.com.ua"],
    "RU": ["yclients.com", "dikidi.net"],
    "KZ": ["alteg.io", "yclients.com", "dikidi.net"],
    "BY": ["yclients.com", "dikidi.net"],
}
BOOKING_SITES_DEFAULT = ["booksy.com", "fresha.com", "alteg.io"]

DEFAULT_SOURCES = ["google_maps", "osm", "twogis", "instagram", "booking", "facebook", "web"]


@dataclass
class Settings:
    city: str = ""
    country: str = ""  # ISO-2: PL, UA, KZ...
    langs: list[str] = field(default_factory=lambda: ["en"])
    msg_lang: str = ""
    sender: str = ""
    sources: list[str] = field(default_factory=lambda: list(DEFAULT_SOURCES))
    format: str = "xlsx"
    bbox: list[float] = field(default_factory=list)  # юг, запад, север, восток

    queries: dict[str, list[str]] = field(default_factory=lambda: {k: list(v) for k, v in QUERIES.items()})
    # Запись считается барбершопом, если совпало в названии, описании или категории.
    niche_regex: str = (
        r"barber|барбер|fryzjer\w* męsk|męski\w* fryzjer|мужск\w+ (парикмахер|стриж)"
        r"|парикмахер\w+ для мужчин|чоловіч\w+ (перукар|стриж)|men.?s (hair|groom)"
    )
    exclude_regex: str = (
        r"hurtownia|wholesale|\bоптом\b|\bгурт\b|barber supply|vacanc|ваканс|\bpraca\b|szkolen"
    )
    booking_sites: list[str] = field(default_factory=list)
    osm_all_hairdressers: bool = False

    pages: int = 3               # страниц выдачи на запрос (по 10 результатов)
    serper_maps_grid: int = 2    # сетка N x N точек поиска по карте через Serper
    serper_maps_depth: int = 1   # сколько раз делить переполненную точку на 4 (главный запрос каждого языка)
    google_max_depth: int = 3    # сколько раз делить переполненный квадрат на 4
    verify_limit: int = 200      # у скольких лидов без сайта перепроверять это поиском
    monthly_limits: dict[str, int] = field(
        default_factory=lambda: {"google": 900, "serper": 2400, "brave": 900, "twogis": 900}
    )
    slow_seconds: float = 4.0
    audit_workers: int = 8
    audit_ttl_days: int = 14
    # Идентификатор клиента для OSM. Контакт (ссылка на ваш сайт) добавьте по желанию.
    user_agent: str = "barbershop-leadgen/1.0"

    db_path: str = "data/leads.db"
    output_dir: str = "output"

    google_key: str = field(default="", repr=False)
    serper_key: str = field(default="", repr=False)
    brave_key: str = field(default="", repr=False)
    twogis_key: str = field(default="", repr=False)

    @property
    def job(self) -> str:
        return re.sub(r"[^\w]+", "-", f"{self.city}-{self.country}".lower()).strip("-")


def norm_lang(code: str) -> str:
    code = code.strip().lower()
    return LANG_ALIASES.get(code, code)


def load_settings(config_path: str | None, overrides: dict) -> Settings:
    load_dotenv(".env")
    data: dict = {}
    path = Path(config_path or "config.yaml")
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    elif config_path:
        raise ValueError(f"Файл настроек не найден: {config_path}")

    allowed = {f.name for f in fields(Settings) if not f.name.endswith("_key")}
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f"Неизвестные параметры в {path}: {', '.join(sorted(unknown))}")

    settings = Settings()
    for key, value in {**data, **{k: v for k, v in overrides.items() if v is not None}}.items():
        current = getattr(settings, key)
        if isinstance(current, dict) and isinstance(value, dict):
            value = {**current, **value}
        setattr(settings, key, value)

    settings.city = str(settings.city).strip()
    settings.country = str(settings.country).strip().upper()
    if not settings.city or not re.fullmatch(r"[A-Z]{2}", settings.country):
        raise ValueError('Укажите город и код страны из 2 букв, например: --city "Warszawa" --country PL')
    settings.langs = list(dict.fromkeys(norm_lang(x) for x in settings.langs))
    missing = [x for x in settings.langs if not settings.queries.get(x)]
    if missing:
        raise ValueError(
            f"Нет запросов для языков: {', '.join(missing)}. Добавьте их в config.yaml, раздел queries."
        )
    settings.msg_lang = norm_lang(settings.msg_lang) if settings.msg_lang else settings.langs[0]
    if settings.msg_lang not in ("ru", "uk", "pl", "en"):
        raise ValueError("Язык сообщений (msg_lang) должен быть одним из: ru, uk, pl, en")
    bad = set(settings.sources) - set(DEFAULT_SOURCES)
    if bad:
        raise ValueError(f"Неизвестные источники: {', '.join(sorted(bad))}. Есть: {', '.join(DEFAULT_SOURCES)}")
    if settings.format not in ("csv", "xlsx", "both"):
        raise ValueError("Формат должен быть csv, xlsx или both")
    if settings.bbox:
        if len(settings.bbox) != 4 or settings.bbox[0] >= settings.bbox[2] or settings.bbox[1] >= settings.bbox[3]:
            raise ValueError("bbox задаётся как: юг,запад,север,восток")
    if not settings.booking_sites:
        settings.booking_sites = BOOKING_SITES.get(settings.country, BOOKING_SITES_DEFAULT)

    settings.google_key = os.getenv("GOOGLE_PLACES_API_KEY", "").strip()
    settings.serper_key = os.getenv("SERPER_API_KEY", "").strip()
    settings.brave_key = os.getenv("BRAVE_API_KEY", "").strip()
    settings.twogis_key = os.getenv("TWOGIS_API_KEY", "").strip()
    return settings
