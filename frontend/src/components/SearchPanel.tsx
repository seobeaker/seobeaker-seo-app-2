import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { big, cleanDomain, ENGINES, guessBrand, looksLikeDomain, money } from "../lib/lib";
import type { Engine, Market, PromptLength, SearchInput } from "../types";

interface Props {
  mode?: "mentions" | "keyword";
  markets: Market[];
  initial: SearchInput;
  busy: boolean;
  minWords: number;
  /** Long-tail length in characters for Japanese, Chinese and Thai, which don't use spaces. */
  minChars?: number;
  spaceless?: string[];
  ttl: number;
  onRun: (p: SearchInput) => void;
}

const mkey = (x: { location_code: number; language_code: string }) => `${x.location_code}|${x.language_code}`;

export default function SearchPanel({ mode = "mentions", markets, initial, busy, minWords, minChars = 12, spaceless = ["ja", "zh", "th"], ttl, onRun }: Props) {
  const kwMode = mode === "keyword";
  const fid = (name: string) => (kwMode ? `k-${name}` : name); // both panels are on the page at once
  const [type, setType] = useState<"domain" | "brand">(initial.query_type);
  const [query, setQuery] = useState(initial.query);
  const [second, setSecond] = useState(initial.query_type === "domain" ? initial.brand_name : initial.brand_domain);
  const [aliases, setAliases] = useState(initial.aliases.join(", "));
  const [category, setCategory] = useState(initial.category_words.join(", "));
  const [market, setMarket] = useState(`${initial.location_code}|${initial.language_code}`);
  const [engines, setEngines] = useState<Set<Engine>>(new Set(initial.engines));
  const [length, setLength] = useState<PromptLength>(initial.prompt_length);
  const [limit, setLimit] = useState(initial.limit);
  const [keywords, setKeywords] = useState<string[]>(initial.keywords ?? []);
  const [kwDraft, setKwDraft] = useState("");
  const [estimate, setEstimate] = useState<number | null>(null);
  const [note, setNote] = useState("");
  const edited = useRef(false);

  // Reload the panel when a past search is opened.
  useEffect(() => {
    setType(initial.query_type);
    setQuery(initial.query);
    setSecond(initial.query_type === "domain" ? initial.brand_name : initial.brand_domain);
    setAliases(initial.aliases.join(", "));
    setCategory(initial.category_words.join(", "));
    setMarket(`${initial.location_code}|${initial.language_code}`);
    setEngines(new Set(initial.engines));
    setLength(initial.prompt_length);
    setLimit(initial.limit);
    setKeywords(initial.keywords ?? []);
    setNote("");
    edited.current = !!initial.brand_name;
  }, [initial]);

  // Engine-aware market list. One engine ticked: only the markets that have it (e.g. the 16 ChatGPT pairs).
  // Both ticked: every market, ChatGPT ones first; a Google-only market then runs on Google AI Overviews alone.
  const only = engines.size === 1 ? [...engines][0] : null;
  const offered = useMemo(() => (only ? markets.filter((x) => x.platforms.includes(only)) : markets), [markets, only]);
  const withGpt = offered.filter((x) => x.platforms.includes("chat_gpt"));
  const googleOnly = offered.filter((x) => !x.platforms.includes("chat_gpt"));
  const gptCount = useMemo(() => markets.filter((x) => x.platforms.includes("chat_gpt")).length, [markets]);
  const m = useMemo(() => markets.find((x) => mkey(x) === market), [markets, market]);
  const available = m?.platforms ?? ["google"];
  const chosen = [...engines].filter((e) => available.includes(e)) as Engine[];
  const dropped = [...engines].filter((e) => !available.includes(e)) as Engine[];
  const lang = m?.language_code ?? "en";
  const unit = spaceless.includes(lang) ? "characters" : "words";
  const minLen = unit === "characters" ? minChars : minWords;

  // The picked market doesn't have a ticked engine: move to the nearest one that does and say so.
  useEffect(() => {
    if (!m || !offered.length || offered.some((x) => mkey(x) === market)) return;
    const next = offered.find((x) => x.location_code === m.location_code)
      ?? offered.find((x) => x.country_iso_code === "US" && x.language_code === "en") ?? offered[0];
    const missing = only ? ENGINES[only].long : "";
    setNote(`${missing} has no data for ${m.location_name} · ${m.language_name}, so the country changed to ${next.location_name} · ${next.language_name}.`);
    setMarket(mkey(next));
  }, [offered, m, market, only]);

  const input: SearchInput = {
    query: query.trim(),
    query_type: type,
    brand_name: type === "domain" ? second.trim() : "",
    brand_domain: type === "brand" ? second.trim() : "",
    aliases: aliases.split(",").map((s) => s.trim()).filter(Boolean),
    category_words: category.split(",").map((s) => s.trim()).filter(Boolean),
    location_code: m?.location_code ?? 2840,
    language_code: m?.language_code ?? "en",
    engines: chosen,
    prompt_length: length,
    limit,
    ...(kwMode ? { keywords: [...keywords, ...(kwDraft.trim() ? [kwDraft.trim()] : [])].slice(0, 5) } : {}),
  };

  // Prefill the brand name from a saved profile, or guess it from the domain.
  useEffect(() => {
    if (type !== "domain" || edited.current) return;
    const d = cleanDomain(query);
    if (!d.includes(".")) { setSecond(guessBrand(d)); return; }
    setSecond(guessBrand(d));
    const t = setTimeout(() => {
      api.brandProfile(d, lang).then((p) => {
        if (edited.current) return;
        if (!p.guessed) { setSecond(p.brand); setAliases(p.aliases.join(", ")); setCategory((p.category_words ?? []).join(", ")); }
      }).catch(() => {});
    }, 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, type]);

  // Category words are saved per language: picking another language loads the ones saved for it.
  const pickMarket = (v: string) => {
    setMarket(v); setNote("");
    const next = markets.find((x) => mkey(x) === v);
    const d = cleanDomain(type === "domain" ? query : second);
    if (!next || next.language_code === lang || !d.includes(".")) return;
    api.brandProfile(d, next.language_code)
      .then((p) => setCategory(p.guessed ? "" : (p.category_words ?? []).join(", "))).catch(() => {});
  };

  const key = JSON.stringify(input);
  useEffect(() => {
    if (!input.query || !input.engines.length || (kwMode && !input.keywords?.length)) { setEstimate(null); return; }
    let stale = false;  // ignore an older estimate that arrives after a newer one
    const t = setTimeout(() => (kwMode ? api.keywordEstimate(input) : api.estimate(input)).then((e) => { if (!stale) setEstimate(e.estimate_usd); })
      .catch(() => { if (!stale) setEstimate(null); }), 250);
    return () => { stale = true; clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const switchType = (t: "domain" | "brand") => {
    if (t === type) return;
    // carry the values across: domain <-> brand
    const q = query, s = second;
    setType(t);
    setQuery(s || (t === "brand" ? guessBrand(q) : ""));
    setSecond(q);
    edited.current = true;
  };

  const onQuery = (v: string) => {
    setQuery(v);
    if (type === "brand" && looksLikeDomain(v) && !second) {
      // typed a domain into the brand box: switch for them
      setType("domain");
      edited.current = false;
    }
  };

  const toggle = (e: Engine) => {
    const n = new Set(engines);
    n.has(e) ? n.delete(e) : n.add(e);
    setEngines(n);
    setNote("");
  };

  const addKeyword = (raw: string) => {
    const parts = raw.split(",").map((k) => k.trim().replace(/\s+/g, " ")).filter(Boolean);
    if (!parts.length) return;
    setKeywords((ks) => [...new Set([...ks, ...parts])].slice(0, 5));
    setKwDraft("");
  };
  const canRun = !!input.query && chosen.length > 0 && !busy && (!kwMode || !!input.keywords?.length);
  const submit = (ev: React.FormEvent) => { ev.preventDefault(); if (canRun) onRun(input); };

  return (
    <form className="panel hero search" aria-label={kwMode ? "Keyword visibility check" : "Brand mentions check"} onSubmit={submit}>
      <p className="eyebrow">{kwMode ? "Keyword visibility" : "Brand mentions"}</p>
      <h1>
        {kwMode
          ? <>How often AI names {(type === "domain" ? second : query) || "your brand"} <span className="soft">for your keywords</span></>
          : <>Prompts where AI mentions {(type === "domain" ? second : query) || "your brand"}</>}
      </h1>
      <div className="row">
        <div className="field main-in">
          <label htmlFor={fid("q")}>Domain or brand</label>
          <div className="combo">
            <div className="seg" role="group" aria-label="Input type">
              <button type="button" aria-pressed={type === "domain"} onClick={() => switchType("domain")}>Domain</button>
              <button type="button" aria-pressed={type === "brand"} onClick={() => switchType("brand")}>Brand</button>
            </div>
            <input type="text" id={fid("q")} value={query} onChange={(e) => onQuery(e.target.value)}
              placeholder={type === "domain" ? "e.g. cba.com.au" : "e.g. CommBank"} autoComplete="off" />
          </div>
        </div>
        <div className="field f-sm">
          <label htmlFor={fid("second")}>{type === "domain" ? "Brand name (prefilled, editable)" : "Your domain (optional, for link status)"}</label>
          <input type="text" id={fid("second")} value={second} placeholder={type === "domain" ? "e.g. CommBank" : "e.g. cba.com.au"}
            onChange={(e) => { setSecond(e.target.value); edited.current = true; }} />
        </div>
        <div className="field f-sm">
          <label htmlFor={fid("aliases")}>Aliases (optional, comma separated)</label>
          <input type="text" id={fid("aliases")} value={aliases} placeholder="e.g. CBA, Commonwealth Bank" onChange={(e) => setAliases(e.target.value)} />
        </div>
        {!kwMode && <div className="field f-sm">
          <label htmlFor={fid("category")} title="Only keep answers that name your brand next to one of these words. A link to your site always counts. Saved separately for each language.">
            Category words in {m?.language_name ?? "English"} (optional)
          </label>
          <input type="text" id={fid("category")} value={category} placeholder="e.g. health insurance, hospital cover, extras"
            onChange={(e) => setCategory(e.target.value)} />
        </div>}
      </div>
      {kwMode && (
        <div className="row">
          <div className="field" style={{ flex: "1 1 100%" }}>
            <label htmlFor={fid("kwin")}>Keywords that must be in the prompt (up to 5)</label>
            <div className="kwbox">
              {keywords.map((k) => (
                <span className="kwchip" key={k}>{k}
                  <button type="button" aria-label={`Remove ${k}`} onClick={() => setKeywords(keywords.filter((x) => x !== k))}>×</button>
                </span>
              ))}
              {keywords.length < 5 && (
                <input type="text" id={fid("kwin")} value={kwDraft} autoComplete="off"
                  placeholder={keywords.length ? "Add another keyword, press Enter" : "e.g. health insurance, press Enter"}
                  onChange={(e) => (e.target.value.includes(",") ? addKeyword(e.target.value) : setKwDraft(e.target.value))}
                  onBlur={() => addKeyword(kwDraft)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && kwDraft.trim()) { e.preventDefault(); addKeyword(kwDraft); }
                    if (e.key === "Backspace" && !kwDraft && keywords.length) setKeywords(keywords.slice(0, -1));
                  }} />
              )}
            </div>
          </div>
        </div>
      )}
      <div className="row">
        <div className="field" style={{ flex: "0 1 260px" }}>
          <label htmlFor={fid("country")}>Country{markets.length > 0 && <span className="lbl-n"> · {only ? `${offered.length} with ${ENGINES[only].name}` : `${offered.length} markets`}</span>}</label>
          <select id={fid("country")} value={market} onChange={(e) => pickMarket(e.target.value)}>
            {only || !withGpt.length || !googleOnly.length
              ? offered.map((x) => <option key={mkey(x)} value={mkey(x)}>{x.location_name} · {x.language_name}</option>)
              : <>
                  <optgroup label="ChatGPT + Google AI Overviews">
                    {withGpt.map((x) => <option key={mkey(x)} value={mkey(x)}>{x.location_name} · {x.language_name}</option>)}
                  </optgroup>
                  <optgroup label="Google AI Overviews only">
                    {googleOnly.map((x) => <option key={mkey(x)} value={mkey(x)}>{x.location_name} · {x.language_name}</option>)}
                  </optgroup>
                </>}
            {m && !offered.some((x) => mkey(x) === market) && <option value={market}>{m.location_name} · {m.language_name}</option>}
          </select>
          {m?.responses_count ? <small className="mkt-hint" title="AI answers DataForSEO has collected for this country and language">{big(m.responses_count)} AI answers on file</small> : null}
        </div>
        <div className="field">
          <span className="lbl">AI engines</span>
          <div className="engines">
            {(["google", "chat_gpt"] as Engine[]).map((e) => {
              const na = engines.has(e) && dropped.includes(e);
              return (
                <label key={e} className={"eng" + (na ? " na" : "")}
                  title={na ? `${ENGINES[e].long} has no data for ${m?.location_name}. Untick ${ENGINES[e].name === "ChatGPT" ? "Google AI Overviews" : "ChatGPT"} to see only the markets that have it.`
                    : e === "chat_gpt" ? `ChatGPT data covers ${gptCount} country/language pairs` : ""}>
                  <input type="checkbox" checked={engines.has(e)} onChange={() => toggle(e)} />
                  <span className={"eb " + ENGINES[e].cls}>{ENGINES[e].icon}</span> {ENGINES[e].long}
                  {na ? <small>not in {m?.location_name}</small> : e === "chat_gpt" && gptCount > 0 && <small>{gptCount} markets</small>}
                </label>
              );
            })}
          </div>
        </div>
        <div className="field">
          <span className="lbl">Prompts</span>
          <div className="seg" role="group" aria-label="Prompt length">
            <button type="button" aria-pressed={length === "long"} onClick={() => setLength("long")} title={`Questions with ${minLen} or more ${unit}`}>Long-tail {minLen}+ {unit === "characters" ? "chars" : "words"}</button>
            <button type="button" aria-pressed={length === "short"} onClick={() => setLength("short")} title={`Questions with 1 to ${minLen - 1} ${unit}`}>Short 1–{minLen - 1}</button>
          </div>
        </div>
        <div className="field" style={{ flex: "0 0 auto" }}>
          <label htmlFor={fid("limit")}>{kwMode ? "Per keyword" : "How many"}</label>
          <select id={fid("limit")} value={limit} onChange={(e) => setLimit(+e.target.value)}>
            {[...new Set([15, 25, 50, 100, limit])].sort((a, b) => a - b).map((n) => <option key={n} value={n}>{n} prompts</option>)}
          </select>
        </div>
        <span className="spacer" />
        <button className="btn" type="submit" disabled={!canRun}>
          {busy ? "Checking…" : "Check"} {estimate != null && !busy && <span className="cost">~{money(estimate)}</span>}
        </button>
      </div>
      {note && <div className="mkt-note" role="status">{note}</div>}
      <div className="estline">
        {!chosen.length ? <b>Pick at least one AI engine.</b> : kwMode && !input.keywords?.length ? <b>Add at least one keyword.</b> : (
          <>
            {dropped.length > 0 && chosen.length > 0 && <span><b>{dropped.map((e) => ENGINES[e].long).join(", ")}</b> has no data for {m?.location_name}, so this check uses {chosen.map((e) => ENGINES[e].long).join(" + ")} only.</span>}
            <span><span className="gdot" />Estimated cost <b>{estimate != null ? `~${money(estimate)}` : "…"}</b> (free if cached)</span>
            {kwMode
              ? <span>One call per keyword: <b>{input.keywords!.length} × {limit} {length === "long" ? `long-tail (${minLen}+ ${unit})` : length === "short" ? `short (1–${minLen - 1} ${unit})` : ""} prompts</b>. You get every top prompt containing the keyword, <b>whether or not your brand is in the answer</b>. Cached for {ttl} days.</span>
              : <span>Up to <b>{limit} {length === "long" ? `long-tail prompts (${minLen}+ ${unit})` : length === "short" ? `short prompts (1–${minLen - 1} ${unit})` : "prompts"}</b> that mention you, sorted by AI search volume. Re-running within {ttl} days is free (cached).</span>}
          </>
        )}
      </div>
    </form>
  );
}
