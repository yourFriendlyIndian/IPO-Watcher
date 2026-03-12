"""LangGraph node functions for each step of the IPO analysis pipeline."""
import asyncio
import logging
from typing import Optional

from scrapers.chittorgarh_scraper import ChittorgarhScraper
from scrapers.rhp_downloader import download_rhp
from processors.rhp_processor import analyze_rhp
from processors.youtube_processor import analyze_youtube
from processors.market_risk_processor import get_market_risk
from aggregator.report_builder import build_report
from output.telegram_sender import send_report, send_error_alert
from output.notion_writer import write_report as notion_write
from output.sheets_writer import append_row
from workflow.state import IPOState

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Discovery (called by run_pipeline, not a graph node)
# ---------------------------------------------------------------------------

def discover_ipos_node(days_ahead: int = 21, min_issue_size_cr: int = 50) -> list[dict]:
    """Fetch upcoming IPOs from Chittorgarh."""
    scraper = ChittorgarhScraper()
    ipos = scraper.get_upcoming_ipos(days_ahead=days_ahead, min_issue_size_cr=min_issue_size_cr)
    logger.info(f"Discovered {len(ipos)} upcoming IPOs")
    return ipos


# ---------------------------------------------------------------------------
# Parallel analysis helpers (blocking calls wrapped for asyncio.gather)
# ---------------------------------------------------------------------------

async def _analyze_rhp_async(ipo: dict) -> dict:
    company_name = ipo.get("company_name", "Unknown")
    rhp_url: Optional[str] = ipo.get("rhp_url")
    try:
        loop = asyncio.get_event_loop()
        pdf_path = await loop.run_in_executor(None, download_rhp, company_name, rhp_url)
        if pdf_path is None:
            return {
                "error": "RHP PDF not found",
                "ai_recommendation": "neutral",
                "ai_sentiment": "neutral",
                "red_flags": [],
                "key_risks": [],
                "positive_factors": [],
            }
        result = await loop.run_in_executor(None, analyze_rhp, pdf_path, company_name)
        return result
    except Exception as e:
        logger.error(f"RHP analysis failed for {company_name}: {e}")
        return {
            "error": str(e),
            "ai_recommendation": "neutral",
            "ai_sentiment": "neutral",
            "red_flags": [],
            "key_risks": [],
            "positive_factors": [],
        }


async def _analyze_youtube_async(ipo: dict) -> dict:
    company_name = ipo.get("company_name", "Unknown")
    ipo_open_date: Optional[str] = ipo.get("open_date")
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, analyze_youtube, company_name, ipo_open_date)
        return result
    except Exception as e:
        logger.error(f"YouTube analysis failed for {company_name}: {e}")
        return {
            "error": str(e),
            "consensus": "neutral",
            "videos_analyzed": 0,
            "sentiment_score": 0.0,
            "top_concerns": [],
            "key_themes": [],
        }


async def _get_market_risk_async() -> dict:
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, get_market_risk)
        return result
    except Exception as e:
        logger.error(f"Market risk analysis failed: {e}")
        return {
            "error": str(e),
            "risk_level": "medium",
            "risk_score": 0.5,
            "india_vix": None,
            "market_condition": "unknown",
            "recommendation_modifier": "neutral",
        }


# ---------------------------------------------------------------------------
# Graph nodes
# ---------------------------------------------------------------------------

async def parallel_analysis_node(state: IPOState) -> dict:
    """Run RHP, YouTube, and market risk analyses concurrently."""
    ipo = state["ipo"]
    company_name = ipo.get("company_name", "Unknown")
    logger.info(f"Starting parallel analysis for {company_name}")

    rhp_result, youtube_result, market_result = await asyncio.gather(
        _analyze_rhp_async(ipo),
        _analyze_youtube_async(ipo),
        _get_market_risk_async(),
    )

    errors: list[str] = []
    if rhp_result.get("error"):
        errors.append(f"RHP: {rhp_result['error']}")
    if youtube_result.get("error"):
        errors.append(f"YouTube: {youtube_result['error']}")
    if market_result.get("error"):
        errors.append(f"Market: {market_result['error']}")

    return {
        "rhp_analysis": rhp_result,
        "youtube_analysis": youtube_result,
        "market_risk": market_result,
        "errors": errors,
    }


def generate_report_node(state: IPOState) -> dict:
    """Build the final scored report from all analyses."""
    company_name = state["ipo"].get("company_name", "Unknown")
    logger.info(f"Generating report for {company_name}")
    try:
        report = build_report(
            ipo=state["ipo"],
            rhp=state["rhp_analysis"] or {},
            youtube=state["youtube_analysis"] or {},
            market=state["market_risk"] or {},
        )
        return {"final_report": report}
    except Exception as e:
        logger.error(f"Report generation failed for {company_name}: {e}")
        return {"errors": [f"Report generation: {e}"]}


def deliver_node(state: IPOState) -> dict:
    """Send report to all configured output channels (Telegram, Notion, Sheets)."""
    report = state.get("final_report")
    if not report:
        return {"errors": ["Delivery skipped: no report to deliver"]}

    company_name = state["ipo"].get("company_name", "Unknown")
    logger.info(f"Delivering report for {company_name}")
    errors: list[str] = []

    telegram_msg = report.get("telegram_message", "")
    if telegram_msg:
        if not send_report(telegram_msg):
            errors.append("Telegram delivery failed")

    if not notion_write(report):
        errors.append("Notion write failed")

    if not append_row(report):
        errors.append("Sheets write failed")

    return {"errors": errors}


def error_handler_node(state: IPOState) -> dict:
    """Send a Telegram alert summarising any errors that occurred."""
    errors = state.get("errors", [])
    if errors:
        company_name = state["ipo"].get("company_name", "Unknown")
        send_error_alert(f"IPO pipeline [{company_name}]", "; ".join(errors))
    return {}
