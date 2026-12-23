"""Структуры данных, общие для всех модулей."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Lead:
    """Одна сырая запись из одного источника."""

    source: str
    source_id: str
    name: str = ""
    address: str = ""
    lat: float | None = None
    lon: float | None = None
    phones: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    rating: float | None = None
    reviews: int | None = None
    followers: int | None = None
    maps_url: str = ""
    # True, если источник обычно знает о сайте: тогда его отсутствие что-то значит.
    # В OSM или выдаче Instagram пустое поле «сайт» не говорит ни о чём.
    site_known: bool = False
    note: str = ""
    # uid другой записи, к которой эта запись точно относится.
    attach_to: str = ""

    @property
    def uid(self) -> str:
        return f"{self.source}:{self.source_id}"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Company:
    """Заведение после склейки дублей."""

    uids: list[str] = field(default_factory=list)
    name: str = ""
    address: str = ""
    lat: float | None = None
    lon: float | None = None
    phones: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    website: str = ""
    instagram: str = ""
    facebook: str = ""
    booking: list[str] = field(default_factory=list)
    linkhubs: list[str] = field(default_factory=list)
    messengers: list[str] = field(default_factory=list)
    socials: list[str] = field(default_factory=list)
    rating: float | None = None
    reviews: int | None = None
    followers: int | None = None
    maps_url: str = ""
    sources: list[str] = field(default_factory=list)
    locations: int = 1
    site_known: bool = False
    notes: list[str] = field(default_factory=list)


@dataclass
class Audit:
    """Результат проверки сайта."""

    url: str
    final_url: str = ""
    # ok | down | blocked | parked | redirect (ушли на чужую площадку)
    state: str = "ok"
    http_status: int | None = None
    error: str = ""
    # True - сертификат в порядке, False - ошибка или нет HTTPS, None - неизвестно
    ssl_ok: bool | None = None
    load_seconds: float | None = None
    viewport: bool | None = None
    # yes | no | unknown
    booking: str = "unknown"
    booking_via: str = ""
    redirect_kind: str = ""
    seo_issues: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
