"""2GIS Places API. Полезен в Казахстане, РФ, Узбекистане, Кыргызстане, ОАЭ."""
from __future__ import annotations

import logging

from ..context import Context
from ..http import ApiError
from ..models import Lead
from ..normalize import clean_url, find_emails, instagram_handle, normalize_phone
from .base import Skipped

log = logging.getLogger("leadgen")

URL = "https://catalog.api.2gis.com/3.0/items"
PAGE_SIZE, MAX_PAGES = 10, 5  # ограничения демо-ключа


def run(ctx: Context) -> None:
    s = ctx.settings
    if not s.twogis_key:
        raise Skipped("нет TWOGIS_API_KEY")
    for lang, query in ctx.queries():
        if lang not in ("ru", "en"):
            continue
        for page in range(1, MAX_PAGES + 1):
            task = f"2gis:{query}:{page}"
            count = ctx.store.task_result(s.job, task)
            if count is None:
                params = {"q": query, "key": s.twogis_key, "page": page, "page_size": PAGE_SIZE, "type": "branch",
                          "fields": "items.point,items.contact_groups,items.reviews,items.rubrics"}
                if ctx.geo.bbox:
                    south, west, north, east = ctx.geo.bbox
                    params["location"] = f"{(west + east) / 2:.5f},{(south + north) / 2:.5f}"
                ctx.store.spend("twogis")
                data = ctx.http.json("GET", URL, delay=1, params=params)
                meta = data.get("meta") or {}
                # Ошибки 2GIS приходят с HTTP 200 и кодом внутри ответа; 404 - «ничего не найдено».
                if meta.get("code", 200) not in (200, 404):
                    message = (meta.get("error") or {}).get("message", "")
                    raise ApiError(f"2GIS: код {meta['code']} {message}", meta["code"])
                items = (data.get("result") or {}).get("items", [])
                count = len(items)
                ctx.store.save_leads(s.job, [x for i in items if (x := parse(ctx, i))], task, count)
            if count < PAGE_SIZE:
                break


def parse(ctx: Context, item: dict) -> Lead | None:
    name = item.get("name", "")
    rubrics = " ".join(r.get("name", "") for r in item.get("rubrics") or [])
    if not ctx.is_niche(f"{name} {rubrics}") or ctx.is_excluded(name):
        return None
    phones, emails, links = [], [], []
    for group in item.get("contact_groups") or []:
        for contact in group.get("contacts") or []:
            kind, value = contact.get("type"), contact.get("value") or contact.get("text") or ""
            if kind == "phone":
                phones.append(normalize_phone(value, ctx.settings.country))
            elif kind == "email":
                emails += find_emails(value)
            elif kind == "website":
                # value у 2GIS бывает служебным редиректом, настоящий адрес - в url или text
                links.append(clean_url(contact.get("url") or contact.get("text") or value))
            elif kind == "instagram" and "instagram.com" not in value:
                handle = instagram_handle(value)
                links.append(f"https://www.instagram.com/{handle}/" if handle else "")
            else:
                links.append(clean_url(contact.get("url") or value))
    point, reviews = item.get("point") or {}, item.get("reviews") or {}
    # id вида «7000000_хэш»: хэш меняется от запроса к запросу
    firm_id = str(item["id"]).split("_")[0]
    return Lead(
        source="twogis", source_id=firm_id, name=name, address=item.get("address_name", ""),
        lat=point.get("lat"), lon=point.get("lon"),
        phones=[p for p in dict.fromkeys(phones) if p], emails=emails, links=[x for x in links if x],
        rating=float(reviews["general_rating"]) if reviews.get("general_rating") else None,
        reviews=reviews.get("general_review_count"), maps_url=f"https://2gis.com/firm/{firm_id}",
        # Без права на contact_groups ключ не показывает сайты, и пустота ничего не доказывает.
        site_known="contact_groups" in item,
    )
