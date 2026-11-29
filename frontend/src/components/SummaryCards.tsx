import { ENGINES, fmt } from "../lib/lib";
import type { Engine, Summary } from "../types";

interface Props {
  s: Summary;
  engines: Engine[];
  hasDomain: boolean;
  src: string | null;
  onSrc: (d: string | null) => void;
}

export default function SummaryCards({ s, engines, hasDomain, src, onSrc }: Props) {
  const n = s.total || 1;
  const tot = s.total_ai_search_volume || 0;
  const mx = s.top_cited_domains[0]?.answers || 1;
  return (
    <div className="cards">
      <div className="panel card">
        <span className="lbl">Total AI search volume</span>
        <span className="big">{tot.toLocaleString()}</span>
        <div className="stack">
          {engines.map((e) => <i key={e} style={{ width: `${tot ? ((s.volume_by_engine[e] || 0) / tot) * 100 : 0}%`, background: ENGINES[e].color }} />)}
        </div>
        <div className="legend">
          {engines.map((e) => <span key={e}><i className="dot" style={{ background: ENGINES[e].color }} />{ENGINES[e].name} {fmt(s.volume_by_engine[e] || 0)}</span>)}
        </div>
      </div>
      <div className="panel card">
        <span className="lbl">Citation rate</span>
        <span className="big">{s.citation_rate == null ? "—" : `${Math.round(s.citation_rate)}%`}</span>
        {hasDomain ? (
          <>
            <div className="stack">
              <i style={{ width: `${(s.linked / n) * 100}%`, background: "var(--good)" }} />
              <i style={{ width: `${(s.unlinked / n) * 100}%`, background: "var(--warn)" }} />
            </div>
            <div className="legend">
              <span><i className="dot" style={{ background: "var(--good)" }} />Linked {s.linked}</span>
              <span><i className="dot" style={{ background: "var(--warn)" }} />Text only {s.unlinked}</span>
              <span><i className="dot" style={{ background: "var(--line)" }} />Neither {s.neither}</span>
            </div>
          </>
        ) : <span className="sub">Add your domain to see how often AI links to you.</span>}
      </div>
      <div className="panel card">
        <span className="lbl">Branded vs Discovery</span>
        <span className="big">{s.branded} · {s.discovery}</span>
        <div className="stack">
          <i style={{ width: `${(s.branded / n) * 100}%`, background: "var(--info)" }} />
          <i style={{ width: `${(s.discovery / n) * 100}%`, background: "var(--accent)" }} />
        </div>
        <span className="sub">
          <span style={{ color: "var(--info)", fontWeight: 600 }}>{s.branded} Branded</span> ·{" "}
          <span style={{ color: "var(--accent)", fontWeight: 600 }}>{s.discovery} Discovery</span>
          {hasDomain && <><br />{s.opportunities} discovery prompts name you without a link</>}
        </span>
      </div>
      <div className="panel card">
        <span className="lbl">Top cited source domains</span>
        <ul className="srcs">
          {s.top_cited_domains.slice(0, 6).map((d) => (
            <li key={d.domain} className={src === d.domain ? "sel" : ""}>
              <button type="button" aria-pressed={src === d.domain} onClick={() => onSrc(src === d.domain ? null : d.domain)}>
                <span className="nm"><span>{d.domain}</span><i className="bar" style={{ width: `${(d.answers / mx) * 100}%` }} /></span>
                <span className="ct">{d.answers} ans.</span>
              </button>
            </li>
          ))}
          {!s.top_cited_domains.length && <li className="sub">No third-party sources.</li>}
        </ul>
        <span className="sub">Click a site to see the answers that cite it.</span>
      </div>
    </div>
  );
}
