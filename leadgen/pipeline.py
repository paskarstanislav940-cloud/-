"""Порядок работы: сбор -> склейка -> перепроверка -> аудит -> оценка -> выгрузка."""
from __future__ import annotations

import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import verify
from .audit import LocalNetworkError, audit_site, site_phones
from .collectors import COLLECTORS, importer
from .collectors.base import CITY_NOTE, Skipped
from .config import Settings
from .context import Context
from .dedupe import dedupe
from .export import build_row, export
from .http import ApiError
from .models import Audit, Company, Lead
from .normalize import site_key
from .scoring import judge
from .store import BudgetExceeded

log = logging.getLogger("leadgen")


def collect(ctx: Context) -> None:
    for name, run in COLLECTORS.items():
        if name not in ctx.settings.sources:
            continue
        try:
            run(ctx)
        except Skipped as exc:
            log.info("[%s] пропущен: %s", name, exc)
            continue
        except BudgetExceeded as exc:
            log.warning("[%s] остановлен: %s. Собранное сохранено.", name, exc)
        except ApiError as exc:
            # Один упавший источник не мешает остальным; повторный запуск его продолжит.
            log.error("[%s] %s %s", name, exc, exc.body[:200])
        count = sum(x.source == name for x in ctx.store.leads(ctx.settings.job))
        log.info("[%s] записей в базе: %d", name, count)


def run_audits(ctx: Context, companies: list[Company]) -> dict[str, Audit]:
    s = ctx.settings
    urls = list(dict.fromkeys(c.website for c in companies if c.website))
    results = {u: a for u in urls if (a := ctx.store.audit_get(u, s.audit_ttl_days))}
    todo = [u for u in urls if u not in results]
    if todo:
        log.info("Проверяю сайты: %d", len(todo))
    failed = 0
    pool = ThreadPoolExecutor(max_workers=s.audit_workers)
    try:
        futures = {pool.submit(audit_site, u, s.slow_seconds): u for u in todo}
        for i, future in enumerate(as_completed(futures), 1):
            url = futures[future]
            try:
                results[url] = future.result()
                ctx.store.audit_put(results[url])
            except LocalNetworkError as exc:
                failed += 1
                log.warning("%s: %s. Повторю при следующем запуске.", url, exc)
            except Exception:
                # Чужой HTML непредсказуем: один сайт не должен остановить весь аудит.
                failed += 1
                log.exception("Ошибка аудита %s", url)
            if i % 25 == 0:
                log.info("Проверено %d из %d", i, len(todo))
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    if failed:
        log.warning("Не удалось проверить сайтов: %d (в таблице confidence = low)", failed)
    return results


def site_leads(ctx: Context, audits: dict[str, Audit]) -> list[Lead]:
    """Контакты с сайтов: помогают склеить сайт с аккаунтом Instagram и карточкой записи."""
    leads = []
    for url, audit in audits.items():
        phones, key = site_phones(audit, ctx.settings.country), site_key(url)
        if key and (phones or audit.emails or audit.links):
            leads.append(Lead(source="site", source_id=key, phones=phones, emails=audit.emails,
                              links=[url, *audit.links]))
    # Контакт на нескольких доменах - это веб-студия или платформа, а не барбершоп.
    counts = Counter(v for x in leads for v in {*x.phones, *x.emails, *x.links[1:]})
    for lead in leads:
        lead.phones = [p for p in lead.phones if counts[p] == 1]
        lead.emails = [e for e in lead.emails if counts[e] == 1]
        lead.links = lead.links[:1] + [x for x in lead.links[1:] if counts[x] == 1]
    return leads


def process(ctx: Context) -> list[dict]:
    s = ctx.settings
    leads = ctx.store.leads(s.job)
    companies = dedupe(leads, ctx.city_words)
    log.info("Записей: %d, после склейки: %d", len(leads), len(companies))

    audits = run_audits(ctx, companies)
    # Сначала склеиваем по контактам с сайтов: так меньше платных перепроверок.
    companies = dedupe(ctx.store.leads(s.job) + site_leads(ctx, audits), ctx.city_words)
    try:
        verify.run(ctx, companies)
    except (ApiError, BudgetExceeded) as exc:
        log.warning("Перепроверка остановлена: %s", exc)

    companies = dedupe(ctx.store.leads(s.job) + site_leads(ctx, audits), ctx.city_words)
    audits = run_audits(ctx, companies)

    rows = []
    for company in companies:
        # Адрес с карты важнее того, что город не упомянут в выдаче.
        on_map = {"google_maps", "osm", "twogis", "import"} & set(company.sources)
        if on_map:
            company.notes = [x for x in company.notes if x != CITY_NOTE]
        audit = audits.get(company.website) if company.website else None
        verdict = judge(company, audit, verify.is_checked(ctx, company), s.slow_seconds)
        if CITY_NOTE in company.notes:
            verdict.confidence, verdict.score = "low", max(0, verdict.score - 12)
        rows.append(build_row(company, verdict, audit, s.msg_lang, s.sender, s.city))
    return rows


def run_city(ctx: Context, imports: list[str]) -> list[dict]:
    log.info("=== %s ===", ctx.settings.city)
    if imports:
        log.info("Импортировано записей: %d", importer.run(ctx, imports))
    collect(ctx)
    return process(ctx)


def mark_networks(rows: list[dict]) -> None:
    """Сеть в нескольких городах - один владелец: не стоит писать ему из каждой строки."""
    cities: dict[str, list[str]] = {}
    keys = [{k for k in (site_key(r["website"]), r["instagram"], *r["phone"].split(", ")) if k} for r in rows]
    for row, row_keys in zip(rows, keys):
        for key in row_keys:
            cities.setdefault(key, []).append(row["city"])
    for row, row_keys in zip(rows, keys):
        other = sorted({c for k in row_keys for c in cities[k]} - {row["city"]})
        if other:
            row["notes"] = "; ".join(x for x in (row["notes"], "сеть, есть также: " + ", ".join(other)) if x)


def finish(settings: Settings, rows: list[dict], job: str) -> list[Path]:
    mark_networks(rows)
    order = {"HOT": 0, "WARM": 1, "COLD": 2}
    rows.sort(key=lambda r: (order[r["priority"]], -r["score"], r["name"].lower()))
    if not rows:
        log.warning("Лидов нет. Проверьте ключи, написание города и сообщения выше.")
        return []
    counts = Counter(r["priority"] for r in rows)
    log.info("Готово: HOT %d, WARM %d, COLD %d", counts["HOT"], counts["WARM"], counts["COLD"])
    return export(rows, job, settings.format, settings.output_dir)
