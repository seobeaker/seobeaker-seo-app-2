import { agoText, dateLong, daysAgo, freshness, seenOk, type SeenWithin, type SortBy } from "../lib/lib";

/** The Last seen cell: date, a freshness dot (green 30 days, blue 90 days, amber older) and the first-seen date on hover. */
export function LastSeen({ last, first }: { last: string | null; first: string | null }) {
  const d = daysAgo(last);
  if (d == null) return <span className="ls none">—</span>;
  const title = `Last seen ${dateLong(last)} (${agoText(d)})${first ? ` · first seen ${dateLong(first)}` : ""}`;
  return <span className={"ls " + freshness(d)} title={title}><span className="dot" aria-hidden="true" />{dateLong(last)}</span>;
}

/** Sortable "Last seen" header: click to sort newest first, click again for AI search volume order. */
export function LastSeenHead({ sort, onSort }: { sort: SortBy; onSort: (s: SortBy) => void }) {
  const on = sort === "last";
  return (
    <th aria-sort={on ? "descending" : "none"}>
      <button type="button" className={"thsort" + (on ? " on" : "")} onClick={() => onSort(on ? "volume" : "last")}
        title={on ? "Sorted by last seen, newest first. Click to sort by AI search volume." : "Sort by last seen, newest first"}>
        Last seen{on ? " ↓" : ""}
      </button>
    </th>
  );
}

/** "Seen in 30 days / 90 days / Any time" buttons with a count each. */
export function SeenIn({ rows, value, onChange }: { rows: { last_seen: string | null }[]; value: SeenWithin; onChange: (v: SeenWithin) => void }) {
  const opts: [SeenWithin, string][] = [["30", "30 days"], ["90", "90 days"], ["any", "Any time"]];
  return (
    <span className="seenin" role="group" aria-label="Seen in">
      <span className="lbl2">Seen in</span>
      {opts.map(([k, l]) => (
        <button key={k} type="button" className="chipf" aria-pressed={value === k} onClick={() => onChange(k)}>
          {l} · {rows.filter((r) => seenOk(r.last_seen, k)).length}
        </button>
      ))}
    </span>
  );
}
