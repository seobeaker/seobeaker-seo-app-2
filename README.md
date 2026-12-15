# AI Visibility Lab (AI Brand Visibility Tracker)

See how your brand shows up inside AI answers. Two checks, same look as seo-app-1 (icon rail, light/dark):

- **Brand mentions**: the top prompts that mention you (below).
- **Keyword visibility**: for up to 5 keywords (e.g. "health insurance"), the top prompts that *contain the keyword*,
  whether or not you're in the answer. You get your **visibility** (% of answers that name you), **cited** rate,
  **share of voice** against the other brands named, and **gaps**: prompts where a competitor is named and you aren't.
  One DataForSEO call per keyword (the keyword is matched in the question only), so 3 keywords × 25 prompts ≈ $0.375.

Every check of either kind is saved in **Past checks**: pin, rename, reopen free, refresh, or compare with the previous
run of the same brand (for keyword checks: visibility change per keyword, prompts where you're newly named or dropped out).

Brand mentions in detail: Type a **domain** (or a brand name), pick a
**country** and the **AI engines** (Google AI Overviews, ChatGPT), and get the top **15 AI prompts**
that mention you, from the [DataForSEO](https://dataforseo.com/) LLM Mentions API. Each prompt is tagged:

- **Branded** (your name is in the question) or **Discovery** (only the AI brought you up)
- **Linked** (the AI cited your site), **Unlinked mention** (named, no link: an outreach opportunity) or **Linked, not named**
- **Mentioned / cited alongside**: the competitors in the same answer
- **Engine badge** and **AI search volume** with a 12‑month trend

Above the table: total AI search volume, citation rate, Branded vs Discovery, and the third‑party
sites AI cites most (where to get featured). There's also a **Historical** view (monthly mentions
since August 2025) and **Past checks** (every check is saved; reopen or compare for free).

![Screenshot (mock data)](docs/screenshot.png)

- Backend: Python FastAPI + httpx + SQLite. Your DataForSEO credentials stay on the server.
- Frontend: React + TypeScript + Vite.
- Design and endpoint details: [docs/PLAN.md](docs/PLAN.md). VPS: [docs/DEPLOY.md](docs/DEPLOY.md).

## 1. Set up your credentials

```bash
cp .env.example .env
```

Open `.env` and paste your DataForSEO **API** login and password (from
https://app.dataforseo.com/api-access):

```
DATAFORSEO_LOGIN=you@example.com
DATAFORSEO_PASSWORD=your-api-password
DATAFORSEO_MOCK=false
DAILY_SPEND_CAP_USD=3.0
```

To try it without spending anything, set `DATAFORSEO_MOCK=true`. The app then uses built‑in sample
answers (a yellow "Mock mode" badge shows in the header). Whatever domain you type is swapped into
the samples, so every feature works.

## 2a. Run with Docker (simplest)

```bash
docker compose up --build
```

Open http://localhost:8081 (8081 so it can run next to seo-app-1 on 8080). Everything is saved in
`./data/app.db`.

## 2b. Run with two terminals (while developing)

Needs Python 3.11+ and Node 20+.

```bash
# Terminal 1, the API
cd backend
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001
```

```bash
# Terminal 2, the web app
cd frontend
npm install
npm run dev
```

Open http://localhost:5174.

## Using it

- **Domain or brand**: type your domain and the app fills in the brand name (`cba.com.au` → "Cba").
  Fix it if it's wrong ("CommBank") and add **aliases** ("CBA, Commonwealth Bank"). The app remembers
  the name and aliases for that domain. The domain is used to check links, the name to check the
  question and answer text, so they don't need to match.
- **Country / engines**: with both engines ticked, every market is listed, ChatGPT markets first; a
  Google-only market then runs on Google AI Overviews alone. Tick just one engine to see only its markets. ChatGPT
  covers 16 country/language pairs (US English and Spanish, UK, Canada English and French, Australia,
  India English and Hindi, France, Germany, Italy, Netherlands, Poland, Spain, Sweden, Japan); Google AI
  Overviews covers many more. The list comes from DataForSEO's free Locations endpoint, so new markets
  appear by themselves. Under the list you see how many AI answers DataForSEO holds for that market.
- **Last seen**: both prompt tables show when DataForSEO last saw each answer, with a dot (green within
  30 days, blue within 90, amber older); hover for the first-seen date. Click the header to sort newest
  first, and use **Seen in 30 days / 90 days / Any time** to hide old answers. CSV and Copy table include
  First seen and Last seen as YYYY-MM-DD. No extra API cost: the dates come with every prompt.
- **Other languages**: category words are saved per language. In Japanese (and Chinese or Thai), which
  don't put spaces between words, long-tail means 12+ characters (`LONG_TAIL_MIN_CHARS`), measured in the
  app, so a 15-prompt check there fetches 100 rows (~$0.20).
- **Prompts: Long-tail / Short**: Long-tail (4+ words, the default) shows the conversational
  questions people ask AI; Short (1–3 words) shows brand and head-term searches. The word-count
  filter is sent to DataForSEO, so you still only pay for 15 rows. History covers all lengths.
- **How many**: 15 (default), 25, 50 or 100 prompts. Each call costs $0.10 + $0.001 per prompt, so
  100 prompts is about $0.20.
- **Only relevant prompts**: the brand name is matched in the question, the answer and the brands
  the AI named, not on source pages. As a safety net the app also hides any prompt where your brand
  isn't in the question or answer and your site isn't cited; the table shows "N unrelated hidden".
- **Category words** (optional): what the brand does, e.g. "health insurance, hospital cover, extras"
  for ahm. A prompt then only counts if the brand appears next to one of these words in the question
  or answer, so "AHM" the Ahmedabad cricket ground isn't taken for ahm the insurer. A link to your
  site always counts. The words are remembered with the brand, are checked in the app (no extra
  cost, and changing them re-uses the cached data), and an empty box turns the check off.
- **Filters**: ★ Opportunities (Discovery + Unlinked), Branded/Discovery, Linked/Unlinked, engine.
  Click a site in "Top cited source domains" to see the answers that cite it.
- **Click a row** for the full answer (your brand highlighted), the sources (your site marked),
  co‑mentioned brands and the follow‑up searches the AI ran.
- **Copy table** (pastes into Excel/Sheets) and **Export CSV**.
- **Historical**: press *Load history* (one call per engine, about $0.12 each, then cached).
- **Past checks** (rail icon): reopen any earlier check for free, filter by type, brand, keyword or country, pin,
  rename, and compare a check with the previous run of the same brand (new/dropped prompts, link changes).
- **Light / dark**: the sun icon at the bottom of the rail (same as seo-app-1). Your choice is remembered in this browser.

## Cost

DataForSEO charges **$0.10 per call + $0.001 per row**. One search = one call of 15 rows ≈
**$0.115**. The estimate shows on the Run button, the real cost of every call is logged, and the
header shows today's spend against `DAILY_SPEND_CAP_USD`. Repeats within `CACHE_TTL_DAYS` are free.

**First real search, please check:** the app sends your domain and brand name in one call
(`MENTIONS_TARGET_MODE=combined`). If DataForSEO only returns prompts containing *both*, you'll see
mostly "Linked" rows and few or no "Unlinked mention" rows. In that case set
`MENTIONS_TARGET_MODE=separate` (two calls merged, ≈ $0.23 a search).

## Tests

```bash
cd backend && pip install -r requirements-dev.txt && pytest     # mock data, no API calls
cd frontend && npm test
```

## Project layout

```
backend/   FastAPI app (app/), tests, Dockerfile
  app/analysis.py   the Branded/Discovery, link status, co-mention and summary rules
  app/services.py   DataForSEO requests, history, saved searches, compare
  app/mock.py       sample responses for mock mode
frontend/  React app (src/), Caddyfile(s), Dockerfile
docs/      PLAN.md, DEPLOY.md
```
