"""Страницы Facebook через поисковую выдачу."""
from __future__ import annotations

from ..context import Context
from ..models import Lead
from ..normalize import classify_url, facebook_key, facebook_url, find_emails, find_phones
from ..search import Hit
from .base import CITY_NOTE, run_serp, title_name


def parse(ctx: Context, hit: Hit) -> Lead | None:
    if classify_url(hit.url) != "facebook":
        return None
    key = facebook_key(hit.url)
    text = f"{hit.title} {hit.snippet} {key}"
    if not key or not ctx.is_niche(text):
        return None
    return Lead(
        source="facebook", source_id=key, name=title_name(hit.title),
        phones=find_phones(hit.snippet, ctx.settings.country), emails=find_emails(hit.snippet),
        links=[facebook_url(key)], note="" if ctx.mentions_city(text) else CITY_NOTE,
    )


def queries(ctx: Context) -> list[tuple[str, str]]:
    return [(lang, f"site:facebook.com {query}") for lang, query in ctx.queries()]


def run(ctx: Context) -> None:
    run_serp(ctx, "facebook", queries(ctx), lambda hit: parse(ctx, hit))
