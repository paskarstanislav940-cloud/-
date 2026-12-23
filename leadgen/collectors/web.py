"""Обычный поиск Google: собственные сайты барбершопов."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from ..context import Context
from ..models import Lead
from ..normalize import classify_url, clean_url, find_phones, fold, site_key
from ..search import Hit
from .base import run_serp

# Домены, по которым сразу видно барбершоп.
DOMAIN = re.compile(r"barb|brb|frisor|frizer|cyrul|tsyrul|zirul|golyar|holyar|goliar|borod|brod|britva|brytva", re.I)
# Подборки и статьи: «10 лучших барбершопов», «ТОП-15», «ranking».
LISTING = re.compile(
    r"барбершоп(?:и|ы|ів|ов)\b|\d+\s+(?:майстр|мастер)|\b(top|топ)[\s-]*\d+|\b\d+\s+(best|najleps|лучш|найкращ)|\bbest\s+(barber|\d)|najleps\w+ (barber|fryzjer)"
    r"|лучши[ехй]\w*\s+барбер|найкращ\w+\s+барбер|\branking\b|рейтинг барбер|каталог", re.I)


def site_name(title: str, url: str) -> str:
    """Часть заголовка, похожая на домен. Заголовки вроде «Барбершоп Київ» названием не считаются."""
    label = re.sub(r"[^a-z0-9]", "", site_key(url).split("/")[0].split(".")[0])
    best, score = "", 0.45
    for part in re.split(r"\s*[|•·»:–—]\s*|\s+-\s+", title):
        key = re.sub(r"[^a-z0-9]", "", fold(part))
        ratio = SequenceMatcher(None, key, label).ratio()
        if ratio > score:
            best, score = part.strip(), ratio
    return best[:80] or label.capitalize()


def parse(ctx: Context, hit: Hit) -> Lead | None:
    url = clean_url(hit.url)
    text = f"{hit.title} {hit.snippet}"
    if classify_url(url) != "site" or LISTING.search(hit.title) or re.search(r"/(blog|news|article)s?/", url):
        return None
    if not ctx.is_niche(f"{text} {url}") or not ctx.mentions_city(f"{text} {url}"):
        return None
    parts = urlsplit(url)
    # Порталы и справочники пишут о барбершопах на внутренних страницах. У самого заведения
    # об этом говорит домен или заголовок главной.
    home = re.fullmatch(r"/?(?:(?:ua|uk|ru|en|pl)/?)?", parts.path) is not None
    if not (DOMAIN.search(parts.netloc) or (home and ctx.is_niche(hit.title))):
        return None
    home = f"{parts.scheme}://{parts.netloc}/" if site_key(url) == site_key(f"https://{parts.netloc}/") else url
    return Lead(source="web", source_id=site_key(url), name=site_name(hit.title, url),
                phones=find_phones(hit.snippet, ctx.settings.country), links=[home])


def run(ctx: Context) -> None:
    run_serp(ctx, "web", ctx.queries(), lambda hit: parse(ctx, hit))
