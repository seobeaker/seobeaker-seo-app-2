import { useEffect, useState } from "react";
import { api } from "../api";
import { dateTime, ENGINES, LINK, money } from "../lib/lib";
import type { Compare, Market, PastSearch } from "../types";

interface Props {
  markets: Market[];
  currentId: number | null;
  onOpen: (id: number) => void;
  onClose: () => void;
}

export default function PastSearches({ markets, currentId, onOpen, onClose }: Props) {
  const [q, setQ] = useState("");
  const [loc, setLoc] = useState(0);
  const [list, setList] = useState<PastSearch[]>([]);
  const [cmp, setCmp] = useState<Compare | null>(null);
  const [err, setErr] = useState("");

  const load = () => api.searches(q, loc || undefined).then(setList).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t); /* eslint-disable-next-line */ }, [q, loc]);

  const countries = [...new Map(markets.map((m) => [m.location_code, m.location_name])).entries()];
  const current = list.find((s) => s.id === currentId);
  const sameBrand = current ? list.filter((s) => s.id !== current.id && s.label === current.label && s.location_code === current.location_code) : [];

  const del = async (id: number) => { await api.deleteSearch(id); load(); };
  const compare = async (other: number) => {
    if (!currentId) return;
    try { setCmp(await api.compare(currentId, other)); } catch (e) { setErr(String((e as Error).message)); }
  };

  const d = cmp?.kpi_delta;
  const sign = (v: number | null | undefined, unit = "") => v == null ? "—" : `${v > 0 ? "+" : ""}${v.toLocaleString()}${unit}`;

  return (
    <>
      <div className="scrim" onClick={onClose} />
      <aside className="drawer" aria-label="Past searches"
        style={{ left: 0, right: "auto", borderLeft: 0, borderRight: "1px solid var(--line)", paddingLeft: "max(18px, env(safe-area-inset-left, 0px))", paddingRight: 18 }}>
        <button className="btn ghost x" type="button" aria-label="Close" onClick={onClose}>✕</button>
        <h3>Past searches</h3>
        <div className="hint">Every search you run is saved on this machine. Reopening one is free and shows it exactly as it was.</div>
        <div className="row">
          <div className="field" style={{ flex: "1 1 160px" }}>
            <label htmlFor="pq">Search</label>
            <input type="text" id="pq" value={q} placeholder="Brand or domain" onChange={(e) => setQ(e.target.value)} />
          </div>
          <div className="field" style={{ flex: "0 1 170px" }}>
            <label htmlFor="pc">Country</label>
            <select id="pc" value={loc} onChange={(e) => setLoc(+e.target.value)}>
              <option value={0}>All</option>
              {countries.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
            </select>
          </div>
        </div>
        {err && <div className="err">{err}</div>}

        {current && sameBrand.length > 0 && (
          <div className="note good cmp">
            <div><b>Compare the open search with an earlier run:</b></div>
            <div className="dmeta">
              {sameBrand.slice(0, 6).map((s) => (
                <button key={s.id} className="chipf" type="button" onClick={() => compare(s.id)}>{dateTime(s.created_at)}</button>
              ))}
            </div>
            {cmp && d && (
              <>
                <div className="kpid">
                  <span>AI volume {sign(d.total_ai_search_volume)}</span>
                  <span>Citation rate {sign(d.citation_rate, " pts")}</span>
                  <span>Linked {sign(d.linked)}</span>
                  <span>Unlinked {sign(d.unlinked)}</span>
                </div>
                <h4>New prompts ({cmp.new_prompts.length})</h4>
                <ul>{cmp.new_prompts.map((p) => <li key={p.platform + p.question}>{p.question} <span className="hint">({ENGINES[p.platform].name})</span></li>)}</ul>
                <h4>Dropped prompts ({cmp.dropped_prompts.length})</h4>
                <ul>{cmp.dropped_prompts.map((p) => <li key={p.platform + p.question}>{p.question} <span className="hint">({ENGINES[p.platform].name})</span></li>)}</ul>
                {cmp.link_changes.length > 0 && (
                  <>
                    <h4>Link status changed ({cmp.link_changes.length})</h4>
                    <ul>{cmp.link_changes.map((c) => <li key={c.platform + c.question}>{c.question}: {LINK[c.from][0]} → <b>{LINK[c.to][0]}</b></li>)}</ul>
                  </>
                )}
              </>
            )}
          </div>
        )}

        <ul className="slist" id="plist" style={{ gap: 8 }}>
          {list.map((p) => (
            <li key={p.id}>
              <button type="button" className="prow" onClick={() => onOpen(p.id)} style={p.id === currentId ? { borderColor: "var(--accent)" } : undefined}>
                <span style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <b>{p.label}</b><span className="hint">{dateTime(p.created_at)}</span>
                </span>
                <span className="hint">
                  {p.location_name}{" "}
                  {p.engines.map((e) => <span key={e} className={"eb " + ENGINES[e].cls} style={{ marginLeft: 4 }}>{ENGINES[e].icon}</span>)}
                  {p.brand && p.domain && p.label !== p.brand && <> · brand “{p.brand}”</>}
                  {p.prompt_length !== "any" && <> · {p.prompt_length === "long" ? "long-tail" : "short"}</>}
                </span>
                <span className="hint">
                  AI volume <b>{p.total_volume.toLocaleString()}</b> · Citation rate <b>{p.citation_rate == null ? "n/a" : `${Math.round(p.citation_rate)}%`}</b> · cost {money(p.cost)}
                </span>
              </button>
              <div style={{ textAlign: "right", marginTop: 2 }}>
                <button type="button" className="chipf" style={{ fontSize: 11.5, padding: "2px 9px" }} onClick={() => del(p.id)}>Delete</button>
              </div>
            </li>
          ))}
          {!list.length && <li className="hint">No past searches yet.</li>}
        </ul>
      </aside>
    </>
  );
}
