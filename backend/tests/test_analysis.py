from app import analysis as a

IGNORE = {"g2.com", "reddit.com", "wikipedia.org"}


def item(**kw):
    base = {"platform": "google", "question": "", "answer": "", "sources": [], "brand_entities": None,
            "ai_search_volume": 100, "monthly_searches": []}
    base.update(kw)
    return base


def run(it, brand="Notion", aliases=(), domain="notion.so"):
    rx = a.brand_regex(a.brand_terms(brand, list(aliases), domain))
    return a.analyse_item(it, own_domain=domain, rx=rx, ignore=IGNORE)


def test_clean_domain_and_guess():
    assert a.clean_domain("https://www.Notion.so/product?x=1") == "notion.so"
    assert a.clean_domain("shop.example.com.au:443/") == "shop.example.com.au"
    assert a.guess_brand("cba.com.au") == "Cba"
    assert a.looks_like_domain("notion.so") and not a.looks_like_domain("Notion AI")


def test_branded_vs_discovery():
    assert run(item(question="Is Notion worth it?", answer="Notion is great."))["prompt_type"] == "branded"
    assert run(item(question="best project management apps", answer="Try Notion."))["prompt_type"] == "discovery"


def test_whole_word_only():
    r = run(item(question="notional value of a swap", answer="A notional amount is..."))
    assert r["prompt_type"] == "discovery"
    assert r["named_in_answer"] is False


def test_possessive_alias_and_spacing():
    assert run(item(answer="Notion's new AI feature"))["named_in_answer"]
    r = run(item(answer="Many use CBA for loans", sources=[]), brand="CommBank", aliases=["CBA"], domain="cba.com.au")
    assert r["link_status"] == a.UNLINKED
    assert run(item(answer="try Tally-Board"), brand="Tally Board", domain="tallyboard.com")["named_in_answer"]
    assert run(item(answer="try Tallyboard"), brand="Tally Board", domain="x.com")["named_in_answer"]


def test_link_status_cases():
    src = [{"rank": 1, "domain": "g2.com"}, {"rank": 3, "domain": "help.notion.so", "url": "https://help.notion.so/a"}]
    r = run(item(answer="Notion is popular", sources=src))
    assert r["link_status"] == a.LINKED and r["best_source_rank"] == 3 and r["your_urls"] == ["https://help.notion.so/a"]
    assert run(item(answer="Boards are popular", sources=src))["link_status"] == a.LINKED_NOT_NAMED
    assert run(item(answer="Notion is popular", sources=src[:1]))["link_status"] == a.UNLINKED
    assert run(item(answer="Nothing here", sources=src[:1]))["link_status"] == a.NEITHER
    assert run(item(answer="Notion", sources=src), domain="")["link_status"] == a.UNKNOWN


def test_search_results_count_as_link_and_position_fallback():
    it = item(platform="chat_gpt", answer="Notion", sources=[{"position": 2, "domain": "notion.so"}],
              search_results=[{"position": 1, "domain": "notion.so"}])
    r = run(it)
    assert r["link_status"] == a.LINKED and r["best_source_rank"] == 2


def test_co_mentions_chatgpt_uses_brand_entities():
    it = item(platform="chat_gpt", answer="Notion, Asana", brand_entities=[{"title": "Notion"}, {"title": "Asana"},
                                                                           {"title": "Monday.com"}])
    assert run(it)["co_mentioned_brands"] == ["Asana", "Monday.com"]


def test_co_mentions_google_uses_domains_minus_ignore_and_own():
    it = item(sources=[{"domain": "g2.com"}, {"domain": "asana.com"}, {"domain": "www.notion.so"}, {"domain": "asana.com"}])
    assert run(it)["co_cited_domains"] == ["asana.com"]


def test_summary_cards():
    rows = [
        run(item(platform="google", question="notion review", answer="Notion", ai_search_volume=1000,
                 sources=[{"rank": 1, "domain": "notion.so"}, {"rank": 2, "domain": "g2.com"}, {"rank": 3, "domain": "g2.com"}])),
        run(item(platform="chat_gpt", question="best apps", answer="Notion, Asana", ai_search_volume=500,
                 brand_entities=[{"title": "Notion"}, {"title": "Asana"}], sources=[{"rank": 1, "domain": "g2.com"}])),
        run(item(platform="google", question="best apps 2", answer="Asana only", ai_search_volume=250,
                 sources=[{"rank": 1, "domain": "asana.com"}])),
    ]
    s = a.summarise(rows, own_domain="notion.so")
    assert s["total_ai_search_volume"] == 1750
    assert s["volume_by_engine"] == {"google": 1250, "chat_gpt": 500}
    assert (s["linked"], s["unlinked"], s["neither"]) == (1, 1, 1)
    assert s["citation_rate"] == 33.3
    assert (s["branded"], s["discovery"], s["opportunities"]) == (1, 2, 1)
    # g2 counted once per answer, own domain excluded
    assert s["top_cited_domains"][0] == {"domain": "g2.com", "answers": 2, "ai_search_volume": 1500}
    assert all(d["domain"] != "notion.so" for d in s["top_cited_domains"])
    # Asana (brand) and asana.com (domain) merge into one competitor
    assert s["top_competitors"][0]["name"] == "Asana" and s["top_competitors"][0]["answers"] == 2


def test_brand_name_hint():
    rows = [run(item(answer="Some other words", sources=[{"rank": 1, "domain": "mybrandhq.com"}]),
                brand="Wrongname", domain="mybrandhq.com") for _ in range(2)]
    assert a.summarise(rows, own_domain="mybrandhq.com")["brand_name_hint"] is True


def test_brand_inside_web_address_is_not_a_mention():
    # "ahm" only appears inside URLs/domains, never as a word: not named, so not "Unlinked"
    for ans in ["Compare cover at https://www.compare.com.au/ahm-health-insurance today.",
                "See [this review](https://www.finder.com.au/ahm) for details.",
                "Sources: finder.com.au/health/ahm-review"]:
        r = run(item(answer=ans, sources=[{"rank": 1, "domain": "finder.com.au"}]), brand="ahm", domain="ahm.com.au")
        assert r["named_in_answer"] is False, ans
        assert r["link_status"] == a.NEITHER, ans


def test_own_address_written_in_answer_counts_as_link():
    r = run(item(answer="ahm offers cheap cover, see ahm.com.au/cover for prices.", sources=[]),
            brand="ahm", domain="ahm.com.au")
    assert r["named_in_answer"] and r["linked_in_text"] and r["link_status"] == a.LINKED
    r = run(item(answer="Prices are on [the website](https://www.ahm.com.au/health).", sources=[]),
            brand="ahm", domain="ahm.com.au")
    assert r["link_status"] == a.LINKED_NOT_NAMED


def test_real_unlinked_mention_still_found():
    r = run(item(answer="Popular funds include ahm, Bupa and Medibank (see bupa.com.au).",
                 sources=[{"rank": 1, "domain": "bupa.com.au"}]), brand="ahm", domain="ahm.com.au")
    assert r["link_status"] == a.UNLINKED


def test_markdown_link_text_still_counts_as_name():
    r = run(item(answer="Try [Notion](https://g2.com/notion) for notes.", sources=[]))
    assert r["named_in_answer"] and r["link_status"] == a.UNLINKED


def test_domain_like_brand_name_kept():
    rx_terms = a.brand_terms("Monday.com", [], "monday.com")
    r = a.analyse_item(item(answer="Many teams use Monday.com for this.", sources=[]), own_domain="mondayapp.io",
                       rx=a.brand_regex(rx_terms), ignore=IGNORE, rx_terms=rx_terms)
    assert r["named_in_answer"] is True


def test_category_words_tell_brands_apart():
    from app.analysis import category_regex, is_relevant
    crx = category_regex(["health insurance", "hospital cover", "extras"])
    row = {"link_status": "unlinked", "prompt_type": "discovery", "named_in_answer": True}
    cricket = {**row, "question": "pak vs south africa score today", "answer": "The match at AHM starts at 2pm."}
    insurer = {**row, "question": "cheapest private health cover", "answer": "ahm offers Health Insurance from $20."}
    plural = {**row, "question": "best value cover", "answer": "ahm has good extras."}
    assert not is_relevant(cricket, crx) and is_relevant(cricket, None)
    assert is_relevant(insurer, crx) and is_relevant(plural, crx)
    linked = {**cricket, "link_status": "linked_not_named", "named_in_answer": False}
    assert is_relevant(linked, crx)
    assert category_regex([]) is None and category_regex([" "]) is None


def test_brand_matches_next_to_japanese_text():
    from app.analysis import brand_regex
    rx = brand_regex(["Notion", "ノーション"])
    assert rx.search("Notionのテンプレートが人気です")       # Latin brand right before kana
    assert rx.search("おすすめはノーションです")              # Japanese brand inside a sentence
    assert not rx.search("Notional value")                    # still whole word in English
    assert rx.search("Notion's pricing") and rx.search("die Notion-App")
    assert not rx.search("visit notion.so today")


def test_accented_letters_count_as_part_of_a_word():
    from app.analysis import brand_regex, category_regex
    rx = brand_regex(["Ahm"])
    assert not rx.search("Ahmé") and rx.search("Ahm é")
    crx = category_regex(["Krankenversicherung"])
    assert crx.search("die beste Krankenversicherung für Studenten")
    assert category_regex(["保険"]).search("おすすめの医療保険は")


def test_japanese_competitor_names_are_kept():
    from app.analysis import competitor_keys
    row = {"co_mentioned_brands": ["ソニー", "Bose"], "co_cited_domains": []}
    assert set(competitor_keys(row).values()) == {"ソニー", "Bose"}


def test_length_units():
    from app.analysis import is_spaceless, length_units
    assert length_units("best cheap wireless earbuds") == 4
    assert is_spaceless("おすすめ") and length_units("おすすめの イヤホン") == 9
