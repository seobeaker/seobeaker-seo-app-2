from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings

US = {"location_code": 2840, "language_code": "en"}
AU = {"location_code": 2036, "language_code": "en"}


def test_health(client):
    j = client.get("/api/health").json()
    assert j["ok"] and j["mock"] and j["prompts_limit"] == 15


def test_markets_default_and_chatgpt_us_only(client):
    j = client.get("/api/markets").json()
    assert j["default"]["country_iso_code"] == "AU"
    by = {(m["location_code"], m["language_code"]): m for m in j["markets"]}
    assert by[(2840, "en")]["platforms"] == ["google", "chat_gpt"]
    assert by[(2036, "en")]["platforms"] == ["google"]
    assert "chat_gpt" not in by[(2840, "es")]["platforms"]


def test_mentions_domain_input(client):
    r = client.post("/api/mentions", json={"query": "https://www.notion.so/", **US, "engines": ["google", "chat_gpt"]})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["params"]["domain"] == "notion.so" and j["params"]["brand"] == "Notion"
    assert len(j["rows"]) == 15
    vols = [x["ai_search_volume"] for x in j["rows"]]
    assert vols == sorted(vols, reverse=True)
    assert {x["platform"] for x in j["rows"]} == {"google", "chat_gpt"}
    assert {x["prompt_type"] for x in j["rows"]} == {"branded", "discovery"}
    assert {"linked", "unlinked"} <= {x["link_status"] for x in j["rows"]}
    assert j["summary"]["total"] == 15 and j["cost"] > 0 and j["cached"] is False


def test_brand_input_without_domain_is_unknown(client):
    j = client.post("/api/mentions", json={"query": "Notion", **US, "engines": ["chat_gpt"]}).json()
    assert j["params"]["query_type"] == "brand"
    assert {x["link_status"] for x in j["rows"]} == {"unknown"}
    assert {x["platform"] for x in j["rows"]} == {"chat_gpt"}
    assert j["summary"]["citation_rate"] is None


def test_chatgpt_rejected_outside_us(client):
    r = client.post("/api/mentions", json={"query": "notion.so", **AU, "engines": ["chat_gpt"]})
    assert r.status_code == 400 and "United States" in r.json()["detail"]
    ok = client.post("/api/mentions", json={"query": "notion.so", **AU, "engines": ["google"]})
    assert ok.status_code == 200 and {x["platform"] for x in ok.json()["rows"]} == {"google"}


def test_request_shape(client):
    svc = client.app.state.mentions
    from app.services import MentionsRequest
    req = MentionsRequest(query="notion.so", aliases=["Notion AI"], **US, engines=["google", "chat_gpt"])
    tasks = svc.tasks(req, svc.resolve(req))
    assert len(tasks) == 1
    t = tasks[0]
    assert "platform" not in t and t["limit"] == 15 and t["order_by"] == ["ai_search_volume,desc"]
    assert t["target"][0] == {"domain": "notion.so", "include_subdomains": True, "search_scope": ["any"]}
    assert [e["keyword"] for e in t["target"][1:]] == ["Notion", "Notion AI"]
    one = svc.tasks(MentionsRequest(query="notion.so", **US, engines=["google"]), svc.resolve(req))
    assert one[0]["platform"] == "google"


def test_separate_target_mode(tmp_path):
    app = create_app(make_settings(tmp_path, mentions_target_mode="separate"))
    with TestClient(app) as c:
        j = c.post("/api/mentions", json={"query": "notion.so", **US}).json()
        assert len(j["rows"]) == 15
        assert abs(j["cost"] - 2 * 0.115) < 1e-6  # domain call + brand call, merged
        e = c.post("/api/estimate", json={"query": "notion.so", **US}).json()
        assert e["calls"] == 2 and e["estimate_usd"] == 0.23


def test_cache_hit_is_free(client):
    body = {"query": "notion.so", **US}
    first = client.post("/api/mentions", json=body).json()
    second = client.post("/api/mentions", json=body).json()
    assert first["cost"] > 0 and second["cost"] == 0 and second["cached"] is True
    third = client.post("/api/mentions", json={**body, "refresh": True}).json()
    assert third["cost"] > 0
    spent = client.get("/api/usage").json()["spent_today_usd"]
    assert abs(spent - (first["cost"] + third["cost"])) < 1e-6


def test_spend_cap_402(tmp_path):
    app = create_app(make_settings(tmp_path, daily_spend_cap_usd=0.05))
    with TestClient(app) as c:
        r = c.post("/api/mentions", json={"query": "notion.so", **US})
        assert r.status_code == 402 and "cap" in r.json()["detail"]


def test_brand_profile_remembered(client):
    client.post("/api/mentions", json={"query": "cba.com.au", "brand_name": "CommBank", "aliases": ["CBA"], **AU,
                                       "engines": ["google"]})
    p = client.get("/api/brand-profile", params={"domain": "www.cba.com.au"}).json()
    assert p == {"domain": "cba.com.au", "brand": "CommBank", "aliases": ["CBA"], "category_words": []}
    # next search without a brand name uses the saved one
    j = client.post("/api/mentions", json={"query": "cba.com.au", **AU, "engines": ["google"]}).json()
    assert j["params"]["brand"] == "CommBank"
    assert client.get("/api/brand-profile", params={"domain": "new.com"}).json()["guessed"] is True


def test_history(client):
    j = client.post("/api/history", json={"query": "notion.so", **US}).json()
    assert j["months"][0]["month"] == "2025-08"
    assert set(j["months"][0]["engines"]) == {"google", "chat_gpt"}
    months = [m["month"] for m in j["months"]]
    assert months == sorted(months)


def test_past_searches_reopen_compare_delete(client):
    a = client.post("/api/mentions", json={"query": "notion.so", **US}).json()
    b = client.post("/api/mentions", json={"query": "notion.so", **US, "engines": ["google"]}).json()
    lst = client.get("/api/searches").json()
    assert [s["id"] for s in lst] == [b["id"], a["id"]]
    assert client.get("/api/searches", params={"q": "zzz"}).json() == []
    assert len(client.get("/api/searches", params={"location_code": 2036}).json()) == 0
    again = client.get(f"/api/searches/{a['id']}").json()
    assert again["rows"] == a["rows"] and again["cost"] == 0
    cmp = client.get(f"/api/searches/{a['id']}/compare/{b['id']}").json()
    assert cmp["newer"]["id"] == b["id"]
    assert cmp["dropped_prompts"] and all(p["platform"] == "chat_gpt" for p in cmp["dropped_prompts"])
    assert client.delete(f"/api/searches/{a['id']}").json()["ok"]
    assert client.get(f"/api/searches/{a['id']}").status_code == 404


def _words(j):
    return [len(r["question"].split()) for r in j["rows"]]


def test_long_tail_is_default_and_filtered_at_dataforseo(client):
    from app.services import MentionsRequest
    svc = client.app.state.mentions
    req = MentionsRequest(query="notion.so", **US)
    assert req.prompt_length == "long"
    t = svc.tasks(req, svc.resolve(req))[0]
    assert t["filters"] == ["question", "like", "% % % %"] and t["limit"] == 15
    j = client.post("/api/mentions", json={"query": "notion.so", **US}).json()
    assert j["rows"] and min(_words(j)) >= 4
    assert abs(j["cost"] - 0.115) < 1e-6


def test_short_and_any(client):
    short = client.post("/api/mentions", json={"query": "notion.so", **US, "prompt_length": "short"}).json()
    assert short["rows"] and max(_words(short)) <= 3
    assert short["params"]["prompt_length"] == "short"
    any_ = client.post("/api/mentions", json={"query": "notion.so", **US, "prompt_length": "any"}).json()
    assert min(_words(any_)) <= 3 and max(_words(any_)) >= 4


def test_number_of_prompts(client):
    from app.services import MentionsRequest
    svc = client.app.state.mentions
    req = MentionsRequest(query="notion.so", **US, limit=50)
    assert svc.tasks(req, svc.resolve(req))[0]["limit"] == 50
    e = client.post("/api/estimate", json={"query": "notion.so", **US, "limit": 100}).json()
    assert e["estimate_usd"] == 0.2
    j = client.post("/api/mentions", json={"query": "notion.so", **US, "limit": 5}).json()
    assert len(j["rows"]) == 5 and j["params"]["limit"] == 5
    assert client.post("/api/mentions", json={"query": "notion.so", **US, "limit": 500}).status_code == 422


def test_unrelated_prompts_hidden_and_keyword_scope(client):
    from app.services import MentionsRequest
    svc = client.app.state.mentions
    req = MentionsRequest(query="notion.so", **US)
    kw = [e for e in svc.tasks(req, svc.resolve(req))[0]["target"] if "keyword" in e][0]
    assert kw["search_scope"] == ["question", "answer", "brand_entities"]
    j = client.post("/api/mentions", json={"query": "notion.so", **US, "engines": ["google"], "limit": 100}).json()
    qs = [r["question"] for r in j["rows"]]
    assert "pak vs south africa cricket score today" not in qs
    assert j["summary"]["hidden_unrelated"] == 1
    assert all(r["prompt_type"] == "branded" or r["named_in_answer"] or r["link_status"].startswith("linked") for r in j["rows"])


def test_falls_back_to_local_filter_when_api_refuses(client, monkeypatch):
    from app import mock
    real = mock.respond
    calls = []

    def refusing(endpoint, body):
        calls.append(body)
        if body and body[0].get("filters"):
            return {"status_code": 20000, "cost": 0, "tasks": [{"status_code": 40501, "status_message": "Invalid Field: 'question'.", "cost": 0}]}
        return real(endpoint, body)

    monkeypatch.setattr(mock, "respond", refusing)
    j = client.post("/api/mentions", json={"query": "notion.so", **US}).json()
    assert j["rows"] and min(_words(j)) >= 4
    assert calls[-1][0]["limit"] == 100 and "filters" not in calls[-1][0]
    # remembered: the next estimate already uses local mode
    e = client.post("/api/estimate", json={"query": "notion.so", **US}).json()
    assert e["estimate_usd"] == 0.2


def test_category_words_filter_and_are_remembered(client):
    body = {"query": "notion.so", **US, "engines": ["google"], "limit": 100}
    base = client.post("/api/mentions", json=body).json()
    # A word no sample answer uses: only prompts that link to the site survive.
    j = client.post("/api/mentions", json={**body, "category_words": ["zebra crossing"]}).json()
    assert j["cost"] == 0  # same DataForSEO request, served from cache
    assert j["params"]["category_words"] == ["zebra crossing"]
    assert all(r["link_status"].startswith("linked") for r in j["rows"])
    assert j["summary"]["hidden_unrelated"] > base["summary"]["hidden_unrelated"]
    p = client.get("/api/brand-profile", params={"domain": "notion.so"}).json()
    assert p["category_words"] == ["zebra crossing"]
    # Not sent = use the saved words; an empty list clears them.
    again = client.post("/api/mentions", json=body).json()
    assert again["params"]["category_words"] == ["zebra crossing"]
    cleared = client.post("/api/mentions", json={**body, "category_words": []}).json()
    assert len(cleared["rows"]) == len(base["rows"])
