"""Склейка дублей из разных источников.

Точные ключи: телефон, аккаунт Instagram/Facebook, домен сайта, карточка записи.
Затем осторожные совпадения по названию вместе с адресом или координатами.
Сеть с общим сайтом или телефоном становится одним лидом: продавать нужно одному владельцу.
"""
from __future__ import annotations

from collections import defaultdict
from difflib import SequenceMatcher
from itertools import combinations

from . import normalize as n
from .models import Company, Lead

SOURCE_PRIORITY = ["google_maps", "twogis", "import", "osm", "booking", "web", "site", "facebook", "instagram", "verify"]


def _rank(lead: Lead) -> int:
    return SOURCE_PRIORITY.index(lead.source) if lead.source in SOURCE_PRIORITY else 99


def strong_keys(lead: Lead) -> set[str]:
    keys = {f"tel:{p}" for p in lead.phones} | {f"uid:{lead.uid}"}
    if lead.attach_to:
        keys.add(f"uid:{lead.attach_to}")
    for link in lead.links:
        kind = n.classify_url(link)
        value = {
            "instagram": n.instagram_handle, "facebook": n.facebook_key,
            "booking": n.booking_key, "site": n.site_key,
        }.get(kind, lambda _: "")(link)
        if value:
            keys.add(f"{kind}:{value}")
    return keys


class _Union:
    def __init__(self, size: int):
        self.parent = list(range(size))

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def join(self, a: int, b: int) -> None:
        self.parent[self.find(b)] = self.find(a)


def _same_place(a: Lead, b: Lead, key_a: str, key_b: str) -> bool:
    if not key_a or not key_b:
        return False
    located = None not in (a.lat, a.lon, b.lat, b.lon)
    meters = n.distance_m(a.lat, a.lon, b.lat, b.lon) if located else 0
    if meters > 300:
        return False  # сначала дешёвая проверка: сравнивать все названия на больших списках долго
    similarity = 1.0 if key_a == key_b else SequenceMatcher(None, key_a, key_b).ratio()
    contains = min(len(key_a), len(key_b)) >= 4 and (key_a in key_b or key_b in key_a)
    if located:
        if meters < 150 and similarity == 1.0:
            return True
        if meters < 60 and (similarity >= 0.85 or contains):
            return True
    address_a, address_b = n.address_key(a.address), n.address_key(b.address)
    return bool(address_a and address_a == address_b and (similarity >= 0.8 or contains))


def cluster(leads: list[Lead], city_words: frozenset[str] = frozenset()) -> list[list[Lead]]:
    union = _Union(len(leads))
    owner: dict[str, int] = {}
    keys = [strong_keys(x) for x in leads]
    for i, lead_keys in enumerate(keys):
        for key in lead_keys:
            if key in owner:
                union.join(owner[key], i)
            else:
                owner[key] = i

    names = [n.name_key(x.name, city_words) for x in leads]
    located = [i for i, x in enumerate(leads) if x.lat is not None or x.address]
    for i, j in combinations(located, 2):
        if union.find(i) != union.find(j) and _same_place(leads[i], leads[j], names[i], names[j]):
            union.join(i, j)

    _join_by_name_only(leads, names, keys, union, city_words)

    groups: dict[int, list[Lead]] = defaultdict(list)
    for i, lead in enumerate(leads):
        groups[union.find(i)].append(lead)
    return list(groups.values())


def _join_by_name_only(leads, names, keys, union, city_words) -> None:
    """Instagram и карточки записи часто без адреса. Клеим их по редкому названию,
    но только если подходит ровно одна группа и контакты не противоречат друг другу."""
    groups: dict[int, dict] = {}
    for i, lead in enumerate(leads):
        group = groups.setdefault(union.find(i), {"names": set(), "keys": set(), "located": False})
        if len(names[i]) >= 4:
            group["names"].add(names[i])
        for key in keys[i]:
            if key.startswith("instagram:"):
                short = n.handle_key(key.split(":", 1)[1], city_words)
                if len(short) >= 5:
                    group["names"].add(short)
        group["keys"] |= keys[i]
        group["located"] |= lead.lat is not None or bool(lead.address)

    by_name: dict[str, set[int]] = defaultdict(set)
    for root, group in groups.items():
        for name in group["names"]:
            by_name[name].add(root)

    def kinds(root: int, prefix: str) -> set[str]:
        return {k for k in groups[root]["keys"] if k.startswith(prefix)}

    for roots in by_name.values():
        if len(roots) != 2:
            continue
        a, b = roots
        if union.find(a) != a or union.find(b) != b or (groups[a]["located"] and groups[b]["located"]):
            continue
        # У обеих групп есть данные одного типа, и они разные: это разные заведения.
        if any(kinds(a, p) and kinds(b, p) for p in ("tel:", "instagram:", "facebook:", "site:")):
            continue
        union.join(a, b)


def _unique(values) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))


def merge(group: list[Lead], city_words: frozenset[str] = frozenset()) -> Company:
    group = sorted(group, key=lambda x: (_rank(x), -(x.reviews or 0), x.uid))
    company = Company(uids=[x.uid for x in group])

    def first(attr: str):
        return next((getattr(x, attr) for x in group if getattr(x, attr) not in (None, "")), None)

    company.name = first("name") or ""
    company.address = first("address") or ""
    located = next((x for x in group if x.lat is not None and x.lon is not None), None)
    if located:
        company.lat, company.lon = located.lat, located.lon
    rated = next((x for x in group if x.rating is not None), None)
    if rated:
        company.rating, company.reviews = rated.rating, rated.reviews
    company.followers = max((x.followers for x in group if x.followers is not None), default=None)
    company.maps_url = first("maps_url") or ""
    company.phones = _unique(p for x in group for p in x.phones)
    company.emails = _unique(e for x in group for e in x.emails)
    company.sources = _unique(x.source for x in group if x.source not in ("site", "verify"))
    company.site_known = any(x.site_known for x in group)
    company.notes = _unique(x.note for x in group)

    # Точки сети: разные адреса внутри группы.
    addresses = {n.address_key(x.address) for x in group} - {None}
    company.locations = max(1, len(addresses))

    seen: dict[str, str] = {}
    for link in (clean for x in group for link in x.links if (clean := n.clean_url(link))):
        kind = n.classify_url(link)
        if kind == "site":
            company.website = company.website or link
        elif kind == "instagram":
            handle = n.instagram_handle(link)
            if handle and not company.instagram:
                company.instagram = f"https://www.instagram.com/{handle}/"
        elif kind == "facebook":
            key = n.facebook_key(link)
            if key and not company.facebook:
                company.facebook = n.facebook_url(key)
        elif kind in ("booking", "linkhub", "messenger", "social"):
            key = (n.booking_key(link) if kind == "booking" else "") or link.rstrip("/").lower()
            if key not in seen:
                seen[key] = link
                getattr(company, {"booking": "booking", "linkhub": "linkhubs",
                                  "messenger": "messengers", "social": "socials"}[kind]).append(link)
    if not company.name and company.instagram:
        company.name = "@" + n.instagram_handle(company.instagram)
    return company


def dedupe(leads: list[Lead], city_words: frozenset[str] = frozenset()) -> list[Company]:
    # Записи-дополнения без основной записи (например, после --fresh) не образуют лид.
    known = {x.uid for x in leads}
    leads = [x for x in leads if not x.attach_to or x.attach_to in known]
    return [merge(group, city_words) for group in cluster(leads, city_words)]
