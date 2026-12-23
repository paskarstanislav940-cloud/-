"""Обычный поиск Google: собственные сайты барбершопов."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..context import Context
from ..models import Lead
from ..normalize import classify_url, clean_url, find_phones, site_key
from ..search import Hit
from .base import run_serp, title_name

# Подборки и статьи: «10 лучших барбершопов», «ТОП-15», «ranking».
LISTING = re.compile(
    r"\b(top|топ)[\s-]*\d+|\b\d+\s+(best|najleps|лучш|найкращ)|\bbest\s+(barber|\d)|najleps\w+ (barber|fryzjer)"
    r"|лучши[ехй]\w*\s+барбер|найкращ\w+\s+барбер|\branking\b|рейтинг барбер|каталог", re.I)


def parse(ctx: Context, hit: Hit) -> Lead | None:
    url = clean_url(hit.url)
    text = f"{hit.title} {hit.snippet}"
    if classify_url(url) != "site" or LISTING.search(hit.title) or re.search(r"/(blog|news|article)s?/", url):
        return None
    if not ctx.is_niche(f"{text} {url}") or not ctx.mentions_city(f"{text} {url}"):
        return None
    parts = urlsplit(url)
    home = f"{parts.scheme}://{parts.netloc}/" if site_key(url) == site_key(f"https://{parts.netloc}/") else url
    return Lead(source="web", source_id=site_key(url), name=title_name(hit.title),
                phones=find_phones(hit.snippet, ctx.settings.country), links=[home])


def run(ctx: Context) -> None:
    run_serp(ctx, "web", ctx.queries(), lambda hit: parse(ctx, hit))
