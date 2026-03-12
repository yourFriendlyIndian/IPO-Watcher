"""Writes IPO-Watcher analysis reports to a Notion database."""
from notion_client import Client
from config import config


def write_report(report: dict) -> bool:
    """Create a new page in the configured Notion database."""
    if not config.NOTION_API_KEY or not config.NOTION_DATABASE_ID:
        print("Notion not configured — skipping")
        return False

    notion = Client(auth=config.NOTION_API_KEY)
    ipo = report.get("ipo", {})
    score = report.get("final_score", {})
    rhp = report.get("rhp_analysis", {})
    market = report.get("market_risk", {})
    narrative = report.get("ai_narrative", {})

    rec = score.get("recommendation", "NEUTRAL")
    rec_color = {
        "STRONG SUBSCRIBE": "green",
        "SUBSCRIBE": "green",
        "NEUTRAL": "yellow",
        "AVOID": "red",
        "STRONG AVOID": "red",
    }.get(rec, "default")

    try:
        notion.pages.create(
            parent={"database_id": config.NOTION_DATABASE_ID},
            properties={
                "Name": {"title": [{"text": {"content": ipo.get("company_name", "Unknown")}}]},
                "Recommendation": {"select": {"name": rec, "color": rec_color}},
                "Score": {"number": score.get("weighted_total", 0)},
                "Open Date": {"date": {"start": _iso_date(ipo.get("open_date"))}},
                "Close Date": {"date": {"start": _iso_date(ipo.get("close_date"))}},
                "Price Band": {"rich_text": [{"text": {"content": str(ipo.get("price_band", ""))}}]},
                "Issue Size (Cr)": {"number": ipo.get("issue_size_cr") or 0},
                "India VIX": {"number": market.get("india_vix") or 0},
                "RHP Sentiment": {"select": {"name": (rhp.get("ai_sentiment") or "neutral").title()}},
                "Report Generated": {"date": {"start": report.get("generated_at", "")[:10]}},
            },
            children=[
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {
                        "rich_text": [{"type": "text", "text": {"content": narrative.get("final_summary", "")[:2000]}}]
                    }
                }
            ]
        )
        return True
    except Exception as e:
        print(f"Notion write failed: {e}")
        return False


def _iso_date(date_str: str) -> str:
    """Convert 'DD-Mon-YYYY' to 'YYYY-MM-DD' for Notion."""
    if not date_str:
        return ""
    from datetime import datetime
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(date_str, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return date_str
