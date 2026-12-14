import { describe, expect, it } from "vitest";
import { brandRegex, cleanDomain, guessBrand, looksLikeDomain, passes, renderAnswer, toCSV, toTSV } from "./lib";
import type { Row } from "../types";

const row = (over: Partial<Row>): Row => ({
  n: 1, platform: "google", model_name: null, question: "q", answer: "", ai_search_volume: 10, monthly_searches: [],
  first_seen: null, last_seen: null, prompt_type: "discovery", named_in_answer: false, link_status: "unlinked",
  best_source_rank: null, your_urls: [], co_mentioned_brands: [], co_cited_domains: [], sources: [], search_results: [],
  fan_out_queries: [], ...over,
});

describe("domain helpers", () => {
  it("cleans and guesses", () => {
    expect(cleanDomain("https://www.CBA.com.au/home")).toBe("cba.com.au");
    expect(guessBrand("notion.so")).toBe("Notion");
    expect(looksLikeDomain("notion.so")).toBe(true);
    expect(looksLikeDomain("Notion AI")).toBe(false);
  });
});

describe("brandRegex", () => {
  it("matches whole words, aliases and spacing variants", () => {
    const rx = brandRegex("Tally Board", ["TB App"], "tallyboard.com")!;
    expect("Use Tallyboard today".match(rx)).toBeTruthy();
    expect("Use Tally-Board today".match(rx)).toBeTruthy();
    expect("TB App's new plan".match(rx)).toBeTruthy();
    expect("tallyboarding".match(rx)).toBeNull();
  });
});

describe("renderAnswer", () => {
  it("escapes HTML, renders bold/lists and highlights the brand", () => {
    const html = renderAnswer("<script>x</script>\n- **Notion** is good\n- Asana", brandRegex("Notion", [], ""));
    expect(html).not.toContain("<script>");
    expect(html).toContain("<ul><li><strong><mark>Notion</mark></strong> is good</li><li>Asana</li></ul>");
  });
  it("does not highlight inside link URLs", () => {
    const html = renderAnswer("[Notion](https://notion.so/x)", brandRegex("Notion", [], "notion.so"));
    expect(html).toContain('href="https://notion.so/x"');
    expect(html).toContain("<mark>Notion</mark></a>");
  });
});

describe("web addresses", () => {
  it("does not treat a brand inside a URL or domain as a mention", () => {
    const rx = brandRegex("ahm", [], "ahm.com.au")!;
    expect("visit ahm.com.au today".match(rx)).toBeNull();
    const html = renderAnswer("ahm is cheap, see https://compare.com.au/ahm-cover or ahm.com.au", rx);
    expect(html).toContain("<mark>ahm</mark> is cheap");
    expect(html.match(/<mark>/g)?.length).toBe(1);
  });
});

describe("filters", () => {
  const rows = [
    row({ question: "a", prompt_type: "discovery", link_status: "unlinked", sources: [{ rank: 1, domain: "g2.com", url: null, title: null, own: false }] }),
    row({ question: "b", prompt_type: "branded", link_status: "linked", platform: "chat_gpt" }),
    row({ question: "c", prompt_type: "discovery", link_status: "linked_not_named" }),
  ];
  const q = (f: string[], src: string | null = null) => rows.filter((r) => passes(r, new Set(f as never), src)).map((r) => r.question);
  it("opportunities = discovery + unlinked", () => expect(q(["opp"])).toEqual(["a"]));
  it("linked includes linked-not-named", () => expect(q(["link:linked"])).toEqual(["b", "c"]));
  it("engine and source filters", () => {
    expect(q(["eng:chat_gpt"])).toEqual(["b"]);
    expect(q([], "g2.com")).toEqual(["a"]);
  });
});

describe("export", () => {
  it("TSV and CSV", () => {
    const r = [row({ question: 'say "hi", ok' })];
    expect(toTSV(r).split("\n")[1].split("\t")[1]).toBe('say "hi", ok');
    expect(toCSV(r).split("\n")[1]).toContain('"say ""hi"", ok"');
  });
});

describe("brandRegex in other languages", () => {
  it("matches a brand right next to Japanese text, and Japanese brand names", () => {
    const rx = brandRegex("Notion", ["ノーション"], "notion.so")!;
    expect("Notionのテンプレート".match(rx)).toEqual(["Notion"]);
    expect("おすすめはノーションです".match(rx)).toEqual(["ノーション"]);
    expect("Notional".match(rx)).toBeNull();
    expect("Ahmé".match(brandRegex("Ahm", [], "")!)).toBeNull();
  });
});

describe("lengthLabel and big", () => {
  it("counts characters for Japanese and shortens large counts", async () => {
    const { lengthLabel, big } = await import("./lib");
    expect(lengthLabel("long", 12, "characters")).toBe("long-tail prompts (12+ characters)");
    expect(lengthLabel("short", 4)).toBe("short prompts (1–3 words)");
    expect(big(18518399)).toBe("19M");
    expect(big(2210551)).toBe("2.2M");
  });
});

describe("last seen helpers", () => {
  it("parses DataForSEO dates, ages them and filters/sorts", async () => {
    const { ymd, daysAgo, freshness, seenOk, sortRows, agoText } = await import("./lib");
    const now = Date.parse("2026-12-15T00:00:00Z");
    expect(ymd("2026-11-28 10:00:00 +00:00")).toBe("2026-11-28");
    expect(ymd(null)).toBe("");
    expect(daysAgo("2026-12-12 10:00:00 +00:00", now)).toBe(2);
    expect(freshness(2)).toBe("new");
    expect(freshness(45)).toBe("mid");
    expect(freshness(120)).toBe("old");
    expect(freshness(null)).toBe("none");
    expect(agoText(2)).toBe("2 days ago");
    expect(seenOk("2026-11-01 10:00:00 +00:00", "30", now)).toBe(false);
    expect(seenOk("2026-11-01 10:00:00 +00:00", "90", now)).toBe(true);
    expect(seenOk(null, "90", now)).toBe(false);
    expect(seenOk(null, "any", now)).toBe(true);
    const rows = [
      { q: "a", last_seen: "2026-10-01 00:00:00 +00:00", ai_search_volume: 900 },
      { q: "b", last_seen: null, ai_search_volume: 800 },
      { q: "c", last_seen: "2026-12-01 00:00:00 +00:00", ai_search_volume: 100 },
    ];
    expect(sortRows(rows, "last").map((r) => r.q)).toEqual(["c", "a", "b"]);
    expect(sortRows(rows, "volume")).toBe(rows);
  });
  it("puts First seen and Last seen in the CSV", async () => {
    const { toCSV } = await import("./lib");
    const head = toCSV([]).split("\n")[0];
    expect(head).toContain("First seen,Last seen");
  });
});
