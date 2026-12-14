"""Keyword visibility: every top prompt containing a keyword, with or without your brand."""
from app import analysis as a
from app.services import KeywordRequest

US = {"location_code": 2840, "language_code": "en"}
AU = {"location_code": 2036, "language_code": "en"}
IGNORE = {"g2.com"}


def row(question, answer, sources=(), brands=None, vol=100, platform="google"):
    rx = a.brand_regex(a.brand_terms("Tallyboard", [], "tallyboard.com"))
    it = {"platform": platform, "question": question, "answer": answer, "ai_search_volume": vol, "monthly_searches": [],
          "sources": [{"domain": d, "url": f"https://{d}/", "rank": i + 1} for i, d in enumerate(sources)],
          "brand_entities": [{"title": b} for b in brands] if brands else None}
    return a.analyse_item(it, own_domain="tallyboard.com", rx=rx, ignore=IGNORE)


def test_keyword_summary_rules():
    rows = [
        row("best kanban app", "Try **Tallyboard** or Planloop.", ["tallyboard.com", "planloop.io"], vol=500),  # linked
        row("cheap kanban app", "Tallyboard and Taskwise are cheap.", ["taskwise.app"], vol=300),               # named
        row("kanban app for devs", "Use Planloop.", ["planloop.io", "tallyboard.com"], vol=200),                # linked, not named
        row("kanban app reviews", "Planloop and Taskwise lead.", ["planloop.io", "taskwise.app"], vol=150),     # gap
        row("what is a kanban app", "A board with columns.", ["g2.com"], vol=50),                                # missing, no competitor
    ]
    s = a.keyword_summary(rows, brand="Tallyboard")
    assert [r["you"] for r in rows] == ["linked", "named", "linked_not_named", "missing", "missing"]
    assert [r["gap"] for r in rows] == [False, False, False, True, False]
    assert s["total"] == 5 and s["named"] == 2 and s["linked"] == 2 and s["gaps"] == 1
    assert s["visibility"] == 40.0 and s["cited_rate"] == 40.0
    assert s["named_volume"] == 800 and s["gap_volume"] == 150
    sov = {x["name"]: x for x in s["share_of_voice"]}
    # "Planloop" (name) and planloop.io (cited) count once per answer; you count when named or linked
    assert sov["Planloop"]["answers"] == 3 and sov["Tallyboard"]["answers"] == 3 and sov["Tallyboard"]["you"]
    assert s["your_rank"] == 1  # ties put you first
    assert rows[3]["competitors"] == ["Planloop", "Taskwise"]


def test_keyword_summary_empty():
    s = a.keyword_summary([], brand="X")
    assert s["total"] == 0 and s["visibility"] is None and s["your_rank"] is None


def test_keyword_request_shape(client):
    svc = client.app.state.mentions
    req = KeywordRequest(query="ahm.com.au", keywords=[" health  insurance ", "hospital cover", "health insurance"], **AU,
                         engines=["google"], limit=25)
    assert req.keywords == ["health insurance", "hospital cover"]
    tasks = svc.keyword_tasks(req, svc.resolve(req))
    assert len(tasks) == 2
    t = tasks[0]
    assert t["target"] == [{"keyword": "health insurance", "match_type": "word_match", "search_scope": ["question"]}]
    assert t["platform"] == "google" and t["limit"] == 25 and t["filters"] == ["question", "like", "% % % %"]
    e = client.post("/api/keyword-estimate", json={"query": "ahm.com.au", "keywords": ["a b", "c d"], **AU, "engines": ["google"], "limit": 25}).json()
    assert e["estimate_usd"] == 0.25 and e["calls"] == 2


def test_keyword_visibility_end_to_end(client):
    body = {"query": "tallyboard.com", "keywords": ["project management software", "kanban app"], **US,
            "engines": ["google", "chat_gpt"], "limit": 15}
    r = client.post("/api/keyword-visibility", json=body)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["kind"] == "keyword" and [k["keyword"] for k in j["keywords"]] == body["keywords"]
    for k in j["keywords"]:
        assert 0 < len(k["rows"]) <= 15
        assert all(body["keywords"][0].split()[0] in x["question"] or "kanban" in x["question"] for x in k["rows"])
        assert all(len(x["question"].split()) >= 4 for x in k["rows"])
        you = {x["you"] for x in k["rows"]}
        assert "missing" in you and you & {"linked", "named"}, you  # unlike Brand mentions, unnamed prompts stay
        vols = [x["ai_search_volume"] for x in k["rows"]]
        assert vols == sorted(vols, reverse=True)
    s = j["summary"]
    assert s["keywords"] == 2 and s["total"] == sum(len(k["rows"]) for k in j["keywords"]) and 0 < s["visibility"] < 100

    # saved, listed with its kind, reopened for free, pinned and renamed
    lst = client.get("/api/searches?kind=keyword").json()
    assert len(lst) == 1 and lst[0]["kind"] == "keyword" and lst[0]["keywords"] == body["keywords"]
    assert lst[0]["visibility"] == s["visibility"]
    assert client.get("/api/searches?kind=mentions").json() == []
    sid = lst[0]["id"]
    assert client.patch(f"/api/searches/{sid}", json={"pinned": True, "label": "Q4 report"}).json()["ok"]
    one = client.get(f"/api/searches/{sid}").json()
    assert one["kind"] == "keyword" and one["pinned"] and one["label"] == "Q4 report" and one["cost"] == 0
    assert one["keywords"][0]["summary"] == j["keywords"][0]["summary"]
    assert client.get("/api/searches?pinned=true").json()[0]["id"] == sid
    assert client.get("/api/searches?q=kanban").json()[0]["id"] == sid  # searchable by keyword


def test_keyword_compare_and_kind_mismatch(client):
    body = {"query": "tallyboard.com", "keywords": ["kanban app"], **US, "engines": ["google"]}
    a1 = client.post("/api/keyword-visibility", json=body).json()
    a2 = client.post("/api/keyword-visibility", json={**body, "keywords": ["kanban app", "crm"]}).json()
    c = client.get(f"/api/searches/{a2['id']}/compare/{a1['id']}").json()
    assert c["kind"] == "keyword" and c["newer"]["id"] == a2["id"]
    by = {k["keyword"]: k for k in c["keywords"]}
    assert by["kanban app"]["in_older"] and by["kanban app"]["visibility_delta"] == 0 and by["kanban app"]["new_prompts"] == []
    assert by["crm"]["in_older"] is False
    m = client.post("/api/mentions", json={"query": "tallyboard.com", **US}).json()
    assert client.get(f"/api/searches/{m['id']}/compare/{a1['id']}").status_code == 400


def test_keyword_needs_a_keyword(client):
    r = client.post("/api/keyword-visibility", json={"query": "x.com", "keywords": ["  "], **US})
    assert r.status_code == 422


def test_keyword_rows_keep_first_and_last_seen(client):
    j = client.post("/api/keyword-visibility", json={"query": "notion.so", "location_code": 2840, "language_code": "en",
                                                     "engines": ["google", "chat_gpt"], "keywords": ["project tools"]}).json()
    rows = j["keywords"][0]["rows"]
    assert rows and all(r["first_seen"] and r["last_seen"] for r in rows)
    assert all(r["first_seen"] < r["last_seen"] for r in rows)
    saved = client.get(f"/api/searches/{j['id']}").json()
    assert saved["keywords"][0]["rows"][0]["last_seen"] == rows[0]["last_seen"]
