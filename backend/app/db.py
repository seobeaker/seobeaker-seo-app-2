"""SQLite storage: API response cache, spend log, markets, saved searches, brand profiles."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS api_cache (
    key TEXT PRIMARY KEY,
    endpoint TEXT NOT NULL,
    request_json TEXT NOT NULL,
    response_json TEXT NOT NULL,
    cost REAL NOT NULL DEFAULT 0,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS api_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    day TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    cost REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_api_calls_day ON api_calls(day);
CREATE TABLE IF NOT EXISTS markets (
    location_code INTEGER NOT NULL,
    language_code TEXT NOT NULL,
    location_name TEXT NOT NULL,
    language_name TEXT NOT NULL,
    country_iso_code TEXT,
    platforms_json TEXT NOT NULL,
    responses_count INTEGER,
    PRIMARY KEY (location_code, language_code)
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS searches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    label TEXT NOT NULL,
    domain TEXT,
    brand TEXT,
    location_code INTEGER NOT NULL,
    location_name TEXT NOT NULL,
    language_code TEXT NOT NULL,
    engines TEXT NOT NULL,
    total_volume INTEGER NOT NULL DEFAULT 0,
    citation_rate REAL,
    prompts INTEGER NOT NULL DEFAULT 0,
    cost REAL NOT NULL DEFAULT 0,
    params_json TEXT NOT NULL,
    result_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_searches_created ON searches(created_at);
CREATE TABLE IF NOT EXISTS brand_profiles (
    domain TEXT PRIMARY KEY,
    brand TEXT NOT NULL,
    aliases_json TEXT NOT NULL,
    category_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);
"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def cache_key(endpoint: str, body: Any) -> str:
    raw = endpoint + "|" + json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


class Database:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        if path != ":memory:":
            self._conn.execute("PRAGMA journal_mode = WAL")
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)
            cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(brand_profiles)")}
            if "category_json" not in cols:  # databases made before category words existed
                self._conn.execute("ALTER TABLE brand_profiles ADD COLUMN category_json TEXT NOT NULL DEFAULT '[]'")
            cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(markets)")}
            if "responses_count" not in cols:  # how many AI answers DataForSEO holds for the market
                self._conn.execute("ALTER TABLE markets ADD COLUMN responses_count INTEGER")
            cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(searches)")}
            # kind: "mentions" (prompts that mention you) or "keyword" (keyword visibility)
            for col, ddl in (("kind", "TEXT NOT NULL DEFAULT 'mentions'"), ("pinned", "INTEGER NOT NULL DEFAULT 0"),
                             ("visibility", "REAL")):
                if col not in cols:
                    self._conn.execute(f"ALTER TABLE searches ADD COLUMN {col} {ddl}")
            self._conn.commit()

    def _exec(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _all(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    # ---- cache -------------------------------------------------------------
    def cache_get(self, key: str, ttl_days: int) -> dict | None:
        rows = self._all("SELECT response_json, fetched_at FROM api_cache WHERE key = ?", (key,))
        if not rows:
            return None
        fetched_at = datetime.fromisoformat(rows[0]["fetched_at"])
        if utcnow() - fetched_at > timedelta(days=ttl_days):
            return None
        return {"response": json.loads(rows[0]["response_json"]), "fetched_at": rows[0]["fetched_at"]}

    def cache_put(self, key: str, endpoint: str, body: Any, response: dict, cost: float) -> str:
        fetched_at = utcnow().isoformat()
        self._exec(
            "INSERT OR REPLACE INTO api_cache(key, endpoint, request_json, response_json, cost, fetched_at)"
            " VALUES (?,?,?,?,?,?)",
            (key, endpoint, json.dumps(body), json.dumps(response), cost, fetched_at),
        )
        return fetched_at

    # ---- spend -------------------------------------------------------------
    def log_call(self, endpoint: str, cost: float) -> None:
        now = utcnow()
        self._exec(
            "INSERT INTO api_calls(ts, day, endpoint, cost) VALUES (?,?,?,?)",
            (now.isoformat(), now.date().isoformat(), endpoint, cost),
        )

    def spend_today(self) -> float:
        rows = self._all(
            "SELECT COALESCE(SUM(cost), 0) AS s FROM api_calls WHERE day = ?", (utcnow().date().isoformat(),)
        )
        return float(rows[0]["s"])

    def spend_total(self) -> float:
        return float(self._all("SELECT COALESCE(SUM(cost), 0) AS s FROM api_calls")[0]["s"])

    # ---- meta --------------------------------------------------------------
    def meta_get(self, key: str) -> str | None:
        rows = self._all("SELECT value FROM meta WHERE key = ?", (key,))
        return rows[0]["value"] if rows else None

    def meta_set(self, key: str, value: str) -> None:
        self._exec("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, value))

    # ---- markets -----------------------------------------------------------
    def replace_markets(self, rows: list[dict]) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM markets")
            self._conn.executemany(
                "INSERT OR REPLACE INTO markets(location_code, language_code, location_name, language_name,"
                " country_iso_code, platforms_json, responses_count) VALUES (?,?,?,?,?,?,?)",
                [
                    (r["location_code"], r["language_code"], r["location_name"], r["language_name"],
                     r.get("country_iso_code"), json.dumps(r["platforms"]), r.get("responses_count"))
                    for r in rows
                ],
            )
            self._conn.commit()

    @staticmethod
    def _market(r: sqlite3.Row) -> dict:
        return {**{k: r[k] for k in ("location_code", "language_code", "location_name", "language_name",
                                     "country_iso_code", "responses_count")}, "platforms": json.loads(r["platforms_json"])}

    def markets(self) -> list[dict]:
        return [self._market(r) for r in self._all("SELECT * FROM markets ORDER BY location_name, language_name")]

    def market(self, location_code: int, language_code: str) -> dict | None:
        rows = self._all("SELECT * FROM markets WHERE location_code = ? AND language_code = ?",
                         (location_code, language_code))
        return self._market(rows[0]) if rows else None

    # ---- saved searches ----------------------------------------------------
    def save_search(self, row: dict) -> int:
        cur = self._exec(
            "INSERT INTO searches(created_at, label, domain, brand, location_code, location_name, language_code,"
            " engines, total_volume, citation_rate, prompts, cost, params_json, result_json, kind, visibility)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (utcnow().isoformat(), row["label"], row.get("domain"), row.get("brand"), row["location_code"],
             row["location_name"], row["language_code"], ",".join(row["engines"]), row["total_volume"],
             row.get("citation_rate"), row["prompts"], row["cost"], json.dumps(row["params"]),
             json.dumps(row["result"]), row.get("kind", "mentions"), row.get("visibility")),
        )
        return int(cur.lastrowid)

    def list_searches(self, q: str = "", location_code: int | None = None, limit: int = 200,
                      kind: str = "", pinned_only: bool = False) -> list[dict]:
        sql = ("SELECT id, created_at, label, domain, brand, location_code, location_name, language_code, engines,"
               " total_volume, citation_rate, prompts, cost, kind, pinned, visibility, params_json FROM searches WHERE 1=1")
        params: list[Any] = []
        if q:
            sql += " AND (label LIKE ? OR domain LIKE ? OR brand LIKE ? OR params_json LIKE ?)"
            params += [f"%{q}%"] * 4
        if location_code:
            sql += " AND location_code = ?"
            params.append(location_code)
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        if pinned_only:
            sql += " AND pinned = 1"
        sql += " ORDER BY pinned DESC, id DESC LIMIT ?"
        params.append(limit)
        out = []
        for r in self._all(sql, tuple(params)):
            d = dict(r)
            d["engines"] = [e for e in d["engines"].split(",") if e]
            d["pinned"] = bool(d["pinned"])
            p = json.loads(d.pop("params_json") or "{}")
            d["prompt_length"] = p.get("prompt_length", "any")
            d["keywords"] = p.get("keywords") or []
            d["limit"] = p.get("limit")
            out.append(d)
        return out

    def update_search(self, search_id: int, label: str | None = None, pinned: bool | None = None) -> None:
        if label is not None:
            self._exec("UPDATE searches SET label = ? WHERE id = ?", (label, search_id))
        if pinned is not None:
            self._exec("UPDATE searches SET pinned = ? WHERE id = ?", (int(pinned), search_id))

    def get_search(self, search_id: int) -> dict | None:
        rows = self._all("SELECT * FROM searches WHERE id = ?", (search_id,))
        if not rows:
            return None
        r = rows[0]
        return {"id": r["id"], "created_at": r["created_at"], "params": json.loads(r["params_json"]),
                "result": json.loads(r["result_json"]), "kind": r["kind"], "label": r["label"], "pinned": bool(r["pinned"])}

    def delete_search(self, search_id: int) -> None:
        self._exec("DELETE FROM searches WHERE id = ?", (search_id,))

    # ---- brand profiles ----------------------------------------------------
    @staticmethod
    def _category_by_language(raw: str | None) -> dict[str, list[str]]:
        """Category words are kept per language ({"en": [...], "de": [...]}).
        Profiles saved before that hold a plain list, which was English."""
        v = json.loads(raw or "[]")
        if isinstance(v, list):
            return {"en": v} if v else {}
        return {k: list(w) for k, w in (v or {}).items()}

    def brand_profile(self, domain: str, language_code: str = "en") -> dict | None:
        rows = self._all("SELECT * FROM brand_profiles WHERE domain = ?", (domain,))
        if not rows:
            return None
        return {"domain": rows[0]["domain"], "brand": rows[0]["brand"], "aliases": json.loads(rows[0]["aliases_json"]),
                "category_words": self._category_by_language(rows[0]["category_json"]).get(language_code, [])}

    def save_brand_profile(self, domain: str, brand: str, aliases: list[str], category_words: list[str] | None = None,
                           language_code: str = "en") -> None:
        """Saves the brand and aliases, and the category words for this language only (other languages are kept)."""
        rows = self._all("SELECT category_json FROM brand_profiles WHERE domain = ?", (domain,))
        by_lang = self._category_by_language(rows[0]["category_json"]) if rows else {}
        if category_words:
            by_lang[language_code] = category_words
        else:
            by_lang.pop(language_code, None)
        self._exec(
            "INSERT OR REPLACE INTO brand_profiles(domain, brand, aliases_json, category_json, updated_at) VALUES (?,?,?,?,?)",
            (domain, brand, json.dumps(aliases), json.dumps(by_lang), utcnow().isoformat()),
        )
