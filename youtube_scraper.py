#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сбор базы YouTube-каналов с контактами без YouTube Data API и API-ключей.

Запуск: двойной клик по start.bat (Windows) / start.command (macOS)
или `python youtube_scraper.py`.
"""

import base64
import csv
import json
import os
import random
import re
import sys
import threading
import time
import unicodedata
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import requests

# ============================== НАСТРОЙКИ ==============================

# Запросы удобнее менять в queries.txt (по одному на строку).
# Этот список используется, только если queries.txt нет или он пустой.
QUERIES = [
    "обзор игр",
    "подбор авто",
    "инвестиции",
    "подкаст",
    "лайфстайл влог",
    "монтаж видео",
    "крипта",
]

TARGET_CHANNELS = 1500        # сколько каналов должно быть в файле ВСЕГО
MIN_SUBS = 5_000              # минимум подписчиков
MAX_SUBS = 100_000            # максимум подписчиков
MAX_DAYS_SINCE_VIDEO = 60     # последнее видео не старше N дней
ONLY_WITH_CONTACTS = True     # только с контактом (Email / Telegram / Instagram / VK / WhatsApp)
ONLY_CYRILLIC = True          # для запросов на кириллице брать только каналы с кириллицей в названии
                              # или описании (YouTube переводит запросы и подмешивает иностранцев)

ONLY_UKRAINIAN = False        # только украинские каналы; включается через start_ukraine.bat / --ua

AUTO_EXPAND = True            # запросы кончились, а цель нет -> искать по тегам найденных каналов
MAX_EXPANDED_QUERIES = 300    # не больше стольких дополнительных запросов

WORKERS = 10                  # число потоков (при блокировках уменьшите до 3-5)
DELAY = (0.3, 1.0)            # случайная пауза перед каждым запросом, секунды
RETRIES = 4                   # попыток на один запрос
REGION = ""                   # код страны выдачи: "RU", "UA", "KZ"...; пусто = по вашему IP

OUTPUT_FILE = "youtube_channels.csv"

# =======================================================================

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_PATH = BASE_DIR / OUTPUT_FILE
QUERIES_PATH = BASE_DIR / "queries.txt"

COLUMNS = ["Название", "Ссылка на канал", "Подписчики", "Последнее видео",
           "Email", "Telegram", "Instagram/прочие соцсети", "Запрос"]

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
]

# Один поиск отдаёт ограниченное число каналов, поэтому каждый запрос
# прогоняется с несколькими фильтрами YouTube - выдача у них разная.
SEARCH_FILTERS = [
    "EgQIBBAB",      # видео за месяц
    "EgYIBBABGAI=",  # за месяц, длинные
    "EgQIAxAB",      # за неделю
    "EgQIBRAB",      # за год
]
STALE_PAGES = 4      # страниц подряд без новых каналов -> бросаем этот поиск
MAX_FAILS = 25       # ошибок сети подряд -> останавливаемся

client_version = "2.20261222.00.00"  # при старте заменяется актуальной


# ------------------------------- Сеть ----------------------------------

class NetworkError(Exception):
    """Запрос не удался после всех попыток."""


_local = threading.local()
_pause_lock = threading.Lock()
_pause_until = 0.0
stop_event = threading.Event()


def set_pause(seconds):
    """Общая пауза для всех потоков - когда YouTube просит притормозить."""
    global _pause_until
    with _pause_lock:
        now = time.monotonic()
        if now + seconds > _pause_until:
            if _pause_until <= now:
                log(f"  ! YouTube ограничивает запросы, пауза {seconds:.0f} с")
            _pause_until = now + seconds


def get_session():
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
        # Без этого cookie в ЕС вместо страницы приходит окно согласия
        _local.session.cookies.set("SOCS", "CAI", domain=".youtube.com")
    return _local.session


def request(method, url, allow_404=False, **kwargs):
    """HTTP-запрос с паузами, ротацией User-Agent и повторами."""
    error = "?"
    for attempt in range(RETRIES):
        if attempt:
            stop_event.wait(2 ** attempt + random.random())
        stop_event.wait(random.uniform(*DELAY))
        while not stop_event.is_set() and _pause_until > time.monotonic():
            stop_event.wait(min(1.0, max(0.05, _pause_until - time.monotonic())))
        if stop_event.is_set():
            raise NetworkError("остановлено")
        headers = {"User-Agent": random.choice(USER_AGENTS),
                   "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.7"}
        try:
            r = get_session().request(method, url, headers=headers, timeout=25, **kwargs)
        except requests.RequestException as e:
            error = type(e).__name__
            continue
        if r.status_code == 200 and "google.com/sorry" not in r.url:
            return r
        if r.status_code == 404 and allow_404:
            return None
        error = f"HTTP {r.status_code}"
        if r.status_code in (403, 429) or "google.com/sorry" in r.url:
            set_pause(20 * (attempt + 1) + random.uniform(0, 10))
        elif 400 <= r.status_code < 500 and r.status_code != 408:
            break                 # повторять бессмысленно
    raise NetworkError(error)


def innertube(endpoint, **body):
    """Внутренний JSON-запрос, который делает сам сайт (ключ не нужен)."""
    client = {"clientName": "WEB", "clientVersion": client_version, "hl": "ru"}
    if REGION:
        client["gl"] = REGION
    r = request("POST", f"https://www.youtube.com/youtubei/v1/{endpoint}?prettyPrint=false",
                json={"context": {"client": client}, **body})
    return r.json()


def page_data(url):
    """ytInitialData из обычной HTML-страницы."""
    html = request("GET", url, params={"hl": "ru"}).text
    m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", html, re.S)
    return json.loads(m.group(1)) if m else {}


def find(obj, key):
    """Все значения ключа key на любой глубине JSON."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from find(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from find(v, key)


def first(obj, key):
    return next(find(obj, key), None)


# ------------------------------- Разбор --------------------------------

CYRILLIC = re.compile(r"[а-яёіїєґ]", re.I)


# ї, є, ґ есть только в украинском (і встречается и в казахском с белорусским)
UKRAINIAN = re.compile(r"[їєґ]|\.ua\b|(?<!\d)\+?380[\s(-]*\d{2}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\d)", re.I)


def is_ukrainian(about, title, links=()):
    """Страна канала - Украина, либо это видно по языку, сайту .ua или телефону."""
    if about.get("country") in ("Украина", "Україна", "Ukraine"):
        return True
    text = "\n".join([title, about.get("description") or "", *links])
    if about.get("country"):      # указана другая страна: верим только украинскому языку
        return len(re.findall(r"[їєґ]", text, re.I)) >= 2
    return bool(UKRAINIAN.search(text))


def parse_count(text):
    """'54,8 тыс. подписчиков' / '1.2M subscribers' -> число."""
    text = (text or "").replace("\xa0", " ").replace("\u202f", " ").lower()
    m = re.search(r"(\d[\d ]*(?:[.,]\d+)?)\s*(тыс|млн|млрд|[kmb]\b)?", text)
    if not m:
        return None
    number, unit = m.group(1).replace(" ", ""), m.group(2)
    if unit:
        mult = {"тыс": 1e3, "k": 1e3, "млн": 1e6, "m": 1e6, "млрд": 1e9, "b": 1e9}[unit]
        return round(float(number.replace(",", ".")) * mult)
    return int(re.sub(r"\D", "", number))


EMAIL_RE = re.compile(r"(?<![\w.+-])[a-z0-9][a-z0-9._%+-]*@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}(?![\w@])", re.I)
AT_RE = re.compile(r"\s*[\[({]\s*(?:at|собака|dog)\s*[\])}]\s*", re.I)
HOST = r"(?<![\w.-])(?:https?://)?(?:www\.|m\.)?"
TG_RE = re.compile(HOST + r"(?:t\.me|telegram\.me|telegram\.dog)/(?:s/)?(\+[\w-]{8,}|joinchat/[\w-]+|[a-z]\w{3,31})", re.I)
TG_SUB_RE = re.compile(r"(?<![\w.-])(?:https?://)?([a-z]\w{3,31})\.t\.me\b", re.I)
TG_SKIP = {"share", "joinchat", "addstickers", "addemoji", "addlist", "proxy", "socks", "login", "setlanguage", "boost"}
IG_RE = re.compile(HOST + r"(?:instagram\.com|instagr\.am)/([a-z0-9_.]{2,30})", re.I)
IG_SKIP = {"p", "reel", "reels", "explore", "stories", "tv", "accounts", "invites", "share"}
VK_RE = re.compile(HOST + r"(?:vk\.com|vk\.ru|vk\.me|vkontakte\.ru)/([a-z0-9_.]{2,50})", re.I)
VK_SKIP = {"share.php", "video", "wall", "away.php", "feed", "app", "music", "market", "donut"}
OTHER_RE = re.compile(
    HOST + r"((?:tiktok\.com/@|wa\.me/\+?|api\.whatsapp\.com/send\?phone=|discord\.gg/|discord\.com/invite/|"
    r"facebook\.com/(?!share|sharer|profile\.php|groups|pages|people|watch)|(?:ru\.)?twitch\.tv/|boosty\.to/|threads\.(?:net|com)/@|twitter\.com/|x\.com/)[\w.%-]{2,60})", re.I)
WHATSAPP_RE = re.compile(r"wa\.me/|api\.whatsapp\.com/", re.I)

# @ник сам по себе может быть и YouTube-каналом, поэтому смотрим на подпись рядом
MENTION_RE = re.compile(r"(?<![\w.@/])@([a-z][a-z0-9_.]{3,31})", re.I)
LABEL_RE = re.compile(
    r"(?P<tg>telegram|телеграм\w*|телега|телеге|\b(?:tg|тг)\b|✈)"
    r"|(?P<ig>instagram|инстаграм\w*|\b(?:insta|inst|ig|инста|инст)\b)"
    r"|(?P<no>youtube|ютуб\w*|tik\s?tok|тик\s?ток\w*|twitter|discord|дискорд|twitch|твич|\b(?:vk|вк|канал\w*|channel)\b)"
    r"|(?P<ad>реклам\w*|сотруднич\w*|связ\w*|менеджер\w*|вопрос\w*|пиши\w*|контакт\w*|business|contact\w*|manager|collab\w*)", re.I)


def uniq(items):
    seen, out = set(), []
    for x in items:
        if x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out


def extract_contacts(description, links=(), own_handle=""):
    """Описание + ссылки канала -> email, telegram, соцсети."""
    text = unicodedata.normalize("NFKC", description or "")
    text = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", text)
    text = AT_RE.sub("@", text)
    text += "\n" + "\n".join(links)

    emails = uniq(m.lower() for m in EMAIL_RE.findall(text)
                  if not re.search(r"\.(?:png|jpe?g|gif|webp)$", m, re.I))
    tg = [n for n in TG_RE.findall(text) + TG_SUB_RE.findall(text) if n.lower() not in TG_SKIP]
    ig = [n.rstrip(".") for n in IG_RE.findall(text) if n.lower() not in IG_SKIP]
    vk = [n.rstrip(".") for n in VK_RE.findall(text) if n.lower().rstrip(".") not in VK_SKIP]

    label_above = None            # подпись на строке выше: "Telegram:\n@name"
    for line in EMAIL_RE.sub(" ", text).splitlines():
        labels = [(m.start(), m.lastgroup) for m in LABEL_RE.finditer(line)]
        for m in MENTION_RE.finditer(line):
            name = m.group(1).rstrip(".")
            if name.lower() == own_handle.lower().lstrip("@"):
                continue
            before = [kind for pos, kind in labels if pos < m.start()]
            kind = before[-1] if before else label_above
            if kind in ("tg", "ad") and re.fullmatch(r"\w{4,32}", name):
                tg.append(name)
            elif kind == "ig":
                ig.append(name)
        if line.strip():
            label_above = labels[-1][1] if labels and line.strip()[-1] in ":-–—👇⬇↓" else None

    other = uniq(o.rstrip(".") for o in OTHER_RE.findall(text))
    social = ([f"https://instagram.com/{n}" for n in uniq(ig)]
              + [f"https://vk.com/{n}" for n in uniq(vk)]
              + [f"https://{o}" for o in other])
    return {
        "email": emails,
        "telegram": [f"https://t.me/{n}" for n in uniq(tg)],
        "social": social,
        "has_contact": bool(emails or tg or ig or vk or any(WHATSAPP_RE.search(o) for o in other)),
    }


AGO_DAYS = [(r"сек|мин|час|ч\.|second|minute|hour", 0), (r"дн|день|day", 1), (r"нед|week", 7),
            (r"мес|month", 30), (r"год|лет|г\.|л\.|year", 365)]


def parse_ago(text):
    """'5 дней назад' -> примерная дата."""
    m = re.search(r"(\d+)\s*(\S+)\s+(?:назад|ago)", (text or "").replace("\xa0", " "), re.I)
    if m:
        for pattern, days in AGO_DAYS:
            if re.match(pattern, m.group(2), re.I):
                return datetime.now(timezone.utc) - timedelta(days=int(m.group(1)) * days)
    return None


# ------------------------------- YouTube -------------------------------

def search_page(query, params, token):
    """Одна страница поиска -> ({channel_id: (название, дата видео)}, следующий токен)."""
    data = innertube("search", continuation=token) if token else innertube("search", query=query, params=params)
    channels = {}
    for video in find(data, "videoRenderer"):
        owner = video.get("ownerText") or {}
        cid = first(owner, "browseId")
        if cid and cid.startswith("UC"):
            when = parse_ago((video.get("publishedTimeText") or {}).get("simpleText"))
            channels.setdefault(cid, (first(owner, "text") or "", when))
    tokens = [t for c in find(data, "continuationItemRenderer") for t in find(c, "token")]
    return channels, tokens[-1] if tokens else None


# Токен панели «О канале»: меняем в нём id канала и получаем ~20 КБ JSON
# вместо полной страницы на 1.5-2 МБ.
_ABOUT_ID = b"UC4rqnEz5u28SFnX_2l0PjTQ"
_ABOUT_TOKEN = base64.urlsafe_b64decode(
    "4qmFsgJgEhhVQzRycW5FejV1MjhTRm5YXzJsMFBqVFEaRDhnWXJHaW1hQVNZS0pEWm1NV05tWVRS"
    "aUxUQXdNREF0TW1aak5DMDRNamRpTFRVNE1qUXlPV0kzWlRFM05BJTNEJTNE")


def get_about(cid):
    try:
        token = base64.urlsafe_b64encode(_ABOUT_TOKEN.replace(_ABOUT_ID, cid.encode())).decode()
        about = first(innertube("browse", continuation=quote(token)), "aboutChannelViewModel")
        if about and about.get("channelId") == cid:
            return about
    except (NetworkError, ValueError):
        pass
    return first(page_data(f"https://www.youtube.com/channel/{cid}/about"), "aboutChannelViewModel")


def link_target(view_model):
    """Полный адрес ссылки (YouTube прячет его в redirect?q=...)."""
    for url in find(view_model, "url"):
        if isinstance(url, str) and "/redirect?" in url:
            q = parse_qs(urlparse(url).query).get("q")
            if q:
                return q[0]
    return ((view_model.get("link") or {}).get("content")) or ""


def last_video(cid):
    """(дата последнего видео, точное название канала) из RSS.

    Если RSS не отвечает - примерная дата со страницы видео.
    """
    try:
        r = request("GET", "https://www.youtube.com/feeds/videos.xml",
                    params={"channel_id": cid}, allow_404=True)
        if r is not None:
            dates = re.findall(r"<entry>.*?<published>([^<]+)</published>", r.text, re.S)
            if dates:
                name = re.search(r"<title>([^<]*)</title>", r.text)
                return max(datetime.fromisoformat(d) for d in dates), unescape(name.group(1)) if name else ""
    except (NetworkError, ValueError):
        pass
    data = page_data(f"https://www.youtube.com/channel/{cid}/videos")
    name = (first(data, "channelMetadataRenderer") or {}).get("title") or ""
    for meta in find(data, "lockupMetadataViewModel"):
        for text in find(meta, "content"):
            when = parse_ago(text) if isinstance(text, str) else None
            if when:
                return when, name
    return None, name


def check_channel(cid, title, query, seen_date):
    """Проверка канала фильтрами. Возвращает строку для CSV или None."""
    about = get_about(cid)
    if not about:
        return None
    subs = parse_count(about.get("subscriberCountText"))
    if subs is None or not MIN_SUBS <= subs <= MAX_SUBS:
        return None

    # У совместных видео имя приходит как "Канал А и Канал Б" - это "и" не в счёт
    text = re.sub(r"\sи\s(?:ещ[её]\s.*)?", " ", title) + (about.get("description") or "")
    if ONLY_CYRILLIC and CYRILLIC.search(query) and not CYRILLIC.search(text):
        return None

    links = [link_target(v) for v in find(about.get("links") or [], "channelExternalLinkViewModel")]
    if ONLY_UKRAINIAN and not is_ukrainian(about, title, links):
        return None
    handle = unquote((about.get("canonicalChannelUrl") or "").rsplit("/", 1)[-1])
    contacts = extract_contacts(about.get("description"), links, handle)
    if ONLY_WITH_CONTACTS and not contacts["has_contact"]:
        return None

    try:
        last, name = last_video(cid)
        last = last or seen_date
    except NetworkError:
        last, name = seen_date, ""  # видео из поиска тоже подтверждает активность
    if not last or datetime.now(timezone.utc) - last > timedelta(days=MAX_DAYS_SINCE_VIDEO):
        return None

    return {
        "Название": name or title,
        "Ссылка на канал": f"https://www.youtube.com/channel/{cid}",
        "Подписчики": subs,
        "Последнее видео": last.strftime("%Y-%m-%d"),
        "Email": ", ".join(contacts["email"]),
        "Telegram": ", ".join(contacts["telegram"]),
        "Instagram/прочие соцсети": ", ".join(contacts["social"]),
        "Запрос": query,
    }


def channel_tags(cid):
    """Теги канала - источник новых поисковых запросов."""
    meta = page_data(f"https://www.youtube.com/channel/{cid}").get("metadata") or {}
    tags = [a or b for a, b in re.findall(r'"([^"]+)"|(\S+)', first(meta, "keywords") or "")]
    return {t.strip().lower() for t in tags if 4 <= len(t.strip()) <= 40}


# --------------------------------- CSV ---------------------------------

def load_existing():
    if not OUTPUT_PATH.exists():
        return []
    text = OUTPUT_PATH.read_text(encoding="utf-8-sig", errors="replace")
    return uniq_ids(re.findall(r"youtube\.com/channel/(UC[\w-]{22})", text))


def uniq_ids(ids):
    return list(dict.fromkeys(ids))   # id чувствительны к регистру


def open_output():
    """Открывает CSV на дозапись, при необходимости чинит оборванный конец."""
    is_new = not OUTPUT_PATH.exists() or OUTPUT_PATH.stat().st_size == 0
    broken_tail = False
    if not is_new:
        with open(OUTPUT_PATH, "rb") as f:
            f.seek(-1, os.SEEK_END)
            broken_tail = f.read(1) != b"\n"
    # utf-8-sig пишет BOM только в начало нового файла
    f = open(OUTPUT_PATH, "a", encoding="utf-8-sig" if is_new else "utf-8", newline="")
    if broken_tail:
        f.write("\r\n")
    writer = csv.DictWriter(f, COLUMNS, delimiter=";")
    if is_new:
        writer.writeheader()
    f.flush()
    return f, writer


def lock_output():
    """Не даёт двум копиям скрипта писать в один файл. None - уже запущен другой."""
    lock = open(OUTPUT_PATH.with_suffix(".lock"), "a+")
    try:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        return None
    return lock                   # снимается сама при завершении программы


def excel_safe(value):
    """Название вида '=...' Excel принял бы за формулу."""
    if isinstance(value, str):
        value = " ".join(value.split())
        if value[:1] in ("=", "+", "-", "@"):
            value = "'" + value
    return value


def log(message):
    print(message, flush=True)


# -------------------------------- Сборщик ------------------------------

class Collector:
    """Вся логика очередей живёт в главном потоке, потоки только ходят в сеть."""

    def __init__(self, queries, saved_ids, writer, file):
        self.writer, self.file = writer, file
        self.seen = set(saved_ids)
        self.saved = len(saved_ids)
        self.checked = self.errors = self.fails_in_row = 0
        self.candidates = deque()
        self.searches = deque()
        self.used_queries = set()
        self.expanded = 0
        self.tag_sources = deque(random.sample(saved_ids, len(saved_ids)))
        self.tags = Counter()
        self.cyrillic_only = all(CYRILLIC.search(q) for q in queries)
        self.pending = {}
        # Чередуем запросы, чтобы база была равномерной по темам
        for params in SEARCH_FILTERS:
            for q in queries:
                self.searches.append((q, params, None, 0))
        self.used_queries.update(q.lower() for q in queries)

    def submit(self, pool, kind, func, *args, info=None):
        self.pending[pool.submit(func, *args)] = (kind, info)

    def fill(self, pool):
        """Догружает потоки: сначала проверка каналов, затем поиск, затем теги."""
        limit = WORKERS * 2
        while len(self.pending) < limit and self.candidates:
            self.submit(pool, "channel", check_channel, *self.candidates.popleft())
        searching = sum(kind == "search" for kind, _ in self.pending.values())
        max_searching = max(2, WORKERS // 2) if self.candidates else WORKERS
        while len(self.pending) < limit and self.searches and searching < max_searching:
            search = self.searches.popleft()
            self.submit(pool, "search", search_page, *search[:3], info=search)
            searching += 1
        if AUTO_EXPAND and not self.searches and not searching and not self.candidates:
            self.expand(pool)

    def expand(self, pool):
        if self.expanded >= MAX_EXPANDED_QUERIES or any(k == "tags" for k, _ in self.pending.values()):
            return
        fresh = [t for t, _ in self.tags.most_common() if t not in self.used_queries][:7]
        if len(fresh) < 7 and self.tag_sources:
            for _ in range(min(20, len(self.tag_sources))):
                self.submit(pool, "tags", channel_tags, self.tag_sources.popleft())
            return
        for tag in fresh[:MAX_EXPANDED_QUERIES - self.expanded]:
            self.used_queries.add(tag)
            self.expanded += 1
            for params in SEARCH_FILTERS[:2]:
                self.searches.append((tag, params, None, 0))
        if fresh:
            log("  + новые запросы по тегам: " + ", ".join(fresh))
            self.fill(pool)

    def handle(self, kind, info, result):
        if kind == "search":
            query, params, _, stale = info
            channels, token = result
            new = {c: v for c, v in channels.items() if c not in self.seen}
            self.seen.update(new)
            self.candidates.extend((c, title, query, when) for c, (title, when) in new.items())
            stale = 0 if new else stale + 1
            if token and stale < STALE_PAGES:
                self.searches.append((query, params, token, stale))
        elif kind == "tags":
            self.tags.update(t for t in result if CYRILLIC.search(t) or not self.cyrillic_only)
        elif kind == "channel":
            self.checked += 1
            if result:
                self.save(result)
            elif self.checked % 100 == 0:
                log(f"  ... проверено каналов: {self.checked}, подошло: {self.saved}, в очереди: {len(self.candidates)}")

    def save(self, row):
        if self.saved >= TARGET_CHANNELS:
            return
        self.writer.writerow({k: excel_safe(v) for k, v in row.items()})
        self.file.flush()
        self.saved += 1
        self.tag_sources.append(row["Ссылка на канал"].rsplit("/", 1)[-1])
        contacts = [row[c] for c in ("Email", "Telegram", "Instagram/прочие соцсети") if row[c]]
        text = " | ".join(contacts) or "нет"
        if len(text) > 110:
            text = text[:107] + "..."
        log(f"[Собрано: {self.saved}/{TARGET_CHANNELS}] | Канал: {row['Название']} "
            f"({row['Подписчики']} подп.) | Контакты: {text}")

    def run(self):
        """Возвращает причину остановки."""
        pool = ThreadPoolExecutor(max_workers=WORKERS)
        try:
            while self.saved < TARGET_CHANNELS:
                self.fill(pool)
                if not self.pending:
                    return "запросы закончились - добавьте новые в " + QUERIES_PATH.name
                # timeout нужен, чтобы на Windows срабатывал Ctrl+C
                done, _ = wait(self.pending, timeout=1, return_when=FIRST_COMPLETED)
                for future in done:
                    kind, info = self.pending.pop(future)
                    try:
                        self.handle(kind, info, future.result())
                        self.fails_in_row = 0
                    except NetworkError as e:
                        self.errors += 1
                        self.fails_in_row += 1
                        log(f"  ! запрос не удался ({e})")
                    except OSError:
                        raise             # не записался CSV - продолжать нельзя
                    except Exception as e:  # один битый канал не ломает весь сбор
                        self.errors += 1
                        log(f"  ! пропуск: {type(e).__name__}: {e}")
                if self.fails_in_row >= MAX_FAILS:
                    return "YouTube не отвечает или временно ограничил ваш IP - подождите час и запустите снова"
            return "цель достигнута"
        except KeyboardInterrupt:
            return "остановлено вами"
        finally:
            stop_event.set()
            pool.shutdown(wait=True, cancel_futures=True)


def load_queries():
    if QUERIES_PATH.exists():
        raw = QUERIES_PATH.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:        # Блокнот старых Windows
            text = raw.decode("cp1251", errors="replace")
        lines = [s.strip() for s in text.splitlines()]
        queries = uniq(s for s in lines if s and not s.startswith("#"))
        if queries:
            return queries
    return uniq(QUERIES)


def ukrainian_mode():
    """Отдельные запросы и отдельный файл, чтобы базы не смешивались."""
    global ONLY_UKRAINIAN, REGION, QUERIES_PATH, OUTPUT_FILE, OUTPUT_PATH
    ONLY_UKRAINIAN, REGION = True, "UA"
    QUERIES_PATH = BASE_DIR / "queries_ukraine.txt"
    OUTPUT_FILE = "youtube_channels_ukraine.csv"
    OUTPUT_PATH = BASE_DIR / OUTPUT_FILE


def main():
    global client_version
    if "--ua" in sys.argv[1:]:
        ukrainian_mode()
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    lock = lock_output()
    if lock is None:
        log("Скрипт уже запущен в другом окне. Дождитесь его или закройте то окно.")
        return 1
    queries = load_queries()
    saved_ids = load_existing()
    log("=" * 70)
    log(("Режим: только украинские каналы | " if ONLY_UKRAINIAN else "") + f"Запросов: {len(queries)} | Цель: {TARGET_CHANNELS} | Подписчики: {MIN_SUBS}-{MAX_SUBS} | Потоков: {WORKERS}")
    log(f"Файл: {OUTPUT_PATH}")
    if saved_ids:
        log(f"Уже собрано ранее: {len(saved_ids)} - продолжаю")
    log("Остановить: Ctrl+C (всё собранное уже в файле)")
    log("=" * 70)
    if len(saved_ids) >= TARGET_CHANNELS:
        log("Цель уже достигнута. Увеличьте TARGET_CHANNELS или переименуйте старый CSV.")
        return 0

    try:
        file, writer = open_output()
    except PermissionError:
        log(f"Нет доступа к {OUTPUT_FILE}. Закройте его в Excel и запустите снова.")
        return 1

    with file:
        try:
            m = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"',
                          request("GET", "https://www.youtube.com/", params={"hl": "ru"}).text)
            if m:
                client_version = m.group(1)
        except NetworkError as e:
            log(f"Не удалось открыть YouTube ({e}). Проверьте интернет/VPN.")
            return 1
        started = time.monotonic()
        collector = Collector(queries, saved_ids, writer, file)
        reason = collector.run()

    minutes = (time.monotonic() - started) / 60
    log("=" * 70)
    log(f"Готово: {reason}")
    log(f"В файле: {collector.saved} (новых: {collector.saved - len(saved_ids)}) | "
        f"Проверено: {collector.checked} | Ошибок: {collector.errors} | Время: {minutes:.1f} мин")
    log(f"Файл: {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nОстановлено.")
