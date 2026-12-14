export type Engine = "google" | "chat_gpt";
export type LinkStatus = "linked" | "linked_not_named" | "unlinked" | "neither" | "unknown";
export type PromptType = "branded" | "discovery";
export type PromptLength = "long" | "short" | "any";

export interface Market {
  location_code: number;
  language_code: string;
  location_name: string;
  language_name: string;
  country_iso_code: string | null;
  platforms: Engine[];
  /** AI answers DataForSEO holds for this market (from the free locations list). */
  responses_count?: number | null;
}

export interface Health {
  ok: boolean; mock: boolean; credentials_set: boolean; prompts_limit: number; cache_ttl_days: number;
  long_tail_min_words: number; long_tail_min_chars?: number; spaceless_languages?: string[];
}

export interface Source {
  rank: number | null;
  domain: string;
  url: string | null;
  title: string | null;
  own: boolean;
}

export interface Row {
  n: number;
  platform: Engine;
  model_name: string | null;
  question: string;
  answer: string;
  ai_search_volume: number;
  monthly_searches: { year: number; month: number; search_volume: number }[];
  first_seen: string | null;
  last_seen: string | null;
  prompt_type: PromptType;
  named_in_answer: boolean;
  linked_in_text?: boolean;
  link_status: LinkStatus;
  best_source_rank: number | null;
  your_urls: string[];
  co_mentioned_brands: string[];
  co_cited_domains: string[];
  sources: Source[];
  search_results: Source[];
  fan_out_queries: string[];
}

export interface Summary {
  total: number;
  total_ai_search_volume: number;
  volume_by_engine: Partial<Record<Engine, number>>;
  linked: number;
  unlinked: number;
  neither: number;
  citation_rate: number | null;
  branded: number;
  discovery: number;
  opportunities: number;
  top_cited_domains: { domain: string; answers: number; ai_search_volume: number }[];
  top_competitors: { name: string; answers: number; ai_search_volume: number }[];
  brand_name_hint: boolean;
  hidden_unrelated?: number;
}

export interface SearchInput {
  query: string;
  query_type: "domain" | "brand";
  brand_name: string;
  brand_domain: string;
  aliases: string[];
  category_words: string[];
  location_code: number;
  language_code: string;
  engines: Engine[];
  prompt_length: PromptLength;
  limit: number;
  keywords?: string[];
  refresh?: boolean;
}

export interface Params extends SearchInput {
  domain: string;
  brand: string;
  location_name: string;
  language_name: string;
}

export interface MentionsResult {
  id: number;
  kind?: "mentions";
  label?: string;
  created_at: string;
  params: Params;
  rows: Row[];
  summary: Summary;
  cost: number;
  cached: boolean;
  fetched_at: string | null;
  saved_cost?: number;
}

export interface Estimate {
  estimate_usd: number;
  calls: number;
  history_estimate_usd: number;
}

export interface HistoryResult {
  months: { month: string; engines: Partial<Record<Engine, { mentions: number; ai_search_volume: number }>> }[];
  engines: Engine[];
  location_name: string;
  cost: number;
  cached: boolean;
  fetched_at: string | null;
}

export type CheckKind = "mentions" | "keyword";

export interface PastSearch {
  id: number;
  kind: CheckKind;
  pinned: boolean;
  visibility: number | null;
  keywords: string[];
  limit: number | null;
  created_at: string;
  label: string;
  domain: string | null;
  brand: string | null;
  location_code: number;
  location_name: string;
  language_code: string;
  engines: Engine[];
  total_volume: number;
  citation_rate: number | null;
  prompts: number;
  cost: number;
  prompt_length: PromptLength;
}

export interface Compare {
  kind?: "mentions";
  newer: { id: number; created_at: string };
  older: { id: number; created_at: string };
  new_prompts: Row[];
  dropped_prompts: Row[];
  link_changes: { question: string; platform: Engine; from: LinkStatus; to: LinkStatus }[];
  kpi_delta: Record<string, number | null>;
}

export interface Usage {
  spent_today_usd: number;
  spent_total_usd: number;
  cap_usd: number;
}

export type YouStatus = "linked" | "named" | "linked_not_named" | "missing";

export interface KeywordRow extends Row {
  you: YouStatus;
  competitors: string[];
  gap: boolean;
}

export interface KeywordSummary {
  total: number;
  total_ai_search_volume: number;
  named: number;
  linked: number;
  missing: number;
  gaps: number;
  visibility: number | null;
  cited_rate: number | null;
  named_volume: number;
  gap_volume: number;
  share_of_voice: { name: string; answers: number; share: number; you: boolean }[];
  your_rank: number | null;
  brands_named: number;
}

export interface KeywordPart {
  keyword: string;
  rows: KeywordRow[];
  summary: KeywordSummary;
}

export interface KeywordResult {
  id: number;
  kind: "keyword";
  label?: string;
  created_at: string;
  params: Params & { keywords: string[] };
  keywords: KeywordPart[];
  summary: { keywords: number; total: number; total_ai_search_volume: number; named: number; linked: number; gaps: number; visibility: number | null; cited_rate: number | null };
  cost: number;
  cached: boolean;
  fetched_at: string | null;
  saved_cost?: number;
}

export interface KeywordCompare {
  kind: "keyword";
  newer: { id: number; created_at: string };
  older: { id: number; created_at: string };
  keywords: { keyword: string; in_older: boolean; visibility_delta?: number | null; cited_delta?: number | null;
    new_prompts?: string[]; dropped_prompts?: string[]; now_named?: string[]; no_longer_named?: string[] }[];
  kpi_delta: Record<string, number | null>;
}
