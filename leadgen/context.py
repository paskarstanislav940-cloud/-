"""Общий контекст запуска: настройки, база, HTTP, география, фильтр ниши."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .config import Settings
from .http import HttpClient
from .normalize import fold
from .store import Store


@dataclass
class Geo:
    bbox: list[float] = field(default_factory=list)  # юг, запад, север, восток
    osm_area: int | None = None
    names: dict[str, str] = field(default_factory=dict)  # язык -> название города


@dataclass
class Context:
    settings: Settings
    store: Store
    http: HttpClient
    geo: Geo = field(default_factory=Geo)

    def __post_init__(self):
        self._niche = re.compile(self.settings.niche_regex, re.I)
        self._exclude = re.compile(self.settings.exclude_regex, re.I)

    def city(self, lang: str) -> str:
        return self.geo.names.get(lang) or self.settings.city

    @property
    def city_names(self) -> list[str]:
        return list(dict.fromkeys([self.settings.city, *self.geo.names.values()]))

    @property
    def city_words(self) -> frozenset[str]:
        return frozenset(w for name in self.city_names for w in re.findall(r"[a-z0-9]+", fold(name)))

    def mentions_city(self, text: str) -> bool:
        """Учитывает падежи, но не прилагательные: «Киевская улица» есть во многих городах."""
        folded = fold(text)
        for name in self.city_names:
            stem = fold(name)
            if len(stem) > 5:
                stem = stem[:-1]
            if stem and re.search(rf"(?<![a-z]){re.escape(stem)}(?!sk)", folded):
                return True
        return False

    def is_niche(self, text: str) -> bool:
        return bool(self._niche.search(text or "")) and not self._exclude.search(text or "")

    def is_excluded(self, text: str) -> bool:
        return bool(self._exclude.search(text or ""))

    def queries(self) -> list[tuple[str, str]]:
        """Пары (язык, «барбершоп Город») без повторов."""
        seen, result = set(), []
        for lang in self.settings.langs:
            for query in self.settings.queries[lang]:
                text = f"{query} {self.city(lang)}"
                if text.lower() not in seen:
                    seen.add(text.lower())
                    result.append((lang, text))
        return result
