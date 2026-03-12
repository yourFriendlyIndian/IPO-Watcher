from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from scrapers.rhp_downloader import download_rhp
from processors.rhp_processor import analyze_rhp

router = APIRouter()


class RHPRequest(BaseModel):
    company_name: str
    rhp_url: Optional[str] = None
    isin: Optional[str] = None


@router.post("/analyze-rhp")
def analyze_rhp_endpoint(req: RHPRequest):
    pdf_path = download_rhp(req.company_name, req.rhp_url)
    if not pdf_path:
        raise HTTPException(
            status_code=404,
            detail=f"Could not find or download RHP for '{req.company_name}'. "
                   "Please provide rhp_url directly."
        )
    result = analyze_rhp(pdf_path, req.company_name)
    return result
