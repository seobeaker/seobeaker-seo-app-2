"""The insight rules: Branded vs Discovery, link status, co-mentions and the summary cards.

Pure functions over the parsed search_mentions items, so they are easy to test.
"""
from __future__ import annotations

import re
from collections import Counter

LINKED = "linked"              # your domain is a cited source and your name is in the answer
LINKED_NOT_NAMED = "linked_not_named"
UNLINKED = "unlinked"          # named in the answer, not linked: outreach opportunity
NEITHER = "neither"
UNKNOWN = "unknown"            # no domain given, cannot check links


def clean_domain(value: str) -> str:
    v = (value or "").strip().lower()
    v = re.sub(r"^[a-z]+://", "", v)
    v = v.split("/")[0].split("?")[0].split("#")[0].split(":")[0]
    if v.startswith("www."):
        v = v[4:]
    return v.strip(".")


def guess_brand(domain: str) -> str:
    name = clean_domain(domain).split(".")[0]
    return name[:1].upper() + name[1:] if name else ""


def looks_like_domain(value: str) -> bool:
    v = (value or "").strip()
    return " " not in v and "." in v.strip(".")


def brand_terms(brand: str, aliases: list[str], domain: str = "") -> list[str]:
    terms = [t.strip() for t in [brand, *aliases] if t and t.strip()]
    if domain:
        stem = clean_domain(domain).split(".")[0]
        if len(stem) >= 3:
            terms.append(stem)
    seen, out = set(), []
    for t in sorted(terms, key=len, reverse=True):
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


def brand_regex(terms: list[str]) -> re.Pattern | None:
    if not terms:
        return None
    parts = []
    for t in terms:
        words = [re.escape(w) for w in re.split(r"[\s\-]+", t) if w]
        # "Tally Board" also matches "Tallyboard" and "Tally-Board"
        parts.append(r"[\s\-]?".join(words))
    return re.compile(r"(?<![\w])(?:" + "|".join(parts) + r")(?:['’]s)?(?![\w])", re.IGNORECASE)


def is_own(domain: str, own: str) -> bool:
    d = clean_domain(domain)
    return bool(own) and (d == own or d.endswith("." + own))


def _source_domains(item: dict) -> list[dict]:
    out = []
    for s in (item.get("sources") or []):
        out.append({"kind": "source", **s})
    for s in (item.get("search_results") or []):
        out.append({"kind": "search_result", **s})
    return out


def analyse_item(item: dict, *, own_domain: str, rx: re.Pattern | None, ignore: set[str]) -> dict:
    question = item.get("question") or ""
    answer = item.get("answer") or ""
    entities = [e.get("title") or "" for e in (item.get("brand_entities") or []) if e]

    in_question = bool(rx and rx.search(question))
    named = bool(rx and (rx.search(answer) or any(rx.fullmatch(e.strip()) or rx.search(e) for e in entities)))

    links = _source_domains(item)
    own_links = [s for s in links if is_own(s.get("domain") or "", own_domain)]
    linked = bool(own_links)
    if not own_domain:
        status = UNKNOWN
    elif linked and named:
        status = LINKED
    elif linked:
        status = LINKED_NOT_NAMED
    elif named:
        status = UNLINKED
    else:
        status = NEITHER

    def rank(s: dict):
        return s.get("rank") if s.get("rank") is not None else s.get("position")

    ranks = [rank(s) for s in own_links if s["kind"] == "source" and rank(s) is not None]

    # Co-mentions: ChatGPT gives brand names; Google AI Overviews only gives cited domains.
    co_brands = [e for e in entities if e and not (rx and rx.search(e))]
    co_domains: list[str] = []
    for s in item.get("sources") or []:
        d = clean_domain(s.get("domain") or "")
        if d and not is_own(d, own_domain) and not any(d == i or d.endswith("." + i) for i in ignore) and d not in co_domains:
            co_domains.append(d)

    monthly = sorted(
        [m for m in (item.get("monthly_searches") or []) if m],
        key=lambda m: (m.get("year") or 0, m.get("month") or 0),
    )
    return {
        "platform": item.get("platform"),
        "model_name": item.get("model_name"),
        "question": question,
        "answer": answer,
        "ai_search_volume": int(item.get("ai_search_volume") or 0),
        "monthly_searches": [{"year": m.get("year"), "month": m.get("month"),
                              "search_volume": int(m.get("search_volume") or 0)} for m in monthly],
        "first_seen": item.get("first_response_at"),
        "last_seen": item.get("last_response_at"),
        "prompt_type": "branded" if in_question else "discovery",
        "named_in_answer": named,
        "link_status": status,
        "best_source_rank": min(ranks) if ranks else None,
        "your_urls": list(dict.fromkeys(s.get("url") for s in own_links if s.get("url"))),
        "co_mentioned_brands": list(dict.fromkeys(co_brands)),
        "co_cited_domains": co_domains,
        "sources": [{"rank": rank(s), "domain": clean_domain(s.get("domain") or ""), "url": s.get("url"),
                     "title": s.get("title"), "own": is_own(s.get("domain") or "", own_domain)}
                    for s in (item.get("sources") or [])],
        "search_results": [{"rank": rank(s), "domain": clean_domain(s.get("domain") or ""), "url": s.get("url"),
                            "title": s.get("title"), "own": is_own(s.get("domain") or "", own_domain)}
                           for s in (item.get("search_results") or [])],
        "fan_out_queries": [q if isinstance(q, str) else (q or {}).get("query") or str(q)
                            for q in (item.get("fan_out_queries") or [])],
    }


def _name_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def summarise(rows: list[dict], *, own_domain: str) -> dict:
    n = len(rows)
    vol_by = Counter()
    for r in rows:
        vol_by[r["platform"] or "unknown"] += r["ai_search_volume"]
    linked = sum(1 for r in rows if r["link_status"] in (LINKED, LINKED_NOT_NAMED))
    unlinked = sum(1 for r in rows if r["link_status"] == UNLINKED)
    branded = sum(1 for r in rows if r["prompt_type"] == "branded")

    cited = Counter()
    cited_vol = Counter()
    for r in rows:
        for d in {s["domain"] for s in r["sources"] if s["domain"] and not s["own"]}:
            cited[d] += 1
            cited_vol[d] += r["ai_search_volume"]
    # Brand names (ChatGPT) and cited domains (Google) are merged on a simple name key,
    # so "Planloop" and "planloop.io" count as the same competitor.
    competitors = Counter()
    comp_vol = Counter()
    display: dict[str, str] = {}
    for r in rows:
        keys = {}
        for c in r["co_mentioned_brands"]:
            keys.setdefault(_name_key(c), c)
        for d in r["co_cited_domains"]:
            keys.setdefault(_name_key(d.split(".")[0]), guess_brand(d))
        for k, label in keys.items():
            if not k:
                continue
            if k not in display or (display[k].islower() and not label.islower()):
                display[k] = label
            competitors[k] += 1
            comp_vol[k] += r["ai_search_volume"]

    return {
        "total": n,
        "total_ai_search_volume": sum(vol_by.values()),
        "volume_by_engine": dict(vol_by),
        "linked": linked,
        "unlinked": unlinked,
        "neither": n - linked - unlinked,
        "citation_rate": (round(linked / n * 100, 1) if n and own_domain else None),
        "branded": branded,
        "discovery": n - branded,
        "opportunities": sum(1 for r in rows if r["prompt_type"] == "discovery" and r["link_status"] == UNLINKED),
        "top_cited_domains": [{"domain": d, "answers": c, "ai_search_volume": cited_vol[d]}
                              for d, c in cited.most_common(8)],
        "top_competitors": [{"name": display[k], "answers": c, "ai_search_volume": comp_vol[k]}
                            for k, c in competitors.most_common(8)],
        # Domain is cited a lot but the name never matches: the brand name is probably wrong.
        "brand_name_hint": bool(own_domain and linked >= 2 and not any(r["named_in_answer"] for r in rows)),
    }
