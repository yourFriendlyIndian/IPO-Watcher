# IPO Analysis AI Automation

An AI-powered automation system that analyzes upcoming Indian IPOs and delivers scored investment recommendations by combining Red Herring Prospectus (RHP) analysis, YouTube analyst sentiment, and live market conditions.

---

## High-Level Design

```
┌─────────────────────────────────────────────────────────────────────┐
│                        n8n Workflow Orchestrator                    │
│   Schedule (Mon/Thu 7AM IST) ──► Discover IPOs ──► Split per IPO   │
│                                        │                            │
│                          ┌─────────────┼─────────────┐             │
│                          ▼             ▼             ▼             │
│                     Analyze RHP  Analyze YouTube  Market Risk       │
│                          │             │             │             │
│                          └─────────────┴─────────────┘             │
│                                        │                            │
│                                 Generate Report                     │
│                                        │                            │
│                          ┌─────────────┼─────────────┐             │
│                          ▼             ▼             ▼             │
│                       Telegram       Notion     Google Sheets       │
└─────────────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────────────┐
│                       Python Backend (FastAPI)                       │
│                                                                      │
│   scrapers/          processors/           aggregator/               │
│   ├─ Chittorgarh     ├─ rhp_processor      ├─ scoring_engine         │
│   ├─ rhp_downloader  ├─ youtube_processor  └─ report_builder         │
│   └─ market_data     └─ market_risk                                  │
│                                                                      │
│   ai/  (provider abstraction — swap Claude ↔ OpenAI via .env only)  │
│   ├─ base_provider   ├─ claude_provider   ├─ openai_provider         │
│   └─ provider_factory                                                │
└──────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────┐
│     Web Dashboard (FastAPI port 8080)│
│     Browse all generated reports     │
└─────────────────────────────────────┘
```

### Scoring Formula
```
Final Score = (RHP × 45%) + (YouTube × 30%) + (Market × 25%)

Score → Recommendation:
  80-100  STRONG SUBSCRIBE
  65-79   SUBSCRIBE
  50-64   NEUTRAL
  35-49   AVOID
  0-34    STRONG AVOID

Hard Overrides (applied after scoring):
  India VIX > 22              → cap at NEUTRAL
  RHP + YouTube both AVOID    → force AVOID
  Debt/Equity > 3.0           → deduct 20 pts
  Revenue decline 2+ years    → deduct 15 pts
```

---

## Project Structure

```
IPO/
├── .env.example              # Template — copy to .env and fill in keys
├── config.py                 # Central config loader (reads .env)
├── requirements.txt          # All Python dependencies
│
├── ai/                       # AI provider abstraction layer
│   ├── base_provider.py      # Abstract interface (AIMessage, AIResponse)
│   ├── provider_factory.py   # get_provider() — reads AI_PROVIDER from .env
│   ├── claude_provider.py    # Anthropic Claude implementation
│   ├── openai_provider.py    # OpenAI GPT implementation
│   └── prompts/              # Prompt templates for each analysis type
│       ├── rhp_analysis.txt
│       ├── youtube_summary.txt
│       ├── market_risk.txt
│       └── final_report.txt
│
├── scrapers/                 # Data acquisition
│   ├── chittorgarh_scraper.py  # Upcoming IPO discovery
│   ├── rhp_downloader.py       # RHP PDF download (SEBI EDGAR → NSE → BSE)
│   └── market_data_scraper.py  # FII/DII data from NSE API
│
├── processors/               # Data processing + AI analysis
│   ├── rhp_processor.py      # PDF parse → chunk → AI analysis
│   ├── youtube_processor.py  # YouTube search + transcript + AI summary
│   └── market_risk_processor.py  # Nifty/VIX/FII scoring
│
├── aggregator/               # Scoring and report assembly
│   ├── scoring_engine.py     # Weighted score + hard overrides → recommendation
│   └── report_builder.py     # Assembles final JSON + Telegram/Sheets format
│
├── output/                   # Delivery channels
│   ├── telegram_sender.py
│   ├── notion_writer.py
│   └── sheets_writer.py
│
├── api/                      # FastAPI HTTP server (n8n calls these)
│   ├── server.py             # App entry point + API key middleware
│   └── routes/
│       ├── ipo_discovery.py  # POST /discover-ipos
│       ├── rhp_analysis.py   # POST /analyze-rhp
│       ├── youtube_analysis.py  # POST /analyze-youtube
│       ├── market_risk.py    # POST /market-risk
│       └── report.py         # POST /generate-report
│
├── dashboard/                # Web UI (port 8080)
│   ├── app.py
│   └── templates/
│       ├── index.html        # Report list
│       └── report.html       # Report detail
│
├── n8n/
│   └── workflows/
│       └── ipo_analysis_main.json  # Import this into n8n
│
├── storage/                  # Auto-created at runtime
│   ├── pdfs/                 # Downloaded RHP PDFs
│   ├── transcripts/          # YouTube transcripts
│   ├── cache/                # Intermediate JSON (IPO list, market risk)
│   └── reports/              # Final JSON reports (one per IPO)
│
└── tests/
    ├── test_scrapers.py
    ├── test_ai_providers.py
    ├── test_aggregator.py
    └── fixtures/
        └── sample_rhp_excerpt.txt
```

---

## Package Overview

### `ai/` — AI Provider Abstraction
Decouples all LLM calls from provider-specific code. Every module calls `get_provider()` and uses the `BaseAIProvider` interface. Switching providers requires only changing one `.env` variable — no code changes.

- **`base_provider.py`** — Defines `AIMessage`, `AIResponse`, and the `BaseAIProvider` abstract class with `complete()` and `count_tokens()` methods.
- **`claude_provider.py`** — Uses the `anthropic` SDK. Best for large documents (RHP PDFs).
- **`openai_provider.py`** — Uses the `openai` SDK. Uses `tiktoken` for accurate token counting.
- **`provider_factory.py`** — Singleton `get_provider()` function cached with `lru_cache`.
- **`prompts/`** — Plain-text prompt templates loaded at runtime. Edit these to tune AI analysis without touching Python code.

### `scrapers/` — Data Acquisition
- **`chittorgarh_scraper.py`** — Scrapes `chittorgarh.com` for upcoming IPO listings (name, dates, price band, lot size, issue size, GMP). Results cached for 6 hours.
- **`rhp_downloader.py`** — Searches SEBI EDGAR → NSE → BSE for the RHP PDF. Downloads to `storage/pdfs/{company-slug}/rhp.pdf`. Validates file size and PDF header.
- **`market_data_scraper.py`** — Fetches FII/DII net buy/sell data from the NSE API for the last N trading days.

### `processors/` — Analysis Engines
- **`rhp_processor.py`** — Most complex module. Extracts text by section (Risk Factors, Objects of Issue, Financials, etc.), chunks large sections to fit token limits, runs AI analysis per chunk, then synthesizes into a single `RHPAnalysis` result.
- **`youtube_processor.py`** — Searches YouTube Data API v3 for analyst videos, fetches transcripts via `youtube-transcript-api` (free, no quota cost), summarizes each via AI, then aggregates into a consensus score.
- **`market_risk_processor.py`** — Fetches Nifty 50, India VIX, and Sensex via `yfinance`. Combines with FII/DII data to produce a risk score (0–1) and recommendation modifier. Cached for 4 hours.

### `aggregator/` — Scoring & Report Building
- **`scoring_engine.py`** — Applies weighted formula, hard override rules, and maps final score to recommendation label.
- **`report_builder.py`** — Combines all analysis into a single report dict, generates AI narrative via final report prompt, formats Telegram message and Google Sheets row, saves JSON to `storage/reports/`.

### `output/` — Delivery
- **`telegram_sender.py`** — Sends Markdown-formatted message to Telegram bot. Also used for error alerts.
- **`notion_writer.py`** — Creates a new Notion database page with structured properties + narrative body.
- **`sheets_writer.py`** — Appends a summary row to Google Sheets via service account credentials. Auto-creates header row if sheet is empty.

### `api/` — FastAPI HTTP Server
The Python backend that n8n calls. Protected by `X-API-Key` header middleware. All endpoints accept/return JSON.

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check + shows active AI provider |
| `/discover-ipos` | POST | Scrape upcoming IPOs |
| `/analyze-rhp` | POST | Download + AI-analyze RHP PDF |
| `/analyze-youtube` | POST | YouTube search + transcript analysis |
| `/market-risk` | POST | Current Nifty/VIX/FII market risk |
| `/generate-report` | POST | Score + report + deliver to all outputs |

### `dashboard/` — Web UI
A lightweight FastAPI app (separate process, port 8080) that reads JSON files from `storage/reports/` and renders them as HTML. No database needed.

### `n8n/` — Workflow Orchestrator
A pre-built n8n workflow JSON that wires all 5 API endpoints together. Runs on a schedule (Mon/Thu 7AM IST) or manually triggered. Handles one IPO at a time in sequence to respect API rate limits.

---

## Setup

### 1. Prerequisites
- Python 3.11+
- n8n (self-hosted or cloud)

### 2. Install Dependencies
```bash
cd /Users/nikhilprasanna/IPO-Watcher
pip install -r requirements.txt
```

Or with a virtual environment (recommended):
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure Environment
```bash
cp .env.example .env
```

Open `.env` and fill in:

```bash
# Required — pick one AI provider
AI_PROVIDER=claude              # or "openai"
ANTHROPIC_API_KEY=sk-ant-...   # if using claude
OPENAI_API_KEY=sk-...          # if using openai

# Required for YouTube analysis
YOUTUBE_API_KEY=AIza...

# Required for Telegram alerts
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...

# Optional — Notion output
NOTION_API_KEY=secret_...
NOTION_DATABASE_ID=...

# Optional — Google Sheets output
GOOGLE_SHEETS_ID=...
GOOGLE_CREDENTIALS_JSON=./google-creds.json

# Internal API security key
API_SECRET_KEY=<generate with: python -c "import secrets; print(secrets.token_hex(32))">
```

### 4. External Service Setup

**Telegram Bot**
1. Message `@BotFather` → `/newbot` → copy token → `TELEGRAM_BOT_TOKEN`
2. Add bot to your group, then fetch: `https://api.telegram.org/bot{TOKEN}/getUpdates`
3. Copy `chat_id` → `TELEGRAM_CHAT_ID`

**Google Sheets**
1. Google Cloud Console → Enable Sheets API + Drive API
2. Create Service Account → download JSON credentials → set `GOOGLE_CREDENTIALS_JSON`
3. Share your Sheet with the service account email
4. Copy Sheet ID from URL → `GOOGLE_SHEETS_ID`

**Notion**
1. `notion.so/my-integrations` → Create integration → copy token → `NOTION_API_KEY`
2. Create a database, share it with your integration
3. Copy database ID from URL → `NOTION_DATABASE_ID`

---

## Running the Project

### Start the API Server (n8n backend)
```bash
cd /Users/nikhilprasanna/IPO-Watcher
uvicorn api.server:app --host 0.0.0.0 --port 8001 --reload
```
API available at: `http://localhost:8001`
Interactive docs: `http://localhost:8001/docs`

### Start the Web Dashboard
```bash
uvicorn dashboard.app:app --host 0.0.0.0 --port 8080 --reload
```
Dashboard available at: `http://localhost:8080`

### Run Both Together (background)
```bash
uvicorn api.server:app --port 8001 &
uvicorn dashboard.app:app --port 8080 &
```

---

## Switching AI Provider

No code changes needed. Just edit `.env`:

```bash
AI_PROVIDER=claude    # Use Anthropic Claude (best for large PDFs)
# or
AI_PROVIDER=openai    # Use OpenAI GPT-4o
```

Then restart the API server. The provider_factory uses `lru_cache` so restart is required to pick up the change.

---

## Running Tests

```bash
cd /Users/nikhilprasanna/IPO-Watcher
pytest tests/ -v
```

Run a specific test file:
```bash
pytest tests/test_aggregator.py -v       # Scoring logic (no API keys needed)
pytest tests/test_scrapers.py -v         # Scraper unit tests (no API keys needed)
pytest tests/test_ai_providers.py -v     # Requires AI API key in .env
```

---

## Testing API Endpoints Manually

```bash
# Health check (no auth required)
curl http://localhost:8001/health

# Discover upcoming IPOs
curl -X POST http://localhost:8001/discover-ipos \
  -H "X-API-Key: your-api-secret-key" \
  -H "Content-Type: application/json" \
  -d '{"days_ahead": 21, "min_issue_size_cr": 50}'

# Market risk (fast, no AI calls)
curl -X POST http://localhost:8001/market-risk \
  -H "X-API-Key: your-api-secret-key" \
  -H "Content-Type: application/json" \
  -d '{}'

# Analyze RHP (slow — 2-5 minutes, downloads PDF + AI analysis)
curl -X POST http://localhost:8001/analyze-rhp \
  -H "X-API-Key: your-api-secret-key" \
  -H "Content-Type: application/json" \
  -d '{"company_name": "Ather Energy", "rhp_url": "https://..."}'

# YouTube analysis
curl -X POST http://localhost:8001/analyze-youtube \
  -H "X-API-Key: your-api-secret-key" \
  -H "Content-Type: application/json" \
  -d '{"company_name": "Ather Energy", "ipo_open_date": "15-Mar-2026"}'
```

---

## Setting Up n8n Workflow

1. Start n8n:
   ```bash
   npx n8n start
   # or: docker run -p 5678:5678 n8nio/n8n
   ```
2. Open `http://localhost:5678`
3. **Import workflow**: Settings → Import → Upload `n8n/workflows/ipo_analysis_main.json`
4. Set n8n environment variables:
   - `API_BASE_URL` = `http://localhost:8001`
   - `API_SECRET_KEY` = same value as your `.env`
5. **Activate** the workflow
6. Click **Execute Workflow** to run manually and test

The workflow runs automatically every **Monday and Thursday at 7:00 AM IST**.

---

## Data Sources

| Data | Source | Method |
|------|--------|--------|
| Upcoming IPOs | Chittorgarh | HTML scraping |
| ISIN / NSE cross-ref | NSE India API | HTTP JSON |
| RHP PDFs | SEBI EDGAR → NSE → BSE | httpx download |
| Nifty 50 / India VIX / Sensex | Yahoo Finance | `yfinance` library |
| FII / DII activity | NSE India API | HTTP JSON |
| YouTube videos | YouTube Data API v3 | `google-api-python-client` |
| Video transcripts | youtube-transcript-api | Free Python library (no quota) |

**Trusted YouTube channels prioritized in search:**
Pranjal Kamra · CA Rachana Ranade · Akshat Shrivastava · NDTV Profit · ET Markets · Finology Ventures

---

## Key Dependencies

| Package | Purpose |
|---------|---------|
| `fastapi` + `uvicorn` | HTTP API server |
| `anthropic` | Claude AI SDK |
| `openai` | OpenAI GPT SDK |
| `tiktoken` | Token counting for OpenAI models |
| `httpx` | Async HTTP client for scraping/downloads |
| `beautifulsoup4` + `lxml` | HTML parsing (Chittorgarh scraper) |
| `pdfplumber` | PDF text extraction (RHP analysis) |
| `PyMuPDF` | PDF fallback parser |
| `youtube-transcript-api` | Free YouTube transcript fetcher |
| `google-api-python-client` | YouTube Data API v3 |
| `yfinance` | Nifty / VIX / Sensex market data |
| `pandas` | Data manipulation for market data |
| `python-dotenv` | `.env` file loader |
| `pydantic` | Request/response validation in FastAPI |
| `gspread` + `google-auth` | Google Sheets integration |
| `notion-client` | Notion API integration |
| `python-telegram-bot` | Telegram bot messaging |
| `jinja2` | HTML templating for dashboard |
| `pytest` | Test runner |

---

## Storage Layout

All runtime data is stored under `storage/` (auto-created):

```
storage/
├── pdfs/{company-slug}/rhp.pdf     # Downloaded RHP PDFs
├── cache/
│   ├── chittorgarh_upcoming.json   # IPO list cache (6 hours)
│   └── market_risk.json            # Market data cache (4 hours)
└── reports/{company}-{date}.json   # Final report per IPO
```

Reports are plain JSON files — the dashboard reads them directly with no database needed.

---

## Tuning & Customization

All tuneable parameters are in `.env`:

| Variable | Default | Effect |
|----------|---------|--------|
| `AI_PROVIDER` | `claude` | Switch between `claude` and `openai` |
| `CLAUDE_MODEL` | `claude-sonnet-4-6` | Change Claude model |
| `OPENAI_MODEL` | `gpt-4o` | Change OpenAI model |
| `MAX_PDF_PAGES` | `500` | Cap pages read from RHP |
| `CHUNK_SIZE_TOKENS` | `3000` | AI chunk size for large documents |
| `MIN_ISSUE_SIZE_CR` | `50` | Filter out micro IPOs |
| `DAYS_AHEAD_SCAN` | `21` | How far ahead to look for IPOs |

To tune the scoring weights or hard overrides, edit `aggregator/scoring_engine.py` — the `WEIGHTS` dict and threshold constants are at the top of the file.

To tune AI analysis behavior, edit the prompt files in `ai/prompts/` — no Python changes needed.
