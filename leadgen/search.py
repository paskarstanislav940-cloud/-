"""Поисковая выдача через API (Serper = Google, Brave = собственный индекс).

Это безопасный способ искать Instagram и Facebook: скрипт не заходит на эти сайты,
а читает то, что поисковик уже проиндексировал. Банить нечего и некого.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from .context import Context
from .http import ApiError

log = logging.getLogger("leadgen")

BRAVE_COUNTRIES = set(
    "AR AU AT BE BR CA CL DK FI FR DE GR HK IN ID IT JP KR MY MX NL NZ NO CN PL PT PH RU SA ZA ES SE CH TW TR GB US".split()
)


@dataclass
class Hit:
    url: str
    title: str = ""
    snippet: str = ""


def available(ctx: Context) -> bool:
    return bool(ctx.settings.serper_key or ctx.settings.brave_key)


def search(ctx: Context, query: str, lang: str, page: int = 1) -> list[Hit]:
    """Одна страница выдачи. Ответы кэшируются, повторный запуск ничего не стоит."""
    provider = "serper" if ctx.settings.serper_key else "brave"
    key = f"serp:{provider}:{ctx.settings.country}:{lang}:{page}:{query}"
    rows = ctx.store.cache_get(key)
    if rows is None:
        rows = (_serper if provider == "serper" else _brave)(ctx, query, lang, page)
        ctx.store.cache_put(key, rows)
    return [Hit(*row) for row in rows]


def _serper(ctx: Context, query: str, lang: str, page: int) -> list[list[str]]:
    def call(text: str):
        ctx.store.spend("serper")
        return ctx.http.json(
            "POST", "https://google.serper.dev/search", delay=0.5,
            headers={"X-API-KEY": ctx.settings.serper_key},
            json={"q": text, "gl": ctx.settings.country.lower(), "hl": lang, "page": page},
        )

    try:
        data = call(query)
    except ApiError as exc:
        # Бесплатный тариф Serper может отклонять операторы вроде site:.
        # Тогда ищем обычной фразой: лишние домены всё равно отсеет сборщик.
        if exc.status != 400 or "site:" not in query or "not allowed" not in exc.body.lower():
            raise
        data = call(plain_query(query))
    rows = []
    for item in data.get("organic", []):
        title, shown = item.get("title", ""), item.get("displayedLink", "")
        rows.append([real_url(item.get("link", ""), title, shown, query), title,
                     f"{item.get('snippet', '')} {shown}".strip()])
    return rows


def real_url(url: str, title: str, shown: str, query: str) -> str:
    """Иногда вместо адреса приходит непрозрачная ссылка google.com/goto.
    Тогда аккаунт берём из заголовка «Название (@account)», а сайт - из показанного адреса."""
    if "google.com/goto" not in url:
        return url
    handle = re.search(r"\(@([\w.]+)\)", title)
    for social in ("instagram", "facebook"):
        if social in query and handle:
            return f"https://www.{social}.com/{handle.group(1)}/"
    match = re.match(r"https?://[^\s›/]+", shown)
    return match.group() if match else ""


def plain_query(query: str) -> str:
    """site:instagram.com барбершоп -> барбершоп instagram"""
    sites = re.findall(r"site:(\S+)", query)
    rest = re.sub(r"site:\S+\s*", "", query).strip()
    return " ".join([rest, *(s.split("/")[0].rsplit(".", 1)[0] for s in sites)])


def _brave(ctx: Context, query: str, lang: str, page: int) -> list[list[str]]:
    if page > 10:
        return []
    ctx.store.spend("brave")
    country = ctx.settings.country
    data = ctx.http.json(
        "GET", "https://api.search.brave.com/res/v1/web/search", delay=1.1,
        headers={"X-Subscription-Token": ctx.settings.brave_key, "Accept": "application/json"},
        params={"q": query, "count": 20, "offset": page - 1, "search_lang": lang, "text_decorations": "false",
                "country": country if country in BRAVE_COUNTRIES else "ALL"},
    )
    results = (data.get("web") or {}).get("results") or []
    return [[x.get("url", ""), x.get("title", ""), x.get("description", "")] for x in results]
