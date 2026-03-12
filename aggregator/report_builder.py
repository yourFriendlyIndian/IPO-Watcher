"""Assembles the final IPO-Watcher report from all analysis components."""
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from ai.provider_factory import get_provider
from ai.base_provider import AIMessage
from aggregator.scoring_engine import compute_final_score
from config import config


def build_report(ipo: dict, rhp: dict, youtube: dict, market: dict) -> dict:
    """Full report assembly pipeline."""
    company_name = ipo.get("company_name", "Unknown Company")
    score_data = compute_final_score(rhp, youtube, market)
    ai_narrative = _generate_ai_narrative(company_name, rhp, youtube, market, score_data)

    report = {
        "report_id": str(uuid.uuid4()),
        "generated_at": datetime.now().isoformat(),
        "ipo": ipo,
        "rhp_analysis": rhp,
        "youtube_analysis": youtube,
        "market_risk": market,
        "final_score": score_data,
        "ai_narrative": ai_narrative,
        "telegram_message": _format_telegram(company_name, ipo, score_data, rhp, youtube, market, ai_narrative),
        "sheets_row": _format_sheets_row(company_name, ipo, score_data, rhp, market),
    }

    # Save report to disk
    slug = re.sub(r"[^a-z0-9]+", "-", company_name.lower()).strip("-")
    report_path = config.REPORTS_DIR / f"{slug}-{datetime.now().strftime('%Y%m%d')}.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, default=str))
    report["report_path"] = str(report_path)

    return report


def _generate_ai_narrative(company_name: str, rhp: dict, youtube: dict, market: dict, score: dict) -> dict:
    """Generate final human-readable narrative via AI."""
    provider = get_provider()
    prompt_template = (Path(__file__).parent.parent / "ai" / "prompts" / "final_report.txt").read_text()

    summary_input = json.dumps({
        "company": company_name,
        "rhp_summary": {
            "recommendation": rhp.get("ai_recommendation"),
            "sentiment": rhp.get("ai_sentiment"),
            "key_risks": (rhp.get("key_risks") or [])[:3],
            "red_flags": (rhp.get("red_flags") or [])[:3],
            "positive_factors": (rhp.get("positive_factors") or [])[:3],
        },
        "youtube_summary": {
            "consensus": youtube.get("consensus"),
            "videos_analyzed": youtube.get("videos_analyzed"),
            "top_concerns": (youtube.get("top_concerns") or [])[:3],
            "key_themes": (youtube.get("key_themes") or [])[:3],
        },
        "market_summary": {
            "risk_level": market.get("risk_level"),
            "india_vix": market.get("india_vix"),
            "market_condition": market.get("market_condition"),
            "fii_net_10d_cr": market.get("fii_net_10d_cr"),
        },
        "final_score": score.get("weighted_total"),
        "recommendation": score.get("recommendation"),
    }, indent=2)

    try:
        response = provider.complete(
            messages=[AIMessage(role="user", content=summary_input)],
            system_prompt=prompt_template,
            max_tokens=1000,
            temperature=0.3,
        )
        parsed = _parse_json_response(response.content)
        return parsed or {"final_summary": response.content}
    except Exception as e:
        return {"final_summary": f"Analysis complete. Recommendation: {score.get('recommendation')}"}


def _format_telegram(
    company_name: str, ipo: dict, score: dict, rhp: dict, youtube: dict, market: dict, narrative: dict
) -> str:
    rec = score.get("recommendation", "N/A")
    total = score.get("weighted_total", 0)
    price_band = ipo.get("price_band", "N/A")
    lot_size = ipo.get("lot_size", "N/A")
    open_date = ipo.get("open_date", "N/A")
    close_date = ipo.get("close_date", "N/A")

    rec_emoji = {
        "STRONG SUBSCRIBE": "🟢🟢",
        "SUBSCRIBE": "🟢",
        "NEUTRAL": "🟡",
        "AVOID": "🔴",
        "STRONG AVOID": "🔴🔴",
    }.get(rec, "⚪")

    final_summary = narrative.get("final_summary", "See full report for details.")

    msg = f"""*IPO-Watcher ANALYSIS REPORT*
{rec_emoji} *{company_name}*

*Recommendation: {rec}* (Score: {total:.0f}/100)

📅 Open: {open_date} | Close: {close_date}
💰 Price Band: ₹{price_band} | Lot: {lot_size} shares

*FUNDAMENTALS (RHP)*
Sentiment: {(rhp.get('ai_sentiment') or 'N/A').title()}
Red Flags: {len(rhp.get('red_flags') or [])} identified

*ANALYST SENTIMENT ({youtube.get('videos_analyzed', 0)} videos)*
Consensus: {(youtube.get('consensus') or 'N/A').title()}

*MARKET CONDITIONS*
VIX: {market.get('india_vix', 'N/A')} | Risk: {market.get('risk_level', 'N/A')}
Nifty: {market.get('nifty_30d_change_pct', 0):+.1f}% (30d)

*VERDICT*
{final_summary}"""

    return msg


def _format_sheets_row(company_name: str, ipo: dict, score: dict, rhp: dict, market: dict) -> dict:
    return {
        "Report Date": datetime.now().strftime("%Y-%m-%d"),
        "Company": company_name,
        "Open Date": ipo.get("open_date", ""),
        "Close Date": ipo.get("close_date", ""),
        "Price Band": ipo.get("price_band", ""),
        "Lot Size": ipo.get("lot_size", ""),
        "Issue Size (Cr)": ipo.get("issue_size_cr", ""),
        "RHP Score": score.get("rhp_score", ""),
        "YouTube Score": score.get("youtube_score", ""),
        "Market Score": score.get("market_score", ""),
        "Final Score": score.get("weighted_total", ""),
        "Recommendation": score.get("recommendation", ""),
        "India VIX": market.get("india_vix", ""),
        "Market Condition": market.get("market_condition", ""),
        "RHP Sentiment": rhp.get("ai_sentiment", ""),
        "Red Flags Count": len(rhp.get("red_flags") or []),
    }


def _parse_json_response(text: str) -> Optional[dict]:
    try:
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(text[start:end])
    except (json.JSONDecodeError, ValueError):
        pass
    return None
