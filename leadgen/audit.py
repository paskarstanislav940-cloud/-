"""Аудит сайта: доступность, SSL, скорость, адаптив, онлайн-запись, базовое SEO."""
from __future__ import annotations

import re
import time
import warnings
from urllib.parse import urljoin, urlsplit, urlunsplit

import requests
import urllib3
from bs4 import BeautifulSoup

from .models import Audit
from .normalize import DOMAINS, classify_url, clean_url, find_emails, instagram_handle, normalize_phone

# Обычный браузерный заголовок: сайт проверяем таким, каким его видит клиент с телефона.
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/130.0.0.0 Mobile Safari/537.36",
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pl,uk;q=0.9,ru;q=0.8,en;q=0.7",
}
MAX_BYTES = 3_000_000
MAX_SECONDS = 40
UNSURE = "не удалось проверить отсюда"
PROBES = ("https://www.google.com/generate_204", "https://pypi.org/simple/pip/")

BOOKING_TEXT = re.compile(
    r"\bbook(?:ing)?\b|\bappointment|\breserv|запис(?:ь|ат|ы|ис|уй)|брон(?:ь|ир|юв)|zarezerwuj|rezerw|umów|umow\b", re.I)
PARKED = re.compile(
    r"domain (?:is |may be )?for sale|buy this domain|domena (?:jest )?na sprzeda|домен прода|домен припаркован"
    r"|this domain is parked|account (?:has been )?suspended|parkingcrew|sedoparking|hugedomains", re.I)
CHALLENGE = re.compile(r"cf-challenge|challenge-platform|just a moment|captcha-delivery|ddos-guard|sgcaptcha", re.I)
_BOOKING_HOST = re.compile(
    r"(?<![\w-])(?:[\w-]+\.)*(" + "|".join(re.escape(d) for d in DOMAINS["booking"]) + r")(?![\w-])", re.I)


class LocalNetworkError(Exception):
    """Проблема у нас, а не у сайта: такой результат нельзя сохранять."""


def _get(url: str, verify: bool = True) -> tuple[requests.Response, str, float]:
    """Ответ, текст страницы и время загрузки HTML."""
    started = time.monotonic()
    with requests.Session() as session, warnings.catch_warnings():
        warnings.simplefilter("ignore", urllib3.exceptions.InsecureRequestWarning)
        resp = session.get(url, headers=HEADERS, timeout=(10, 20), stream=True, verify=verify)
        body = b""
        for chunk in resp.iter_content(65536):
            body += chunk
            if len(body) > MAX_BYTES or time.monotonic() - started > MAX_SECONDS:
                break
        resp.close()
    elapsed = time.monotonic() - started
    encoding = resp.encoding
    if not encoding or encoding.lower() == "iso-8859-1":
        match = re.search(rb"charset=[\"']?([\w-]+)", body[:4096], re.I)
        encoding = match.group(1).decode() if match else "utf-8"
    try:
        text = body.decode(encoding, errors="replace")
    except LookupError:
        text = body.decode("utf-8", errors="replace")
    return resp, text, elapsed


def online() -> bool:
    for url in PROBES:
        try:
            requests.head(url, timeout=8)
            return True
        except requests.RequestException:
            continue
    return False


def domain_missing(host: str) -> bool:
    try:
        data = requests.get("https://dns.google/resolve", params={"name": host}, timeout=10).json()
    except (requests.RequestException, ValueError):
        return False
    # 3 = NXDOMAIN; без записи Answer у домена нет адреса
    return data.get("Status") == 3 or (data.get("Status") == 0 and not data.get("Answer"))


def _ssl_verdict(exc: Exception) -> tuple[bool | None, str]:
    text = str(exc).lower()
    if "unable to get local issuer" in text:
        # Нет промежуточного сертификата. Браузеры обычно догружают его сами: клиент ошибки не видит.
        return None, "неполная цепочка сертификатов"
    if "has expired" in text:
        return False, "сертификат истёк"
    if "hostname mismatch" in text or "doesn't match" in text or "not valid for" in text:
        return False, "сертификат выдан на другой домен"
    if "self-signed" in text or "self signed" in text:
        return False, "самоподписанный сертификат"
    if "certificate_verify_failed" in text:
        return False, "ошибка сертификата"
    return None, "не удалось проверить SSL"


def _swap(url: str, **parts) -> str:
    return urlunsplit(urlsplit(url)._replace(**parts))


def _variants(url: str) -> list[str]:
    """Сначала HTTPS, затем HTTP; при голом домене ещё и www."""
    parts = urlsplit(url)
    hosts = [parts.netloc]
    if parts.netloc.count(".") == 1 and not parts.port:
        hosts.append("www." + parts.netloc)
    schemes = [parts.scheme] if parts.port else ["https", "http"]
    return [_swap(url, scheme=scheme, netloc=host) for host in hosts for scheme in schemes]


def audit_site(url: str, slow_seconds: float = 4.0) -> Audit:
    result = Audit(url=url)
    page = None
    errors: list[str] = []
    for candidate in _variants(url):
        https = candidate.startswith("https")
        try:
            page = _get(candidate)
            if https and page[0].url.startswith("https"):
                result.ssl_ok = True
            elif result.ssl_ok is None and "SSL" not in " ".join(errors):
                result.ssl_ok = False
                result.error = result.error or "сайт открывается только по HTTP"
            break
        except requests.exceptions.ProxyError as exc:
            # За прокси несуществующий домен неотличим от запрета: уточняем через публичный DNS.
            if not domain_missing(urlsplit(candidate).hostname or ""):
                raise LocalNetworkError("прокси не пропустил запрос") from exc
            errors.append("домен не существует")
        except requests.exceptions.SSLError as exc:
            result.ssl_ok, result.error = _ssl_verdict(exc)
            errors.append(f"SSL: {result.error}")
            try:
                # Содержимое всё равно нужно для аудита; данные мы туда не отправляем.
                page = _get(candidate, verify=False)
                break
            except requests.RequestException:
                continue
        except requests.Timeout:
            errors.append("таймаут")
        except requests.TooManyRedirects:
            errors.append("бесконечный редирект")
        except requests.RequestException as exc:
            text = str(exc).lower()
            dns = "resolve" in text or "name or service" in text or "getaddrinfo" in text
            if dns and not domain_missing(urlsplit(candidate).hostname or ""):
                errors.append(UNSURE)  # домен есть, не открылся именно у нас
            else:
                errors.append("домен не существует" if dns else "сервер не отвечает")

    if page is None:
        if not online():
            raise LocalNetworkError("нет подключения к интернету")
        result.ssl_ok = None
        result.error = errors[-1] if len(set(errors)) == 1 else ", ".join(dict.fromkeys(errors))
        # Таймаут может быть и защитой от чужих стран, поэтому сломанным сайт не объявляем.
        result.state = "blocked" if set(errors) & {"таймаут", UNSURE} else "down"
        return result

    resp, html, elapsed = page
    result.final_url, result.http_status = resp.url, resp.status_code
    result.load_seconds = round(elapsed, 2)

    kind = classify_url(resp.url)
    if kind and kind != "site":
        result.state, result.redirect_kind = "redirect", kind
        return result
    if resp.status_code >= 400:
        protected = CHALLENGE.search(html) or "cf-mitigated" in resp.headers
        dead = resp.status_code in (404, 410) or (resp.status_code >= 500 and not protected)
        # HTTPS не ответил, а ошибка пришла по HTTP: её мог отдать прокси, а не сам сайт.
        doubtful = bool(errors) and not resp.url.startswith("https")
        # Удалена одна страница: сам сайт при этом может работать.
        doubtful |= resp.status_code in (404, 410) and bool(urlsplit(url).path.strip("/"))
        result.state = "down" if dead and not doubtful else "blocked"
        result.error = f"HTTP {resp.status_code}"
        return result
    if CHALLENGE.search(html[:20000]) and len(html) < 20000:
        result.state, result.error = "blocked", "защита от ботов"
        return result
    if elapsed > slow_seconds:
        # Одно медленное измерение может быть случайностью.
        try:
            result.load_seconds = round(min(elapsed, _get(resp.url, verify=result.ssl_ok is True)[2]), 2)
        except requests.RequestException:
            pass
    analyse_html(result, html)
    return result


def analyse_html(result: Audit, html: str) -> None:
    soup = BeautifulSoup(html, "lxml")
    base = result.final_url or result.url
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    scripts = " ".join(s.get("src") or s.get_text() for s in soup.find_all("script"))
    frames = [f.get("src") or "" for f in soup.find_all(["iframe", "frame"])]
    # Мета-редирект на соцсеть вместо сайта.
    refresh = soup.find("meta", attrs={"http-equiv": re.compile("^refresh$", re.I)})
    if refresh and (match := re.search(r"url=(.+)", refresh.get("content", ""), re.I)):
        kind = classify_url(match.group(1).strip("'\" "))
        if kind and kind != "site":
            result.state, result.redirect_kind, result.final_url = "redirect", kind, clean_url(match.group(1))
            return

    anchors = [(a.get("href") or "", a.get_text(" ", strip=True)) for a in soup.find_all("a")]
    controls = [x.get_text(" ", strip=True) or x.get("value") or "" for x in soup.find_all(["button", "input"])]
    ld_json = " ".join(s.get_text() for s in soup.find_all("script", type="application/ld+json"))
    meta = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    viewport = soup.find("meta", attrs={"name": re.compile("^viewport$", re.I)})
    has_h1 = soup.find("h1") is not None
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True)

    if PARKED.search(f"{title} {text[:3000]}") and len(text) < 3000:
        result.state = "parked"
        return
    result.viewport = bool(viewport and "width" in (viewport.get("content") or "").lower())

    # Запись: сначала известные платформы, затем кнопки «Записаться».
    platform = _BOOKING_HOST.search(" ".join([h for h, _ in anchors] + frames) + " " + html)
    # Пустая страница со скриптами: содержимое рисует JavaScript, судить о нём нельзя.
    js_only = len(text) < 250 and len(scripts) > 200
    if platform:
        result.booking, result.booking_via = "yes", platform.group(1).lower()
    else:
        result.booking = "unknown" if js_only else "no"
        for href, label in anchors:
            if not BOOKING_TEXT.search(label):
                continue
            target = urljoin(base, href)
            if href.lower().startswith(("tel:", "mailto:", "viber:", "tg:", "sms:")) or classify_url(target) in (
                    "messenger", "instagram", "facebook", "social"):
                continue  # «Записаться» ведёт в звонок или переписку: это не онлайн-запись
            result.booking, result.booking_via = "yes", "форма или страница на сайте"
            break
        else:
            if any(BOOKING_TEXT.search(x) for x in controls):
                result.booking, result.booking_via = "yes", "кнопка на сайте"

    if not js_only:
        if not title or len(title) < 10:
            result.seo_issues.append("нет нормального title")
        if not meta or len((meta.get("content") or "").strip()) < 30:
            result.seo_issues.append("нет description")
        if not has_h1:
            result.seo_issues.append("нет заголовка H1")
        if not re.search(r"LocalBusiness|HairSalon|BarberShop|HealthAndBeautyBusiness|BeautySalon", ld_json):
            result.seo_issues.append("нет разметки LocalBusiness")

    result.links = _contacts(anchors, base)
    result.emails = list(dict.fromkeys(
        [e for h, _ in anchors if h.lower().startswith("mailto:") for e in find_emails(h)] + find_emails(text)))[:3]
    # Телефоны хранятся как есть; страну знает вызывающий код.
    result.phones = list(dict.fromkeys(h[4:].strip() for h, _ in anchors if h.lower().startswith("tel:")))[:3]


def _contacts(anchors: list[tuple[str, str]], base: str) -> list[str]:
    """Ссылки на соцсети с сайта. Два разных Instagram на странице - неясно, чей чей, пропускаем."""
    found = [clean_url(urljoin(base, h)) for h, _ in anchors if h]
    handles = {instagram_handle(x) for x in found if classify_url(x) == "instagram"} - {""}
    links = [f"https://www.instagram.com/{handles.pop()}/"] if len(handles) == 1 else []
    links += [x for x in dict.fromkeys(found) if classify_url(x) in ("booking", "messenger")][:3]
    return links


def site_phones(audit: Audit, country: str) -> list[str]:
    return [p for p in dict.fromkeys(normalize_phone(x, country) for x in audit.phones) if p]
