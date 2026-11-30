import { useState } from "react";
import { ENGINES, fmt, money } from "../lib/lib";
import type { Engine, HistoryResult } from "../types";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const label = (m: string) => `${MONTHS[+m.slice(5, 7) - 1]} ${m.slice(2, 4)}`;

interface Props {
  data: HistoryResult | null;
  loading: boolean;
  error: string;
  estimate: number | null;
  onLoad: () => void;
}

export default function HistoryView({ data, loading, error, estimate, onLoad }: Props) {
  const [metric, setMetric] = useState<"mentions" | "ai_search_volume">("mentions");

  if (!data) {
    return (
      <section className="panel hist">
        <div className="lbl">Mentions per month</div>
        <p className="hint" style={{ margin: 0 }}>
          Monthly mentions and AI search volume since August 2025, the earliest month DataForSEO has. It covers
          prompts of every length. This is loaded only
          when you ask for it{estimate != null && <> (about <b>{money(estimate)}</b>, then cached)</>}.
        </p>
        {error && <div className="err">{error}</div>}
        <div><button className="btn" type="button" onClick={onLoad} disabled={loading}>{loading ? "Loading…" : "Load history"}</button></div>
      </section>
    );
  }

  const ks = data.engines;
  const months = data.months;
  const val = (i: number, k: Engine) => months[i]?.engines[k]?.[metric] ?? 0;
  const W = 900, H = 280, L = 56, R = 16, T = 16, B = 34;
  const all = months.flatMap((_, i) => ks.map((k) => val(i, k)));
  const max = Math.max(1, ...all) * 1.1;
  const p = Math.pow(10, Math.floor(Math.log10(max)));
  const step = [1, 2, 2.5, 5, 10].find((x) => x * p * 4 >= max)! * p;
  const top = Math.ceil(max / step) * step;
  const x = (i: number) => L + (months.length > 1 ? (i * (W - L - R)) / (months.length - 1) : (W - L - R) / 2);
  const y = (v: number) => T + (H - T - B) * (1 - v / top);
  const ticks: number[] = [];
  for (let v = 0; v <= top + 1e-9; v += step) ticks.push(v);
  const every = Math.ceil(months.length / 9);

  return (
    <section className="panel hist">
      <div className="viewbar">
        <div>
          <div className="lbl">{metric === "mentions" ? "Mentions" : "AI search volume"} per month · {data.location_name}</div>
          <div className="hint">Since August 2025. {data.cached ? "From cache (free)." : `This load cost ${money(data.cost)}.`}</div>
        </div>
        <span className="spacer" />
        <div className="seg" role="group" aria-label="Metric">
          <button type="button" aria-pressed={metric === "mentions"} onClick={() => setMetric("mentions")}>Mentions</button>
          <button type="button" aria-pressed={metric === "ai_search_volume"} onClick={() => setMetric("ai_search_volume")}>AI search volume</button>
        </div>
      </div>
      {!months.length ? <div className="empty">No history for these settings.</div> : (
        <>
          <div className="legend">{ks.map((k) => <span key={k}><i className="dot" style={{ background: ENGINES[k].color }} />{ENGINES[k].long}</span>)}</div>
          <div className="chartbox">
            <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Monthly ${metric}`}>
              {ticks.map((v) => (
                <g key={v}>
                  <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="var(--line)" />
                  <text x={L - 8} y={y(v) + 4} textAnchor="end" fontSize="11" fill="var(--muted)" fontFamily="JetBrains Mono,monospace">{fmt(v)}</text>
                </g>
              ))}
              {months.map((m, i) => i % every === 0 && (
                <text key={m.month} x={x(i)} y={H - 10} textAnchor="middle" fontSize="11" fill="var(--muted)">{label(m.month)}</text>
              ))}
              {ks.map((k) => {
                const c = ENGINES[k].color;
                const d = months.map((_, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(val(i, k)).toFixed(1)).join(" ");
                const li = months.length - 1;
                return (
                  <g key={k}>
                    <path d={`${d} L${x(li)} ${y(0)} L${x(0)} ${y(0)}Z`} fill={c} opacity=".08" />
                    <path d={d} fill="none" stroke={c} strokeWidth="2.2" strokeLinejoin="round" />
                    <circle cx={x(li)} cy={y(val(li, k))} r="4" fill={c} />
                    <text x={x(li) - 8} y={y(val(li, k)) - 10} textAnchor="end" fontSize="12" fontWeight="600" fill={c}>{fmt(val(li, k))}</text>
                  </g>
                );
              })}
            </svg>
          </div>
          <div className="tablewrap">
            <table className="htable">
              <thead><tr><th>Month</th>{ks.map((k) => <th key={k} className="num">{ENGINES[k].name}</th>)}<th className="num">Total</th><th className="num">vs prev. month</th></tr></thead>
              <tbody>
                {months.map((_, j) => {
                  const i = months.length - 1 - j;
                  const t = ks.reduce((a, k) => a + val(i, k), 0);
                  const pt = i ? ks.reduce((a, k) => a + val(i - 1, k), 0) : null;
                  const ch = pt ? ((t - pt) / pt) * 100 : null;
                  return (
                    <tr key={months[i].month} style={{ cursor: "default" }}>
                      <td>{label(months[i].month)}</td>
                      {ks.map((k) => <td key={k} className="num mono">{val(i, k).toLocaleString()}</td>)}
                      <td className="num mono"><b>{t.toLocaleString()}</b></td>
                      <td className={"num mono " + (ch == null ? "" : ch >= 0 ? "up" : "down")}>{ch == null ? "—" : `${ch >= 0 ? "↑" : "↓"} ${Math.abs(ch).toFixed(1)}%`}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
