"""Google Maps: официальный Places API (New), а без него - Google Maps через Serper."""
from __future__ import annotations

import logging

from ..context import Context
from ..models import Lead
from ..normalize import clean_url, normalize_phone
from .base import Skipped

log = logging.getLogger("leadgen")

URL = "https://places.googleapis.com/v1/places:searchText"
FIELDS = ",".join(["nextPageToken"] + [f"places.{x}" for x in (
    "id", "displayName", "formattedAddress", "location", "rating", "userRatingCount", "websiteUri",
    "internationalPhoneNumber", "googleMapsUri", "businessStatus", "types", "primaryType",
)])
FULL = 60  # Google отдаёт не больше 60 результатов на запрос


def run(ctx: Context) -> None:
    if ctx.settings.google_key:
        run_places(ctx)
    elif ctx.settings.serper_key:
        run_serper(ctx)
    else:
        raise Skipped("нет GOOGLE_PLACES_API_KEY или SERPER_API_KEY (без ключа: выгрузка карт + --import)")


# --- Places API ---------------------------------------------------------------

def split(box: list[float]) -> list[list[float]]:
    south, west, north, east = box
    lat, lon = (south + north) / 2, (west + east) / 2
    return [[south, west, lat, lon], [south, lon, lat, east], [lat, west, north, lon], [lat, lon, north, east]]


def run_places(ctx: Context) -> None:
    box = ctx.geo.bbox
    if not box:
        log.warning("Google Maps: границы города неизвестны, ищу без сетки (до %d мест на запрос)", FULL)
    # Обход в ширину: если кончится лимит, город всё равно покрыт равномерно.
    queue = [(lang, query, box, 0) for lang, query in ctx.queries()]
    while queue:
        lang, query, area, depth = queue.pop(0)
        task = "google:{}:{}:{}".format(lang, query, ",".join(f"{x:.5f}" for x in area))
        count = ctx.store.task_result(ctx.settings.job, task)
        if count is None:
            count = _search_area(ctx, lang, query, area, task)
        if count >= FULL and area and depth < ctx.settings.google_max_depth:
            queue += [(lang, query, part, depth + 1) for part in split(area)]


def _search_area(ctx: Context, lang: str, query: str, area: list[float], task: str) -> int:
    body = {"textQuery": query, "languageCode": lang, "regionCode": ctx.settings.country, "pageSize": 20}
    if area:
        south, west, north, east = area
        body["locationRestriction"] = {"rectangle": {
            "low": {"latitude": south, "longitude": west}, "high": {"latitude": north, "longitude": east}}}
    count = 0
    while True:
        ctx.store.spend("google")
        data = ctx.http.json("POST", URL, delay=0.5, json=body, headers={
            "X-Goog-Api-Key": ctx.settings.google_key, "X-Goog-FieldMask": FIELDS})
        places = data.get("places", [])
        count += len(places)
        token = data.get("nextPageToken")
        last = not token or count >= FULL
        leads = [x for p in places if (x := parse_place(ctx, p))]
        ctx.store.save_leads(ctx.settings.job, leads, task if last else None, count)
        if last:
            return count
        body["pageToken"] = token


def parse_place(ctx: Context, place: dict) -> Lead | None:
    name = (place.get("displayName") or {}).get("text", "")
    if place.get("businessStatus") == "CLOSED_PERMANENTLY":
        return None
    is_barber = "barber_shop" in [place.get("primaryType"), *place.get("types", [])]
    if not (is_barber or ctx.is_niche(name)) or ctx.is_excluded(name):
        return None
    location = place.get("location") or {}
    phone = normalize_phone(place.get("internationalPhoneNumber", ""), ctx.settings.country)
    site = clean_url(place.get("websiteUri", ""))
    return Lead(
        source="google_maps", source_id=place["id"], name=name, address=place.get("formattedAddress", ""),
        lat=location.get("latitude"), lon=location.get("longitude"),
        phones=[phone] if phone else [], links=[site] if site else [],
        rating=place.get("rating"), reviews=place.get("userRatingCount"),
        maps_url=place.get("googleMapsUri", ""), site_known=True,
        note="временно закрыто по данным Google" if place.get("businessStatus") == "CLOSED_TEMPORARILY" else "",
    )


# --- Serper Maps ----------------------------------------------------------------

def grid(box: list[float], size: int) -> list[tuple[float, float]]:
    south, west, north, east = box
    return [(south + (north - south) * (i + 0.5) / size, west + (east - west) * (j + 0.5) / size)
            for i in range(size) for j in range(size)]


def run_serper(ctx: Context) -> None:
    points = grid(ctx.geo.bbox, ctx.settings.serper_maps_grid) if ctx.geo.bbox else [None]
    for lang, query in ctx.queries():
        for point in points:
            for page in range(1, (ctx.settings.pages if point else 1) + 1):
                task = f"serper-maps:{lang}:{query}:{point}:{page}"
                count = ctx.store.task_result(ctx.settings.job, task)
                if count is None:
                    body = {"q": query, "gl": ctx.settings.country.lower(), "hl": lang, "page": page}
                    if point:
                        body["ll"] = f"@{point[0]:.5f},{point[1]:.5f},13z"
                    ctx.store.spend("serper", 3)  # запрос к картам стоит 3 кредита
                    data = ctx.http.json("POST", "https://google.serper.dev/maps", delay=0.5, json=body,
                                         headers={"X-API-KEY": ctx.settings.serper_key})
                    places = data.get("places", [])
                    count = len(places)
                    leads = [x for p in places if (x := parse_serper(ctx, p))]
                    ctx.store.save_leads(ctx.settings.job, leads, task, count)
                if count < 20:
                    break


def parse_serper(ctx: Context, place: dict) -> Lead | None:
    name = place.get("title", "")
    source_id = place.get("placeId") or place.get("cid")
    category = " ".join([place.get("type") or "", *(place.get("types") or [])])
    if not source_id or not ctx.is_niche(f"{name} {category}") or ctx.is_excluded(name):
        return None
    lat, lon, box = place.get("latitude"), place.get("longitude"), ctx.geo.bbox
    if box and lat is not None and lon is not None and not (box[0] <= lat <= box[2] and box[1] <= lon <= box[3]):
        return None  # соседний город
    phone = normalize_phone(place.get("phoneNumber") or "", ctx.settings.country)
    site = clean_url(place.get("website") or "")
    cid = place.get("cid")
    return Lead(
        source="google_maps", source_id=str(source_id), name=name, address=place.get("address") or "",
        lat=lat, lon=lon, phones=[phone] if phone else [], links=[site] if site else [],
        rating=place.get("rating"), reviews=place.get("ratingCount"),
        maps_url=f"https://www.google.com/maps?cid={cid}" if cid
        else f"https://www.google.com/maps/place/?q=place_id:{source_id}",
        site_known=True,
    )
