"""Business logic: markets list, the mentions search, history and run comparison."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from . import analysis
from .config import Settings
from .dataforseo import DataForSEOClient, DataForSEOError
from .db import Database, utcnow

log = logging.getLogger(__name__)

EP_LOCATIONS = "ai_optimization/llm_mentions/locations_and_languages"
EP_SEARCH = "ai_optimization/llm_mentions/search_mentions/live"
EP_HISTORICAL = "ai_optimization/llm_mentions/historical/live"

Engine = Literal["google", "chat_gpt"]
ENGINE_NAMES = {"google": "Google AI Overviews", "chat_gpt": "ChatGPT"}
HISTORY_START = (2025, 8)
# Bump to make every install fetch the market list again on its next start (e.g. when DataForSEO adds markets).
MARKETS_VERSION = "2"


# Languages written without spaces between words.
SPACELESS_LANGUAGES = {"ja", "zh", "zh-cn", "zh-tw", "th"}


def match_type(term: str) -> str:
    """word_match needs spaces around the word; Japanese/Chinese/Thai terms have none, so match the characters."""
    return "partial_match" if analysis.is_spaceless(term) else "word_match"


class MentionsRequest(BaseModel):
    query: str = Field(min_length=1, max_length=250)
    query_type: Literal["domain", "brand"] | None = None  # None = detect
    brand_name: str = Field(default="", max_length=250)
    brand_domain: str = Field(default="", max_length=250)
    aliases: list[str] = Field(default_factory=list, max_length=8)
    # Words about what the brand does ("health insurance, hospital cover"). None = use the saved ones.
    category_words: list[str] | None = Field(default=None, max_length=12)
    location_code: int
    language_code: str = "en"
    engines: list[Engine] = Field(default_factory=lambda: ["google", "chat_gpt"], min_length=1)
    prompt_length: Literal["long", "short", "any"] = "long"
    limit: int | None = Field(default=None, ge=1, le=100)  # None = PROMPTS_LIMIT
    refresh: bool = False

    @field_validator("aliases")
    @classmethod
    def _aliases(cls, v: list[str]) -> list[str]:
        return [a.strip()[:250] for a in v if a and a.strip()]

    @field_validator("category_words")
    @classmethod
    def _category(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return list(dict.fromkeys(w.strip()[:60] for w in v if w and w.strip()))

    @field_validator("engines")
    @classmethod
    def _engines(cls, v: list[str]) -> list[str]:
        return sorted(set(v))


class KeywordRequest(MentionsRequest):
    """Keyword visibility: every top prompt containing each keyword, mentioned or not."""
    keywords: list[str] = Field(min_length=1, max_length=5)

    @field_validator("keywords")
    @classmethod
    def _keywords(cls, v: list[str]) -> list[str]:
        out = list(dict.fromkeys(" ".join(k.split())[:80] for k in v if k and k.strip()))
        if not out:
            raise ValueError("Add at least one keyword.")
        return out


class MarketService:
    def __init__(self, settings: Settings, db: Database, client: DataForSEOClient):
        self.s, self.db, self.client = settings, db, client

    async def ensure(self, force: bool = False) -> None:
        stamp = self.db.meta_get("markets_fetched_at")
        fresh = stamp and utcnow() - datetime.fromisoformat(stamp) < timedelta(days=self.s.locations_ttl_days)
        if self.db.meta_get("markets_version") != MARKETS_VERSION:
            force = True  # a list saved by an older version of the app, e.g. when ChatGPT was US only
        if fresh and not force and self.db.markets():
            return
        res = await self.client.call(EP_LOCATIONS, None, method="GET", ttl_days=self.s.locations_ttl_days,
                                     refresh=bool(force))
        rows = []
        for loc in res["result"] or []:
            if not loc or not loc.get("location_code"):
                continue
            for lang in loc.get("available_languages") or [{}]:
                code = lang.get("language_code")
                if not code:
                    continue
                platforms = lang.get("available_platforms") or loc.get("available_platforms") or ["google"]
                if isinstance(platforms, str):
                    platforms = [platforms]
                # The docs say ChatGPT data exists for the United States / English only.
                # Engines come straight from DataForSEO's list (ChatGPT is in 16 markets since Dec 2026).
                platforms = [p for p in ("google", "chat_gpt") if p in platforms]
                rows.append({
                    "location_code": int(loc["location_code"]), "location_name": loc.get("location_name") or "",
                    "country_iso_code": loc.get("country_iso_code"), "language_code": code,
                    "language_name": lang.get("language_name") or code, "platforms": platforms or ["google"],
                    "responses_count": lang.get("responses_count"),
                })
        if rows:
            self.db.replace_markets(rows)
            self.db.meta_set("markets_fetched_at", utcnow().isoformat())
            self.db.meta_set("markets_version", MARKETS_VERSION)

    async def list(self) -> dict:
        await self.ensure()
        markets = self.db.markets()
        default = next((m for m in markets if m["country_iso_code"] == self.s.default_country_iso
                        and m["language_code"] == self.s.default_language_code), None)
        default = default or next((m for m in markets if m["location_code"] == 2840 and m["language_code"] == "en"), None)
        return {"markets": markets, "default": default}


class MentionsService:
    def __init__(self, settings: Settings, db: Database, client: DataForSEOClient, markets: MarketService):
        self.s, self.db, self.client, self.markets = settings, db, client, markets

    # ---- inputs -> target entities ----------------------------------------
    def resolve(self, req: MentionsRequest) -> dict:
        qtype = req.query_type or ("domain" if analysis.looks_like_domain(req.query) else "brand")
        if qtype == "domain":
            domain = analysis.clean_domain(req.query)
            profile = self.db.brand_profile(domain, req.language_code) if domain else None
            brand = req.brand_name.strip() or (profile or {}).get("brand") or analysis.guess_brand(domain)
            aliases = req.aliases or ((profile or {}).get("aliases") or [])
        else:
            brand = req.query.strip()
            domain = analysis.clean_domain(req.brand_domain)
            aliases = req.aliases
            profile = self.db.brand_profile(domain, req.language_code) if domain else None
        category = req.category_words if req.category_words is not None else ((profile or {}).get("category_words") or [])
        if qtype == "domain" and not domain:
            raise DataForSEOError("Enter a domain like example.com.", 400)
        terms = [t for t in dict.fromkeys([brand, *aliases]) if t]
        return {"query_type": qtype, "domain": domain, "brand": brand, "aliases": [a for a in aliases if a != brand],
                "terms": terms, "category_words": category}

    def entities(self, r: dict) -> list[dict]:
        ents: list[dict] = []
        if r["domain"]:
            ents.append({"domain": r["domain"], "include_subdomains": True, "search_scope": ["any"]})
        for t in r["terms"]:
            # Only the prompt, the answer and ChatGPT's brand list. "any" also searches source pages and
            # follow-up queries, which pulls in unrelated prompts for short names (e.g. "ahm").
            ents.append({"keyword": t, "match_type": match_type(t),
                         "search_scope": ["question", "answer", "brand_entities"]})
        return ents[:10]

    async def check_market(self, req: MentionsRequest) -> dict:
        await self.markets.ensure()
        m = self.db.market(req.location_code, req.language_code)
        if not m:
            raise DataForSEOError("That country/language isn't in DataForSEO's LLM Mentions list.", 400)
        missing = [e for e in req.engines if e not in m["platforms"]]
        if missing:
            others = [f"{x['location_name']} ({x['language_name']})" for x in self.db.markets()
                      if all(e in x["platforms"] for e in missing)]
            raise DataForSEOError(
                f"{', '.join(ENGINE_NAMES[e] for e in missing)} data isn't available for {m['location_name']} "
                f"({m['language_name']}). It is available for {len(others)} markets"
                + (f", for example {', '.join(others[:4])}." if others else "."), 400)
        return m

    def limit(self, req: MentionsRequest) -> int:
        return req.limit or self.s.prompts_limit

    def length_mode(self) -> str:
        # Remembered once the API refuses the word-count filter.
        return self.db.meta_get("length_filter_mode") or self.s.length_filter_mode

    def length_filter(self, prompt_length: str, language_code: str = "en") -> list | None:
        """The API's word-count filter. None for Japanese, Chinese or Thai: the pattern counts spaces,
        which those languages don't use, so their prompts are fetched in bulk and measured here instead."""
        if prompt_length == "any" or language_code in SPACELESS_LANGUAGES:
            return None
        pattern = "%" + " %" * (max(2, self.s.long_tail_min_words) - 1)  # 4 words -> "% % % %"
        return ["question", "like" if prompt_length == "long" else "not_like", pattern]

    def tasks(self, req: MentionsRequest, r: dict, mode: str | None = None) -> list[dict]:
        mode = mode or self.length_mode()
        base = {"location_code": req.location_code, "language_code": req.language_code,
                "order_by": ["ai_search_volume,desc"], "limit": self.limit(req)}
        f = self.length_filter(req.prompt_length, req.language_code)
        if f and mode == "api":
            base["filters"] = f
        elif f or self.local_length(req):
            base["limit"] = self.local_limit(req)
        if len(req.engines) == 1:
            base["platform"] = req.engines[0]
        ents = self.entities(r)
        if self.s.mentions_target_mode == "separate" and len(ents) > 1:
            return [{"target": [e], **base} for e in ents]
        return [{"target": ents, **base}]

    def estimate_for(self, n_tasks: int, rows_per_task: int) -> float:
        return round(n_tasks * (self.s.price_per_task + self.s.price_per_row * rows_per_task), 4)

    async def estimate(self, req: MentionsRequest) -> dict:
        r = self.resolve(req)
        tasks = self.tasks(req, r)
        est = sum(self.estimate_for(1, t["limit"]) for t in tasks)
        return {"estimate_usd": round(est, 4), "calls": len(tasks),
                "history_estimate_usd": self.estimate_for(len(req.engines), 16), "resolved": r}

    # ---- the search --------------------------------------------------------
    async def run(self, req: MentionsRequest) -> dict:
        market = await self.check_market(req)
        r = self.resolve(req)
        tasks = self.tasks(req, r)
        self.client.check_budget(sum(self.estimate_for(1, t["limit"]) for t in tasks))
        merged: dict[tuple, dict] = {}
        cost, cached, fetched_at = 0.0, True, None
        queue = list(tasks)
        while queue:
            t = queue.pop(0)
            try:
                res = await self.client.call(EP_SEARCH, t, estimate=self.estimate_for(1, t["limit"]), refresh=req.refresh)
            except DataForSEOError as exc:
                # The word-count filter was refused: fetch more rows and filter here instead, and remember that.
                if "filters" in t and exc.status == 400:
                    log.warning("DataForSEO refused the question length filter (%s); switching to local filtering", exc)
                    self.db.meta_set("length_filter_mode", "local")
                    queue = self.tasks(req, r, mode="local")
                    merged.clear()
                    continue
                raise
            cost += res["cost"]
            cached = cached and res["cached"]
            fetched_at = max(filter(None, [fetched_at, res["fetched_at"]]))
            for block in res["result"] or []:
                for it in (block or {}).get("items") or []:
                    if not it or it.get("platform") not in req.engines:
                        continue
                    key = (it.get("platform"), (it.get("question") or "").strip().lower())
                    if key not in merged:
                        merged[key] = it
        items = [i for i in merged.values() if self.length_ok(i.get("question") or "", req.prompt_length)]
        items = sorted(items, key=lambda i: int(i.get("ai_search_volume") or 0), reverse=True)

        terms = analysis.brand_terms(r["brand"], r["aliases"], r["domain"])
        rx = analysis.brand_regex(terms)
        analysed = [analysis.analyse_item(i, own_domain=r["domain"], rx=rx, ignore=self.s.ignore_domains,
                                          rx_terms=terms) for i in items]
        # Relevance check: keep a prompt only if your brand is in the question or answer, or your site is cited.
        # With category words, a brand mention also needs one of them nearby (in the question or answer).
        crx = analysis.category_regex(r["category_words"])
        relevant = [x for x in analysed if analysis.is_relevant(x, crx)]
        hidden = len(analysed) - len(relevant)
        rows = relevant[: self.limit(req)]
        for n, row in enumerate(rows, 1):
            row["n"] = n
        summary = analysis.summarise(rows, own_domain=r["domain"])
        summary["hidden_unrelated"] = hidden

        if r["domain"] and r["brand"]:
            self.db.save_brand_profile(r["domain"], r["brand"], r["aliases"], r["category_words"], req.language_code)

        params = {**req.model_dump(exclude={"refresh"}), **{k: r[k] for k in ("query_type", "domain", "brand", "aliases", "category_words")},
                  "location_name": market["location_name"], "language_name": market["language_name"]}
        result = {"rows": rows, "summary": summary, "cost": round(cost, 4), "cached": cached, "fetched_at": fetched_at}
        search_id = self.db.save_search({
            "label": r["domain"] if r["query_type"] == "domain" else r["brand"], "domain": r["domain"],
            "brand": r["brand"], "location_code": req.location_code, "location_name": market["location_name"],
            "language_code": req.language_code, "engines": req.engines,
            "total_volume": summary["total_ai_search_volume"], "citation_rate": summary["citation_rate"],
            "prompts": len(rows), "cost": round(cost, 4), "params": params, "result": result,
        })
        return {"id": search_id, "kind": "mentions", "created_at": utcnow().isoformat(), "params": params, **result}

    def local_length(self, req: MentionsRequest) -> bool:
        """Prompt length is measured here, not by the API (Japanese, Chinese, Thai)."""
        return req.prompt_length != "any" and req.language_code in SPACELESS_LANGUAGES

    def local_limit(self, req: MentionsRequest) -> int:
        return min(1000, max(self.s.local_fetch_limit, self.limit(req) * 4))

    def length_ok(self, question: str, prompt_length: str) -> bool:
        """Long-tail = at least LONG_TAIL_MIN_WORDS words, or LONG_TAIL_MIN_CHARS characters in Japanese/Chinese/Thai."""
        if prompt_length == "any":
            return True
        long_ = (analysis.length_units(question) >= self.s.long_tail_min_chars if analysis.is_spaceless(question)
                 else len(question.split()) >= self.s.long_tail_min_words)
        return long_ if prompt_length == "long" else not long_

    # ---- history -----------------------------------------------------------
    async def history(self, req: MentionsRequest) -> dict:
        market = await self.check_market(req)
        r = self.resolve(req)
        ents = self.entities(r)
        est = self.estimate_for(1, 16)
        self.client.check_budget(est * len(req.engines))
        months: dict[str, dict] = {}
        cost, cached, fetched_at = 0.0, True, None
        for engine in req.engines:
            task = {"target": ents, "platform": engine, "location_code": req.location_code,
                    "language_code": req.language_code}
            res = await self.client.call(EP_HISTORICAL, task, estimate=est, refresh=req.refresh)
            cost += res["cost"]
            cached = cached and res["cached"]
            fetched_at = max(filter(None, [fetched_at, res["fetched_at"]]))
            for block in res["result"] or []:
                for it in (block or {}).get("items") or []:
                    y, m = it.get("year"), it.get("month")
                    if not y or not m or (y, m) < HISTORY_START:
                        continue
                    metrics = it.get("metrics") or it
                    if isinstance(metrics, list):
                        metrics = metrics[0] if metrics else {}
                    key = f"{y:04d}-{m:02d}"
                    months.setdefault(key, {"month": key, "engines": {}})["engines"][engine] = {
                        "mentions": int(metrics.get("mentions") or 0),
                        "ai_search_volume": int(metrics.get("ai_search_volume") or 0),
                    }
        return {"months": [months[k] for k in sorted(months)], "engines": req.engines,
                "location_name": market["location_name"], "cost": round(cost, 4), "cached": cached,
                "fetched_at": fetched_at}

    # ---- keyword visibility --------------------------------------------------
    def keyword_tasks(self, req: KeywordRequest, r: dict, mode: str | None = None) -> list[dict]:
        """One call per keyword. The keyword is matched in the question only, so the answers can name anyone."""
        mode = mode or self.length_mode()
        out = []
        for kw in req.keywords:
            t = {"target": [{"keyword": kw, "match_type": match_type(kw), "search_scope": ["question"]}],
                 "location_code": req.location_code, "language_code": req.language_code,
                 "order_by": ["ai_search_volume,desc"], "limit": self.limit(req)}
            f = self.length_filter(req.prompt_length, req.language_code)
            if f and mode == "api":
                t["filters"] = f
            elif f or self.local_length(req):
                t["limit"] = self.local_limit(req)
            if len(req.engines) == 1:
                t["platform"] = req.engines[0]
            if self.s.dataforseo_mock:  # lets the sample data put your brand in some answers
                t["mock_brand"], t["mock_domain"] = r["brand"], r["domain"]
            out.append(t)
        return out

    async def keyword_estimate(self, req: KeywordRequest) -> dict:
        r = self.resolve(req)
        tasks = self.keyword_tasks(req, r)
        return {"estimate_usd": round(sum(self.estimate_for(1, t["limit"]) for t in tasks), 4), "calls": len(tasks),
                "history_estimate_usd": 0, "resolved": r}

    async def keyword_run(self, req: KeywordRequest) -> dict:
        market = await self.check_market(req)
        r = self.resolve(req)
        tasks = self.keyword_tasks(req, r)
        self.client.check_budget(sum(self.estimate_for(1, t["limit"]) for t in tasks))
        terms = analysis.brand_terms(r["brand"], r["aliases"], r["domain"])
        rx = analysis.brand_regex(terms)
        cost, cached, fetched_at = 0.0, True, None
        parts = []
        i = 0
        while i < len(tasks):
            t, kw = tasks[i], req.keywords[i]
            try:
                res = await self.client.call(EP_SEARCH, t, estimate=self.estimate_for(1, t["limit"]), refresh=req.refresh)
            except DataForSEOError as exc:
                if "filters" in t and exc.status == 400:
                    log.warning("DataForSEO refused the question length filter (%s); switching to local filtering", exc)
                    self.db.meta_set("length_filter_mode", "local")
                    tasks = self.keyword_tasks(req, r, mode="local")
                    continue
                raise
            cost += res["cost"]
            cached = cached and res["cached"]
            fetched_at = max(filter(None, [fetched_at, res["fetched_at"]]))
            merged: dict[tuple, dict] = {}
            for block in res["result"] or []:
                for it in (block or {}).get("items") or []:
                    if not it or it.get("platform") not in req.engines:
                        continue
                    if not self.length_ok(it.get("question") or "", req.prompt_length):
                        continue
                    merged.setdefault((it.get("platform"), (it.get("question") or "").strip().lower()), it)
            items = sorted(merged.values(), key=lambda x: int(x.get("ai_search_volume") or 0), reverse=True)
            rows = [analysis.analyse_item(x, own_domain=r["domain"], rx=rx, ignore=self.s.ignore_domains, rx_terms=terms)
                    for x in items][: self.limit(req)]
            for n, row in enumerate(rows, 1):
                row["n"] = n
            parts.append({"keyword": kw, "rows": rows, "summary": analysis.keyword_summary(rows, brand=r["brand"])})
            i += 1
        overall = analysis.keyword_overall(parts)

        if r["domain"] and r["brand"]:
            self.db.save_brand_profile(r["domain"], r["brand"], r["aliases"], r["category_words"], req.language_code)
        params = {**req.model_dump(exclude={"refresh"}), **{k: r[k] for k in ("query_type", "domain", "brand", "aliases", "category_words")},
                  "location_name": market["location_name"], "language_name": market["language_name"]}
        result = {"keywords": parts, "summary": overall, "cost": round(cost, 4), "cached": cached, "fetched_at": fetched_at}
        search_id = self.db.save_search({
            "kind": "keyword", "label": r["domain"] if r["query_type"] == "domain" else r["brand"], "domain": r["domain"],
            "brand": r["brand"], "location_code": req.location_code, "location_name": market["location_name"],
            "language_code": req.language_code, "engines": req.engines,
            "total_volume": overall["total_ai_search_volume"], "citation_rate": overall["cited_rate"],
            "visibility": overall["visibility"], "prompts": overall["total"], "cost": round(cost, 4),
            "params": params, "result": result,
        })
        return {"id": search_id, "kind": "keyword", "created_at": utcnow().isoformat(), "params": params, **result}

    def compare_keyword(self, a: dict, b: dict) -> dict:
        """a = newer, b = older. Per keyword: visibility change, new and dropped prompts, prompts where you appeared or dropped out."""
        def key(row):
            return (row["platform"], row["question"].strip().lower())

        old = {p["keyword"].lower(): p for p in b["result"]["keywords"]}
        out = []
        for p in a["result"]["keywords"]:
            q = old.get(p["keyword"].lower())
            if not q:
                out.append({"keyword": p["keyword"], "in_older": False})
                continue
            ra, rb = {key(x): x for x in p["rows"]}, {key(x): x for x in q["rows"]}
            va, vb = p["summary"]["visibility"], q["summary"]["visibility"]
            out.append({
                "keyword": p["keyword"], "in_older": True,
                "visibility_delta": None if va is None or vb is None else round(va - vb, 1),
                "cited_delta": None if p["summary"]["cited_rate"] is None or q["summary"]["cited_rate"] is None
                else round(p["summary"]["cited_rate"] - q["summary"]["cited_rate"], 1),
                "new_prompts": [ra[k]["question"] for k in ra.keys() - rb.keys()],
                "dropped_prompts": [rb[k]["question"] for k in rb.keys() - ra.keys()],
                "now_named": [ra[k]["question"] for k in ra.keys() & rb.keys()
                              if ra[k]["you"] in ("linked", "named") and rb[k]["you"] not in ("linked", "named")],
                "no_longer_named": [ra[k]["question"] for k in ra.keys() & rb.keys()
                                    if rb[k]["you"] in ("linked", "named") and ra[k]["you"] not in ("linked", "named")],
            })
        sa, sb = a["result"]["summary"], b["result"]["summary"]
        delta = {k: (None if sa.get(k) is None or sb.get(k) is None else round(sa[k] - sb[k], 1))
                 for k in ("visibility", "cited_rate", "gaps", "total_ai_search_volume")}
        return {"kind": "keyword", "newer": {"id": a["id"], "created_at": a["created_at"]},
                "older": {"id": b["id"], "created_at": b["created_at"]}, "keywords": out, "kpi_delta": delta}

    # ---- compare two saved runs ---------------------------------------------
    def compare(self, a_id: int, b_id: int) -> dict:
        a, b = self.db.get_search(a_id), self.db.get_search(b_id)
        if not a or not b:
            raise DataForSEOError("Saved search not found.", 404)
        # a = newer, b = older
        if a["created_at"] < b["created_at"]:
            a, b = b, a
        if a["kind"] != b["kind"]:
            raise DataForSEOError("Those two checks are different kinds, so they can't be compared.", 400)
        if a["kind"] == "keyword":
            return self.compare_keyword(a, b)

        def key(row):
            return (row["platform"], row["question"].strip().lower())

        ra = {key(x): x for x in a["result"]["rows"]}
        rb = {key(x): x for x in b["result"]["rows"]}
        sa, sb = a["result"]["summary"], b["result"]["summary"]

        def delta(k):
            va, vb = sa.get(k), sb.get(k)
            return None if va is None or vb is None else round(va - vb, 1)

        changed = []
        for k in ra.keys() & rb.keys():
            if ra[k]["link_status"] != rb[k]["link_status"]:
                changed.append({"question": ra[k]["question"], "platform": ra[k]["platform"],
                                "from": rb[k]["link_status"], "to": ra[k]["link_status"]})
        return {
            "kind": "mentions",
            "newer": {"id": a["id"], "created_at": a["created_at"]},
            "older": {"id": b["id"], "created_at": b["created_at"]},
            "new_prompts": [ra[k] for k in ra.keys() - rb.keys()],
            "dropped_prompts": [rb[k] for k in rb.keys() - ra.keys()],
            "link_changes": changed,
            "kpi_delta": {k: delta(k) for k in ("total_ai_search_volume", "citation_rate", "linked", "unlinked",
                                                 "branded", "discovery")},
        }
