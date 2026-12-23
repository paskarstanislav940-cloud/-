"""Нормализация ссылок, телефонов, названий и адресов."""
from __future__ import annotations

import math
import re
import unicodedata
from urllib.parse import parse_qs, unquote, urlsplit

import phonenumbers

# --- ссылки ------------------------------------------------------------------

DOMAINS = {
    "instagram": ["instagram.com"],
    "facebook": ["facebook.com", "fb.com", "fb.me"],
    "booking": [
        "booksy.com", "booksy.net", "fresha.com", "treatwell.com", "treatwell.co.uk", "treatwell.de",
        "treatwell.pl", "yclients.com", "alteg.io", "altegio.com", "dikidi.net", "dikidi.ru", "dikidi.app",
        "setmore.com", "simplybook.it", "simplybook.me", "getsquire.com", "noona.app", "reservio.com",
        "easyweek.io", "calendly.com", "wlaunch.net", "bookon.ua", "altegio.me",
        "easyweek.com.ua", "bumpix.net", "mysprava.app", "bking.com.ua", "shinebooking.com.ua", "natodi.com", "helpercrm.com",
        "beautyprosoftware.com", "sprava.my", "ionline.cc", "manaro.io", "obirai.com", "sonline.su", "planity.com", "salonized.com",
    ],
    "linkhub": [
        "linktr.ee", "taplink.cc", "taplink.at", "taplink.ws", "beacons.ai", "bio.link", "bio.site",
        "lnk.bio", "campsite.bio", "hipolink.me", "hipolink.net", "mssg.me", "msha.ke", "linkin.bio",
        "solo.to", "allmylinks.com", "linkfly.to", "instabio.cc", "heylink.me", "lptp.biz", "mobicard.com.ua",
    ],
    "messenger": ["t.me", "telegram.me", "wa.me", "whatsapp.com", "m.me", "viber.com", "viber.click"],
    "social": [
        "tiktok.com", "youtube.com", "youtu.be", "vk.com", "vk.ru", "vkontakte.ru", "ok.ru", "twitter.com", "x.com",
        "pinterest.com", "threads.net", "threads.com", "linkedin.com", "snapchat.com",
    ],
    # Карты, каталоги, доски объявлений, СМИ: не сайт барбершопа и не его аккаунт.
    "directory": [
        "goo.gl", "google.com", "google.pl", "google.com.ua", "g.page", "business.site", "2gis.ru", "2gis.kz",
        "2gis.com", "2gis.uz", "2gis.kg", "2gis.ae", "go.2gis.com", "yandex.ru", "yandex.com", "yandex.kz",
        "openstreetmap.org", "apple.com", "waze.com", "moovitapp.com", "tripadvisor.com", "yelp.com", "yelp.pl",
        "foursquare.com", "wikipedia.org", "reddit.com", "quora.com", "panoramafirm.pl", "pkt.pl", "oferteo.pl",
        "fixly.pl", "aleo.com", "gowork.pl", "olx.pl", "olx.ua", "olx.kz", "pracuj.pl", "groupon.pl",
        "groupon.com", "zoon.ru", "zoon.com.ua", "yell.ru", "flamp.ru", "avito.ru", "hh.ru", "work.ua",
        "robota.ua", "jooble.org", "indeed.com", "cylex-polska.pl", "cylex.pl", "hotfrog.pl", "top20.ua",
        "list.in.ua", "vgorode.ua", "tomas.kiev.ua", "prom.ua", "allegro.pl", "amazon.com", "etsy.com",
        "ceneo.pl", "wolt.com", "glovoapp.com", "tripadvisor.pl", "medium.com", "spotify.com", "timeout.com",
        "firmy.net", "nearcut.com", "wanderlog.com", "restaurantguru.com", "top-rated.online",
        "barbershops.net", "barb.ua", "spot.ua", "beauty-sfera.com.ua", "kyiv-city.com", "kyivmaps.com",
        "pokupon.ua", "ua-region.com.ua", "uba.top", "makeup.com.ua", "youcontrol.com.ua", "bodo.ua", "dovidnik.com.ua", "kabanchik.ua", "kharkovone.com", "kiev.link.ua",
        "mapia.ua", "misto.biz.ua", "ratelist.top", "upgrade-studio.kh.ua", "my-kiev.com", "places-ua.com", "061.ua", "investsite.com.ua", "opendatabot.ua", "shutterstock.com", "istockphoto.com", "unsplash.com", "canva.com",
    ],
}
_KIND = {domain: kind for kind, domains in DOMAINS.items() for domain in domains}

IG_RESERVED = {
    "p", "reel", "reels", "explore", "stories", "tv", "accounts", "about", "directory", "popular",
    "developer", "legal", "web", "s", "share", "tags", "locations", "instagram",
}
FB_RESERVED = {
    "groups", "events", "watch", "marketplace", "sharer", "sharer.php", "share.php", "share", "login", "login.php",
    "photo", "photo.php", "photos", "posts", "permalink.php", "story.php", "hashtag", "reel", "help", "policies",
    "plugins", "tr", "dialog", "videos", "public", "search", "privacy", "business",
}
# На этих хостах разные сайты различаются первой частью пути, а не доменом.
PATH_HOSTS = ("wixsite.com", "sites.google.com", "github.io", "bit.ly", "cutt.ly", "tinyurl.com", "is.gd")


def clean_url(url: str) -> str:
    """Приводит ссылку к виду https://host/path; для мусора возвращает пустую строку."""
    url = (url or "").strip().strip("\"'<>")
    if not url or re.match(r"(?i)(tel|mailto|javascript|data|viber|tg|sms):", url) or url.startswith(("#", "/")):
        return ""
    if not re.match(r"(?i)https?://", url):
        if "://" in url:
            return ""
        url = "https://" + url
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        parts.port  # проверка корректности порта
    except ValueError:
        return ""
    if " " in host or "." not in host:
        return ""
    # Обёртки-редиректы: берём настоящую цель.
    if (host.startswith("www.google.") or host == "google.com") and parts.path == "/url":
        query = parse_qs(parts.query)
        return clean_url((query.get("q") or query.get("url") or [""])[0])
    if host in ("l.instagram.com", "l.facebook.com", "lm.facebook.com"):
        return clean_url((parse_qs(parts.query).get("u") or [""])[0])
    return url


def host_of(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower() if url else ""
    return host[4:] if host.startswith("www.") else host


def classify_url(url: str) -> str:
    """instagram | facebook | booking | linkhub | messenger | social | directory | site | ''"""
    url = clean_url(url)
    if not url:
        return ""
    host = host_of(url)
    if host == "sites.google.com":
        return "site"
    labels = host.split(".")
    for i in range(len(labels) - 1):
        kind = _KIND.get(".".join(labels[i:]))
        if kind:
            return kind
    return "site"


def _segments(url: str) -> list[str]:
    return [unquote(x) for x in urlsplit(url).path.split("/") if x]


def instagram_handle(value: str) -> str:
    """Имя аккаунта из ссылки или @name; для постов без имени автора - пустая строка."""
    value = (value or "").strip()
    if "instagram.com" in value.lower():
        segments = _segments(clean_url(value))
        if segments[:1] == ["stories"] and len(segments) > 1:
            segments = segments[1:]
        value = segments[0] if segments else ""
    value = value.lstrip("@").lower()
    if value in IG_RESERVED or not re.fullmatch(r"[a-z0-9_.]{2,30}", value):
        return ""
    return value


def facebook_key(url: str) -> str:
    """Стабильная часть ссылки на страницу Facebook; для групп, постов и прочего - пустая строка."""
    parts = urlsplit(clean_url(url))
    segments = _segments(clean_url(url))
    if not segments:
        return ""
    first = segments[0].lower()
    if first == "profile.php":
        return "id:" + parse_qs(parts.query)["id"][0] if parse_qs(parts.query).get("id") else ""
    if first in ("p", "people", "pages") and len(segments) > 1:
        match = re.search(r"(\d{6,})$", segments[-1])
        return "id:" + match.group(1) if match else segments[-1].lower()
    if first in FB_RESERVED or not re.fullmatch(r"[\w.\-]{3,}", first):
        return ""
    # Аккаунты вида Name-1000123 - та же страница, что profile.php?id=1000123
    match = re.search(r"-(\d{9,})$", first)
    return "id:" + match.group(1) if match else first


def facebook_url(key: str) -> str:
    return f"https://www.facebook.com/{'profile.php?id=' + key[3:] if key.startswith('id:') else key}"


def booking_key(url: str) -> str:
    """Ключ карточки заведения на площадке записи; для списков и статей - пустая строка."""
    url = clean_url(url)
    host, segments = host_of(url), _segments(url)
    if host.endswith("booksy.com"):
        for segment in segments:
            match = re.match(r"(\d+)_", segment)
            # /pl-pl/s/barber-shop/3_warszawa - это список по городу, не карточка
            if match and "s" not in segments:
                return f"booksy:{match.group(1)}"
        return ""
    if host.endswith("fresha.com"):
        for i, segment in enumerate(segments[:-1]):
            if segment in ("a", "book-now"):
                return f"fresha:{segments[i + 1].lower()}"
        return ""
    if host.endswith(("yclients.com", "alteg.io")):
        match = re.match(r"[nbw](\d+)\.", host)
        company = re.search(r"/company/(\d+)", url)
        if company:
            return f"altegio-company:{company.group(1)}"
        return f"altegio:{host.split('.')[-2]}:{match.group(1)}" if match else ""
    if host.endswith("wlaunch.net"):
        match = re.search(r"/i/([0-9a-f-]{8,})", url)
        return f"wlaunch:{match.group(1)}" if match else ""
    if host == "bookon.ua":
        segments = [s for s in segments if s != "ru"]
        if len(segments) > 2 and segments[0] == "m":
            return f"bookon:{segments[2].lower()}"
        if len(segments) == 2 and segments[0] in ("s", "lite"):
            return f"bookon:{segments[1].lower()}"
        # /cb/ и /cs/ - списки по городу
        return f"bookon:{segments[0].lower()}" if len(segments) == 1 and len(segments[0]) > 2 else ""
    if host.endswith("easyweek.com.ua"):
        # Одно заведение доступно и как поддомен, и как путь
        segments = [s for s in segments if s not in ("p", "ru", "en")]
        slug = host.removesuffix("easyweek.com.ua").strip(".") or (segments[0].lower() if segments else "")
        return f"easyweek:{slug}" if slug and slug not in ("barbershop", "ua", "ru", "blog") else ""
    if "dikidi" in host:
        found = [s for s in segments if re.fullmatch(r"\d{4,}", s)]
        return f"dikidi:{found[0]}" if found else ""
    if "treatwell" in host:
        return f"treatwell:{segments[1].lower()}" if len(segments) > 1 and segments[0] in ("place", "salon") else ""
    # Остальные площадки: заведение - это либо поддомен, либо первая содержательная часть пути.
    platform = next((d for d in DOMAINS["booking"] if host == d or host.endswith("." + d)), "")
    prefix = host.removesuffix(platform).rstrip(".")
    if prefix and prefix not in ("w", "booking", "book", "app", "widget", "online", "my"):
        return host
    slug = next((x.lower() for x in segments if len(x) > 2 and x.lower() not in (
        "lite", "book", "booking", "blog", "reviews", "prices", "about", "features", "catalog", "login")), "")
    return f"{platform}/{slug}" if slug else ""


def site_key(url: str) -> str:
    """Ключ собственного сайта: домен, а для общих хостингов ещё и первая часть пути."""
    url = clean_url(url)
    if classify_url(url) != "site":
        return ""
    host, segments = host_of(url), _segments(url)
    # Языковая или мобильная версия того же сайта: ru.m15.ua = m15.ua
    host = re.sub(r"^(?:ru|ua|uk|en|pl|m)\.(?=[^.]+\.)", "", host)
    if host.endswith(PATH_HOSTS) and segments:
        index = 1 if host == "sites.google.com" and len(segments) > 1 else 0
        return f"{host}/{segments[index].lower()}"
    return host


# --- телефоны и почта ----------------------------------------------------------

def normalize_phone(raw: str, country: str) -> str:
    try:
        number = phonenumbers.parse(str(raw), country)
    except phonenumbers.NumberParseException:
        return ""
    if not phonenumbers.is_valid_number(number):
        return ""
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


def find_phones(text: str, country: str) -> list[str]:
    found = (
        phonenumbers.format_number(m.number, phonenumbers.PhoneNumberFormat.E164)
        for m in phonenumbers.PhoneNumberMatcher(text or "", country)
    )
    return list(dict.fromkeys(found))


def is_mobile(phone: str) -> bool:
    try:
        kind = phonenumbers.number_type(phonenumbers.parse(phone))
    except phonenumbers.NumberParseException:
        return False
    return kind in (phonenumbers.PhoneNumberType.MOBILE, phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE)


_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)*\.[a-zA-Z]{2,}")


def find_emails(text: str) -> list[str]:
    bad = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".js", ".css")
    skip = ("example.", "sentry", "wixpress", "domain.com", "email.com")
    found = [x.lower() for x in _EMAIL.findall(text or "")]
    return list(dict.fromkeys(x for x in found if not x.endswith(bad) and not any(s in x for s in skip)))


# --- названия и адреса -----------------------------------------------------------

_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ґ": "g", "д": "d", "е": "e", "ё": "e", "є": "e", "ж": "zh",
    "з": "z", "и": "i", "і": "i", "ї": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh",
    "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya", "ў": "u", "ł": "l", "ß": "ss",
}


def fold(text: str) -> str:
    """Нижний регистр, латиница, без диакритики."""
    text = "".join(_CYR.get(c, c) for c in unicodedata.normalize("NFKC", text or "").lower())
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


GENERIC = {
    fold(x) for x in (
        "barbershop barbershops barber barbers barberia shop studio salon hair the and i by for men mens man "
        "gentlemen club fryzjer fryzjerski fryzjerstwo meski męski meska męska zaklad zakład strzyzenie "
        "барбершоп барбер барбершопа шоп студия студія салон мужская мужской мужские чоловіча чоловічий "
        "парикмахерская перукарня стрижки стрижка сеть мережа official"
    ).split()
}


def name_tokens(name: str, city_words: frozenset[str] = frozenset()) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", re.sub(r"['’`]", "", fold(name)))
    return [t for t in tokens if t not in GENERIC and t not in city_words]


def name_key(name: str, city_words: frozenset[str] = frozenset()) -> str:
    """Различимая часть названия без пробелов: «OldBoy Barbershop Warszawa» -> oldboy.

    Для «Barber Shop» вернёт пустую строку: по такому названию склеивать нельзя.
    """
    return "".join(name_tokens(name, city_words))


def handle_key(handle: str, city_words: frozenset[str] = frozenset()) -> str:
    text = re.sub(r"[^a-z0-9]", "", handle.lower())
    words = {"barbershop", "barber", "shop", "official"} | {w for w in city_words if len(w) > 3}
    for word in sorted(words, key=len, reverse=True):
        text = text.replace(word, "")
    return text


_STREET_WORDS = {
    fold(x) for x in (
        "ul ulica al aleja aleje pl plac os osiedle lok lokal ул улица пр проспект просп пер переулок бульвар "
        "бул вул вулиця пл площа площадь пров провулок д дом буд будинок street st avenue ave road rd"
    ).split()
}


def address_key(address: str) -> tuple[str, str] | None:
    """(самое длинное слово улицы, номер дома) или None, если адрес неполный."""
    street = re.sub(r"\b\d{2}-\d{3}\b|\b\d{5,6}\b", " ", fold(address))
    for chunk in street.split(","):
        # «Marszałkowska 10/16» и «Абая 10» - номер после улицы; «10 Baker St» - перед ней.
        numbers = re.findall(r"\b\d+[a-z]?\b", chunk)
        words = [w for w in re.findall(r"[a-z]{3,}", chunk) if w not in _STREET_WORDS]
        if numbers and words:
            return max(words, key=len), numbers[0]
    # «ул. Абая, 10»: номер отделён запятой.
    match = re.search(r"([a-z][a-z .\-]{2,}),\s*(\d+[a-z]?)\b", street)
    if match:
        words = [w for w in re.findall(r"[a-z]{3,}", match.group(1)) if w not in _STREET_WORDS]
        if words:
            return max(words, key=len), match.group(2)
    return None


def distance_m(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    x = math.radians(b_lon - a_lon) * math.cos(math.radians((a_lat + b_lat) / 2))
    return 6371000 * math.hypot(x, math.radians(b_lat - a_lat))
