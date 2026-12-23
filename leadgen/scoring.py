"""Приоритет HOT / WARM / COLD, главная боль и очередь обзвона."""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Audit, Company

# боль -> (приоритет, что предлагать)
PAINS = {
    "no_site": ("HOT", "сайт"),
    "social_only": ("HOT", "сайт"),
    "linkhub_only": ("HOT", "сайт"),
    "booking_only": ("WARM", "сайт"),
    "site_down": ("WARM", "сайт"),
    "parked": ("WARM", "сайт"),
    "no_ssl": ("WARM", "редизайн"),
    "no_mobile": ("WARM", "редизайн"),
    "slow": ("WARM", "редизайн"),
    "no_booking": ("WARM", "онлайн-запись"),
    "seo": ("COLD", "SEO"),
    "unchecked": ("COLD", "проверить вручную"),
    "ok": ("COLD", "SEO"),
}


@dataclass
class Verdict:
    pain: str
    priority: str
    offer: str
    problems: list[str] = field(default_factory=list)
    # high - проверено; low - перед отправкой посмотрите вручную
    confidence: str = "high"
    score: int = 0


def _site_pains(audit: Audit, slow_seconds: float) -> list[str]:
    pains = []
    if audit.ssl_ok is False:
        pains.append("no_ssl")
    if audit.viewport is False:
        pains.append("no_mobile")
    if audit.booking == "no":
        pains.append("no_booking")
    if audit.load_seconds and audit.load_seconds > slow_seconds:
        pains.append("slow")
    if len(audit.seo_issues) >= 2:
        pains.append("seo")
    return pains


def judge(company: Company, audit: Audit | None, checked: bool, slow_seconds: float = 4.0) -> Verdict:
    """checked - отсутствие сайта дополнительно проверено поиском."""
    redirect = audit.redirect_kind if audit and audit.state == "redirect" else ""
    confidence = "high"
    if company.website and audit is None:
        pains, confidence = ["unchecked"], "low"
    elif company.website and not redirect:
        if audit.state == "blocked":
            pains, confidence = ["unchecked"], "low"
        elif audit.state == "down":
            pains = ["site_down"]
        elif audit.state == "parked":
            pains = ["parked"]
        else:
            pains = _site_pains(audit, slow_seconds) or ["ok"]
    else:
        if company.booking or redirect == "booking":
            pains = ["booking_only"]
        elif company.linkhubs or redirect == "linkhub":
            pains = ["linkhub_only"]
        elif company.instagram or company.facebook or company.socials or redirect in ("instagram", "facebook", "social"):
            pains = ["social_only"]
        else:
            pains = ["no_site"]
        if not redirect and not checked:
            confidence = "medium" if company.site_known else "low"
    priority, offer = PAINS[pains[0]]
    verdict = Verdict(pains[0], priority, offer, pains, confidence)
    verdict.score = _score(company, verdict)
    return verdict


def _score(company: Company, verdict: Verdict) -> int:
    """0-100: живой бизнес с контактами важнее пустой карточки."""
    score = {"HOT": 40, "WARM": 25, "COLD": 5}[verdict.priority]
    reviews = company.reviews or 0
    score += 20 if reviews >= 100 else 14 if reviews >= 30 else 7 if reviews >= 5 else 0
    score += 5 if (company.rating or 0) >= 4.5 else 0
    score += 5 if (company.followers or 0) >= 1000 else 0
    score += 12 if company.phones else 0
    score += 8 if company.instagram else 0
    score += 5 if company.emails else 0
    score += 5 if company.locations > 1 else 0
    score -= {"high": 0, "medium": 5, "low": 12}[verdict.confidence]
    return max(0, min(100, score))
