import type { Engine, LinkStatus, Row } from "../types";

export const ENGINES: Record<Engine, { name: string; long: string; cls: string; icon: string; color: string }> = {
  google: { name: "Google AIO", long: "Google AI Overviews", cls: "goo", icon: "G", color: "var(--goo)" },
  chat_gpt: { name: "ChatGPT", long: "ChatGPT", cls: "gpt", icon: "◎", color: "var(--gpt)" },
};

export const LINK: Record<LinkStatus, [string, string]> = {
  linked: ["Linked", "c-linked"],
  unlinked: ["Unlinked mention", "c-unlinked"],
  linked_not_named: ["Linked, not named", "c-lnn"],
  neither: ["Not linked or named", "c-neither"],
  unknown: ["Unknown (add domain)", "c-neither"],
};

/** Long-tail is counted in words, or in characters for Japanese, Chinese and Thai (pass unit "characters"). */
export const lengthLabel = (l: "long" | "short" | "any", min: number, unit: "words" | "characters" = "words") =>
  l === "long" ? `long-tail prompts (${min}+ ${unit})` : l === "short" ? `short prompts (1–${min - 1} ${unit})` : "all prompt lengths";

/** Compact count: 18518399 -> "18.5M". */
export const big = (n: number) =>
  n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 0 : 1).replace(/\.0$/, "") + "M" : n >= 1e3 ? Math.round(n / 1e3) + "k" : String(n);

/** Letters of space-separated scripts (Latin with accents, Greek, Cyrillic, Devanagari). A brand only counts as a
 * whole word when no such letter touches it; Japanese or Chinese text right next to it is fine ("Notionの"). */
const WORD = "0-9A-Za-z_\\u00c0-\\u024f\\u0370-\\u03ff\\u0400-\\u04ff\\u0900-\\u097f";

export const fmt = (n: number) =>
  n >= 1000 ? (n / 1000).toFixed(n >= 10000 ? 0 : 1).replace(/\.0$/, "") + "k" : String(n);
export const money = (n: number) => "$" + n.toFixed(n < 1 ? 3 : 2);

export function cleanDomain(v: string): string {
  let d = (v || "").trim().toLowerCase().replace(/^[a-z]+:\/\//, "");
  d = d.split(/[/?#:]/)[0];
  if (d.startsWith("www.")) d = d.slice(4);
  return d.replace(/^\.+|\.+$/g, "");
}
export const looksLikeDomain = (v: string) => !/\s/.test(v.trim()) && v.replace(/^\.+|\.+$/g, "").includes(".");
export function guessBrand(domain: string): string {
  const n = cleanDomain(domain).split(".")[0];
  return n ? n[0].toUpperCase() + n.slice(1) : "";
}

export function dateShort(s: string | null): string {
  if (!s) return "—";
  const d = new Date(s.replace(" +00:00", "Z").replace(" ", "T"));
  return isNaN(d.getTime()) ? s.slice(0, 10) : d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}
/** DataForSEO dates look like "2026-11-28 10:00:00 +00:00". */
export function parseSeen(s: string | null | undefined): Date | null {
  if (!s) return null;
  const d = new Date(s.replace(" +00:00", "Z").replace(" ", "T"));
  return isNaN(d.getTime()) ? null : d;
}
/** "2026-11-28" for exports, so Excel reads it as a date. */
export const ymd = (s: string | null | undefined) => parseSeen(s)?.toISOString().slice(0, 10) ?? "";
/** "28 Nov 2026" */
export const dateLong = (s: string | null | undefined) =>
  parseSeen(s)?.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) ?? "—";
export function daysAgo(s: string | null | undefined, now = Date.now()): number | null {
  const d = parseSeen(s);
  return d ? Math.max(0, Math.floor((now - d.getTime()) / 864e5)) : null;
}
export function agoText(days: number | null): string {
  if (days == null) return "";
  if (days === 0) return "today";
  if (days < 14) return `${days} day${days === 1 ? "" : "s"} ago`;
  if (days < 60) return `${Math.round(days / 7)} weeks ago`;
  return `${Math.round(days / 30)} months ago`;
}
/** Dot colour: seen in the last 30 days, 30 to 90 days, or longer ago. */
export const freshness = (days: number | null) => (days == null ? "none" : days <= 30 ? "new" : days <= 90 ? "mid" : "old");

export type SeenWithin = "30" | "90" | "any";
export const seenOk = (s: string | null | undefined, within: SeenWithin, now = Date.now()) => {
  if (within === "any") return true;
  const d = daysAgo(s, now);
  return d != null && d <= Number(within);
};
export type SortBy = "volume" | "last";
/** Newest last-seen first (no date last), or the API's order (AI search volume). */
export function sortRows<T extends { last_seen: string | null; ai_search_volume: number }>(rows: T[], by: SortBy): T[] {
  if (by === "volume") return rows;
  const t = (r: T) => parseSeen(r.last_seen)?.getTime() ?? -Infinity;
  return [...rows].sort((a, b) => t(b) - t(a) || b.ai_search_volume - a.ai_search_volume);
}

export function dateTime(s: string): string {
  const d = new Date(s);
  return isNaN(d.getTime()) ? s : d.toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

/** Same matching rule as the backend: whole word, any of brand/aliases/domain name, spaces or hyphens optional. */
export function brandRegex(brand: string, aliases: string[], domain: string): RegExp | null {
  const terms = [brand, ...aliases].map((t) => t.trim()).filter(Boolean);
  const stem = cleanDomain(domain).split(".")[0];
  if (stem.length >= 3) terms.push(stem);
  if (!terms.length) return null;
  const parts = [...new Set(terms.map((t) => t.toLowerCase()))]
    .sort((a, b) => b.length - a.length)
    .map((t) => t.split(/[\s-]+/).filter(Boolean).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("[\\s-]?"));
  // the last lookahead stops "ahm" matching inside "ahm.com.au"
  return new RegExp(`(?<![${WORD}])(?:${parts.join("|")})(?:['’]s)?(?![${WORD}])(?!\\.[a-z]{2,})`, "gi");
}

const URLISH = /((?:https?:\/\/|www\.)[^\s<]+|(?<![\w@/.-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}(?:\/[^\s<]*)?)/i;

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);

/** Tiny, safe markdown: escapes everything, then bold, links, bullet lists, paragraphs; highlights the brand. */
export function renderAnswer(md: string, rx: RegExp | null): string {
  let h = esc(md || "");
  h = h.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  h = h.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  // Highlight the brand in plain text only: never inside tags or web addresses.
  if (rx) h = h.replace(/(<[^>]+>)|([^<]+)/g, (_m, tag, text) => tag ?? text.split(URLISH)
    .map((part: string, i: number) => (i % 2 ? part : part.replace(rx, (x: string) => `<mark>${x}</mark>`))).join(""));
  let out = "";
  let inList = false;
  for (const line of h.split("\n")) {
    const li = line.match(/^\s*(?:[-*]|\d+\.)\s+(.*)$/);
    if (li) {
      if (!inList) { out += "<ul>"; inList = true; }
      out += `<li>${li[1]}</li>`;
    } else {
      if (inList) { out += "</ul>"; inList = false; }
      if (line.trim()) out += /^#{1,6}\s/.test(line) ? `<p><strong>${line.replace(/^#+\s*/, "")}</strong></p>` : `<p>${line}</p>`;
    }
  }
  if (inList) out += "</ul>";
  return out;
}

export type FilterKey = "opp" | "type:branded" | "type:discovery" | "link:linked" | "link:unlinked" | "eng:google" | "eng:chat_gpt";

export function passes(r: Row, filters: Set<FilterKey>, src: string | null): boolean {
  for (const f of filters) {
    if (f === "opp" && !(r.prompt_type === "discovery" && r.link_status === "unlinked")) return false;
    const [k, v] = f.split(":");
    if (k === "type" && r.prompt_type !== v) return false;
    if (k === "link" && !(v === "linked" ? r.link_status === "linked" || r.link_status === "linked_not_named" : r.link_status === v)) return false;
    if (k === "eng" && r.platform !== v) return false;
  }
  if (src && !r.sources.some((s) => s.domain === src)) return false;
  return true;
}

export function alongside(r: Row): { kind: string; items: string[] } {
  return r.co_mentioned_brands.length
    ? { kind: "Mentioned with", items: r.co_mentioned_brands }
    : { kind: "Cited with", items: r.co_cited_domains };
}

const HEAD = ["#", "Prompt", "Engine", "Type", "Link status", "Your best rank", "Alongside", "AI search volume", "First seen", "Last seen", "Your URLs"];
function cells(r: Row): (string | number)[] {
  return [r.n, r.question, ENGINES[r.platform].long, r.prompt_type, LINK[r.link_status][0], r.best_source_rank ?? "",
    alongside(r).items.join(", "), r.ai_search_volume, ymd(r.first_seen), ymd(r.last_seen), r.your_urls.join(" ")];
}
export const toTSV = (rows: Row[]) => [HEAD, ...rows.map(cells)].map((c) => c.map((x) => String(x).replace(/[\t\n]/g, " ")).join("\t")).join("\n");
export const toCSV = (rows: Row[]) =>
  [HEAD, ...rows.map(cells)].map((c) => c.map((x) => {
    const s = String(x);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  }).join(",")).join("\n");
