"""Instagram через поисковую выдачу: site:instagram.com. Сам Instagram не открывается."""
from __future__ import annotations

import re

from ..context import Context
from ..models import Lead
from ..normalize import classify_url, clean_url, find_emails, find_phones, instagram_handle
from ..search import Hit
from .base import CITY_NOTE, run_serp

_COUNT = r"(\d[\d.,\s]*)\s*([KkMm]|тыс\.?|млн|tys\.?|mln)?"
_FOLLOWERS = re.compile(
    _COUNT + r"\+?\s*(?:followers|подписчик|підписник|читач|obserwuj)", re.I)


def followers(text: str) -> int | None:
    match = _FOLLOWERS.search((text or "").replace("\xa0", " "))
    if not match:
        return None
    number, unit = match.group(1).strip(), (match.group(2) or "").lower()
    if unit:
        scale = 1_000_000 if unit.startswith(("m", "млн")) else 1000
        try:
            return int(float(number.replace(" ", "").replace(",", ".")) * scale)
        except ValueError:
            return None
    return int(re.sub(r"\D", "", number))


def profile_name(title: str, handle: str) -> str:
    """«OldBoy (@oldboy) • Instagram photos and videos» -> OldBoy"""
    match = re.match(r"\s*(.+?)\s*\(@", title or "")
    if match:
        return match.group(1)[:80]
    # У публикаций: «OldBoy on Instagram: "..."»
    match = re.match(r"\s*(.+?)\s+(?:on|в|в соцсети|na)\s+Instagram\b", title or "", re.I)
    return match.group(1)[:80] if match else "@" + handle


def parse(ctx: Context, hit: Hit) -> Lead | None:
    if classify_url(hit.url) != "instagram":
        return None
    handle = instagram_handle(hit.url)
    if not handle:
        # У публикаций автор часто указан в заголовке: (@name)
        match = re.search(r"\(@([\w.]+)\)", hit.title)
        handle = instagram_handle(match.group(1)) if match else ""
    text = f"{hit.title} {hit.snippet}"
    if not handle or not ctx.is_niche(f"{handle} {text}"):
        return None
    links = [f"https://www.instagram.com/{handle}/"]
    # Ссылки из описания профиля: taplink, сайт и т.п.
    for raw in re.findall(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}/?[^\s,;()«»\"]*", hit.snippet):
        if classify_url(raw) in ("booking", "linkhub", "messenger"):
            links.append(clean_url(raw))
    return Lead(
        source="instagram", source_id=handle, name=profile_name(hit.title, handle),
        phones=find_phones(hit.snippet, ctx.settings.country), emails=find_emails(hit.snippet),
        links=links, followers=followers(hit.snippet),
        note="" if ctx.mentions_city(f"{handle} {text}") else CITY_NOTE,
    )


def queries(ctx: Context) -> list[tuple[str, str]]:
    return [(lang, f"site:instagram.com {query}") for lang, query in ctx.queries()]


def run(ctx: Context) -> None:
    run_serp(ctx, "instagram", queries(ctx), lambda hit: parse(ctx, hit))
