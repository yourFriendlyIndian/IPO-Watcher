from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from processors.youtube_processor import analyze_youtube

router = APIRouter()


class YouTubeRequest(BaseModel):
    company_name: str
    ipo_open_date: Optional[str] = None


@router.post("/analyze-youtube")
def analyze_youtube_endpoint(req: YouTubeRequest):
    return analyze_youtube(req.company_name, req.ipo_open_date)
