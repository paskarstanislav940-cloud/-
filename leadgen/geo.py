"""Границы города и его названия на разных языках (Nominatim, OpenStreetMap)."""
from __future__ import annotations

import logging

from .context import Context, Geo
from .http import ApiError

log = logging.getLogger("leadgen")


def resolve(ctx: Context) -> Geo:
    s = ctx.settings
    key = f"geo:{s.job}"
    data = ctx.store.cache_get(key, 365)
    if data is None:
        try:
            found = ctx.http.json(
                "GET", "https://nominatim.openstreetmap.org/search", delay=1.5,
                params={"q": s.city, "countrycodes": s.country.lower(), "format": "jsonv2",
                        "featureType": "settlement", "namedetails": 1, "limit": 5},
            )
        except ApiError as exc:
            log.warning("Не удалось определить границы города: %s", exc)
            found = None
        if found == []:
            log.warning("Город «%s» (%s) не найден в OpenStreetMap. Проверьте написание.", s.city, s.country)
        if found:
            # Для карты нужна административная граница, а не точка.
            place = next((x for x in found if x.get("osm_type") == "relation"), found[0])
            south, north, west, east = (float(x) for x in place["boundingbox"])
            details = place.get("namedetails") or {}
            data = {
                "bbox": [south, west, north, east],
                "osm_area": 3600000000 + int(place["osm_id"]) if place.get("osm_type") == "relation" else None,
                "names": {lang: details[f"name:{lang}"] for lang in ("ru", "uk", "en", "pl")
                          if details.get(f"name:{lang}")},
            }
            ctx.store.cache_put(key, data)
    geo = Geo(**data) if data else Geo()
    if s.bbox:
        geo.bbox, geo.osm_area = list(s.bbox), None
    return geo
