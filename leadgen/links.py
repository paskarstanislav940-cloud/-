"""Режим без ключей: страница с готовыми поисковыми ссылками для ручного сбора."""
from __future__ import annotations

from html import escape
from pathlib import Path
from urllib.parse import quote_plus

from .collectors import booking, facebook, instagram
from .context import Context


def write_links(ctx: Context) -> Path:
    s = ctx.settings
    sections = {
        "Google Maps": [(q, f"https://www.google.com/maps/search/{quote_plus(q)}") for _, q in ctx.queries()],
        "Instagram": [(q, _google(q)) for _, q in instagram.queries(ctx)],
        "Площадки записи": [(q, _google(q)) for _, q in booking.queries(ctx)],
        "Facebook": [(q, _google(q)) for _, q in facebook.queries(ctx)],
        "Сайты": [(q, _google(q)) for _, q in ctx.queries()],
    }
    body = "".join(
        f"<h2>{escape(title)}</h2><ul>"
        + "".join(f'<li><a href="{escape(url)}" target="_blank" rel="noopener">{escape(q)}</a></li>' for q, url in items)
        + "</ul>" for title, items in sections.items()
    )
    html = (
        f'<!DOCTYPE html><html lang="ru"><meta charset="utf-8"><title>Поиск: {escape(s.city)}</title>'
        '<meta name="viewport" content="width=device-width"><style>body{font:16px/1.6 sans-serif;max-width:760px;'
        "margin:2em auto;padding:0 1em}</style>"
        f"<h1>Ручной поиск: {escape(s.city)}</h1><p>Откройте ссылку, сохраните страницу выдачи (Ctrl+S) в папку "
        "imports или скопируйте адреса аккаунтов в imports/links.txt. Затем запустите скрипт с параметром "
        f"<code>--import</code>.</p>{body}</html>"
    )
    folder = Path(s.output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{s.job}_links.html"
    path.write_text(html, encoding="utf-8")
    return path


def _google(query: str) -> str:
    return f"https://www.google.com/search?num=50&q={quote_plus(query)}"
