"""OpenStreetMap через Overpass API. Бесплатно и без ключа."""
from __future__ import annotations

import logging
import re

from ..context import Context
from ..http import ApiError
from ..models import Lead
from ..normalize import clean_url, find_emails, normalize_phone
from .base import Skipped

log = logging.getLogger("leadgen")

# Второй сервер используется, только если первый недоступен.
SERVERS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]


def build_query(ctx: Context) -> str:
    if ctx.geo.osm_area:
        prefix, where = f"area({ctx.geo.osm_area})->.a;", "(area.a)"
    else:
        prefix, where = "", "({:.5f},{:.5f},{:.5f},{:.5f})".format(*ctx.geo.bbox)
    return (
        f"[out:json][timeout:60];{prefix}("
        f'nwr["shop"~"^(hairdresser|barber)$"]{where};'
        f'nwr["shop"="beauty"]["name"~"barber|барбер",i]{where};);out center tags;'
    )


def is_barber(ctx: Context, tags: dict) -> bool:
    if ctx.settings.osm_all_hairdressers or tags.get("shop") == "barber" or "barber" in tags.get("hairdresser", ""):
        return True
    if tags.get("male") in ("yes", "only") and tags.get("female") in (None, "no"):
        return True
    return ctx.is_niche(" ".join(v for k, v in tags.items() if k.startswith("name") or k in ("brand", "description")))


def parse(ctx: Context, element: dict) -> Lead | None:
    tags = element.get("tags") or {}
    if not (tags.get("name") or tags.get("brand")) or not is_barber(ctx, tags):
        return None
    return tags_to_lead(ctx, element)


def tags_to_lead(ctx: Context, element: dict) -> Lead:
    tags, s = element["tags"], ctx.settings
    name = tags.get("name") or tags.get("brand")

    def values(*keys: str) -> list[str]:
        return [v.strip() for k in keys for v in tags.get(k, "").split(";") if v.strip()]

    links = [clean_url(x) for x in values("website", "contact:website", "url")]
    for key, host in (("instagram", "instagram.com"), ("facebook", "facebook.com")):
        for value in values(f"contact:{key}", key):
            links.append(clean_url(value) if "." in value and "/" in value else f"https://www.{host}/{value.lstrip('@')}")
    center = element.get("center") or element
    street = tags.get("addr:street") or tags.get("addr:place") or ""
    phones = [normalize_phone(p, s.country)
              for p in values("phone", "contact:phone", "mobile", "contact:mobile", "contact:whatsapp")]
    return Lead(
        source="osm", source_id=f"{element['type']}/{element['id']}", name=name,
        address=" ".join(x for x in (street, tags.get("addr:housenumber")) if x),
        lat=center.get("lat"), lon=center.get("lon"),
        phones=[p for p in dict.fromkeys(phones) if p],
        emails=find_emails(" ".join(values("email", "contact:email"))),
        links=[x for x in dict.fromkeys(links) if x],
        maps_url=f"https://www.openstreetmap.org/{element['type']}/{element['id']}",
    )


def search_nominatim(ctx: Context) -> list[Lead]:
    """Запасной путь: до 40 мест на запрос. Только несколько запросов, как просят правила сервиса."""
    if not ctx.geo.bbox:
        return []
    south, west, north, east = ctx.geo.bbox
    found: dict[str, Lead] = {}
    for query in ("barber", "barbershop", "барбершоп"):
        rows = ctx.http.json(
            "GET", "https://nominatim.openstreetmap.org/search", delay=1.5,
            params={"q": query, "format": "jsonv2", "bounded": 1, "limit": 40, "extratags": 1, "namedetails": 1,
                    "addressdetails": 1, "viewbox": f"{west},{north},{east},{south}"},
        )
        for row in rows:
            if row.get("category") != "shop" or row.get("type") not in ("hairdresser", "barber", "beauty"):
                continue
            address = row.get("address") or {}
            tags = {**(row.get("extratags") or {}), **(row.get("namedetails") or {}), "shop": row["type"],
                    "addr:street": address.get("road", ""), "addr:housenumber": address.get("house_number", "")}
            lead = parse(ctx, {"type": row["osm_type"], "id": row["osm_id"], "tags": tags,
                               "lat": float(row["lat"]), "lon": float(row["lon"])})
            if lead:
                found[lead.uid] = lead
    return list(found.values())


def run(ctx: Context) -> None:
    if ctx.store.task_result(ctx.settings.job, "osm") is not None:
        return
    if not ctx.geo.osm_area and not ctx.geo.bbox:
        raise Skipped("не определены границы города; задайте --bbox")
    data, error = None, None
    for server in SERVERS:
        try:
            data = ctx.http.json("POST", server, delay=5, timeout=75, retries=1, data={"data": build_query(ctx)})
        except ApiError as exc:
            log.warning("Overpass: %s", exc)
            error = exc
            continue
        # При нехватке времени Overpass отвечает 200 с пометкой об ошибке.
        if re.search(r"runtime error|timed out", data.get("remark", "")):
            error, data = ApiError(f"Overpass: {data['remark']}"), None
            continue
        break
    if data is None:
        # Задача не отмечается выполненной: следующий запуск снова попробует Overpass.
        leads = search_nominatim(ctx)
        ctx.store.save_leads(ctx.settings.job, leads)
        log.warning("Overpass недоступен (%s). Взято через Nominatim: %d, список неполный; "
                    "запустите команду ещё раз позже.", error, len(leads))
        return
    leads = [x for e in data.get("elements", []) if (x := parse(ctx, e))]
    ctx.store.save_leads(ctx.settings.job, leads, "osm", len(leads))
