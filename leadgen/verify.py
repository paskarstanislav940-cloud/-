"""Перепроверка лидов без сайта.

Пустое поле «сайт» в карточке ещё не значит, что сайта нет. Ищем «Название Город»
и подключаем найденный сайт или аккаунт, только если он совпадает по названию.
"""
from __future__ import annotations

import logging
import re
from urllib.parse import urlsplit

from . import search
from .collectors.base import title_name
from .collectors.web import LISTING
from .context import Context
from .models import Company, Lead
from .normalize import (booking_key, classify_url, clean_url, facebook_key, fold, handle_key, host_of,
                        instagram_handle, name_key)


log = logging.getLogger("leadgen")


def matches(ctx: Context, key: str, hit: search.Hit) -> bool:
    kind = classify_url(hit.url)
    if kind == "site":
        if LISTING.search(hit.title):
            return False
        domain = re.sub(r"[^a-z0-9]", "", host_of(hit.url).rsplit(".", 1)[0])
        # Внутренняя страница чужого домена - это карточка в справочнике, а не сайт заведения.
        home = re.fullmatch(r"/?(?:(?:ua|uk|ru|en|pl)/?)?", urlsplit(hit.url).path) is not None
        text = f"{hit.title} {hit.snippet} {hit.url}"
        in_title = key in re.sub(r"[^a-z0-9]", "", fold(hit.title))
        return (key in domain or (home and in_title and name_key(title_name(hit.title), ctx.city_words) == key)) and (
            ctx.is_niche(text) and ctx.mentions_city(text))
    if kind == "instagram":
        handle = instagram_handle(hit.url)
        return bool(handle) and handle_key(handle, ctx.city_words) == key and ctx.mentions_city(
            f"{handle} {hit.title} {hit.snippet}")
    if (kind == "facebook" and facebook_key(hit.url)) or (kind == "booking" and booking_key(hit.url)):
        return name_key(title_name(hit.title), ctx.city_words) == key and ctx.mentions_city(
            f"{hit.title} {hit.snippet} {hit.url}")
    return False


def is_checked(ctx: Context, company: Company) -> bool:
    return any(ctx.store.task_result(ctx.settings.job, f"verify:{uid}") is not None for uid in company.uids)


def run(ctx: Context, companies: list[Company]) -> None:
    if not search.available(ctx):
        log.info("Перепроверка «нет сайта» пропущена: нет ключа поисковой выдачи")
        return
    todo = [c for c in companies if not c.website and not is_checked(ctx, c)]
    # Сначала самые заметные: на них важнее не ошибиться.
    todo.sort(key=lambda c: (-(c.reviews or 0), -(c.followers or 0), c.uids[0]))
    lang = ctx.settings.langs[0]
    for company in todo[: ctx.settings.verify_limit]:
        key = name_key(company.name, ctx.city_words)
        if len(key) < 4:
            continue  # «Barber Shop» перепроверить по названию нельзя
        clean = company.name.replace('"', " ").lstrip("@")
        hits = search.search(ctx, f"{clean} barbershop {ctx.city(lang)}", lang)
        links = [clean_url(h.url) for h in hits if matches(ctx, key, h)]
        uid = company.uids[0]
        leads = [Lead(source="verify", source_id=uid, links=links, attach_to=uid)] if links else []
        ctx.store.save_leads(ctx.settings.job, leads, f"verify:{uid}", len(links))
