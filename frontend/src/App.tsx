import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import HistoryView from "./components/HistoryView";
import KeywordResults from "./components/KeywordResults";
import MentionDrawer from "./components/MentionDrawer";
import MentionsTable from "./components/MentionsTable";
import PastChecks from "./components/PastChecks";
import SearchPanel from "./components/SearchPanel";
import SummaryCards from "./components/SummaryCards";
import { brandRegex, dateTime, ENGINES, lengthLabel, money } from "./lib/lib";
import type { Health, HistoryResult, KeywordResult, Market, MentionsResult, Params, Row, SearchInput, Usage } from "./types";

type View = "mentions" | "keyword" | "past";
type Theme = "light" | "dark";

const BLANK: SearchInput = {
  query: "", query_type: "domain", brand_name: "", brand_domain: "", aliases: [], category_words: [],
  location_code: 2036, language_code: "en", engines: ["google", "chat_gpt"], prompt_length: "long", limit: 15,
};
const THEME_KEY = "ai-vis-theme";
const VIEW_NAMES: Record<View, string> = { mentions: "Brand mentions", keyword: "Keyword visibility", past: "Past checks" };

function initialTheme(): Theme {
  try {
    const t = localStorage.getItem(THEME_KEY);
    if (t === "light" || t === "dark") return t;
  } catch { /* private mode */ }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function initialView(): View {
  const h = window.location.hash.replace("#", "");
  return h === "keyword" || h === "past" ? h : "mentions";
}

/** Saved params back into the form's input. */
function toInput(p: Params & { keywords?: string[] }, fallbackLimit: number): SearchInput {
  return {
    query: p.query_type === "domain" ? p.domain : p.brand, query_type: p.query_type,
    brand_name: p.query_type === "domain" ? p.brand : "", brand_domain: p.query_type === "brand" ? p.domain : "",
    aliases: p.aliases, category_words: p.category_words ?? [], location_code: p.location_code, language_code: p.language_code,
    engines: p.engines, prompt_length: p.prompt_length ?? "any", limit: p.limit ?? fallbackLimit,
    ...(p.keywords ? { keywords: p.keywords } : {}),
  };
}

const Icon = {
  logo: <svg className="i" style={{ width: 28, height: 28 }} viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l1.8 4.6L18.5 9l-4.7 1.4L12 15l-1.8-4.6L5.5 9l4.7-1.4z" /><path d="M18 15l.9 2.1L21 18l-2.1.9L18 21l-.9-2.1L15 18l2.1-.9z" /></svg>,
  mentions: <svg className="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z" /><path d="M8 9.5h8M8 12.5h5" /></svg>,
  keyword: <svg className="i" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5M8 11h6M11 8v6" /></svg>,
  past: <svg className="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></svg>,
  sun: <svg className="i" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>,
};

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [markets, setMarkets] = useState<Market[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [view, setViewState] = useState<View>(initialView);
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<{ row: Row; brand: string; rx: RegExp | null } | null>(null);

  // Brand mentions
  const [initial, setInitial] = useState<SearchInput>(BLANK);
  const [last, setLast] = useState<SearchInput | null>(null);
  const [result, setResult] = useState<MentionsResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<"current" | "history">("current");
  const [hist, setHist] = useState<HistoryResult | null>(null);
  const [histBusy, setHistBusy] = useState(false);
  const [histErr, setHistErr] = useState("");
  const [histEst, setHistEst] = useState<number | null>(null);
  const [src, setSrc] = useState<string | null>(null);

  // Keyword visibility
  const [kInitial, setKInitial] = useState<SearchInput>({ ...BLANK, limit: 25, keywords: [] });
  const [kLast, setKLast] = useState<SearchInput | null>(null);
  const [kResult, setKResult] = useState<KeywordResult | null>(null);
  const [kBusy, setKBusy] = useState(false);

  const setView = (v: View) => {
    setViewState(v); setError("");
    window.history.replaceState(null, "", `#${v}`);
    window.scrollTo(0, 0);
  };

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem(THEME_KEY, theme); } catch { /* ignore */ }
  }, [theme]);

  const refreshUsage = useCallback(() => { api.usage().then(setUsage).catch(() => {}); }, []);

  useEffect(() => {
    api.health().then((h) => {
      setHealth(h);
      setInitial((i) => ({ ...i, limit: h.prompts_limit }));
    }).catch(() => {});
    refreshUsage();
    api.markets().then((m) => {
      setMarkets(m.markets);
      // Both engines stay ticked; the country list only offers markets that have the ticked engines.
      if (m.default) {
        const loc = { location_code: m.default.location_code, language_code: m.default.language_code };
        setInitial((i) => ({ ...i, ...loc }));
        setKInitial((i) => ({ ...i, ...loc }));
      }
    }).catch((e) => setError(`Couldn't load the country list: ${e.message}`));
  }, [refreshUsage]);

  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(null); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);

  const run = async (p: SearchInput) => {
    setBusy(true); setError("");
    try {
      const r = await api.mentions(p);
      setResult(r); setLast(p); setInitial({ ...p, refresh: undefined }); setSrc(null); setHist(null); setHistErr(""); setTab("current");
      api.estimate(p).then((e) => setHistEst(e.history_estimate_usd)).catch(() => {});
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false); refreshUsage();
    }
  };

  const runKeyword = async (p: SearchInput) => {
    setKBusy(true); setError("");
    try {
      setKResult(await api.keywordVisibility(p)); setKLast(p);
      setKInitial({ ...p, refresh: undefined }); // the form keeps its values when you switch screens
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setKBusy(false); refreshUsage();
    }
  };

  /** Open a saved check for free; with rerun, run it again (free while still cached). */
  const openSaved = async (id: number, rerun = false) => {
    setError("");
    try {
      const r = await api.search(id);
      if (r.kind === "keyword") {
        const input = toInput(r.params, 25);
        setKInitial(input); setKLast(input); setView("keyword");
        if (rerun) await runKeyword(input); else setKResult(r);
      } else {
        const input = toInput(r.params, r.rows.length || 15);
        setInitial(input); setLast(input); setSrc(null); setHist(null); setTab("current"); setView("mentions");
        if (rerun) await run(input);
        else {
          setResult(r);
          api.estimate(input).then((e) => setHistEst(e.history_estimate_usd)).catch(() => {});
        }
      }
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
  const kp = kResult?.params;
  const krx = useMemo(() => (kp ? brandRegex(kp.brand, kp.aliases, kp.domain) : null), [kp]);
  const minWords = health?.long_tail_min_words ?? 4;
  const ttl = health?.cache_ttl_days ?? 7;
  const minChars = health?.long_tail_min_chars ?? 12;
  const spaceless = health?.spaceless_languages ?? ["ja", "zh", "th"];
  const lenLabel = (q: Params) => spaceless.includes(q.language_code)
    ? lengthLabel(q.prompt_length ?? "any", minChars, "characters") : lengthLabel(q.prompt_length ?? "any", minWords);

  const banner = (r: { created_at: string; saved_cost?: number; label?: string; params: Params }, onRefresh: () => void) =>
    r.saved_cost !== undefined && (
      <div className="banner" role="status">
        <b>Past check from {dateTime(r.created_at)}</b>
        {r.label && r.label !== r.params.domain && r.label !== r.params.brand && <span>“{r.label}”</span>}
        <span>DataForSEO LLM Mentions · cost {money(r.saved_cost)} then</span>
        <span>Opening this was free.</span>
        <span className="r"><button className="btn ghost" type="button" onClick={onRefresh}>Fetch fresh data</button>
          <button className="btn ghost" type="button" onClick={() => setView("past")}>All past checks</button></span>
      </div>
    );

  return (
    <>
      <nav className="rail" aria-label="Main">
        <div className="logo" title="AI Visibility Lab">{Icon.logo}</div>
        {(["mentions", "keyword", "past"] as View[]).map((v) => (
          <button key={v} type="button" className={"ic" + (view === v ? " on" : "")} aria-current={view === v ? "page" : undefined}
            aria-label={VIEW_NAMES[v]} data-tip={VIEW_NAMES[v]} onClick={() => setView(v)}>{Icon[v]}</button>
        ))}
        <span className="grow" />
        {/* Same sun icon as seo-app-1, in both themes */}
        <button type="button" className="ic" aria-label="Switch light or dark theme" title="Light / dark"
          onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>{Icon.sun}</button>
        <div className="avatar" aria-hidden="true">D</div>
      </nav>

      <div className="shell">
        <header className="top">
          <div className="brandname">AI VISIBILITY LAB<span className="hide-sm">{VIEW_NAMES[view]}</span></div>
          <div className="r">
            {health?.mock && <span className="tchip mock" title="DATAFORSEO_MOCK=true: sample data, no API cost">Sample data mode</span>}
            {health && !health.mock && !health.credentials_set && <span className="tchip mock">DataForSEO credentials missing in .env</span>}
            {usage && (
              <span className="tchip">Today <b>{money(usage.spent_today_usd)}</b>{usage.cap_usd > 0 && <> / {money(usage.cap_usd)} cap</>}</span>
            )}
          </div>
        </header>

        <main className="page">
          {error && <div className="err" role="alert">{error}</div>}

          {/* Both check screens stay mounted, so a half-filled form survives switching screens. */}
          <div className="view" hidden={view !== "mentions"}>
              {result && banner(result, () => last && run({ ...last, refresh: true }))}
              <SearchPanel markets={markets} initial={initial} busy={busy} minWords={minWords} minChars={minChars} spaceless={spaceless} ttl={ttl} onRun={run} />

              {!result && !busy && (
                <section className="panel hero">
                  <h2 style={{ margin: 0, fontSize: 20 }}>See where AI talks about your brand</h2>
                  <p className="lede">
                    Enter your domain (for example <b>cba.com.au</b>) and check the brand name, pick a country and the AI engines, then press
                    Check. You'll get the top prompts that mention you, whether each one is a <b>Branded</b> or <b>Discovery</b> prompt, whether
                    the AI <b>linked</b> to you, who you were mentioned alongside, and where the demand is. Every check is saved in Past checks.
                  </p>
                </section>
              )}

              {result && p && (
                <div className={busy ? "loading" : ""} style={{ display: "grid", gap: 18 }}>
                  <div className="viewbar">
                    <h2>{p.query_type === "domain" ? p.domain : p.brand} in AI answers</h2>
                    <span className="meta">
                      {p.location_name} · {p.engines.map((e) => ENGINES[e].long).join(" + ")} · {lenLabel(p)} ·{" "}
                      {result.saved_cost !== undefined ? "saved check, reopened free"
                        : result.cached ? `from cache (free) · data from ${result.fetched_at ? dateTime(result.fetched_at) : "—"}`
                        : `cost ${money(result.cost)}`}
                    </span>
                    <span className="spacer" />
                    <div className="seg" role="group" aria-label="View">
                      <button type="button" aria-pressed={tab === "current"} onClick={() => setTab("current")}>Current</button>
                      <button type="button" aria-pressed={tab === "history"} onClick={() => setTab("history")}>Historical</button>
                    </div>
                  </div>

                  {result.summary.brand_name_hint && (
                    <div className="err">Your domain is cited, but “{p.brand}” never appears in the answers. The brand name may be wrong: check it or add an alias, then run again.</div>
                  )}

                  {tab === "current" ? (
                    <>
                      <SummaryCards s={result.summary} engines={p.engines} hasDomain={!!p.domain} src={src} onSrc={setSrc} />
                      <MentionsTable rows={result.rows} engines={p.engines} hasDomain={!!p.domain} src={src} onSrc={setSrc}
                        hidden={result.summary.hidden_unrelated}
                        onOpen={(row) => setOpen({ row, brand: p.brand, rx })} onRefresh={() => last && run({ ...last, refresh: true })}
                        refreshCost={(result.saved_cost ?? result.cost) || null}
                        fileName={`ai-mentions-${(p.domain || p.brand).replace(/[^a-z0-9]+/gi, "-")}-${p.location_name.replace(/\s+/g, "-")}.csv`} />
                    </>
                  ) : (
                    <HistoryView data={hist} loading={histBusy} error={histErr} estimate={histEst} onLoad={loadHistory} />
                  )}
                </div>
              )}
          </div>

          <div className="view" hidden={view !== "keyword"}>
              {kResult && banner(kResult, () => kLast && runKeyword({ ...kLast, refresh: true }))}
              <SearchPanel mode="keyword" markets={markets} initial={kInitial} busy={kBusy} minWords={minWords} minChars={minChars} spaceless={spaceless} ttl={ttl} onRun={runKeyword} />

              {!kResult && !kBusy && (
                <section className="panel hero">
                  <h2 style={{ margin: 0, fontSize: 20 }}>How visible are you for a topic?</h2>
                  <p className="lede">
                    Add up to 5 keywords, such as <b>health insurance</b>. For each one you get the top AI prompts that contain it,
                    <b> whether or not your brand is in the answer</b>, so you see your share of the topic: how often AI names you, how often it
                    links to you, which competitors it names instead, and the <b>gaps</b> where a competitor is named and you aren't.
                  </p>
                </section>
              )}

              {kResult && kp && (
                <div className={kBusy ? "loading" : ""} style={{ display: "grid", gap: 18 }}>
                  <div className="viewbar">
                    <h2>{kp.query_type === "domain" ? kp.domain : kp.brand} · keyword visibility</h2>
                    <span className="meta">
                      {kp.location_name} · {kp.engines.map((e) => ENGINES[e].long).join(" + ")} · {lenLabel(kp)} ·{" "}
                      {kResult.saved_cost !== undefined ? "saved check, reopened free"
                        : kResult.cached ? "from cache (free)" : `cost ${money(kResult.cost)}`}
                      {kResult.summary.visibility != null && <> · named in <b>{Math.round(kResult.summary.visibility)}%</b> of {kResult.summary.total} answers overall</>}
                    </span>
                  </div>
                  <KeywordResults result={kResult} brand={kp.brand || "your brand"}
                    onOpen={(row) => setOpen({ row, brand: kp.brand, rx: krx })}
                    onRefresh={() => kLast && runKeyword({ ...kLast, refresh: true })}
                    refreshCost={(kResult.saved_cost ?? kResult.cost) || null} />
                </div>
              )}
          </div>

          {view === "past" && (
            <PastChecks markets={markets} currentId={null} ttl={ttl}
              onOpen={(id) => openSaved(id)} onRefresh={(id) => openSaved(id, true)} />
          )}
        </main>
      </div>

      {open && <MentionDrawer row={open.row} brand={open.brand} rx={open.rx} onClose={() => setOpen(null)} />}
    </>
  );
}
