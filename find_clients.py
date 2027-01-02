#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ищет в собранной базе каналы, которым можно предложить Shorts, монтаж или бота.

python find_clients.py [база.csv]   ->  clients.jsonl (сырые данные, можно прерывать и продолжать)
"""
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html import unescape

import youtube_scraper as y

BASE = y.BASE_DIR / (sys.argv[1] if len(sys.argv) > 1 else "youtube_channels_ukraine.csv")
OUT = y.BASE_DIR / "clients.jsonl"
CREDIT = re.compile(r"(?:монтаж\w*|монтував|montage|edit(?:or|ed by)?)\s*[:\-–—]", re.I)


def days_ago(when):
    return None if when is None else max(0, (datetime.now(timezone.utc) - when).days)


def tab(cid, name, title):
    """Данные вкладки; None, если вкладки нет (YouTube открывает главную)."""
    data = y.page_data(f"https://www.youtube.com/channel/{cid}/{name}")
    if not data:
        raise y.NetworkError("пустая страница")
    ok = any(t.get("selected") and t.get("title") == title for t in y.find(data, "tabRenderer"))
    return data if ok else None


def seconds(text):
    total = 0
    for part in text.split(":"):
        total = total * 60 + int(part)
    return total


def long_videos(data):
    out = []
    for m in y.find(data or {}, "lockupViewModel"):
        meta = y.first(m, "lockupMetadataViewModel") or {}
        texts = [t for t in y.find(meta.get("metadata") or {}, "content") if isinstance(t, str)]
        when = next((d for d in map(y.parse_ago, texts) if d), None)
        length = next((t for t in y.find(m, "text") if isinstance(t, str) and re.fullmatch(r"\d+(:\d\d)+", t)), None)
        views = next((y.parse_count(t) for t in texts if re.match(r"\d", t) and not y.parse_ago(t)), None)
        if length and when:
            out.append({"id": m.get("contentId"), "title": (meta.get("title") or {}).get("content", ""),
                        "sec": seconds(length), "days": days_ago(when), "views": views})
    return out


MONTHS = ["янв", "фев", "мар", "апр", "ма", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]


def video_info(vid):
    """(сколько дней назад вышло, описание)."""
    data = y.innertube("next", videoId=vid)
    text = (y.first(data, "dateText") or {}).get("simpleText") or ""
    m = re.search(r"(\d+)\s+([а-я]+)\.?\s+(\d{4})", text)
    when = y.parse_ago(text)
    if m:
        month = next(i for i, p in enumerate(MONTHS, 1) if m.group(2).startswith(p))
        when = datetime(int(m.group(3)), month, int(m.group(1)), tzinfo=timezone.utc)
    return days_ago(when), (y.first(data, "attributedDescription") or {}).get("content", "")


def telegram_kind(link):
    """Кому принадлежит ссылка: person / channel / bot."""
    page = y.request("GET", link).text
    name = re.search(r'og:title" content="([^"]*)', page)
    extra = " ".join(re.findall(r'tgme_page_extra">([^<]*)', page)).lower()
    about = re.search(r'og:description" content="([^"]*)', page)
    kind = ("channel" if re.search(r"subscriber|member|подпис|участ", extra)
            else "bot" if "monthly user" in extra or link.lower().rstrip("/").endswith("bot") else "person")
    return {"url": link, "kind": kind, "name": unescape(name.group(1)) if name else "",
            "about": unescape(about.group(1))[:400] if about else ""}


def check(row):
    cid = row["Ссылка на канал"].rsplit("/", 1)[-1]
    about = y.get_about(cid) or {}
    links = [[(v.get("title") or {}).get("content", ""), y.link_target(v)]
             for v in y.find(about.get("links") or [], "channelExternalLinkViewModel")]
    res = {"id": cid, "name": row["Название"], "subs": y.parse_count(about.get("subscriberCountText")),
           "country": about.get("country"), "about": about.get("description") or "", "links": links,
           "videos": long_videos(tab(cid, "videos", "Видео")), "short_days": None, "shorts": 0, "desc": []}
    shorts = list(y.find(tab(cid, "shorts", "Shorts") or {}, "shortsLockupViewModel"))
    res["shorts"] = len(shorts)
    if shorts:
        res["short_days"] = video_info(shorts[0]["entityId"].split("item-")[-1])[0]
    # описания нужны только тем, кто реально выпускает длинные видео
    if sum(v["sec"] >= 480 and v["days"] <= 45 for v in res["videos"]) >= 2:
        res["desc"] = [video_info(v["id"])[1] for v in res["videos"][:2]]
        text = "\n".join([res["about"], *(u for _, u in links), *res["desc"]])
        c = y.extract_contacts(text)
        res["emails"] = c["email"]
        res["telegram"] = [telegram_kind(t) for t in c["telegram"][:6] if "/+" not in t]
        res["editor"] = [s.strip()[:120] for s in text.splitlines() if CREDIT.search(s)][:3]
    return res


def main():
    import csv
    with open(BASE, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    done = set()
    if OUT.exists():
        done = {json.loads(s)["id"] for s in OUT.read_text(encoding="utf-8").splitlines() if s.strip()}
    todo = [r for r in rows if r["Ссылка на канал"].rsplit("/", 1)[-1] not in done]
    print(f"Каналов: {len(rows)}, осталось проверить: {len(todo)}", flush=True)
    start, errors, n = time.time(), 0, 0
    with open(OUT, "a", encoding="utf-8") as out, ThreadPoolExecutor(y.WORKERS) as pool:
        for fut in as_completed([pool.submit(check, r) for r in todo]):
            n += 1
            try:
                out.write(json.dumps(fut.result(), ensure_ascii=False) + "\n")
                out.flush()
            except Exception as e:
                errors += 1
                print("  ! пропуск:", type(e).__name__, e, flush=True)
            if n % 50 == 0:
                print(f"[Проверено: {n}/{len(todo)}] ошибок {errors}, {(time.time() - start) / 60:.1f} мин", flush=True)


if __name__ == "__main__":
    main()
