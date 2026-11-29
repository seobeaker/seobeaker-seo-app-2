# AI Brand Visibility Tracker — Plan

A personal tool that shows how a brand appears inside AI answers (Google AI
Overviews and ChatGPT), powered by the DataForSEO **AI Optimization API → LLM
Mentions**. Single user, self-hosted, same stack and conventions as seo-app-1.

## Goals

- Enter a **domain** (e.g. `example.com`) or a **brand keyword** (e.g. `Example`),
  pick a platform (Google AI Overview, ChatGPT, or both) and a market.
- See the **top 15 AI prompts** that mention it, ranked by AI search volume, each
  with the answer, the sources the AI cited, and whether *your* site was one of them.
- See **visibility analytics**: total mentions and AI search volume, split by
  platform, plus a monthly trend.
- See **citation insights**: which of your pages get cited, which other domains
  get cited for the same prompts, and which brands are named alongside yours.
- Never surprise you with cost: estimate before a run, daily spend cap, SQLite
  cache, mock mode. Same rules as seo-app-1.

## How the data works (what I verified in the docs)

DataForSEO keeps a database of AI answers. Each record is one **prompt**
(`question`) on one **platform** (`google` = AI Overview, model
`google_ai_overview`; `chat_gpt`) with the `answer` text (markdown), the
`sources` it cited (`domain`, `url`, `title`, `rank`/`position`, `snippet`,
`publication_date`), an `ai_search_volume` and 12 `monthly_searches`, and
`first_response_at` / `last_response_at`. ChatGPT records also carry
`search_results`, `brand_entities` (brands named in the answer, with
`category`) and `fan_out_queries`.

A **target** is up to 10 entities, each one of:
- `{"domain": "example.com", "search_scope": ["any"|"sources"|"search_results"], "include_subdomains": true}`
  (no `https://` or `www.`; `search_results` is ChatGPT only)
- `{"keyword": "example", "search_scope": ["any"|"question"|"answer"|"brand_entities"|"fan_out_queries"], "match_type": "word_match"|"partial_match"}`
- `{"url": "https://example.com/page", "include_subpaths": true}` (newer endpoints only)

Each entity can be `search_filter: "include"` (default) or `"exclude"`.
Location/language default to US / English (`location_code` 2840, `en`).
**ChatGPT data is US/English only.** Google AI Overview data covers about 92
locations (per the `locations_and_languages` docs); Australia is not named on the
pages I could read, so the first thing the build does is call that free endpoint
and confirm 2036 / English is there. If it is, **Australia (Google AI Overview) is
the default market**, with US for ChatGPT.

**History:** the database goes back to **August 2025**. `historical/live` gives
monthly mentions and AI search volume; `timeseries_delta` and
`timeseries_new_lost` give changes by day, week or month. Each prompt record
also has 12 `monthly_searches` and `first_response_at`/`last_response_at`.
All endpoints are Live (answer in the same response).

DataForSEO released a second generation of these endpoints; the old ones still
work but are labelled "replaced". **We build on the new ones.**

## DataForSEO endpoints used

| Purpose | Endpoint (POST, live) | Notes |
|---|---|---|
| **Top 15 prompts** | `ai_optimization/llm_mentions/search_mentions/live` | `target` = the domain or keyword, `order_by: ["ai_search_volume,desc"]`, `limit: 15`, optional `platform`, `filters` (up to 8). Replaces legacy `search/live`. |
| **Visibility totals** | `ai_optimization/llm_mentions/target_metrics/live` | Returns `aggregated_metrics` grouped by `total`, `platform`, `location`, `language`, `sources_domain`, `search_results_domain`, `brand_entities_title`, `brand_entities_category`; each with `mentions` + `ai_search_volume`. `internal_list_limit` up to 10. Replaces `aggregated_metrics/live`. |
| **Historic trend** | `ai_optimization/llm_mentions/historical/live` | Monthly `mentions` + `ai_search_volume` per `year`/`month`, back to August 2025. |
| *Optional:* new vs lost | `ai_optimization/llm_mentions/timeseries_new_lost/live` | `new_mentions` / `lost_mentions` per day/week/month. Off by default (extra $0.10). |
| **Your cited pages** | `ai_optimization/llm_mentions/top_mentioned_pages/live` | Target = your domain, `links_scope: "sources"`, `limit: 10`. Which of your URLs AI cites, with mentions + AI search volume. |
| **Competing cited domains** | `ai_optimization/llm_mentions/top_mentioned_domains/live` | Target = your brand keyword, `limit: 10`. Domains AI cites for prompts about you. |
| Market list | `ai_optimization/llm_mentions/locations_and_languages` | Free lookup, stored in SQLite (30 day refresh). |
| *Phase 2:* competitor compare | `ai_optimization/llm_mentions/multi_target_metrics/live` | You vs up to N competitors side by side. |

Before coding, each request/response shape gets confirmed against the live docs
with one real call per endpoint, saved as the mock fixture. The docs have a few
inconsistencies (default platform, `rank` vs `position` on sources, internal list
limits), so the client reads both spellings defensively.

## Inputs

- **Target type:** Domain or Brand keyword (toggle). Optional second field: when
  you enter a domain you can also give the brand name, which unlocks the
  "mentioned in the answer but not cited" signal (see below).
- **Domain options:** include subdomains (on by default); scope = cited as a
  source (default) / any.
- **Keyword options:** match = whole word (default) / partial; scope = anywhere
  (default) / prompt only / answer only / brand entities.
- **Platform:** Both (default) / Google AI Overview / ChatGPT.
- **Market:** country + language from the LLM Mentions list. US/English default
  (only market with ChatGPT). ChatGPT option is disabled for other markets.
- **Exclude words (optional):** drop prompts containing a word (e.g. "jobs",
  "login"), sent as `filters` so we don't pay for rows we throw away.

## Screen 1: Top 15 prompts

A table, one row per prompt, sorted by AI search volume:

| Column | Source |
|---|---|
| # | rank in this list |
| Prompt | `question` |
| Platform | icon for Google AI Overview / ChatGPT |
| AI search volume | `ai_search_volume` |
| Trend | sparkline of `monthly_searches` |
| Your status | **Cited** (your domain in `sources`) / **Mentioned** (brand named in answer or `brand_entities`, not cited) / both |
| Your best source rank | lowest `rank` of your domain in `sources` (1 = first citation) |
| Sources | count of `sources`; your share of them |
| Other brands named | top `brand_entities` titles (ChatGPT) |
| Last seen | `last_response_at` |

Click a row to open a side panel with the full answer (rendered markdown, your
brand highlighted), the full ordered source list (your URLs highlighted, with
links), fan-out queries and brand entities.

Toolbar: copy table (tab separated, pastes into Excel/Sheets), CSV export, and a
"show 50" option for when 15 is not enough (one more call; costs more rows).

## Screen 2: Visibility analytics

- **KPI tiles:** total mentions, total AI search volume, % of the top 15 where
  you are cited, average source rank when cited.
- **By platform:** mentions and AI search volume, Google vs ChatGPT (bar).
- **Historic trend:** monthly mentions and AI search volume since August 2025
  (`historical/live`), one line per platform.
- **Market split** (when "all markets" is chosen later): by `location`/`language`.

## Screen 3: Citation insights

- **Your most cited pages:** URL, mentions, AI search volume (top_mentioned_pages).
- **Domains AI cites for prompts about you:** top 10 domains with mentions and
  volume, your domain highlighted (top_mentioned_domains / `sources_domain`).
  This is the "who else is winning the citation" list.
- **Brands named alongside you:** `brand_entities_title` and category (ChatGPT).
- **Cited vs mentioned gap:** prompts where you are named but not linked, the
  quickest content/PR wins.

## Saved brands and history

- Save a target (domain + brand + market + platform) as a **tracked brand**.
- Each run stores a **snapshot** (KPIs + the top 15). A history view shows how
  KPIs and rank in the top 15 change across your own runs, independent of the
  API's own trend data. No automatic schedule in v1; you press Refresh (a weekly
  cron job is a small later add).

## Cost estimates

From the pricing page: **$0.10 per request + $0.001 per row returned** (Live).
So the request fee dominates, not the rows. One full brand report:

| Call | Rows | Cost |
|---|---|---|
| search_mentions, limit 15 | 15 | $0.115 |
| target_metrics | aggregates | ~$0.10 |
| historical (Aug 2025 → now, ~16 months) | ~16 | ~$0.116 |
| top_mentioned_pages, limit 10 | 10 | $0.11 |
| top_mentioned_domains, limit 10 | 10 | $0.11 |
| **Total** | | **≈ $0.55 per report** |

"Both platforms" is a single call when `platform` is omitted, so it costs the
same. "Show 50 prompts" adds about $0.15. Cached repeats are free.

To keep it cheaper, the report runs in two steps: **prompts + totals (~$0.22)**
when you press Run, and citations + history (~$0.34) load when you open those
tabs. The estimate is shown on each button. Like seo-app-1 the price model lives
in `.env` and the real `cost` from each response is what gets logged.

DataForSEO may need AI Optimization activated or a minimum balance on your
account. Check the dashboard.

## Caching

Same as seo-app-1: SQLite `api_cache`, key = SHA-256 of endpoint + request
body. Default TTL **7 days** (AI answer data is refreshed more often than
keyword data, so shorter than seo-app-1's 30). The Refresh button bypasses it.
Each screen shows "data from <fetched_at>".

## Daily spend cap

Same as seo-app-1: every call's real `cost` goes into `api_calls`. Before a run,
if today's spend plus the estimate would pass `DAILY_SPEND_CAP_USD` (default
**$3.00**, about five full reports), the backend refuses with HTTP 402 and a clear message; nothing is
called. The header shows "Today: $1.10 of $3.00".

## Mock mode

`DATAFORSEO_MOCK=true` serves bundled sample responses for every endpoint
(fictional brand, both platforms, realistic sources), so the whole UI works with
no credentials and no cost. pytest uses the same fixtures, plus tests for the
cited/mentioned logic, cost estimate, cache hit, and the 402 cap.

## Architecture and stack (reused from seo-app-1)

```
Browser (React SPA)
   │  /api/*  (DataForSEO credentials never reach the browser)
   ▼
FastAPI backend ── httpx ──► api.dataforseo.com/v3/ai_optimization/llm_mentions/*
   │
   └── SQLite (data/app.db): cache, spend log, locations, tracked brands, snapshots
```

- **Backend:** Python 3.12, FastAPI, httpx (async, retry on 429/5xx), stdlib
  `sqlite3`, pydantic-settings. Same `config.py`, `db.py`, `dataforseo.py`
  (client with cache + cap) and `mock.py` layout, copied and trimmed from
  seo-app-1.
- **Frontend:** React + TypeScript + Vite + Tailwind CSS + TanStack Table, a
  small markdown renderer for answers, a light chart lib for the trend.
- **Run:** `docker compose up --build` → http://localhost:8081 (8081 so it can run
  next to seo-app-1 on 8080). Two-terminal dev mode also works.
- **VPS later:** same `docker-compose.prod.yml` + Caddyfile with Let's Encrypt
  and basic auth as seo-app-1.

## API (backend)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Status, mock mode |
| GET | `/api/markets` | LLM Mentions locations/languages, flagged with ChatGPT support |
| POST | `/api/estimate` | Estimated cost of a report |
| POST | `/api/report` | Runs the report (prompts + metrics + trend + citations); `refresh` flag bypasses cache |
| POST | `/api/prompts` | Prompts only, for "show 50" |
| GET | `/api/usage` | Today's spend vs cap |
| GET/POST/DELETE | `/api/brands`, `/api/brands/{id}`, `/api/brands/{id}/snapshots` | Tracked brands and run history |

## Build order

1. Scaffold from seo-app-1 (config, db, client, cap, cache, Docker), mock fixtures.
2. Top 15 prompts table + answer side panel (mock), then live check with real creds.
3. Analytics and citation screens.
4. Tracked brands + snapshots, CSV/copy export.
5. README, DEPLOY.md, tests green.

## Out of scope for v1

- Competitor comparison (multi_target_metrics), phase 2.
- Scheduled weekly refresh and email alerts.
- Live LLM querying (LLM Responses / LLM Scraper APIs) to test your own prompts.
- Multi-user accounts.
