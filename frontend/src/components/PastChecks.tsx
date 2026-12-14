import { Fragment, useEffect, useState } from "react";
import { api } from "../api";
import { ENGINES, LINK, money } from "../lib/lib";
import type { CheckKind, Compare, KeywordCompare, Market, PastSearch } from "../types";

interface Props {
  markets: Market[];
  currentId: number | null;
  onOpen: (id: number) => void;
  onRefresh: (id: number) => void;
  ttl: number;
}

const Star = () => (
  <svg className="i sm" viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z" /></svg>
);

function ago(iso: string): string {
  const d = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  return d <= 0 ? "today" : d === 1 ? "yesterday" : d < 30 ? `${d} days ago` : d < 60 ? "1 month ago" : `${Math.floor(d / 30)} months ago`;
}
const day = (iso: string) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
const sign = (v: number | null | undefined, unit = "") => (v == null ? "—" : `${v > 0 ? "+" : ""}${v.toLocaleString()}${unit}`);
const cls = (v: number | null | undefined) => (v == null || v === 0 ? "" : v > 0 ? "up" : "down");

/** The previous run of the same check: same kind, brand/domain label and country. */
function previous(list: PastSearch[], p: PastSearch): PastSearch | undefined {
  return list.filter((x) => x.id < p.id && x.kind === p.kind && x.location_code === p.location_code
    && (x.domain || x.brand) === (p.domain || p.brand)).sort((a, b) => b.id - a.id)[0];
}

export default function PastChecks({ markets, currentId, onOpen, onRefresh, ttl }: Props) {
  const [q, setQ] = useState("");
  const [kind, setKind] = useState<CheckKind | "">("");
  const [loc, setLoc] = useState(0);
  const [pinnedOnly, setPinnedOnly] = useState(false);
  const [all, setAll] = useState<PastSearch[]>([]);
  const [list, setList] = useState<PastSearch[]>([]);
  const [err, setErr] = useState("");
  const [renaming, setRenaming] = useState<{ id: number; label: string } | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [cmp, setCmp] = useState<{ id: number; data: Compare | KeywordCompare } | null>(null);

  const load = () => {
    api.searches({ q, kind, location_code: loc || undefined, pinned: pinnedOnly }).then(setList).catch((e) => setErr(String(e.message || e)));
    api.searches().then(setAll).catch(() => {});
  };
  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t); /* eslint-disable-next-line */ }, [q, kind, loc, pinnedOnly]);

  const countries = [...new Map(markets.map((m) => [m.location_code, m.location_name])).entries()];
  const spent = list.reduce((a, p) => a + p.cost, 0);

  const pin = async (p: PastSearch) => { await api.updateSearch(p.id, { pinned: !p.pinned }); load(); };
  const rename = async () => {
    if (!renaming) return;
    await api.updateSearch(renaming.id, { label: renaming.label });
    setRenaming(null); load();
  };
  const del = async (id: number) => { await api.deleteSearch(id); setDeleting(null); if (cmp?.id === id) setCmp(null); load(); };
  const compare = async (p: PastSearch) => {
    const prev = previous(all, p);
    if (!prev) return;
    if (cmp?.id === p.id) { setCmp(null); return; }
    try { setCmp({ id: p.id, data: await api.compare(p.id, prev.id) }); } catch (e) { setErr(String((e as Error).message)); }
  };

  return (
    <>
      <section className="panel hero">
        <p className="eyebrow">Past checks</p>
        <h1>Every check is saved</h1>
        <p className="lede">
          Open any check exactly as it was, with no new DataForSEO call and no cost. Refresh fetches new data at today's price
          (free if the same check ran in the last {ttl} days) and keeps the old results, so you can compare runs.
        </p>
        <div className="pform">
          <div className="field"><label htmlFor="pq">Search</label>
            <input type="text" id="pq" value={q} placeholder="Brand, domain, keyword or label" onChange={(e) => setQ(e.target.value)} /></div>
          <div className="field"><label htmlFor="pk">Type</label>
            <select id="pk" value={kind} onChange={(e) => setKind(e.target.value as CheckKind | "")}>
              <option value="">All checks</option><option value="keyword">Keyword visibility</option><option value="mentions">Brand mentions</option>
            </select></div>
          <div className="field"><label htmlFor="pc">Country</label>
            <select id="pc" value={loc} onChange={(e) => setLoc(+e.target.value)}>
              <option value={0}>All countries</option>
              {countries.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
            </select></div>
          <label className="chk"><input type="checkbox" checked={pinnedOnly} onChange={(e) => setPinnedOnly(e.target.checked)} /> Pinned only</label>
        </div>
      </section>

      {err && <div className="err" role="alert">{err}</div>}

      <section className="panel" style={{ overflow: "hidden" }}>
        <div className="sum"><span><b>{list.length}</b> checks</span><span><b>{money(spent)}</b> spent on them</span><span className="r">Pinned first, then newest</span></div>
        <div className="tablewrap">
          <table className="pt">
            <thead><tr><th style={{ width: 40 }} /><th>Brand</th><th>Check</th><th>Market</th><th className="num">Prompts</th><th>Result</th><th className="num">Cost</th><th>Data</th><th /></tr></thead>
            <tbody>
              {list.map((p) => {
                const prev = previous(all, p);
                const stale = Date.now() - new Date(p.created_at).getTime() > ttl * 86400000;
                return (
                  <Fragment key={p.id}>
                    <tr style={p.id === currentId ? { boxShadow: "inset 3px 0 0 var(--accent)" } : undefined}>
                      <td><button className={"pin" + (p.pinned ? " on" : "")} type="button" aria-pressed={p.pinned} aria-label={p.pinned ? "Unpin" : "Pin"} onClick={() => pin(p)}><Star /></button></td>
                      <td>
                        {renaming?.id === p.id ? (
                          <form className="ren" onSubmit={(e) => { e.preventDefault(); rename(); }}>
                            <input type="text" autoFocus value={renaming.label} aria-label="New name" onChange={(e) => setRenaming({ id: p.id, label: e.target.value })} />
                            <button className="link" type="submit">Save</button>
                            <button className="link muted" type="button" onClick={() => setRenaming(null)}>Cancel</button>
                          </form>
                        ) : (
                          <>
                            <div className="nm">{p.label}</div>
                            <small>{[p.domain, p.brand && p.brand !== p.label ? `“${p.brand}”` : ""].filter((x) => x && x !== p.label).join(" · ")}</small>
                          </>
                        )}
                      </td>
                      <td>
                        <span className={"tag " + (p.kind === "keyword" ? "kv" : "bm")}>{p.kind === "keyword" ? "Keyword visibility" : "Brand mentions"}</span>
                        <small style={{ marginTop: 4, maxWidth: 260 }}>
                          {p.kind === "keyword" ? p.keywords.join(", ") : `${p.prompt_length === "long" ? "Long-tail" : p.prompt_length === "short" ? "Short" : "All lengths"} · ${p.limit ?? p.prompts} prompts`}
                        </small>
                      </td>
                      <td>{p.location_name}<small>{p.engines.map((e) => ENGINES[e].long).join(" + ")}</small></td>
                      <td className="num">{p.prompts}{p.kind === "keyword" && p.keywords.length > 1 && <small>{p.keywords.length} keywords</small>}</td>
                      <td style={{ whiteSpace: "nowrap" }}>
                        <b>{p.kind === "keyword" ? (p.visibility == null ? "—" : `${Math.round(p.visibility)}% named`) : (p.citation_rate == null ? "—" : `${Math.round(p.citation_rate)}% cited`)}</b>
                        <small>{p.total_volume.toLocaleString()} AI volume</small>
                      </td>
                      <td className="num">{money(p.cost)}</td>
                      <td style={{ whiteSpace: "nowrap" }}>{day(p.created_at)}<small>{ago(p.created_at)}</small>{stale && <span className="tag exp" style={{ marginTop: 4 }}>Cache expired</span>}</td>
                      <td className="acts">
                        {deleting === p.id ? (
                          <>
                            <span style={{ color: "var(--muted)", fontSize: 13 }}>Delete?</span>
                            <button className="link danger" type="button" onClick={() => del(p.id)}>Yes, delete</button>
                            <button className="link muted" type="button" onClick={() => setDeleting(null)}>Keep</button>
                          </>
                        ) : (
                          <>
                            <button className="link" type="button" onClick={() => onOpen(p.id)}>Open</button>
                            <button className="link" type="button" onClick={() => onRefresh(p.id)} title={stale ? "Fetches new data (costs money)" : "Still cached, so this is free"}>Refresh</button>
                            <button className="link" type="button" disabled={!prev} onClick={() => compare(p)}
                              title={prev ? `Compare with the run from ${day(prev.created_at)}` : "No earlier run of this check yet"}>
                              {cmp?.id === p.id ? "Hide compare" : "Compare"}
                            </button>
                            <button className="link muted" type="button" onClick={() => setRenaming({ id: p.id, label: p.label })}>Rename</button>
                            <button className="link danger" type="button" onClick={() => setDeleting(p.id)}>Delete</button>
                          </>
                        )}
                      </td>
                    </tr>
                    {cmp?.id === p.id && <tr className="cmprow"><td /><td colSpan={8}><CompareBox c={cmp.data} /></td></tr>}
                  </Fragment>
                );
              })}
              {!list.length && <tr><td colSpan={9} className="empty2">{q || kind || loc || pinnedOnly ? "No checks match these filters." : "No checks yet. Run one and it shows up here."}</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="sum" style={{ borderBottom: 0, borderTop: "1px solid var(--line)" }}>
          <span>Compare puts a check next to the previous run of the same brand in the same country: new and dropped prompts, and what changed for you.</span>
        </div>
      </section>
    </>
  );
}

function CompareBox({ c }: { c: Compare | KeywordCompare }) {
  const head = <div>Compared with the run from <b>{day(c.older.created_at)}</b></div>;
  if (c.kind === "keyword") {
    const d = c.kpi_delta;
    return (
      <div className="cmpbox">
        {head}
        <div className="kpid">
          <span className={cls(d.visibility)}>Visibility {sign(d.visibility, " pts")}</span>
          <span className={cls(d.cited_rate)}>Cited {sign(d.cited_rate, " pts")}</span>
          <span className={cls(d.gaps == null ? null : -d.gaps)}>Gaps {sign(d.gaps)}</span>
          <span>AI volume {sign(d.total_ai_search_volume)}</span>
        </div>
        {c.keywords.map((k) => (
          <div key={k.keyword}>
            <h4>“{k.keyword}” {k.in_older
              ? <span className={cls(k.visibility_delta)}>visibility {sign(k.visibility_delta, " pts")}</span>
              : <span style={{ color: "var(--muted)", fontWeight: 400 }}>not in the earlier run</span>}</h4>
            {k.in_older && (
              <ul>
                {!!k.now_named?.length && <li className="up">Now named in: {k.now_named.join("; ")}</li>}
                {!!k.no_longer_named?.length && <li className="down">No longer named in: {k.no_longer_named.join("; ")}</li>}
                <li>{k.new_prompts?.length ?? 0} new prompts, {k.dropped_prompts?.length ?? 0} dropped</li>
              </ul>
            )}
          </div>
        ))}
      </div>
    );
  }
  const d = c.kpi_delta;
  return (
    <div className="cmpbox">
      {head}
      <div className="kpid">
        <span>AI volume {sign(d.total_ai_search_volume)}</span>
        <span className={cls(d.citation_rate)}>Citation rate {sign(d.citation_rate, " pts")}</span>
        <span className={cls(d.linked)}>Linked {sign(d.linked)}</span>
        <span>Unlinked {sign(d.unlinked)}</span>
      </div>
      <h4>New prompts ({c.new_prompts.length})</h4>
      {!!c.new_prompts.length && <ul>{c.new_prompts.map((p) => <li key={p.platform + p.question}>{p.question} <span className="hint">({ENGINES[p.platform].name})</span></li>)}</ul>}
      <h4>Dropped prompts ({c.dropped_prompts.length})</h4>
      {!!c.dropped_prompts.length && <ul>{c.dropped_prompts.map((p) => <li key={p.platform + p.question}>{p.question} <span className="hint">({ENGINES[p.platform].name})</span></li>)}</ul>}
      {c.link_changes.length > 0 && (
        <>
          <h4>Link status changed ({c.link_changes.length})</h4>
          <ul>{c.link_changes.map((x) => <li key={x.platform + x.question}>{x.question}: {LINK[x.from][0]} → <b>{LINK[x.to][0]}</b></li>)}</ul>
        </>
      )}
    </div>
  );
}
