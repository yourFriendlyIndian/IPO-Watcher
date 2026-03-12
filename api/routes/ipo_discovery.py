from fastapi import APIRouter
from pydantic import BaseModel
from scrapers.chittorgarh_scraper import ChittorgarhScraper
from config import config

router = APIRouter()


class DiscoverRequest(BaseModel):
    days_ahead: int = config.DAYS_AHEAD_SCAN
    min_issue_size_cr: int = config.MIN_ISSUE_SIZE_CR


@router.post("/discover-ipos")
def discover_ipos(req: DiscoverRequest):
    scraper = ChittorgarhScraper()
    ipos = scraper.get_upcoming_ipos(
        days_ahead=req.days_ahead,
        min_issue_size_cr=req.min_issue_size_cr,
    )
    return {"count": len(ipos), "ipos": ipos}
