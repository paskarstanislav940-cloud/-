"""HTTP-клиент для API: пауза между запросами к хосту, повторы, понятные ошибки."""
from __future__ import annotations

import logging
import random
import time
from urllib.parse import urlsplit

import requests

log = logging.getLogger("leadgen")

RETRY_STATUSES = {429, 500, 502, 503, 504}


class ApiError(Exception):
    def __init__(self, message: str, status: int | None = None, body: str = ""):
        super().__init__(message)
        self.status = status
        self.body = body


class HttpClient:
    def __init__(self, user_agent: str, retries: int = 4, sleep=time.sleep):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = user_agent
        self.retries = retries
        self._sleep = sleep
        self._last: dict[str, float] = {}

    def _throttle(self, host: str, delay: float) -> None:
        wait = self._last.get(host, float("-inf")) + delay - time.monotonic()
        if wait > 0:
            self._sleep(wait + random.uniform(0, delay * 0.3))
        self._last[host] = time.monotonic()

    def json(self, method: str, url: str, *, delay: float = 1.0, timeout: float = 30,
             retries: int | None = None, **kwargs):
        host = urlsplit(url).netloc
        # В логах и ошибках только адрес без параметров: в них бывает ключ API.
        label = url.split("?")[0]
        error = ApiError(f"{label}: нет ответа")
        retries = self.retries if retries is None else retries
        for attempt in range(retries + 1):
            self._throttle(host, delay)
            wait = min(60.0, 2.0 * 2**attempt)
            try:
                resp = self.session.request(method, url, timeout=timeout, **kwargs)
            except requests.exceptions.ProxyError as exc:
                raise ApiError(f"{label}: прокси не пропустил запрос") from exc
            except (requests.ConnectionError, requests.Timeout) as exc:
                error = ApiError(f"{label}: сеть недоступна ({type(exc).__name__})")
            else:
                if resp.ok:
                    try:
                        return resp.json()
                    except ValueError:
                        error = ApiError(f"{label}: ответ не в формате JSON", resp.status_code, resp.text[:300])
                else:
                    body = resp.text[:500]
                    error = ApiError(f"{label}: HTTP {resp.status_code}", resp.status_code, body)
                    if resp.status_code not in RETRY_STATUSES:
                        raise error
                    retry_after = resp.headers.get("Retry-After", "")
                    if retry_after.isdigit():
                        wait = min(120.0, max(wait, float(retry_after)))
            if attempt < retries:
                log.warning("%s. Повтор через %.0f c", error, wait)
                self._sleep(wait + random.uniform(0, 1))
        raise error
