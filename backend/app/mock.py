"""Offline mock of the DataForSEO LLM Mentions endpoints this app uses.

Enabled with DATAFORSEO_MOCK=true. Responses use the real envelope
(tasks[].result[].items[]) and the item fields from the docs, filled with sample
answers about a fictional brand. Whatever domain/brand you search for is swapped
into the sample, so every insight (Branded/Discovery, Linked/Unlinked,
co-mentions) can be tried without credentials or cost.
"""
from __future__ import annotations

import hashlib
import math
import re
from datetime import date, timedelta

MARKETS = [
    # (location_code, location_name, iso, [(language_name, language_code, platforms, responses_count)])
    # ChatGPT pairs match DataForSEO's December 2026 list (16 location/language pairs).
    (2036, "Australia", "AU", [("English", "en", ["google", "chat_gpt"], 18518399)]),
    (2124, "Canada", "CA", [("English", "en", ["google", "chat_gpt"], 9120334), ("French", "fr", ["google", "chat_gpt"], 2210551)]),
    (2250, "France", "FR", [("French", "fr", ["google", "chat_gpt"], 12004118)]),
    (2276, "Germany", "DE", [("German", "de", ["google", "chat_gpt"], 14650272)]),
    (2356, "India", "IN", [("English", "en", ["google", "chat_gpt"], 16330790), ("Hindi", "hi", ["google", "chat_gpt"], 1408113)]),
    (2380, "Italy", "IT", [("Italian", "it", ["google", "chat_gpt"], 7702840)]),
    (2392, "Japan", "JP", [("Japanese", "ja", ["google", "chat_gpt"], 8150926)]),
    (2528, "Netherlands", "NL", [("Dutch", "nl", ["google", "chat_gpt"], 4380207)]),
    (2554, "New Zealand", "NZ", [("English", "en", ["google"], 2104566)]),
    (2372, "Ireland", "IE", [("English", "en", ["google"], 1630420)]),
    (2076, "Brazil", "BR", [("Portuguese", "pt", ["google"], 7310255)]),
    (2484, "Mexico", "MX", [("Spanish", "es", ["google"], 5120874)]),
    (2710, "South Africa", "ZA", [("English", "en", ["google"], 1290033)]),
    (2616, "Poland", "PL", [("Polish", "pl", ["google", "chat_gpt"], 3990012)]),
    (2702, "Singapore", "SG", [("English", "en", ["google"], 3011987)]),
    (2724, "Spain", "ES", [("Spanish", "es", ["google", "chat_gpt"], 9861403)]),
    (2752, "Sweden", "SE", [("Swedish", "sv", ["google", "chat_gpt"], 2650731)]),
    (2826, "United Kingdom", "GB", [("English", "en", ["google", "chat_gpt"], 21447018)]),
    (2840, "United States", "US", [("English", "en", ["google", "chat_gpt"], 98120554),
                                   ("Spanish", "es", ["google", "chat_gpt"], 6012388)]),
]
CHATGPT = {(code, lc) for code, _, _, langs in MARKETS for _, lc, plats, _ in langs if "chat_gpt" in plats}


def _has_chatgpt(task: dict) -> bool:
    return (task.get("location_code", 2840), task.get("language_code", "en")) in CHATGPT


SAMPLE_BRAND = "Tallyboard"
SAMPLE_DOMAIN = "tallyboard.com"

# (platform, question, answer, sources[(domain, url)], brand_entities, volume, trend, last_seen)
SAMPLES = [
    ("google", "best project management software for small teams",
     "Popular choices for small teams include **Tallyboard**, Planloop and Taskwise. Tallyboard is praised for its simple boards and free tier, while Planloop suits teams that need Gantt charts.",
     [("g2.com", "https://www.g2.com/categories/project-management"), ("tallyboard.com", "https://tallyboard.com/small-teams"),
      ("planloop.io", "https://planloop.io/"), ("techradar.com", "https://www.techradar.com/best/project-management-software"),
      ("reddit.com", "https://www.reddit.com/r/projectmanagement/")], None, 14800, 1.2, "2026-11-27"),
    ("chat_gpt", "what is the best free kanban app",
     "Good free kanban apps:\n- **Tallyboard**: unlimited boards on the free plan\n- Taskwise: strong mobile app\n- Kanbanly: open source option",
     [("capterra.com", "https://www.capterra.com/kanban-software/"), ("reddit.com", "https://www.reddit.com/r/productivity/"),
      ("kanbanly.org", "https://kanbanly.org")], ["Tallyboard", "Taskwise", "Kanbanly"], 9900, 1.0, "2026-11-25"),
    ("google", "is tallyboard worth it",
     "**Tallyboard** is generally considered worth it for teams under 50 people. Reviewers like the price, but some say reporting is basic compared with Planloop.",
     [("g2.com", "https://www.g2.com/products/tallyboard/reviews"), ("tallyboard.com", "https://tallyboard.com/pricing"),
      ("capterra.com", "https://www.capterra.com/p/tallyboard")], None, 6600, 1.4, "2026-11-28"),
    ("chat_gpt", "planloop vs tallyboard which is better",
     "**Planloop** is better for complex projects with dependencies. **Tallyboard** is easier to learn and cheaper per seat.",
     [("tallyboard.com", "https://tallyboard.com/compare/planloop"), ("planloop.io", "https://planloop.io/compare"),
      ("g2.com", "https://www.g2.com/compare/planloop-vs-tallyboard")], ["Planloop", "Tallyboard"], 5400, 1.1, "2026-11-22"),
    ("google", "project management tools for marketing agencies",
     "Agencies often use Planloop, Workfront Lite or **Tallyboard** to manage client work. Taskwise adds time tracking.",
     [("forbes.com", "https://www.forbes.com/advisor/business/software/best-project-management-software/"),
      ("planloop.io", "https://planloop.io/agencies"), ("reddit.com", "https://www.reddit.com/r/marketing/"),
      ("zapier.com", "https://zapier.com/blog/best-project-management-software/")], None, 4400, 0.9, "2026-11-26"),
    ("chat_gpt", "simple alternative to complicated project management tools",
     "If you want something simple, try **Tallyboard** or Kanbanly. Both focus on boards and lists without heavy setup.",
     [("tallyboard.com", "https://tallyboard.com/"), ("zapier.com", "https://zapier.com/blog/simple-project-management/"),
      ("reddit.com", "https://www.reddit.com/r/smallbusiness/")], ["Tallyboard", "Kanbanly"], 3600, 1.3, "2026-11-24"),
    ("google", "tallyboard pricing",
     "**Tallyboard** has a free plan, a Team plan at $8 per user per month and a Business plan at $15.",
     [("tallyboard.com", "https://tallyboard.com/pricing"), ("capterra.com", "https://www.capterra.com/p/tallyboard/pricing")],
     None, 2900, 1.0, "2026-11-29"),
    ("chat_gpt", "best tools to track team tasks remotely",
     "For remote teams, Taskwise, Planloop and **Tallyboard** are common picks. Pair them with a chat tool for daily updates.",
     [("techradar.com", "https://www.techradar.com/best/remote-work-tools"),
      ("pcmag.com", "https://www.pcmag.com/picks/the-best-project-management-software"), ("taskwise.app", "https://taskwise.app")],
     ["Taskwise", "Planloop", "Tallyboard"], 2400, 0.8, "2026-11-20"),
    ("google", "kanban board for software developers",
     "Developers often prefer Kanbanly or Planloop for their Git integrations. A few teams use other board tools with a GitHub add-on.",
     [("kanbanly.org", "https://kanbanly.org/dev"), ("planloop.io", "https://planloop.io/dev"),
      ("medium.com", "https://medium.com/@dev/kanban-tools"), ("tallyboard.com", "https://tallyboard.com/integrations/github")],
     None, 2100, 1.1, "2026-11-21"),
    ("chat_gpt", "how do I set up a content calendar for a small team",
     "Start with a shared board with columns for Ideas, Drafting, Review and Published. Tools like **Tallyboard** or Taskwise have content calendar templates.",
     [("hubspot.com", "https://blog.hubspot.com/marketing/content-calendar"), ("reddit.com", "https://www.reddit.com/r/content_marketing/")],
     ["Tallyboard", "Taskwise"], 1900, 1.2, "2026-11-18"),
    ("google", "tallyboard review",
     "Users rate **Tallyboard** 4.5 out of 5 for ease of use. The most common complaint is limited reporting.",
     [("g2.com", "https://www.g2.com/products/tallyboard/reviews"), ("capterra.com", "https://www.capterra.com/p/tallyboard/reviews"),
      ("trustpilot.com", "https://www.trustpilot.com/review/tallyboard.com")], None, 1600, 1.0, "2026-11-27"),
    ("chat_gpt", "cheapest project management software for startups",
     "Budget options include Kanbanly (free, open source), **Tallyboard** (free tier, $8 Team) and Taskwise ($6).",
     [("capterra.com", "https://www.capterra.com/resources/cheap-project-management/"), ("tallyboard.com", "https://tallyboard.com/pricing"),
      ("taskwise.app", "https://taskwise.app/pricing")], ["Kanbanly", "Tallyboard", "Taskwise"], 1300, 0.9, "2026-11-23"),
    ("google", "tools to manage client projects freelancers",
     "Freelancers often use Taskwise for time tracking and Tallyboard for client boards.",
     [("forbes.com", "https://www.forbes.com/advisor/business/freelance-tools/"), ("reddit.com", "https://www.reddit.com/r/freelance/"),
      ("taskwise.app", "https://taskwise.app/freelancers")], None, 1000, 1.1, "2026-11-19"),
    ("chat_gpt", "tallyboard integrations",
     "**Tallyboard** integrates with Slack, Google Drive, GitHub and Zapier.",
     [("tallyboard.com", "https://tallyboard.com/integrations"), ("zapier.com", "https://zapier.com/apps/tallyboard/integrations")],
     ["Tallyboard", "Slack", "Zapier"], 720, 1.0, "2026-11-17"),
    ("google", "how to run a sprint planning meeting",
     "Review the backlog, agree a sprint goal, then size and assign tasks. Many teams track this in a board tool.",
     [("atlassian.com", "https://www.atlassian.com/agile/scrum/sprint-planning"), ("tallyboard.com", "https://tallyboard.com/blog/sprint-planning"),
      ("wikipedia.org", "https://en.wikipedia.org/wiki/Sprint_(software_development)")], None, 590, 1.0, "2026-11-16"),
    ("google", "best kanban tools australia",
     "Australian teams often pick **Tallyboard**, Taskwise or Planloop. Prices are usually listed in USD.",
     [("finder.com.au", "https://www.finder.com.au/project-management-software"), ("tallyboard.com", "https://tallyboard.com/au"),
      ("reddit.com", "https://www.reddit.com/r/australia/")], None, 880, 1.2, "2026-11-26"),
    ("google", "tallyboard login",
     "Sign in to **Tallyboard** at tallyboard.com/login with your email or Google account.",
     [("tallyboard.com", "https://tallyboard.com/login")], None, 3300, 1.0, "2026-11-28"),
    ("google", "kanban app",
     "Popular kanban apps include Trello-style boards such as Kanbanly, Planloop and Tallyboard.",
     [("kanbanly.org", "https://kanbanly.org"), ("g2.com", "https://www.g2.com/categories/kanban")], None, 8100, 1.1, "2026-11-27"),
    ("chat_gpt", "best kanban tool",
     "For most teams, **Tallyboard** or Kanbanly. Planloop if you need Gantt charts.",
     [("zapier.com", "https://zapier.com/blog/best-kanban-apps/")], ["Tallyboard", "Kanbanly", "Planloop"], 4800, 1.0, "2026-11-26"),
    ("chat_gpt", "what is the easiest project tool for non technical clients",
     "Clients who aren't technical usually find **Tallyboard** and Kanbanly easiest, because they only need a link to view a board.",
     [("techradar.com", "https://www.techradar.com/best/client-portals"), ("kanbanly.org", "https://kanbanly.org/share")],
     ["Tallyboard", "Kanbanly"], 760, 1.2, "2026-11-25"),
    ("google", "how much does tallyboard cost per user",
     "**Tallyboard** costs $8 per user per month on the Team plan, billed yearly.",
     [("tallyboard.com", "https://tallyboard.com/pricing"), ("g2.com", "https://www.g2.com/products/tallyboard/pricing")],
     None, 690, 1.0, "2026-11-24"),
    # Unrelated prompt (brand only on a source page): the app must hide it.
    ("google", "pak vs south africa cricket score today",
     "South Africa lead the series 1-0. Live scores are on the official sites.",
     [("espncricinfo.com", "https://www.espncricinfo.com/live"), ("sofascore.com", "https://www.sofascore.com/cricket")],
     None, 260, 1.0, "2026-11-08"),
    ("chat_gpt", "tallyboard vs taskwise for agencies",
     "Taskwise has built-in time tracking. **Tallyboard** has better client sharing and is easier for non-technical clients.",
     [("g2.com", "https://www.g2.com/compare/tallyboard-vs-taskwise"), ("taskwise.app", "https://taskwise.app/vs/tallyboard")],
     ["Taskwise", "Tallyboard"], 650, 1.1, "2026-11-15"),
]


def _h(s: str) -> int:
    return int(hashlib.md5(s.encode()).hexdigest(), 16)


def _months(base: int, trend: float, seed: str) -> list[dict]:
    today = date(2026, 11, 1)
    out = []
    for i in range(12):
        m = today.month - (11 - i)
        y = today.year + (m - 1) // 12
        m = (m - 1) % 12 + 1
        wiggle = 1 + 0.12 * math.sin(i * 1.3 + _h(seed) % 7)
        out.append({"year": y, "month": m, "search_volume": round(base * (0.75 + trend * i / 11 * 0.4) * wiggle)})
    return list(reversed(out))  # DataForSEO lists newest first


def _swap(text: str, brand: str, domain: str) -> str:
    text = text.replace(SAMPLE_DOMAIN, domain)
    return re.sub(SAMPLE_BRAND, brand, text, flags=re.IGNORECASE) if brand else text


def _target_names(task: dict) -> tuple[str, str]:
    domain, brand = "", ""
    for t in task.get("target") or []:
        if t.get("domain") and not domain:
            domain = t["domain"]
        if t.get("keyword") and not brand:
            brand = t["keyword"]
    if not brand and domain:
        brand = domain.split(".")[0].capitalize()
    if not domain and brand:
        domain = re.sub(r"[^a-z0-9]", "", brand.lower()) + ".com"
    return domain or SAMPLE_DOMAIN, brand or SAMPLE_BRAND


def _envelope(path: str, task: dict | None, result: list, rows: int) -> dict:
    cost = round(0.1 + 0.001 * rows, 4)
    return {
        "version": "0.1.mock", "status_code": 20000, "status_message": "Ok.", "time": "0.1 sec.", "cost": cost,
        "tasks_count": 1, "tasks_error": 0,
        "tasks": [{"id": "mock-" + str(_h(path + str(task)) % 10**8), "status_code": 20000, "status_message": "Ok.",
                   "time": "0.1 sec.", "cost": cost, "result_count": len(result), "path": path.split("/"),
                   "data": task or {}, "result": result}],
    }


def _locations() -> dict:
    items = []
    for code, name, iso, langs in MARKETS:
        items.append({
            "location_code": code, "location_name": name, "country_iso_code": iso, "location_type": "Country",
            "available_languages": [
                {"language_name": ln, "language_code": lc, "available_platforms": plats, "responses_count": n}
                for ln, lc, plats, n in langs
            ],
        })
    env = _envelope("ai_optimization/llm_mentions/locations_and_languages", None, items, 0)
    env["cost"] = env["tasks"][0]["cost"] = 0
    return env


def _like(value: str, pattern: str) -> bool:
    rx = "^" + ".*".join(re.escape(p) for p in pattern.split("%")) + "$"
    return re.match(rx, value, re.IGNORECASE | re.DOTALL) is not None


def _passes(row: dict, f) -> bool:
    if not f:
        return True
    if isinstance(f[0], list):  # [cond, "and"/"or", cond, ...]
        ok = _passes(row, f[0])
        for i in range(1, len(f) - 1, 2):
            ok = (ok and _passes(row, f[i + 1])) if f[i] == "and" else (ok or _passes(row, f[i + 1]))
        return ok
    field, op, val = f
    v = str(row.get(field) or "")
    if op == "like":
        return _like(v, val)
    if op == "not_like":
        return not _like(v, val)
    return True


# Keyword visibility samples: "{k}" = the keyword. who = which brands the answer names
# ("B" = your brand). linked = your site is a cited source.
KW_TEMPLATES = [
    ("what is the best {k} for small businesses", "BPT", True, 1.0),
    ("is {k} worth paying for in 2026", "PT", False, 0.8),
    ("cheapest {k} with a free plan", "BKT", False, 0.7),
    ("how do i choose the right {k} for my team", "PW", False, 0.6),
    ("{k} that works well for remote teams", "TBP", True, 0.5),
    ("best {k} for beginners with no experience", "KP", False, 0.45),
    ("which {k} has the best customer support", "PWT", False, 0.4),
    ("simple {k} alternatives to the big brands", "BK", False, 0.35),
    ("how much does {k} usually cost per month", "", True, 0.3),
    ("{k} with the best mobile app reviews", "TK", False, 0.25),
    ("what features should good {k} have", "PB", False, 0.2),
    ("top rated {k} for agencies and freelancers", "WTP", False, 0.15),
]
KW_BRANDS = {"P": ("Planloop", "planloop.io"), "T": ("Taskwise", "taskwise.app"), "K": ("Kanbanly", "kanbanly.org"),
             "W": ("Workfront Lite", "workfrontlite.com")}


def _keyword_search(task: dict, keyword: str) -> dict:
    brand = task.get("mock_brand") or SAMPLE_BRAND
    domain = task.get("mock_domain") or ""
    platform = task.get("platform")
    loc = task.get("location_code", 2840)
    base = 1500 + _h(keyword) % 4000
    rows = []
    for i, (q, who, linked, share) in enumerate(KW_TEMPLATES):
        for p in ("google", "chat_gpt"):
            if (platform and p != platform) or (p == "chat_gpt" and (not _has_chatgpt(task) or i % 3)):
                continue
            # Vary who is named per keyword so each keyword looks different.
            if (_h(keyword + q) % 3 == 0) and "B" in who:
                who = who.replace("B", "")
            names = [brand if c == "B" else KW_BRANDS[c][0] for c in who]
            doms = [KW_BRANDS[c][1] for c in who if c != "B"]
            sources = [("g2.com", "https://www.g2.com/")] + [(d, f"https://{d}/") for d in doms]
            if linked and domain:
                sources.insert(1, (domain, f"https://{domain}/"))
            question = q.format(k=keyword)
            answer = ("Good options include " + ", ".join(f"**{n}**" for n in names) + ". Compare price, support and integrations."
                      if names else f"Prices for {keyword} vary from free plans to about $20 per user per month.")
            v = max(10, round(base * share * (1 if p == "google" else 0.4) * (1 if loc == 2840 else 0.3)))
            rows.append({
                "platform": p, "model_name": "google_ai_overview" if p == "google" else "gpt-4o",
                "question": question, "answer": answer,
                "sources": [{"rank": j + 1, "position": j + 1, "domain": d, "url": u, "title": d.split(".")[0].capitalize()}
                            for j, (d, u) in enumerate(sources)],
                "search_results": None,
                "brand_entities": [{"position": j + 1, "title": n} for j, n in enumerate(names)] if p == "chat_gpt" and names else None,
                "fan_out_queries": None, "ai_search_volume": v, "monthly_searches": _months(v, 1.1, question),
                # Spread the dates so the Last seen column and the Seen in filter have something to show.
                "first_response_at": (date(2025, 9, 1) + timedelta(days=_h("f" + question + p) % 240)).isoformat() + " 08:00:00 +00:00",
                "last_response_at": (date(2026, 12, 12) - timedelta(days=_h("l" + question + p) % 190)).isoformat() + " 10:00:00 +00:00",
            })
    rows = [r for r in rows if _passes(r, task.get("filters"))]
    rows.sort(key=lambda r: r["ai_search_volume"], reverse=True)
    items = rows[: int(task.get("limit") or 100)]
    result = [{"total_count": len(rows), "current_offset": 0, "search_after_token": None,
               "items_count": len(items), "items": items}]
    return _envelope("ai_optimization/llm_mentions/search_mentions/live", task, result, len(items))


def _search(task: dict) -> dict:
    target = task.get("target") or []
    if len(target) == 1 and target[0].get("keyword") and target[0].get("search_scope") == ["question"]:
        return _keyword_search(task, target[0]["keyword"])
    domain, brand = _target_names(task)
    platform = task.get("platform")
    loc = task.get("location_code", 2840)
    rows = []
    for i, (p, q, a, src, brands, vol, trend, last) in enumerate(SAMPLES):
        if platform and p != platform:
            continue
        if p == "chat_gpt" and not _has_chatgpt(task):
            continue
        scale = 1.0 if loc == 2840 else 0.18 + (_h(str(loc)) % 20) / 100
        v = max(10, round(vol * scale))
        rows.append({
            "platform": p, "model_name": "google_ai_overview" if p == "google" else "gpt-4o",
            "location_code": loc, "language_code": task.get("language_code", "en"),
            "question": _swap(q, brand, domain), "answer": _swap(a, brand, domain),
            "sources": [{"rank": j + 1, "position": j + 1, "domain": _swap(d, brand, domain), "url": _swap(u, brand, domain),
                         "title": _swap(d, brand, domain).split(".")[0].capitalize() + " page", "snippet": None,
                         "source_name": None, "publication_date": None} for j, (d, u) in enumerate(src)],
            "search_results": None,
            "brand_entities": [{"position": j + 1, "title": _swap(b, brand, domain), "category": "Software"}
                               for j, b in enumerate(brands)] if brands else None,
            "fan_out_queries": [_swap(q, brand, domain) + " 2026"] if p == "chat_gpt" else None,
            "ai_search_volume": v, "monthly_searches": _months(v, trend, q),
            "first_response_at": "2025-09-%02d 08:00:00 +00:00" % (1 + i), "last_response_at": last + " 10:00:00 +00:00",
        })
    rows = [r for r in rows if _passes(r, task.get("filters"))]
    rows.sort(key=lambda r: r["ai_search_volume"], reverse=True)
    limit = int(task.get("limit") or 100)
    items = rows[:limit]
    result = [{"total_count": len(rows), "current_offset": 0, "search_after_token": None,
               "items_count": len(items), "items": items}]
    return _envelope("ai_optimization/llm_mentions/search_mentions/live", task, result, len(items))


def _historical(task: dict) -> dict:
    platform = task.get("platform") or "google"
    base = 40 if platform == "google" else 12
    items = []
    y, m = 2025, 8
    i = 0
    while (y, m) <= (2026, 11):
        mentions = round(base * (1 + i * 0.15) * (1 + 0.05 * math.sin(i)))
        vol = mentions * (1050 if platform == "google" else 380)
        items.append({"year": y, "month": m, "metrics": {"mentions": mentions, "ai_search_volume": vol}})
        m += 1
        if m > 12:
            y, m = y + 1, 1
        i += 1
    items.reverse()
    result = [{"items_count": len(items), "items": items}]
    return _envelope("ai_optimization/llm_mentions/historical/live", task, result, len(items))


def respond(endpoint: str, body: list | None) -> dict:
    task = (body or [{}])[0]
    if endpoint.endswith("locations_and_languages"):
        return _locations()
    if endpoint.endswith("search_mentions/live") or endpoint.endswith("llm_mentions/search/live"):
        return _search(task)
    if endpoint.endswith("historical/live"):
        return _historical(task)
    return {"status_code": 40400, "status_message": f"Mock has no endpoint {endpoint}", "tasks": []}
