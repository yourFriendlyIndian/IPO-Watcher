# IPO-Watcher

An AI-powered automation system that analyzes upcoming Indian IPOs and delivers scored investment recommendations by combining Red Herring Prospectus (RHP) analysis, YouTube analyst sentiment, and live market conditions.

---

## Architecture

```
LangGraph Pipeline (Python process)
  APScheduler ──► run_pipeline() ──► discover upcoming IPOs
                                           │
                                  ┌────────┼────────┐
                                  ▼        ▼        ▼
                             Analyze    Analyze   Market
                               RHP      YouTube    Risk
                             (async   (async     (async
                              gather — all 3 run in parallel)
                                  │        │        │
                                  └────────┴────────┘
                                           │
                                    Generate Report
                                    (score + AI narrative)
                                           │
                             ┌─────────────┼─────────────┐
                             ▼             ▼             ▼
                          Telegram       Notion     Google Sheets

┌────────────────────────────────────────────────────────────┐
│                    Python Modules (unchanged)               │
│                                                            │
│   scrapers/          processors/           aggregator/     │
│   ├─ Chittorgarh     ├─ rhp_processor      ├─ scoring_engine│
│   ├─ rhp_downloader  ├─ youtube_processor  └─ report_builder│
│   └─ market_data     └─ market_risk                        │
│                                                            │
│   ai/  (provider abstraction — swap Claude ↔ OpenAI via .env only)
│   ├─ base_provider   ├─ claude_provider   ├─ openai_provider│
│   └─ provider_factory                                      │
└────────────────────────────────────────────────────────────┘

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
IPO-Watcher/
├── .env.example              # Template — copy to .env and fill in keys
├── config.py                 # Central config loader (reads .env)
├── requirements.txt          # All Python dependencies
│
├── workflow/                 # LangGraph pipeline
│   ├── state.py              # IPOState TypedDict (shared graph state)
│   ├── nodes.py              # One async function per pipeline step
│   ├── graph.py              # StateGraph wiring + run_pipeline() entry point
│   └── scheduler.py          # APScheduler daemon (Mon/Thu 7AM IST)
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
├── dashboard/                # Web UI (port 8080)
│   ├── app.py
│   └── templates/
│       ├── index.html        # Report list
│       └── report.html       # Report detail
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
    ├── test_workflow.py       # Workflow node tests (mocked, no API keys needed)
    └── fixtures/
        └── sample_rhp_excerpt.txt
```

---

## Package Overview

### `workflow/` — LangGraph Pipeline
The pipeline is pure Python — no separate server required. LangGraph's `StateGraph` wires the nodes; `asyncio.gather()` in `parallel_analysis_node` runs RHP analysis, YouTube analysis, and market risk concurrently.

- **`state.py`** — `IPOState` TypedDict: one IPO per run, optional analysis results, accumulated error list.
- **`nodes.py`** — `parallel_analysis_node`, `generate_report_node`, `deliver_node`, `error_handler_node`, plus the `discover_ipos_node` helper called before the graph starts.
- **`graph.py`** — Compiles the graph and exposes `run_pipeline()`. Run directly with `python -m workflow.graph` for a one-off execution.
- **`scheduler.py`** — APScheduler daemon. Fires `run_pipeline()` every Monday and Thursday at 07:00 IST (01:30 UTC).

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
- **`rhp_processor.py`** — Extracts text by section (Risk Factors, Objects of Issue, Financials, etc.), chunks large sections to fit token limits, runs AI analysis per chunk, then synthesizes into a single `RHPAnalysis` result.
- **`youtube_processor.py`** — Searches YouTube Data API v3 for analyst videos, fetches transcripts via `youtube-transcript-api` (free, no quota cost), summarizes each via AI, then aggregates into a consensus score.
- **`market_risk_processor.py`** — Fetches Nifty 50, India VIX, and Sensex via `yfinance`. Combines with FII/DII data to produce a risk score (0–1) and recommendation modifier. Cached for 4 hours.

### `aggregator/` — Scoring & Report Building
- **`scoring_engine.py`** — Applies weighted formula, hard override rules, and maps final score to recommendation label.
- **`report_builder.py`** — Combines all analysis into a single report dict, generates AI narrative via final report prompt, formats Telegram message and Google Sheets row, saves JSON to `storage/reports/`.

### `output/` — Delivery
- **`telegram_sender.py`** — Sends Markdown-formatted message to Telegram bot. Also used for error alerts.
- **`notion_writer.py`** — Creates a new Notion database page with structured properties + narrative body.
- **`sheets_writer.py`** — Appends a summary row to Google Sheets via service account credentials. Auto-creates header row if sheet is empty.

### `dashboard/` — Web UI
A lightweight FastAPI app (separate process, port 8080) that reads JSON files from `storage/reports/` and renders them as HTML. No database needed.

---

## Setup

### 1. Prerequisites
- Python 3.11+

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

# Optional — LangSmith visual run tracing (free at smith.langchain.com)
LANGCHAIN_API_KEY=ls__...
LANGCHAIN_PROJECT=ipo-analysis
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

### Run the pipeline once (manual trigger)
```bash
cd /Users/nikhilprasanna/IPO-Watcher
python -m workflow.graph
```
This discovers all upcoming IPOs and runs the full analysis pipeline for each. Reports are saved to `storage/reports/` and delivered to all configured output channels.

### Start the scheduled daemon
```bash
python -m workflow.scheduler
```
Runs the pipeline automatically every **Monday and Thursday at 07:00 IST** (01:30 UTC). Keep this process running in the background (e.g. via `screen`, `tmux`, or a systemd service).

### Start the Web Dashboard
```bash
uvicorn dashboard.app:app --host 0.0.0.0 --port 8080 --reload
```
Dashboard available at: `http://localhost:8080`

---

## Observability with LangSmith (optional)

[LangSmith](https://smith.langchain.com) is LangChain's free observability platform. When `LANGCHAIN_API_KEY` is set in `.env`, every pipeline run is automatically traced with:
- Visual node-by-node execution timeline
- Input/output at each node
- Token usage per AI call
- Error highlighting

Free tier: unlimited traces. Sign up at `smith.langchain.com`, create a project, and set:
```bash
LANGCHAIN_API_KEY=ls__...
LANGCHAIN_PROJECT=ipo-analysis
```

---

## Switching AI Provider

No code changes needed. Just edit `.env`:

```bash
AI_PROVIDER=claude    # Use Anthropic Claude (best for large PDFs)
# or
AI_PROVIDER=openai    # Use OpenAI GPT-4o
```

The `provider_factory` uses `lru_cache`, so restart the pipeline process after changing this.

---

## Running Tests

```bash
cd /Users/nikhilprasanna/IPO-Watcher
pytest tests/ -v
```

Run specific suites:
```bash
pytest tests/test_aggregator.py -v    # Scoring logic (no API keys needed)
pytest tests/test_scrapers.py -v      # Scraper unit tests (no API keys needed)
pytest tests/test_workflow.py -v      # Workflow nodes, all mocked (no API keys needed)
pytest tests/test_ai_providers.py -v  # Requires AI API key in .env
```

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
| `langgraph` | Pipeline orchestration (StateGraph) |
| `apscheduler` | Cron scheduling (Mon/Thu 7AM IST) |
| `langsmith` | Optional visual run tracing |
| `fastapi` + `uvicorn` | Web dashboard only |
| `anthropic` | Claude AI SDK |
| `openai` | OpenAI GPT SDK |
| `tiktoken` | Token counting for OpenAI models |
| `httpx` | HTTP client for scraping/downloads |
| `beautifulsoup4` + `lxml` | HTML parsing (Chittorgarh scraper) |
| `pdfplumber` | PDF text extraction (RHP analysis) |
| `PyMuPDF` | PDF fallback parser |
| `youtube-transcript-api` | Free YouTube transcript fetcher |
| `google-api-python-client` | YouTube Data API v3 |
| `yfinance` | Nifty / VIX / Sensex market data |
| `pandas` | Data manipulation for market data |
| `python-dotenv` | `.env` file loader |
| `gspread` + `google-auth` | Google Sheets integration |
| `notion-client` | Notion API integration |
| `python-telegram-bot` | Telegram bot messaging |
| `jinja2` | HTML templating for dashboard |
| `pytest` + `pytest-asyncio` | Test runner |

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
