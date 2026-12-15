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


# Letters that make up a word in a space-separated language (Latin incl. accents, Greek, Cyrillic,
# Devanagari). Used as the "whole word" edge instead of \w, because Python's \w also matches Japanese and
# Chinese characters, and those languages don't put spaces between words: "Notionの" must still match.
WORD_CHARS = r"0-9A-Za-z_\u00c0-\u024f\u0370-\u03ff\u0400-\u04ff\u0900-\u097f"
_NB = r"(?<![" + WORD_CHARS + r"])"   # not right after a letter
_NA = r"(?![" + WORD_CHARS + r"])"    # not right before a letter
# Scripts written without spaces between words: Thai, Japanese kana, CJK ideographs, half-width kana.
_SPACELESS = re.compile(r"[\u0e00-\u0e7f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9f]")


def is_spaceless(text: str) -> bool:
    """True when the text has Japanese, Chinese or Thai characters (no spaces between words)."""
    return bool(_SPACELESS.search(text or ""))


def length_units(text: str) -> int:
    """Words for space-separated text; characters (spaces ignored) for Japanese, Chinese or Thai."""
    if is_spaceless(text):
        return len(re.sub(r"\s+", "", text or ""))
    return len((text or "").split())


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
    # (?!\.[a-z]{2,}) stops "ahm" matching inside "ahm.com.au"
    return re.compile(_NB + r"(?:" + "|".join(parts) + r")(?:['’]s)?" + _NA + r"(?!\.[a-z]{2,})", re.IGNORECASE)


_MD_LINK = re.compile(r"\[([^\]]*)\]\(\s*<?([^)\s>]+)>?[^)]*\)")
_URL = re.compile(r"(?:https?://|www\.)[^\s)\]>\"']+", re.IGNORECASE)
_BARE_DOMAIN = re.compile(r"(?<![\w@/.-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}(?:/[^\s)\]>\"']*)?",
                          re.IGNORECASE)


def strip_links(text: str, own_domain: str, keep: set[str] = frozenset()) -> tuple[str, bool]:
    """Remove web addresses from answer text so a brand word inside a URL isn't counted as a mention.

    Markdown links keep their visible text. Returns (clean text, whether your own site's address
    appeared in the text). `keep` = brand terms that are themselves domain-like (e.g. "Monday.com").
    """
    own_seen = False

    def host_of(u: str) -> str:
        return clean_domain(u)

    def md(m: re.Match) -> str:
        nonlocal own_seen
        if own_domain and is_own(host_of(m.group(2)), own_domain):
            own_seen = True
        return " " + m.group(1) + " "

    def url(m: re.Match) -> str:
        nonlocal own_seen
        token = m.group(0).rstrip(".,;:!?")
        if token.lower() in keep:
            return m.group(0)
        if own_domain and is_own(host_of(token), own_domain):
            own_seen = True
        return " "

    out = _MD_LINK.sub(md, text or "")
    out = _URL.sub(url, out)
    out = _BARE_DOMAIN.sub(url, out)
    return out, own_seen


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


def analyse_item(item: dict, *, own_domain: str, rx: re.Pattern | None, ignore: set[str],
                 rx_terms: list[str] | None = None) -> dict:
    question = item.get("question") or ""
    answer = item.get("answer") or ""
    entities = [e.get("title") or "" for e in (item.get("brand_entities") or []) if e]

    in_question = bool(rx and rx.search(question))
    keep = {t.lower() for t in (rx_terms or []) if looks_like_domain(t)}
    answer_text, own_in_text = strip_links(answer, own_domain, keep)
    named = bool(rx and (rx.search(answer_text) or any(rx.search(e) for e in entities)))

    links = _source_domains(item)
    own_links = [s for s in links if is_own(s.get("domain") or "", own_domain)]
    # Your web address written out in the answer counts as a link too.
    linked = bool(own_links) or own_in_text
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
        "linked_in_text": own_in_text,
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


def category_regex(words: list[str]) -> re.Pattern | None:
    """Whole-word match for any category word or phrase, plurals included ("insurer" is not "insurance")."""
    parts = []
    for w in words or []:
        bits = [re.escape(b) for b in re.split(r"[\s\-]+", w.strip()) if b]
        if bits:
            parts.append(r"[\s\-]+".join(bits))
    if not parts:
        return None
    return re.compile(_NB + r"(?:" + "|".join(parts) + r")(?:s|es)?" + _NA, re.IGNORECASE)


def is_relevant(row: dict, category: re.Pattern | None = None) -> bool:
    """Your site is cited / written in the answer, or your brand is in the question or answer.

    With category words, a brand mention only counts when one of them is in the question or answer,
    so "AHM" the Ahmedabad cricket ground is not taken for ahm the health insurer. A link to your
    site always counts, since the domain can't be mistaken."""
    if row["link_status"] in (LINKED, LINKED_NOT_NAMED):
        return True
    if not (row["prompt_type"] == "branded" or row["named_in_answer"]):
        return False
    if category is None:
        return True
    return bool(category.search(row.get("question") or "") or category.search(row.get("answer") or ""))


def _name_key(name: str) -> str:
    # Letters and digits in any script, so Japanese or accented names aren't reduced to "".
    return re.sub(r"[\W_]+", "", (name or "").lower())


def competitor_keys(row: dict) -> dict[str, str]:
    """Other brands in one answer, keyed by a simple name key so "Planloop" and "planloop.io" are one brand."""
    keys: dict[str, str] = {}
    for c in row["co_mentioned_brands"]:
        keys.setdefault(_name_key(c), c)
    for d in row["co_cited_domains"]:
        keys.setdefault(_name_key(d.split(".")[0]), guess_brand(d))
    keys.pop("", None)
    return keys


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
        keys = competitor_keys(r)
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


# ---- keyword visibility ------------------------------------------------------
# Every prompt that contains a keyword, whether or not your brand is in the answer.
YOU_LINKED, YOU_NAMED, YOU_LINKED_NOT_NAMED, YOU_MISSING = "linked", "named", "linked_not_named", "missing"
_YOU_KEY = "\x00you"


def you_status(row: dict) -> str:
    s = row["link_status"]
    if s == LINKED:
        return YOU_LINKED
    if s == UNLINKED or (s == UNKNOWN and row["named_in_answer"]):
        return YOU_NAMED
    if s == LINKED_NOT_NAMED:
        return YOU_LINKED_NOT_NAMED
    return YOU_MISSING


def keyword_summary(rows: list[dict], *, brand: str) -> dict:
    """Adds row["you"], row["competitors"], row["gap"] and returns the keyword's numbers.

    Visibility = share of answers that name you. Cited = share that link to your site.
    Gap = you are neither named nor linked, but at least one other brand is.
    Share of voice = share of answers each brand appears in (named, or its site cited).
    """
    n = len(rows)
    sov: Counter = Counter()
    display: dict[str, str] = {}
    for r in rows:
        r["you"] = you_status(r)
        keys = competitor_keys(r)
        r["competitors"] = list(keys.values())
        r["gap"] = r["you"] == YOU_MISSING and bool(keys)
        for k, label in keys.items():
            if k not in display or (display[k].islower() and not label.islower()):
                display[k] = label
            sov[k] += 1
        if r["you"] != YOU_MISSING:
            sov[_YOU_KEY] += 1
    display[_YOU_KEY] = brand
    ranked = sorted(sov.items(), key=lambda kv: (-kv[1], kv[0] != _YOU_KEY))
    rank = next((i + 1 for i, (k, _) in enumerate(ranked) if k == _YOU_KEY), None)
    named = [r for r in rows if r["you"] in (YOU_LINKED, YOU_NAMED)]
    linked = [r for r in rows if r["you"] in (YOU_LINKED, YOU_LINKED_NOT_NAMED)]
    gaps = [r for r in rows if r["gap"]]
    vol = sum(r["ai_search_volume"] for r in rows)
    return {
        "total": n,
        "total_ai_search_volume": vol,
        "named": len(named),
        "linked": len(linked),
        "missing": sum(1 for r in rows if r["you"] == YOU_MISSING),
        "gaps": len(gaps),
        "visibility": round(len(named) / n * 100, 1) if n else None,
        "cited_rate": round(len(linked) / n * 100, 1) if n else None,
        "named_volume": sum(r["ai_search_volume"] for r in named),
        "gap_volume": sum(r["ai_search_volume"] for r in gaps),
        "share_of_voice": [{"name": display[k], "answers": c, "share": round(c / n * 100, 1) if n else 0,
                            "you": k == _YOU_KEY} for k, c in ranked[:10]],
        "your_rank": rank,
        "brands_named": len(ranked),
    }


def keyword_overall(parts: list[dict]) -> dict:
    """Totals across all the keywords of one check. A prompt counted under two keywords counts twice."""
    total = sum(p["summary"]["total"] for p in parts)
    named = sum(p["summary"]["named"] for p in parts)
    linked = sum(p["summary"]["linked"] for p in parts)
    return {
        "keywords": len(parts),
        "total": total,
        "total_ai_search_volume": sum(p["summary"]["total_ai_search_volume"] for p in parts),
        "named": named,
        "linked": linked,
        "gaps": sum(p["summary"]["gaps"] for p in parts),
        "visibility": round(named / total * 100, 1) if total else None,
        "cited_rate": round(linked / total * 100, 1) if total else None,
    }
