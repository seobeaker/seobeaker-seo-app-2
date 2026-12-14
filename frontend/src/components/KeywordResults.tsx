import { useEffect, useMemo, useState } from "react";
import { ENGINES, money, seenOk, sortRows, ymd, type SeenWithin, type SortBy } from "../lib/lib";
import { LastSeen, LastSeenHead, SeenIn } from "./LastSeen";
import type { Engine, KeywordResult, KeywordRow, YouStatus } from "../types";

interface Props {
  result: KeywordResult;
  brand: string;
  onOpen: (r: KeywordRow) => void;
  onRefresh: () => void;
  refreshCost: number | null;
}

export const YOU: Record<YouStatus, string> = {
  linked: "Named + linked",
  named: "Named, no link",
  linked_not_named: "Linked, not named",
  missing: "Not mentioned",
};

type F = "all" | "gaps" | "named" | "linked";
const isNamed = (r: KeywordRow) => r.you === "linked" || r.you === "named";
const isLinked = (r: KeywordRow) => r.you === "linked" || r.you === "linked_not_named";
const pct = (v: number | null) => (v == null ? "—" : `${Math.round(v)}%`);
const escRx = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

const HEAD = ["Keyword", "#", "Prompt", "Engine", "Your brand", "Gap", "Brands named", "AI search volume", "Your best rank", "First seen", "Last seen"];
function cells(kw: string, r: KeywordRow): (string | number)[] {
  return [kw, r.n, r.question, ENGINES[r.platform].long, YOU[r.you], r.gap ? "yes" : "", r.competitors.join(", "),
    r.ai_search_volume, r.best_source_rank ?? "", ymd(r.first_seen), ymd(r.last_seen)];
}

export default function KeywordResults({ result, brand, onOpen, onRefresh, refreshCost }: Props) {
  const [kw, setKw] = useState(result.keywords[0]?.keyword ?? "");
  const [filter, setFilter] = useState<F>("all");
  const [note, setNote] = useState("");
  const [seen, setSeen] = useState<SeenWithin>("any");
  const [sort, setSort] = useState<SortBy>("volume");
  useEffect(() => { setKw(result.keywords[0]?.keyword ?? ""); setFilter("all"); }, [result]);

  const part = result.keywords.find((k) => k.keyword === kw) ?? result.keywords[0];
  const rx = useMemo(() => (part ? new RegExp(`(${part.keyword.split(/\s+/).map(escRx).join("\\s+")})`, "i") : null), [part]);
  if (!part) return <section className="panel empty2">No keywords in this check.</section>;
  const s = part.summary;
  const engines = [...new Set(part.rows.map((r) => r.platform))] as Engine[];
  const rows = sortRows(part.rows.filter((r) => (filter === "all" || (filter === "gaps" && r.gap) || (filter === "named" && isNamed(r)) || (filter === "linked" && isLinked(r)))
    && seenOk(r.last_seen, seen)), sort);
  const maxSov = s.share_of_voice[0]?.answers || 1;

  const tsv = () => [HEAD, ...rows.map((r) => cells(part.keyword, r))].map((c) => c.map((x) => String(x).replace(/[\t\n]/g, " ")).join("\t")).join("\n");
  const copy = async () => {
    try { await navigator.clipboard.writeText(tsv()); setNote("Copied. Paste into Excel or Sheets."); }
    catch { setNote("Your browser blocked copying. Use Export CSV instead."); }
  };
  const csv = () => {
    const all = result.keywords.flatMap((k) => k.rows.map((r) => cells(k.keyword, r)));
    const body = [HEAD, ...all].map((c) => c.map((x) => { const v = String(x); return /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v; }).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob(["﻿" + body], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `ai-keyword-visibility-${(result.params.domain || result.params.brand).replace(/[^a-z0-9]+/gi, "-")}-${result.params.location_name.replace(/\s+/g, "-")}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <div className="layout">
      <aside className="side">
        <section className="panel" aria-label="Keywords">
          <h3>Keywords</h3>
          <ul className="klist">
            {result.keywords.map((k) => {
              const v = k.summary.visibility ?? 0;
              return (
                <li key={k.keyword}>
                  <button type="button" aria-pressed={k.keyword === part.keyword} onClick={() => { setKw(k.keyword); setFilter("all"); }}>
                    <span className="kn">{k.keyword}</span><span className="kp">{pct(k.summary.visibility)}</span>
                    <span className="kb"><i style={{ width: `${v}%` }} /></span>
                    <small>{k.summary.total} prompts · {k.summary.total_ai_search_volume.toLocaleString()} AI volume · {k.summary.gaps} gaps</small>
                  </button>
                </li>
              );
            })}
          </ul>
          <p className="hint">% = share of the keyword's AI answers that name {brand}.</p>
        </section>
        <section className="panel" aria-label="Share of voice">
          <h3>Share of voice</h3>
          {s.share_of_voice.length ? (
            <ul className="sov">
              {s.share_of_voice.slice(0, 8).map((b) => (
                <li key={b.name + b.you} className={b.you ? "me" : ""}>
                  <span title={b.name}>{b.you ? `${b.name} (you)` : b.name}</span><span className="p">{Math.round(b.share)}%</span>
                  <i className="b" style={{ width: `${(b.answers / maxSov) * 100}%` }} />
                </li>
              ))}
            </ul>
          ) : <p className="hint" style={{ margin: 0 }}>No brands were named in these answers.</p>}
          <p className="hint">
            {s.your_rank ? <>{brand} is <b>#{s.your_rank}</b> of {s.brands_named} brands named for “{part.keyword}”.</> : <>{brand} isn't named for “{part.keyword}”.</>}
            {" "}Share = % of answers that name the brand or cite its site.
          </p>
        </section>
      </aside>

      <section className="panel" style={{ overflow: "hidden" }} aria-label={`Prompts for ${part.keyword}`}>
        <div className="stats">
          <div className="stat"><small>Prompts</small><b>{s.total}</b></div>
          <div className="stat"><small>AI search volume</small><b>{s.total_ai_search_volume.toLocaleString()}</b></div>
          <div className="stat"><small>{brand} visibility</small><b className="blue">{pct(s.visibility)}</b></div>
          <div className="stat"><small>Cited (linked)</small><b>{pct(s.cited_rate)}</b></div>
          <div className="stat"><small>★ Gaps</small><b className="gap">{s.gaps}</b></div>
          <div className="acts2">
            <button className="btn ghost" type="button" onClick={copy}>Copy table</button>
            <button className="btn ghost" type="button" onClick={csv} title="All keywords in one file">Export CSV</button>
            <button className="btn ghost" type="button" onClick={onRefresh} title="Fetch new data from DataForSEO">
              Refresh{refreshCost ? ` ~${money(refreshCost)}` : ""}
            </button>
          </div>
        </div>
        <div className="subbar">
          <div className="fseg" role="group" aria-label="Filter prompts">
            {([["all", `All ${s.total}`], ["gaps", `★ Gaps ${s.gaps}`], ["named", `Named ${s.named}`], ["linked", `Linked ${s.linked}`]] as [F, string][]).map(([k, l]) => (
              <button key={k} type="button" className={k === "gaps" ? "gapb" : ""} aria-pressed={filter === k} onClick={() => setFilter(k)}>{l}</button>
            ))}
          </div>
          <SeenIn rows={part.rows} value={seen} onChange={setSeen} />
          <span>Gap = another brand is named and {brand} isn't · <b>{s.gap_volume.toLocaleString()}</b> AI searches / month</span>
          {note && <span role="status">{note}</span>}
        </div>
        <div className="tablewrap">
          <table className="kt">
            <thead><tr>
              <th>#</th><th>Prompt</th>{engines.length > 1 && <th>Engine</th>}<th>{brand} in the answer</th>
              <th>Brands the AI named</th><th className="num">AI search volume</th><LastSeenHead sort={sort} onSort={setSort} /><th className="num">Your rank</th>
            </tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.platform + r.question} tabIndex={0} onClick={() => onOpen(r)} onKeyDown={(e) => { if (e.key === "Enter") onOpen(r); }}>
                  <td style={{ color: "var(--muted)" }}>{r.n}</td>
                  <td className="q">{rx ? r.question.split(rx).map((t, i) => (i % 2 ? <span key={i} className="hlk">{t}</span> : t)) : r.question}</td>
                  {engines.length > 1 && <td><span className={"eb " + ENGINES[r.platform].cls}>{ENGINES[r.platform].icon} {ENGINES[r.platform].name}</span></td>}
                  <td><span className={"st " + (r.gap ? "gap" : r.you)}>{r.gap ? "★ " : ""}{YOU[r.you]}</span></td>
                  <td className="along">{r.competitors.length ? r.competitors.join(", ") : <span style={{ color: "var(--muted)" }}>none</span>}</td>
                  <td className="num">{r.ai_search_volume.toLocaleString()}</td>
                  <td><LastSeen last={r.last_seen} first={r.first_seen} /></td>
                  <td className="num">{r.best_source_rank ? `#${r.best_source_rank}` : <span style={{ color: "var(--muted)" }}>–</span>}</td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={8} className="empty2">No prompts match this filter.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
