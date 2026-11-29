# AI Brand Visibility Tracker — Plan

Type a **domain** or **brand keyword**, pick a **country** and the **AI engines**
to include, and get up to **15 AI prompts** that mention you, each tagged with
what matters to a marketer: was it a **Branded** or **Discovery** prompt, did the
AI **link** to you or only name you, **who else** it mentioned, which **engine**
it came from, and how much **AI search volume** it has.

Powered by the DataForSEO **AI Optimization API → LLM Mentions**. Single user,
self-hosted, same stack and conventions as seo-app-1.

---

## 1. What the data gives us (verified in the DataForSEO docs)

DataForSEO keeps a database of 280M+ real AI prompts and answers. One call to
`POST ai_optimization/llm_mentions/search_mentions/live` returns matching
records. Each record has:

| Field | Meaning | Engines |
|---|---|---|
| `platform`, `model_name` | `google` (`google_ai_overview`) or `chat_gpt` | both |
| `question` | the prompt the user asked | both |
| `answer` | the AI answer, markdown | both |
| `sources[]` | links the AI cited: `domain`, `url`, `title`, `rank`, `snippet` | both |
| `search_results[]` | web results ChatGPT pulled: `domain`, `url`, `title`, `position` | ChatGPT only |
| `brand_entities[]` | brands named in the answer: `title`, `category` | ChatGPT only |
| `ai_search_volume`, `monthly_searches[]` | estimated AI demand + 12-month history | both |
| `first_response_at`, `last_response_at` | when the answer was first / last seen | both |

**Engines available:** Google AI Overviews and ChatGPT. Those are the only two
LLM Mentions has today. **ChatGPT is US / English only.** Google AI Overviews
covers about 92 locations. Australia is not named on the docs pages I could
read, so step 1 of the build is to call the free `locations_and_languages`
endpoint and confirm it.

**Price:** $0.10 per request + $0.001 per row. One search of 15 prompts =
**about $0.115**.

---

## 2. User inputs

| Input | UI | Notes |
|---|---|---|
| **Domain or brand** | One text box with a `Domain / Brand` toggle (auto-detected: anything with a dot and no spaces is a domain) | Domain is cleaned to `example.com` (no `https://`, `www.`, path). |
| **Brand name** | Small text box, shown when the input is a domain, prefilled from the domain (`notion.so` → `Notion`), editable | Needed for the Branded/Discovery and Unlinked checks, which look for the *name*, not the domain. |
| **Brand domain** | Small optional text box, shown when the input is a brand | Needed to tell Linked from Unlinked. Without it, link status shows "Unknown". |
| **Country** | Searchable dropdown from `locations_and_languages`, default **Australia** (if confirmed), else US | Language is set automatically (English where available). |
| **AI engines** | Two checkboxes with logos: **Google AI Overviews**, **ChatGPT** (both on by default) | ChatGPT is greyed out with a "US only" tooltip when the country isn't the US. At least one must be on. |
| **Results** | Fixed at 15 | The backend asks for 15, sorted by AI search volume. |

**When the brand name and domain differ** (e.g. `cba.com.au` = "CommBank",
`mybrandhq.com` = "MyBrand"): nothing breaks, because the two are used for
different checks (domain → links, name → mentions and Branded/Discovery). You
just correct the prefilled name, and add other names people use in **Aliases**
("Commonwealth Bank", "CBA"). The app **remembers the brand name and aliases per
domain**, so you only fix it once. If the domain is cited in several answers but
the name never matches, the app shows a hint: "Your brand name may be wrong, check
it or add an alias."

Below the inputs: **Run** button showing the estimated cost ("Run · ~$0.12"),
and the header shows today's spend vs the daily cap.

---

## 3. How the backend gets the 15 prompts

One request per search:

```json
POST /v3/ai_optimization/llm_mentions/search_mentions/live
[{
  "target": [
    {"domain": "notion.so", "include_subdomains": true, "search_scope": ["any"]},
    {"keyword": "notion", "match_type": "word_match", "search_scope": ["question", "answer", "brand_entities"]}
  ],
  "platform": "chat_gpt",          // omitted when both engines are ticked
  "location_code": 2036,
  "language_code": "en",
  "order_by": ["ai_search_volume,desc"],
  "limit": 15
}]
```

- **Domain input:** target = the domain (cited anywhere) **and** the brand name
  (named in prompt or answer), so we catch both linked and unlinked mentions.
- **Brand input:** target = the brand keyword; plus the brand domain if given.
- **Both engines ticked:** `platform` is left out, so one call returns both.
  Only one engine ticked: `platform` is set.
- **To confirm on the first live call:** whether two target entities are
  combined as OR (what we want). If DataForSEO treats them as AND, the backend
  makes two calls (domain, brand), merges and de-duplicates by
  platform + question, sorts by volume, and keeps the top 15. That doubles the
  cost to ~$0.23, and the estimate would say so.

---

## 4. The four insights, and exactly how each is worked out

All four come from the 15 records already returned, so they cost nothing extra.
The backend computes them (`analysis.py`), so they are unit tested and the
browser just displays them.

### 4.1 Branded vs Discovery
- **Branded:** the brand name appears in the `question`. Example: "Is Notion
  worth it?" The person already knows you.
- **Discovery:** the brand is *not* in the question but appears in the answer,
  sources or brand entities. Example: "best project management apps". The AI
  introduced you, which is high-value organic discovery.
- Matching: case-insensitive, whole word, also matches the domain's name part
  (`notion.so` → `notion`) and simple variants (spaces/hyphens removed, possessive
  `'s`). You can add extra aliases (e.g. "Notion AI") in an "Aliases" field.

### 4.2 Citation & link status
For each prompt, one of:

| Status | Rule | Meaning |
|---|---|---|
| **Linked** | your domain (or a subdomain) is in `sources` or `search_results` | the AI sent a clickable link |
| **Unlinked mention** | brand named in `answer` or `brand_entities`, but your domain is not in `sources` / `search_results` | **outreach / SEO opportunity** |
| **Linked, not named** | your domain is cited, but the name isn't in the answer text | your content is used as evidence |
| **Unknown** | brand input with no brand domain given | can't check links |

For linked prompts we also show **your best source rank** (1 = first citation)
and the cited URL(s).

### 4.3 Co-mentioned competitors
- **ChatGPT:** other `brand_entities` titles in the same answer (excluding yours),
  in the order they appear. Shown as "Mentioned alongside Asana, Monday.com, ClickUp".
- **Google AI Overviews:** there are no `brand_entities`, so we use the **other
  domains in `sources`** ("Cited alongside asana.com, monday.com"), excluding
  generic sites (wikipedia.org, reddit.com, youtube.com, g2.com etc., on an
  editable ignore list).
- Across all 15 prompts, a "Top competitors" list counts how often each
  appears, with the AI search volume of the prompts they share with you.

### 4.4 Platform badges & volume
- Each row gets a badge: **ChatGPT** or **Google AI Overview**.
- `ai_search_volume` is shown as a number, with a 12-month sparkline from
  `monthly_searches`.
- The summary splits total AI search volume by engine, so you can see where the
  demand is.

### 4.5 Summary cards (top of the page, before the 15 rows)
Computed from the same 15 records, so free:

| Card | Rule |
|---|---|
| **Total AI search volume** | sum of `ai_search_volume` across the 15 prompts, with a small Google / ChatGPT split |
| **Citation rate** | % of the 15 answers where your domain is in `sources`/`search_results` (Linked), vs % where you are only named in text (Unlinked). Shown as one bar: Linked · Unlinked · Neither |
| **Top cited source domains** | count of every third-party domain in `sources` across the 15 answers (your own domain excluded), top 5–8, e.g. "g2.com · 9 answers, reddit.com · 7, forbes.com · 4". Tells you where to get featured to influence AI answers. Click one to filter the table to answers citing it |
| **Branded vs Discovery** | count of each (from 4.1) |

Note: this card counts review sites and forums (G2, Reddit, Forbes) on purpose,
because those are the places to get featured. The ignore list in 4.3 only
applies to the *competitors* list, so G2 is never shown as a competitor.

### 4.6 Current vs Historical toggle
A toggle above the results: **Current | Historical**.

- **Current** (default): the 15 prompts and summary cards above, from
  `search_mentions/live`.
- **Historical:** a month-by-month view for the same brand, country and engines,
  from `POST ai_optimization/llm_mentions/historical/live`. Data goes back to
  **August 2025**. Shows:
  - a line chart of **mentions** and **AI search volume** per month, one line per
    engine;
  - a month table with the change vs the previous month (↑/↓ %);
  - a "since" picker (default: all months available).
- The historical call is made **only when you switch to Historical** (~$0.12,
  then cached 7 days), so a normal search stays at ~$0.115.
- Note: "live" in DataForSEO's endpoint names means "answer comes back
  immediately", not "asks ChatGPT right now". Both views read DataForSEO's
  database of collected AI answers. Asking ChatGPT a fresh prompt in real time
  is a different API (LLM Responses) and is listed under "Later".

---

## 5. Frontend plan

**Stack:** React + TypeScript + Vite (same as seo-app-1). Styling is plain CSS
taken from the approved mock-up instead of Tailwind, and the table is a plain
table (15 rows don't need TanStack). Answers use a tiny built-in markdown
renderer that escapes HTML, so no extra dependency.

**Layout (one page):**

```
┌ Header: AI Brand Visibility · Today $0.23 of $3.00 · [Mock] badge ┐
├ Search bar ─────────────────────────────────────────────────────┤
│ [Domain|Brand] [ notion.so          ] Brand name [Notion ]       │
│ Country [Australia ▾]  Engines [x] Google AIO  [ ] ChatGPT (US)  │
│                                              [ Run · ~$0.12 ]    │
├ Summary cards ──────────────────────────────────────────────────┤
│ AI volume 60k     | Citation rate 40%   | Top cited sources      │
│ Google 48k·GPT 12k| Linked 6 · Text 7   | g2 9 · reddit 7 · ...  │
│ Branded 4 · Discovery 11                | Top rivals: Asana, ... │
├ Results table (15 rows) ────────────────────────────────────────┤
│ # | Prompt | Engine | Type | Link status | Rank | Alongside | Vol│
├ Row detail drawer (click a row) ────────────────────────────────┤
│ Full answer (brand highlighted) · sources list (yours marked)    │
│ · co-mentioned brands · first/last seen · copy outreach note     │
└─────────────────────────────────────────────────────────────────┘
```

**Table columns:** #, Prompt, Engine badge, **Branded / Discovery** chip,
**Link status** chip (green Linked, amber Unlinked), best source rank,
"Mentioned alongside" (first 3 + "+2"), AI search volume + sparkline, last seen.

**Interactions:**
- Quick filters above the table: All / Branded / Discovery, All / Linked /
  Unlinked, and engine. These filter the 15 rows in the browser (free).
- Sort by any column.
- **Opportunities** shortcut: Discovery + Unlinked, sorted by volume. This is
  the outreach list.
- Copy table (tab separated, pastes into Excel/Sheets) and CSV export, as in
  seo-app-1.
- Refresh button (bypasses the cache, shows the cost).
- **Past searches** panel (button in the header): every search you've run, newest
  first, with date, domain/brand, country, engines and headline numbers
  (AI volume, citation rate). Search it by brand, filter by country. Click one
  to reopen it exactly as it was, for free. Delete removes one. Saved runs are
  kept forever; the 7-day cache only decides whether a *new* Run calls the API.
- **Compare with an earlier run** of the same brand: shows which prompts are new
  or dropped, and how citation rate and AI volume changed.

**Components:** `SearchBar`, `CountryPicker`, `EnginePicker`, `SummaryCards`,
`MentionsTable`, `MentionDrawer`, `StatusChip`, `EngineBadge`, `Sparkline`,
`SpendMeter`. `api.ts` + `types.ts` mirror the backend schema.

---

## 6. Backend plan

**Stack:** Python 3.12, FastAPI, httpx (async, retries on 429/5xx),
pydantic-settings, stdlib `sqlite3`. Copied and trimmed from seo-app-1.

**Modules:**

| File | Job |
|---|---|
| `config.py` | Settings from `.env` (creds, mock, cap, cache TTL, prices, default country, competitor ignore list) |
| `db.py` | SQLite: `api_cache`, `api_calls` (spend log), `locations`, `searches` (recent searches + results) |
| `dataforseo.py` | Client: cache lookup → spend cap check → call → log real `cost` → cache. Same as seo-app-1. |
| `mock.py` + `fixtures/` | Sample responses for a fictional brand on both engines |
| `llm_mentions.py` | Builds the `search_mentions` request from the inputs (target entities, platform, location), handles the OR/AND fallback |
| `analysis.py` | Pure functions: `classify_prompt` (Branded/Discovery), `link_status`, `co_mentions`, `summary` |
| `main.py` | FastAPI routes |

**API:**

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Status, mock mode |
| GET | `/api/markets` | Countries + languages, each flagged with the engines it supports |
| POST | `/api/estimate` | Cost of a search before running it |
| POST | `/api/mentions` | Run a search; body `{query, query_type, brand_name, brand_domain, aliases, location_code, language_code, engines[], refresh}` |
| GET | `/api/searches?q=&country=` | All past searches (summary rows) |
| GET/DELETE | `/api/searches/{id}` | Reopen a past search exactly as saved / delete it |
| GET | `/api/searches/{id}/compare/{other_id}` | New / dropped prompts and KPI changes between two runs |
| POST | `/api/history` | Monthly mentions + AI search volume for the same inputs (Historical toggle) |
| GET | `/api/usage` | Today's spend vs cap |

**`/api/mentions` response (per prompt):**
`{id, platform, model_name, question, answer, ai_search_volume, monthly_searches,
first_seen, last_seen, prompt_type: "branded"|"discovery", link_status:
"linked"|"unlinked"|"linked_not_named"|"unknown", best_source_rank, your_urls[],
co_mentioned_brands[], co_cited_domains[], sources[]}` plus a `summary` block
`{total, total_ai_search_volume, volume_by_engine, citation_rate, linked, unlinked,
neither, branded, discovery, top_cited_domains[{domain, answers, ai_search_volume}],
top_competitors[]}`
and `{cost, cached, fetched_at}`.

**Validation:** at least one engine; ChatGPT only allowed with US/English (the
API would return nothing otherwise, and we don't want to pay for that); domain
cleaned; brand name 1–250 chars.

---

## 7. Cost, cache, spend cap, mock mode

- **Cost:** ~$0.115 per search (15 rows), ~$0.23 if the OR fallback needs two
  calls. Price model lives in `.env`; the real `cost` from each response is
  logged.
- **Cache:** SQLite, key = SHA-256 of endpoint + request body, **7 days**
  default. Refresh bypasses it. Re-opening a recent search is free.
- **Daily spend cap:** `DAILY_SPEND_CAP_USD=3.00`. If today's spend plus the
  estimate would go over, the backend refuses with HTTP 402 and a clear message.
- **Mock mode:** `DATAFORSEO_MOCK=true` runs the whole app on sample data with
  no credentials and no cost.

---

## 8. Tests

pytest with the mock fixtures:
- Branded vs Discovery on tricky cases ("notion" inside "notional", possessives,
  aliases, brand only in the sources).
- Link status for each of the four cases, including subdomains.
- History: request uses the same target/platform/location; month deltas.
- Summary cards: volume total, citation rate maths, top cited domains (own
  domain excluded, each domain counted once per answer).
- Co-mentions: own brand excluded, ignore list applied, Google uses domains.
- Request builder: platform omitted for both engines, ChatGPT rejected outside
  the US, limit 15, order by volume.
- Cache hit costs $0; spend cap returns 402.

Frontend: vitest for the filter/format helpers (as in seo-app-1).

---

## 9. Running

- `docker compose up --build` → http://localhost:8081 (8081 so it runs beside
  seo-app-1 on 8080).
- Dev: `uvicorn` on :8001 + `npm run dev` on :5174 (Vite proxies `/api`).
- VPS later: same `docker-compose.prod.yml` + Caddy (HTTPS + basic auth) as
  seo-app-1.

---

## 10. Build order

1. Scaffold from seo-app-1; one live call to `locations_and_languages` (free) to
   confirm Australia, and one `search_mentions` call (~$0.12) to confirm the
   response shape and the OR behaviour. Save both as mock fixtures.
2. Backend: request builder, `analysis.py`, `/api/mentions`, tests.
3. Frontend: search bar, table, chips, summary cards, drawer.
4. Filters, Opportunities view, export, recent searches.
5. README, DEPLOY.md.

## 11. Later (not v1)

- Real-time check: ask ChatGPT / Gemini / Perplexity a prompt right now
  (LLM Responses API) to see today's answer.
- Your most-cited pages and top cited domains (`top_mentioned_pages`,
  `top_mentioned_domains`, ~$0.11 each).
- Compare against named competitors (`multi_target_metrics`).
- More than 15 prompts, scheduled weekly re-runs, alerts.
