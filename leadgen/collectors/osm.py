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
        f"[out:json][timeout:120];{prefix}("
        f'nwr["shop"="hairdresser"]{where};nwr["shop"="barber"]{where};'
        f'nwr["name"~"barber|барбер",i]{where};);out center tags;'
    )


def is_barber(ctx: Context, tags: dict) -> bool:
    if tags.get("shop") not in ("hairdresser", "barber", "beauty", None):
        return False  # например, магазин барберского инвентаря
    if tags.get("shop") is None and not (tags.get("craft") or tags.get("amenity") or tags.get("office")):
        # Без тега услуги «Barber» может быть улицей или памятником.
        if tags.get("highway") or tags.get("historic") or tags.get("place") or tags.get("public_transport"):
            return False
    if ctx.settings.osm_all_hairdressers or tags.get("shop") == "barber" or "barber" in tags.get("hairdresser", ""):
        return True
    if tags.get("male") in ("yes", "only") and tags.get("female") in (None, "no"):
        return True
    return ctx.is_niche(" ".join(v for k, v in tags.items() if k.startswith("name") or k in ("brand", "description")))


def parse(ctx: Context, element: dict) -> Lead | None:
    tags = element.get("tags") or {}
    name = tags.get("name") or tags.get("brand") or ""
    if not name or not is_barber(ctx, tags):
        return None
    s = ctx.settings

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


def run(ctx: Context) -> None:
    if ctx.store.task_result(ctx.settings.job, "osm") is not None:
        return
    if not ctx.geo.osm_area and not ctx.geo.bbox:
        raise Skipped("не определены границы города; задайте --bbox")
    data, error = None, None
    for server in SERVERS:
        try:
            data = ctx.http.json("POST", server, delay=5, timeout=150, data={"data": build_query(ctx)})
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
        raise error
    leads = [x for e in data.get("elements", []) if (x := parse(ctx, e))]
    ctx.store.save_leads(ctx.settings.job, leads, "osm", len(leads))
