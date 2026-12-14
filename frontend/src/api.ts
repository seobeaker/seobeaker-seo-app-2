import type { CheckKind, Compare, Estimate, HistoryResult, KeywordCompare, KeywordResult, Market, MentionsResult, PastSearch, SearchInput, Usage } from "./types";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try {
      const body = await r.json();
      if (body?.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch { /* not json */ }
    throw new Error(msg);
  }
  return r.json() as Promise<T>;
}

const post = (body: unknown) => ({ method: "POST", body: JSON.stringify(body) });

export const api = {
  health: () => req<{ ok: boolean; mock: boolean; credentials_set: boolean; prompts_limit: number; cache_ttl_days: number; long_tail_min_words: number }>("/api/health"),
  usage: () => req<Usage>("/api/usage"),
  markets: () => req<{ markets: Market[]; default: Market | null }>("/api/markets"),
  brandProfile: (domain: string) =>
    req<{ domain: string; brand: string; aliases: string[]; category_words?: string[]; guessed?: boolean }>(`/api/brand-profile?domain=${encodeURIComponent(domain)}`),
  estimate: (p: SearchInput) => req<Estimate>("/api/estimate", post(p)),
  mentions: (p: SearchInput) => req<MentionsResult>("/api/mentions", post(p)),
  history: (p: SearchInput) => req<HistoryResult>("/api/history", post(p)),
  keywordEstimate: (p: SearchInput) => req<Estimate>("/api/keyword-estimate", post(p)),
  keywordVisibility: (p: SearchInput) => req<KeywordResult>("/api/keyword-visibility", post(p)),
  searches: (o: { q?: string; location_code?: number; kind?: CheckKind | ""; pinned?: boolean } = {}) => {
    const u = new URLSearchParams({ q: o.q ?? "" });
    if (o.location_code) u.set("location_code", String(o.location_code));
    if (o.kind) u.set("kind", o.kind);
    if (o.pinned) u.set("pinned", "true");
    return req<PastSearch[]>(`/api/searches?${u}`);
  },
  search: (id: number) => req<MentionsResult | KeywordResult>(`/api/searches/${id}`),
  updateSearch: (id: number, body: { label?: string; pinned?: boolean }) =>
    req<{ ok: boolean }>(`/api/searches/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteSearch: (id: number) => req<{ ok: boolean }>(`/api/searches/${id}`, { method: "DELETE" }),
  compare: (a: number, b: number) => req<Compare | KeywordCompare>(`/api/searches/${a}/compare/${b}`),
};
