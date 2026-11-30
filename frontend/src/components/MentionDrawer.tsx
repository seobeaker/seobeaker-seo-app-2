import { useEffect, useRef } from "react";
import { alongside, dateShort, ENGINES, LINK, renderAnswer } from "../lib/lib";
import type { Row, Source } from "../types";
import Sparkline from "./Sparkline";

interface Props {
  row: Row;
  brand: string;
  rx: RegExp | null;
  onClose: () => void;
}

function SourceList({ items }: { items: Source[] }) {
  return (
    <ol className="slist">
      {items.map((s, i) => (
        <li key={i} className={s.own ? "own" : ""}>
          <span className="rk">#{s.rank ?? i + 1}</span>
          <span style={{ minWidth: 0 }}>
            <b>{s.domain}</b> {s.own && <span className="chip c-linked">You</span>}
            {s.title && <div style={{ fontSize: 12.5 }}>{s.title}</div>}
            {s.url && <div className="u"><a href={s.url} target="_blank" rel="noopener">{s.url}</a></div>}
          </span>
        </li>
      ))}
    </ol>
  );
}

export default function MentionDrawer({ row: r, brand, rx, onClose }: Props) {
  const e = ENGINES[r.platform];
  const [lt, lc] = LINK[r.link_status];
  const al = alongside(r);
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => { close.current?.focus(); }, [r]);
  const name = brand || "your brand";

  return (
    <>
      <div className="scrim" onClick={onClose} />
      <aside className="drawer" aria-label="Prompt detail">
        <button ref={close} className="btn ghost x" type="button" aria-label="Close" onClick={onClose}>✕</button>
        <div className="dmeta">
          <span className={"eb " + e.cls}>{e.icon} {e.long}</span>
          <span className={"chip c-" + r.prompt_type}>{r.prompt_type === "branded" ? "Branded" : "Discovery"}</span>
          <span className={"chip " + lc}>{lt}</span>
        </div>
        <h3>{r.question}</h3>
        <div className="dmeta hint">
          <span>AI search volume <b>{r.ai_search_volume.toLocaleString()}</b></span>
          <Sparkline values={r.monthly_searches.map((m) => m.search_volume)} color={e.color} />
          <span>First seen {dateShort(r.first_seen)} · last seen {dateShort(r.last_seen)}</span>
        </div>

        {r.link_status === "unlinked" && (
          <div className="note warn"><b>Outreach opportunity.</b> The AI names {name} but links to other sites. Getting featured on the cited pages, or publishing a page that answers this prompt directly, can turn this into a link.</div>
        )}
        {r.link_status === "linked" && (
          <div className="note good"><b>Linked{r.best_source_rank ? ` at source #${r.best_source_rank}` : ""}.</b>{" "}
            {r.your_urls.map((u, i) => <span key={u}>{i > 0 && ", "}<a href={u} target="_blank" rel="noopener">{u.replace(/^https?:\/\//, "")}</a></span>)}
            {r.linked_in_text && <>{r.your_urls.length ? " · " : ""}Your web address is also written in the answer.</>}
          </div>
        )}
        {r.link_status === "linked_not_named" && (
          <div className="note good"><b>Cited but not named.</b> Your page is used as evidence{r.best_source_rank ? ` (source #${r.best_source_rank})` : ""} but the answer text doesn't say {name}.</div>
        )}
        {r.link_status === "unknown" && (
          <div className="note warn">Add your domain in the search panel to see whether this answer links to you.</div>
        )}

        <div>
          <div className="lbl" style={{ marginBottom: 6 }}>AI answer</div>
          <div className="answer" dangerouslySetInnerHTML={{ __html: renderAnswer(r.answer, rx) }} />
        </div>
        <div>
          <div className="lbl" style={{ marginBottom: 6 }}>Sources cited ({r.sources.length})</div>
          {r.sources.length ? <SourceList items={r.sources} /> : <div className="hint">No sources listed.</div>}
        </div>
        {r.search_results.length > 0 && (
          <div>
            <div className="lbl" style={{ marginBottom: 6 }}>Web results ChatGPT used ({r.search_results.length})</div>
            <SourceList items={r.search_results} />
          </div>
        )}
        {al.items.length > 0 && (
          <div>
            <div className="lbl" style={{ marginBottom: 6 }}>{al.kind}</div>
            <div className="dmeta">{al.items.map((b) => <span key={b} className="chip c-neither">{b}</span>)}</div>
            {r.platform === "google" && (
              <div className="hint" style={{ marginTop: 6 }}>Google AI Overviews has no brand list, so competitors come from the other cited domains (review sites and forums are skipped).</div>
            )}
          </div>
        )}
        {r.fan_out_queries.length > 0 && (
          <div>
            <div className="lbl" style={{ marginBottom: 6 }}>Follow-up searches the AI ran</div>
            <ul style={{ margin: 0, paddingLeft: 18 }}>{r.fan_out_queries.map((q) => <li key={q}>{q}</li>)}</ul>
          </div>
        )}
      </aside>
    </>
  );
}
