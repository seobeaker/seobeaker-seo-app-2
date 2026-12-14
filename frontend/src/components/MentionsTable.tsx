import { useState } from "react";
import { alongside, ENGINES, LINK, passes, seenOk, sortRows, toCSV, toTSV, type FilterKey, type SeenWithin, type SortBy } from "../lib/lib";
import type { Engine, Row } from "../types";
import { LastSeen, LastSeenHead, SeenIn } from "./LastSeen";
import Sparkline from "./Sparkline";

interface Props {
  rows: Row[];
  engines: Engine[];
  hasDomain: boolean;
  src: string | null;
  onSrc: (d: string | null) => void;
  onOpen: (r: Row) => void;
  onRefresh: () => void;
  refreshCost: number | null;
  fileName: string;
  hidden?: number;
}

const GROUPS: { key: FilterKey; label: string }[][] = [
  [{ key: "opp", label: "★ Opportunities" }],
  [{ key: "type:branded", label: "Branded" }, { key: "type:discovery", label: "Discovery" }],
  [{ key: "link:linked", label: "Linked" }, { key: "link:unlinked", label: "Unlinked" }],
  [{ key: "eng:google", label: "Google AIO" }, { key: "eng:chat_gpt", label: "ChatGPT" }],
];

export default function MentionsTable({ rows, engines, hasDomain, src, onSrc, onOpen, onRefresh, refreshCost, fileName, hidden }: Props) {
  const [filters, setFilters] = useState<Set<FilterKey>>(new Set());
  const [note, setNote] = useState("");
  const [seen, setSeen] = useState<SeenWithin>("any");
  const [sort, setSort] = useState<SortBy>("volume");
  const shown = sortRows(rows.filter((r) => passes(r, filters, src) && seenOk(r.last_seen, seen)), sort);

  const toggle = (k: FilterKey) => {
    const n = new Set(filters);
    if (n.has(k)) n.delete(k);
    else {
      if (k !== "opp") for (const f of [...n]) if (f.split(":")[0] === k.split(":")[0]) n.delete(f);
      n.add(k);
    }
    setFilters(n);
  };

  const groups = GROUPS.map((g) => g.filter((f) => (f.key.startsWith("eng:") ? engines.length > 1 : true))
    .filter((f) => (f.key === "opp" || f.key.startsWith("link:") ? hasDomain : true))).filter((g) => g.length);

  const copy = async () => {
    try { await navigator.clipboard.writeText(toTSV(shown)); setNote("Copied. Paste into Excel or Sheets."); }
    catch { setNote("Your browser blocked copying. Use Export CSV instead."); }
  };
  const csv = () => {
    const url = URL.createObjectURL(new Blob(["﻿" + toCSV(shown)], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url; a.download = fileName; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <section className="panel" aria-label="Prompts">
      <div className="foot" style={{ borderBottom: "1px solid var(--line)" }}>
        <div className="filters">
          {groups.map((g, i) => (
            <span key={i} style={{ display: "contents" }}>
              {i > 0 && <span className="sep" />}
              {g.map((f) => (
                <button key={f.key} type="button" className={"chipf" + (f.key === "opp" ? " opp" : "")}
                  aria-pressed={filters.has(f.key)} onClick={() => toggle(f.key)}>{f.label}</button>
              ))}
            </span>
          ))}
          <SeenIn rows={rows} value={seen} onChange={setSeen} />
        </div>
        <span className="spacer" />
        <span className="hint">
          {shown.length} of {rows.length} prompts
          {hidden ? <> · {hidden} unrelated hidden</> : null}
          {src && <> · citing <b>{src}</b> <button type="button" className="chipf" onClick={() => onSrc(null)}>Clear</button></>}
        </span>
      </div>
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>#</th><th>Prompt</th><th>Engine</th><th>Type</th><th>Link status</th><th className="num">Your rank</th>
              <th>Mentioned / cited alongside</th><th className="num">AI search vol.</th><LastSeenHead sort={sort} onSort={setSort} />
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => {
              const [lt, lc] = LINK[r.link_status];
              const e = ENGINES[r.platform];
              const al = alongside(r);
              return (
                <tr key={r.platform + r.question} tabIndex={0} onClick={() => onOpen(r)} onKeyDown={(ev) => ev.key === "Enter" && onOpen(r)}>
                  <td className="mono">{r.n}</td>
                  <td className="q">{r.question}</td>
                  <td><span className={"eb " + e.cls}>{e.icon} {e.name}</span></td>
                  <td><span className={"chip c-" + r.prompt_type}>{r.prompt_type === "branded" ? "Branded" : "Discovery"}</span></td>
                  <td><span className={"chip " + lc}>{lt}</span></td>
                  <td className="num mono">{r.best_source_rank ? "#" + r.best_source_rank : "—"}</td>
                  <td className="along">
                    {al.items.length ? <>{al.kind} <b>{al.items.slice(0, 3).join(", ")}</b>{al.items.length > 3 && ` +${al.items.length - 3}`}</> : "—"}
                  </td>
                  <td className="num">
                    <div className="vol">
                      <span className="mono">{r.ai_search_volume.toLocaleString()}</span>
                      <Sparkline values={r.monthly_searches.map((m) => m.search_volume)} color={e.color} />
                    </div>
                  </td>
                  <td><LastSeen last={r.last_seen} first={r.first_seen} /></td>
                </tr>
              );
            })}
            {!shown.length && (
              <tr><td colSpan={9} className="empty">{rows.length ? "No prompts match these filters." : "DataForSEO has no AI answers mentioning this domain or brand for these settings."}</td></tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="foot">
        <button className="btn ghost" type="button" onClick={copy}>Copy table</button>
        <button className="btn ghost" type="button" onClick={csv}>Export CSV</button>
        <button className="btn ghost" type="button" onClick={onRefresh}>
          Refresh {refreshCost != null && <span className="cost" style={{ color: "var(--muted)" }}>~${refreshCost.toFixed(3)}</span>}
        </button>
        <span className="hint">{note}</span>
      </div>
    </section>
  );
}
