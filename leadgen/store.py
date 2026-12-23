"""Сохранение прогресса в SQLite.

Каждая порция данных пишется сразу: после сбоя повторный запуск продолжает
с места остановки и не тратит платные запросы второй раз.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from .models import Audit, Lead

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (job TEXT, uid TEXT, data TEXT, PRIMARY KEY (job, uid));
CREATE TABLE IF NOT EXISTS tasks (job TEXT, task TEXT, result INTEGER, PRIMARY KEY (job, task));
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, data TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS audits (url TEXT PRIMARY KEY, data TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS usage (provider TEXT, month TEXT, used INTEGER, PRIMARY KEY (provider, month));
"""


class BudgetExceeded(Exception):
    pass


class Store:
    def __init__(self, path: str, limits: dict[str, int] | None = None):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)
        self.limits = limits or {}

    # --- лиды и задачи ---
    def save_leads(self, job: str, leads: list[Lead], task: str | None = None, result: int = 0) -> None:
        """Лиды и отметка о выполненной задаче пишутся одной транзакцией."""
        with self.db:
            self.db.executemany(
                "INSERT OR REPLACE INTO leads VALUES (?,?,?)",
                [(job, x.uid, json.dumps(x.to_dict(), ensure_ascii=False)) for x in leads],
            )
            if task is not None:
                self.db.execute("INSERT OR REPLACE INTO tasks VALUES (?,?,?)", (job, task, result))

    def leads(self, job: str) -> list[Lead]:
        rows = self.db.execute("SELECT data FROM leads WHERE job=? ORDER BY uid", (job,))
        return [Lead(**json.loads(row[0])) for row in rows]

    def task_result(self, job: str, task: str) -> int | None:
        row = self.db.execute("SELECT result FROM tasks WHERE job=? AND task=?", (job, task)).fetchone()
        return row[0] if row else None

    def reset(self, job: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM leads WHERE job=?", (job,))
            self.db.execute("DELETE FROM tasks WHERE job=?", (job,))

    # --- кэш ответов ---
    def cache_get(self, key: str, max_age_days: float = 30):
        row = self.db.execute("SELECT data, ts FROM cache WHERE key=?", (key,)).fetchone()
        if row and time.time() - row[1] < max_age_days * 86400:
            return json.loads(row[0])
        return None

    def cache_put(self, key: str, data) -> None:
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO cache VALUES (?,?,?)",
                (key, json.dumps(data, ensure_ascii=False), time.time()),
            )

    # --- аудит ---
    def audit_get(self, url: str, ttl_days: float) -> Audit | None:
        row = self.db.execute("SELECT data, ts FROM audits WHERE url=?", (url,)).fetchone()
        if row and time.time() - row[1] < ttl_days * 86400:
            return Audit(**json.loads(row[0]))
        return None

    def audit_put(self, audit: Audit) -> None:
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO audits VALUES (?,?,?)",
                (audit.url, json.dumps(audit.to_dict(), ensure_ascii=False), time.time()),
            )

    # --- расход платных запросов ---
    def used(self, provider: str) -> int:
        row = self.db.execute(
            "SELECT used FROM usage WHERE provider=? AND month=?", (provider, time.strftime("%Y-%m"))
        ).fetchone()
        return row[0] if row else 0

    def spend(self, provider: str, amount: int = 1) -> None:
        """Списывает запросы до их отправки, чтобы не превысить бесплатный лимит."""
        limit = self.limits.get(provider)
        if limit is not None and self.used(provider) + amount > limit:
            raise BudgetExceeded(f"{provider}: достигнут месячный лимит {limit} (monthly_limits в config.yaml)")
        with self.db:
            self.db.execute(
                "INSERT INTO usage VALUES (?,?,?) ON CONFLICT(provider, month) DO UPDATE SET used = used + ?",
                (provider, time.strftime("%Y-%m"), amount, amount),
            )
