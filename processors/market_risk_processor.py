"""Fetches and scores current Indian market risk conditions."""
import json
from dataclasses import dataclass, asdict
from pathlib import Path

import yfinance as yf
import pandas as pd

from config import config
from scrapers.market_data_scraper import get_fii_dii_data


@dataclass
class MarketRisk:
    nifty_level: float
    nifty_30d_change_pct: float
    sensex_level: float
    india_vix: float
    fii_net_10d_cr: float
    dii_net_10d_cr: float
    market_condition: str       # "bull" | "bear" | "sideways"
    ipo_market_sentiment: str   # "favorable" | "neutral" | "unfavorable"
    risk_level: str             # "LOW" | "MEDIUM" | "HIGH" | "VERY HIGH"
    risk_score: float           # 0.0 (low risk) to 1.0 (high risk)
    recommendation_modifier: str  # "boost" | "neutral" | "penalize"
    summary: str


def get_market_risk() -> dict:
    """Compute current market risk. Cached for 4 hours."""
    cache_file = config.CACHE_DIR / "market_risk.json"
    cache_file.parent.mkdir(parents=True, exist_ok=True)

    import time
    if cache_file.exists():
        age_hours = (time.time() - cache_file.stat().st_mtime) / 3600
        if age_hours < 4:
            return json.loads(cache_file.read_text())

    result = _compute_market_risk()
    cache_file.write_text(json.dumps(asdict(result), indent=2))
    return asdict(result)


def _compute_market_risk() -> MarketRisk:
    # Fetch Nifty 50 and India VIX from Yahoo Finance
    nifty_data = yf.download("^NSEI", period="2mo", interval="1d", progress=False)
    vix_data = yf.download("^INDIAVIX", period="5d", interval="1d", progress=False)
    sensex_data = yf.download("^BSESN", period="2d", interval="1d", progress=False)

    nifty_level = float(nifty_data["Close"].iloc[-1]) if not nifty_data.empty else 0.0
    nifty_30d_ago = float(nifty_data["Close"].iloc[-22]) if len(nifty_data) >= 22 else nifty_level
    nifty_30d_change = ((nifty_level - nifty_30d_ago) / nifty_30d_ago * 100) if nifty_30d_ago else 0.0

    india_vix = float(vix_data["Close"].iloc[-1]) if not vix_data.empty else 15.0
    sensex_level = float(sensex_data["Close"].iloc[-1]) if not sensex_data.empty else 0.0

    fii_dii = get_fii_dii_data(days=10)
    fii_net = fii_dii.get("fii_net_cr", 0.0)
    dii_net = fii_dii.get("dii_net_cr", 0.0)

    # Market condition based on 30-day Nifty trend
    if nifty_30d_change > 3:
        market_condition = "bull"
    elif nifty_30d_change < -3:
        market_condition = "bear"
    else:
        market_condition = "sideways"

    # Risk scoring
    risk_score = _compute_risk_score(india_vix, nifty_30d_change, fii_net)
    risk_level = _risk_level(risk_score)
    ipo_sentiment = _ipo_sentiment(risk_score, market_condition)
    modifier = _modifier(risk_score)

    summary = (
        f"Nifty at {nifty_level:,.0f} ({nifty_30d_change:+.1f}% 30d). "
        f"India VIX: {india_vix:.1f} ({risk_level} risk). "
        f"FII 10d net: ₹{fii_net:+,.0f} Cr. Market {ipo_sentiment} for IPOs."
    )

    return MarketRisk(
        nifty_level=round(nifty_level, 2),
        nifty_30d_change_pct=round(nifty_30d_change, 2),
        sensex_level=round(sensex_level, 2),
        india_vix=round(india_vix, 2),
        fii_net_10d_cr=round(fii_net, 2),
        dii_net_10d_cr=round(dii_net, 2),
        market_condition=market_condition,
        ipo_market_sentiment=ipo_sentiment,
        risk_level=risk_level,
        risk_score=round(risk_score, 3),
        recommendation_modifier=modifier,
        summary=summary,
    )


def _compute_risk_score(vix: float, nifty_change: float, fii_net: float) -> float:
    score = 0.0

    # VIX contribution (40% weight)
    if vix < 13:
        score += 0.0
    elif vix < 15:
        score += 0.1
    elif vix < 18:
        score += 0.2
    elif vix < 22:
        score += 0.4
    else:
        score += 0.8

    # Nifty trend (35% weight)
    if nifty_change > 5:
        score += 0.0
    elif nifty_change > 1:
        score += 0.05
    elif nifty_change > -3:
        score += 0.15
    elif nifty_change > -7:
        score += 0.25
    else:
        score += 0.35

    # FII activity (25% weight) — in Cr
    if fii_net > 5000:
        score += 0.0
    elif fii_net > 0:
        score += 0.05
    elif fii_net > -5000:
        score += 0.1
    elif fii_net > -15000:
        score += 0.2
    else:
        score += 0.25

    return min(score, 1.0)


def _risk_level(score: float) -> str:
    if score < 0.2:
        return "LOW"
    elif score < 0.4:
        return "MEDIUM"
    elif score < 0.65:
        return "HIGH"
    return "VERY HIGH"


def _ipo_sentiment(score: float, market_condition: str) -> str:
    if score < 0.25 and market_condition == "bull":
        return "favorable"
    elif score > 0.55 or market_condition == "bear":
        return "unfavorable"
    return "neutral"


def _modifier(score: float) -> str:
    if score < 0.25:
        return "boost"
    elif score > 0.5:
        return "penalize"
    return "neutral"
