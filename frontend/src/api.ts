import type { Compare, Estimate, HistoryResult, Market, MentionsResult, PastSearch, SearchInput, Usage } from "./types";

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
  searches: (q = "", location_code?: number) =>
    req<PastSearch[]>(`/api/searches?q=${encodeURIComponent(q)}${location_code ? `&location_code=${location_code}` : ""}`),
  search: (id: number) => req<MentionsResult>(`/api/searches/${id}`),
  deleteSearch: (id: number) => req<{ ok: boolean }>(`/api/searches/${id}`, { method: "DELETE" }),
  compare: (a: number, b: number) => req<Compare>(`/api/searches/${a}/compare/${b}`),
};
