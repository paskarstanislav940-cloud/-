"""Общий цикл для источников, которые читают поисковую выдачу."""
from __future__ import annotations

import logging
import re
from collections.abc import Callable

from .. import search
from ..context import Context
from ..models import Lead

log = logging.getLogger("leadgen")


class Skipped(Exception):
    """Источник не настроен: это не ошибка."""


CITY_NOTE = "город не подтверждён, проверьте вручную"


def run_serp(ctx: Context, source: str, queries: list[tuple[str, str]],
             parse: Callable[[search.Hit], Lead | None]) -> None:
    if not search.available(ctx):
        raise Skipped("нет SERPER_API_KEY или BRAVE_API_KEY (без ключа: команда links + --import)")
    # Одно заведение встречается в выдаче много раз: накапливаем, а не перезаписываем.
    known = {x.uid: x for x in ctx.store.leads(ctx.settings.job) if x.source == source}
    for lang, query in queries:
        for page in range(1, ctx.settings.pages + 1):
            task = f"{source}:{lang}:{page}:{query}"
            done = ctx.store.task_result(ctx.settings.job, task)
            if done is None:
                hits = search.search(ctx, query, lang, page)
                fresh: dict[str, Lead] = {}
                for lead in filter(None, map(parse, hits)):
                    known[lead.uid] = fresh[lead.uid] = combine(known.get(lead.uid), lead)
                done = len(hits)
                ctx.store.save_leads(ctx.settings.job, list(fresh.values()), task, done)
            if done == 0:
                break


def combine(old: Lead | None, new: Lead) -> Lead:
    if old is None:
        return new
    old.phones = list(dict.fromkeys(old.phones + new.phones))
    old.emails = list(dict.fromkeys(old.emails + new.emails))
    old.links = list(dict.fromkeys(old.links + new.links))
    old.name = old.name or new.name
    old.followers = old.followers or new.followers
    # Достаточно одного упоминания города.
    if not new.note:
        old.note = ""
    return old


def title_name(title: str) -> str:
    """Название из заголовка выдачи: часть до первого разделителя."""
    title = re.sub(r"\s*\(@[^)]*\)?", "", title or "")
    parts = re.split(r"\s+[▷|•·–—-]\s+|\s*[|•·]\s*|:\s+", title.strip())
    return next((p.strip(" .,") for p in parts if p.strip(" .,")), "")[:80]
