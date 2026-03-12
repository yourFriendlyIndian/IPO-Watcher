from fastapi import APIRouter
from processors.market_risk_processor import get_market_risk

router = APIRouter()


@router.post("/market-risk")
def market_risk_endpoint():
    return get_market_risk()
