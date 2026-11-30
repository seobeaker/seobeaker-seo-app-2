import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import HistoryView from "./components/HistoryView";
import MentionDrawer from "./components/MentionDrawer";
import MentionsTable from "./components/MentionsTable";
import PastSearches from "./components/PastSearches";
import SearchPanel from "./components/SearchPanel";
import SummaryCards from "./components/SummaryCards";
import { brandRegex, dateTime, ENGINES, lengthLabel, money } from "./lib/lib";
import type { HistoryResult, Market, MentionsResult, Row, SearchInput, Usage } from "./types";

const BLANK: SearchInput = {
  query: "", query_type: "domain", brand_name: "", brand_domain: "", aliases: [], category_words: [],
  location_code: 2036, language_code: "en", engines: ["google", "chat_gpt"], prompt_length: "long", limit: 15,
};

export default function App() {
  const [health, setHealth] = useState<{ mock: boolean; credentials_set: boolean; prompts_limit: number; cache_ttl_days: number; long_tail_min_words: number } | null>(null);
  const [markets, setMarkets] = useState<Market[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [initial, setInitial] = useState<SearchInput>(BLANK);
  const [last, setLast] = useState<SearchInput | null>(null);
  const [result, setResult] = useState<MentionsResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState<"current" | "history">("current");
  const [hist, setHist] = useState<HistoryResult | null>(null);
  const [histBusy, setHistBusy] = useState(false);
  const [histErr, setHistErr] = useState("");
  const [histEst, setHistEst] = useState<number | null>(null);
  const [open, setOpen] = useState<Row | null>(null);
  const [past, setPast] = useState(false);
  const [src, setSrc] = useState<string | null>(null);

  const refreshUsage = useCallback(() => { api.usage().then(setUsage).catch(() => {}); }, []);

  useEffect(() => {
    api.health().then(setHealth).catch(() => {});
    refreshUsage();
    api.markets().then((m) => {
      setMarkets(m.markets);
      // Both engines stay ticked; the panel greys out any the country doesn't have.
      api.health().then((h) => setInitial((i) => ({ ...i, limit: h.prompts_limit }))).catch(() => {});
      if (m.default) setInitial((i) => ({ ...i, location_code: m.default!.location_code, language_code: m.default!.language_code }));
    }).catch((e) => setError(`Couldn't load the country list: ${e.message}`));
  }, [refreshUsage]);

  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(null); setPast(false); } };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);

  const run = async (p: SearchInput) => {
    setBusy(true); setError("");
    try {
      const r = await api.mentions(p);
      setResult(r); setLast(p); setSrc(null); setHist(null); setHistErr(""); setView("current");
      api.estimate(p).then((e) => setHistEst(e.history_estimate_usd)).catch(() => {});
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false); refreshUsage();
    }
  };

  const openSaved = async (id: number) => {
    setPast(false); setError("");
    try {
      const r = await api.search(id);
      const p = r.params;
      const input: SearchInput = {
        query: p.query_type === "domain" ? p.domain : p.brand, query_type: p.query_type,
        brand_name: p.query_type === "domain" ? p.brand : "", brand_domain: p.query_type === "brand" ? p.domain : "",
        aliases: p.aliases, category_words: p.category_words ?? [], location_code: p.location_code, language_code: p.language_code, engines: p.engines,
        prompt_length: p.prompt_length ?? "any", limit: p.limit ?? r.rows.length ?? 15,
      };
      setInitial(input); setLast(input); setResult(r); setSrc(null); setHist(null); setView("current");
      api.estimate(input).then((e) => setHistEst(e.history_estimate_usd)).catch(() => {});
    } catch (e) { setError((e as Error).message); }
  };

  const loadHistory = async () => {
    if (!last) return;
    setHistBusy(true); setHistErr("");
    try { setHist(await api.history(last)); }
    catch (e) { setHistErr((e as Error).message); }
    finally { setHistBusy(false); refreshUsage(); }
  };

  const p = result?.params;
  const rx = useMemo(() => (p ? brandRegex(p.brand, p.aliases, p.domain) : null), [p]);
  const refreshCost = result ? (result.saved_cost ?? result.cost) || null : null;
  const spentPct = usage && usage.cap_usd > 0 ? Math.min(100, (usage.spent_today_usd / usage.cap_usd) * 100) : 0;

  return (
    <>
      <header className="bar"><div className="wrap">
        <div className="logo">
          <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10" fill="var(--accent-soft)" /><path d="M7 13.5l3 3 7-8" stroke="var(--accent)" strokeWidth="2.2" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
          AI Brand Visibility
        </div>
        {health?.mock && <span className="pill mock" title="DATAFORSEO_MOCK=true: sample data, no API cost">Mock mode · sample data</span>}
        {health && !health.mock && !health.credentials_set && <span className="pill mock">DataForSEO credentials missing in .env</span>}
        <span className="spacer" />
        <button className="btn ghost" type="button" style={{ padding: "6px 12px" }} onClick={() => setPast(true)}>🕘 Past searches</button>
        {usage && (
          <span className="spend">
            Today <b style={{ color: "var(--fg)", fontFamily: "var(--f-mono)" }}>{money(usage.spent_today_usd)}</b>
            {usage.cap_usd > 0 && <> of {money(usage.cap_usd)} <span className="meter"><i style={{ width: `${spentPct}%` }} /></span></>}
          </span>
        )}
      </div></header>

      <div className="wrap"><main>
        <SearchPanel markets={markets} initial={initial} busy={busy}
          minWords={health?.long_tail_min_words ?? 4}
          ttl={health?.cache_ttl_days ?? 7} onRun={run} />

        {error && <div className="err" role="alert">{error}</div>}

        {!result && !busy && (
          <section className="panel" style={{ padding: 24 }}>
            <h2 style={{ fontFamily: "var(--f-display)", margin: "0 0 6px" }}>See where AI talks about your brand</h2>
            <p className="hint" style={{ margin: 0, maxWidth: "65ch" }}>
              Enter your domain (for example <b>cba.com.au</b>) and check the brand name, pick a country and the AI engines, then press
              Run. You'll get the top prompts that mention you, whether each one is a <b>Branded</b> or <b>Discovery</b> prompt, whether
              the AI <b>linked</b> to you, who you were mentioned alongside, and where the demand is. Past searches reopen for free.
            </p>
          </section>
        )}

        {result && p && (
          <div className={busy ? "loading" : ""} style={{ display: "grid", gap: 18 }}>
            <div className="viewbar">
              <h2>{p.query_type === "domain" ? p.domain : p.brand} in AI answers</h2>
              <span className="meta">
                {p.location_name} · {p.engines.map((e) => ENGINES[e].long).join(" + ")} ·{" "}
                {lengthLabel(p.prompt_length ?? "any", health?.long_tail_min_words ?? 4)} ·{" "}
                {result.saved_cost !== undefined ? `saved search from ${dateTime(result.created_at)} · reopened free`
                  : result.cached ? `from cache (free) · data from ${result.fetched_at ? dateTime(result.fetched_at) : "—"}`
                  : `cost ${money(result.cost)}`}
              </span>
              <span className="spacer" />
              <div className="seg" role="group" aria-label="View">
                <button type="button" aria-pressed={view === "current"} onClick={() => setView("current")}>Current</button>
                <button type="button" aria-pressed={view === "history"} onClick={() => setView("history")}>Historical</button>
              </div>
            </div>

            {result.summary.brand_name_hint && (
              <div className="err">Your domain is cited, but “{p.brand}” never appears in the answers. The brand name may be wrong: check it or add an alias, then run again.</div>
            )}

            {view === "current" ? (
              <>
                <SummaryCards s={result.summary} engines={p.engines} hasDomain={!!p.domain} src={src} onSrc={setSrc} />
                <MentionsTable rows={result.rows} engines={p.engines} hasDomain={!!p.domain} src={src} onSrc={setSrc}
                  hidden={result.summary.hidden_unrelated}
                  onOpen={setOpen} onRefresh={() => last && run({ ...last, refresh: true })} refreshCost={refreshCost}
                  fileName={`ai-mentions-${(p.domain || p.brand).replace(/[^a-z0-9]+/gi, "-")}-${p.location_name.replace(/\s+/g, "-")}.csv`} />
              </>
            ) : (
              <HistoryView data={hist} loading={histBusy} error={histErr} estimate={histEst} onLoad={loadHistory} />
            )}
          </div>
        )}
      </main></div>

      {open && p && <MentionDrawer row={open} brand={p.brand} rx={rx} onClose={() => setOpen(null)} />}
      {past && <PastSearches markets={markets} currentId={result?.id ?? null} onOpen={openSaved} onClose={() => setPast(false)} />}
    </>
  );
}
