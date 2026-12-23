"""Импорт файлов: выгрузки Google Maps / Instagram, таблицы, списки ссылок, сохранённая выдача.

Поддерживаются CSV, TSV, XLSX, JSON, TXT и HTML. Колонки узнаются по названиям.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup
from openpyxl import load_workbook

from ..context import Context
from ..models import Lead
from ..normalize import (booking_key, classify_url, clean_url, facebook_key, find_emails, find_phones, fold,
                         instagram_handle, normalize_phone, site_key)
from ..search import Hit
from . import booking, facebook, instagram, web
from .base import combine

COLUMNS = {
    "name": ["name", "title", "fullname", "businessname", "placename", "nazwa", "название", "имя", "назва"],
    "address": ["address", "fulladdress", "formattedaddress", "adres", "адрес", "адреса"],
    "phone": ["phone", "phones", "phonenumber", "phoneunformatted", "telephone", "telefon", "mobile", "whatsapp",
              "businessphonenumber", "телефон", "телефоны"],
    "email": ["email", "emails", "mail", "publicemail", "businessemail", "почта", "пошта"],
    "website": ["website", "site", "websiteurl", "externalurl", "web", "domain", "strona", "сайт"],
    "instagram": ["instagram", "instagramurl", "instagrams", "username", "handle", "инстаграм", "profileurl"],
    "facebook": ["facebook", "facebookurl", "facebooks", "фейсбук"],
    "url": ["url", "link", "links", "inputurl", "googlemapsurl", "mapsurl", "placeurl", "ссылка", "посилання"],
    "rating": ["rating", "totalscore", "stars", "averagerating", "ocena", "рейтинг"],
    "reviews": ["reviews", "reviewscount", "reviewcount", "userratingcount", "ratingcount", "отзывы", "відгуки"],
    "followers": ["followers", "followerscount", "подписчики"],
    "lat": ["lat", "latitude", "широта"],
    "lon": ["lon", "lng", "longitude", "долгота"],
    "bio": ["biography", "bio", "description", "описание"],
    "id": ["placeid", "cid"],
}
_ALIASES = {re.sub(r"[^a-z0-9]", "", fold(a)): field for field, names in COLUMNS.items() for a in names}


def _records(path: Path) -> list[dict]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            data = next((v for v in data.values() if isinstance(v, list)), [data])
        rows = [dict(r) for r in data if isinstance(r, dict)]
        for row in rows:
            if isinstance(row.get("location"), dict):
                row.update({k: v for k, v in row["location"].items() if k in ("lat", "lng")})
        return rows
    if suffix == ".xlsx":
        rows = load_workbook(path, read_only=True, data_only=True).active.iter_rows(values_only=True)
        header = [str(x or "") for x in next(rows, [])]
        return [dict(zip(header, row)) for row in rows if any(row)]
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    first = text.split("\n", 1)[0]
    delimiter = max("\t;,", key=first.count)
    return list(csv.DictReader(io.StringIO(text), delimiter=delimiter))


def _number(value) -> float | None:
    match = re.search(r"-?\d+(?:[.,]\d+)?", str(value or "").replace(" ", "").replace("\xa0", ""))
    return float(match.group().replace(",", ".")) if match else None


def _count(value) -> int | None:
    if isinstance(value, (int, float)):
        return int(value)
    digits = re.sub(r"\D", "", str(value or ""))
    return int(digits) if digits else None


def _row_to_lead(ctx: Context, row: dict) -> Lead | None:
    data: dict[str, list] = {}
    for column, value in row.items():
        field = _ALIASES.get(re.sub(r"[^a-z0-9]", "", fold(str(column or ""))))
        if field and value not in (None, "", []):
            data.setdefault(field, []).extend(value if isinstance(value, list) else [value])

    def text(field: str) -> str:
        return str(data[field][0]).strip() if data.get(field) else ""

    country = ctx.settings.country
    phones = []
    for value in data.get("phone", []):
        phones += find_phones(str(value), country) or [normalize_phone(value, country)]
    links, maps_url = [], ""
    for value in data.get("instagram", []):
        handle = instagram_handle(str(value))
        links.append(f"https://www.instagram.com/{handle}/" if handle else "")
    for field in ("website", "facebook", "url"):
        for value in data.get(field, []):
            link = clean_url(str(value))
            if re.search(r"google\.[a-z.]+/maps|maps\.app\.goo\.gl|maps\.google", link):
                maps_url = maps_url or link
            else:
                links.append(link)
    links = [x for x in dict.fromkeys(links) if x]
    phones = [p for p in dict.fromkeys(phones) if p]
    name = text("name")
    if not (name or links or phones):
        return None
    identity = text("id") or maps_url or "|".join([name, text("address"), *phones, *links])
    lat, lon = _number(text("lat")), _number(text("lon"))
    return Lead(
        source="import", source_id=hashlib.sha1(identity.encode()).hexdigest()[:16], name=name,
        address=text("address"), lat=lat if lon is not None else None, lon=lon if lat is not None else None,
        phones=phones, emails=find_emails(" ".join(map(str, data.get("email", [])))) + find_emails(text("bio")),
        links=links, rating=_number(text("rating")), reviews=_count((data.get("reviews") or [None])[0]),
        followers=_count((data.get("followers") or [None])[0]), maps_url=maps_url,
        # Карточка Google Maps: пустая колонка сайта означает, что сайт не указан.
        site_known=bool(maps_url or text("id")),
    )


def _link_to_lead(ctx: Context, url: str, title: str = "", strict: bool = False) -> Lead | None:
    """Ссылка -> лид. strict (сохранённая страница) требует признаков ниши."""
    kind = classify_url(url)
    if strict:
        parser = {"instagram": instagram.parse, "booking": booking.parse,
                  "facebook": facebook.parse, "site": web.parse}.get(kind)
        return parser(ctx, Hit(clean_url(url), title, title)) if parser else None
    key = {"instagram": instagram_handle, "booking": booking_key, "facebook": facebook_key,
           "site": site_key}.get(kind, lambda _: "")(url)
    if not key:
        return None
    name = "@" + key if kind == "instagram" else "" if key.startswith("id:") or kind == "booking" else key
    source = "web" if kind == "site" else kind
    return Lead(source=source, source_id=key, name=name, links=[clean_url(url)])


def load(ctx: Context, path: Path) -> list[Lead]:
    suffix = path.suffix.lower()
    if suffix in (".html", ".htm"):
        soup = BeautifulSoup(path.read_bytes(), "lxml")
        found = [_link_to_lead(ctx, a["href"], a.get_text(" ", strip=True), strict=True)
                 for a in soup.find_all("a", href=True)]
    elif suffix == ".txt":
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        items = re.split(r"[\s,;]+", text)
        found = [_link_to_lead(ctx, f"https://www.instagram.com/{x[1:]}/" if x.startswith("@") else x)
                 for x in items if x.startswith("@") or "." in x]
    elif suffix in (".csv", ".tsv", ".xlsx", ".json"):
        found = [_row_to_lead(ctx, row) for row in _records(path)]
    else:
        raise ValueError(f"Неизвестный формат файла: {path}. Подходят csv, tsv, xlsx, json, txt, html")
    result: dict[str, Lead] = {}
    for lead in filter(None, found):
        result[lead.uid] = combine(result.get(lead.uid), lead)
    return list(result.values())


def run(ctx: Context, paths: list[str]) -> int:
    known = {x.uid: x for x in ctx.store.leads(ctx.settings.job)}
    total = 0
    for path in map(Path, paths):
        leads = [combine(known.get(x.uid), x) for x in load(ctx, path)]
        ctx.store.save_leads(ctx.settings.job, leads)
        known.update({x.uid: x for x in leads})
        total += len(leads)
    return total
