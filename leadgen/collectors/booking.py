"""Карточки на площадках записи (Booksy, Fresha, Altegio, YCLIENTS, DIKIDI) через выдачу."""
from __future__ import annotations

from ..context import Context
from ..models import Lead
from ..normalize import booking_key, classify_url, clean_url, find_phones
from ..search import Hit
from .base import CITY_NOTE, run_serp, title_name
from .web import LISTING


def parse(ctx: Context, hit: Hit) -> Lead | None:
    if classify_url(hit.url) != "booking":
        return None
    key = booking_key(hit.url)
    text = f"{hit.title} {hit.snippet} {hit.url}"
    if not key or LISTING.search(hit.title) or not ctx.is_niche(text):
        return None
    return Lead(
        source="booking", source_id=key, name=title_name(hit.title),
        phones=find_phones(hit.snippet, ctx.settings.country), links=[clean_url(hit.url)],
        note="" if ctx.mentions_city(text) else CITY_NOTE,
    )


def queries(ctx: Context) -> list[tuple[str, str]]:
    return [(lang, f"site:{site} {query}") for site in ctx.settings.booking_sites for lang, query in ctx.queries()]


def run(ctx: Context) -> None:
    run_serp(ctx, "booking", queries(ctx), lambda hit: parse(ctx, hit))
