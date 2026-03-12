"""Weighted scoring engine that converts analysis components into a final recommendation."""

WEIGHTS = {
    "rhp": 0.45,
    "youtube": 0.30,
    "market": 0.25,
}

# Hard override thresholds
VIX_CAP_THRESHOLD = 22.0
DEBT_EQUITY_PENALTY_THRESHOLD = 3.0
DEBT_EQUITY_PENALTY = 20
REVENUE_DECLINE_PENALTY = 15


def compute_final_score(rhp: dict, youtube: dict, market: dict) -> dict:
    """
    Combine three analysis dicts into a final scored recommendation.
    Returns dict with final_score, recommendation, and breakdown.
    """
    rhp_score = _score_rhp(rhp)
    youtube_score = _score_youtube(youtube)
    market_score = _score_market(market)

    weighted = (
        rhp_score * WEIGHTS["rhp"]
        + youtube_score * WEIGHTS["youtube"]
        + market_score * WEIGHTS["market"]
    )

    # Apply hard penalties
    penalties = []

    debt_equity = rhp.get("debt_equity_ratio") or 0.0
    if debt_equity > DEBT_EQUITY_PENALTY_THRESHOLD:
        weighted -= DEBT_EQUITY_PENALTY
        penalties.append(f"High debt/equity ratio ({debt_equity:.1f}x): -{DEBT_EQUITY_PENALTY} pts")


    # Add points for Grey market premium


    # Hard overrides regardless of score
    india_vix = market.get("india_vix", 15.0)
    if india_vix > VIX_CAP_THRESHOLD:
        weighted = min(weighted, 64)  # cap at NEUTRAL
        penalties.append(f"India VIX > {VIX_CAP_THRESHOLD} ({india_vix:.1f}): capped at NEUTRAL")

    rhp_rec = (rhp.get("ai_recommendation") or "").lower()
    yt_consensus = (youtube.get("consensus") or "").lower()
    if rhp_rec == "avoid" and yt_consensus == "avoid":
        weighted = min(weighted, 48)  # force AVOID
        penalties.append("Both RHP analysis and YouTube consensus say AVOID: forced to AVOID")

    weighted = max(0.0, min(100.0, weighted))
    recommendation = _score_to_recommendation(weighted)

    return {
        "rhp_score": round(rhp_score, 1),
        "youtube_score": round(youtube_score, 1),
        "market_score": round(market_score, 1),
        "weighted_total": round(weighted, 1),
        "recommendation": recommendation,
        "penalties_applied": penalties,
        "score_breakdown": {
            "rhp_weight": f"{WEIGHTS['rhp']*100:.0f}%",
            "youtube_weight": f"{WEIGHTS['youtube']*100:.0f}%",
            "market_weight": f"{WEIGHTS['market']*100:.0f}%",
        }
    }


def _score_rhp(rhp: dict) -> float:
    """Convert RHP analysis to 0-100 score."""
    if rhp.get("error"):
        return 40.0  # Neutral-ish if we couldn't analyze

    rec = (rhp.get("ai_recommendation") or "").lower()
    sentiment = (rhp.get("ai_sentiment") or "").lower()
    confidence = float(rhp.get("confidence_score") or 0.5)

    base = {"subscribe": 75, "neutral": 50, "avoid": 25}.get(rec, 50)
    sentiment_mod = {"positive": 10, "neutral": 0, "negative": -10}.get(sentiment, 0)

    red_flags = len(rhp.get("red_flags") or [])
    flag_penalty = min(red_flags * 5, 20)

    score = base + sentiment_mod - flag_penalty
    # Scale by confidence: low confidence pulls toward 50
    score = 50 + (score - 50) * confidence
    return max(0.0, min(100.0, score))


def _score_youtube(youtube: dict) -> float:
    """Convert YouTube analysis to 0-100 score."""
    if youtube.get("error") or not youtube.get("videos_analyzed"):
        return 50.0  # Neutral if no videos found

    consensus = (youtube.get("consensus") or "").lower()
    sentiment_score = float(youtube.get("sentiment_score") or 0.0)  # -1 to 1
    videos = int(youtube.get("videos_analyzed") or 0)

    base = {"subscribe": 72, "mixed": 50, "avoid": 28}.get(consensus, 50)
    sentiment_mod = sentiment_score * 15  # max ±15 points

    # More videos = more confident
    confidence = min(videos / 5.0, 1.0)
    score = 50 + (base + sentiment_mod - 50) * confidence
    return max(0.0, min(100.0, score))


def _score_market(market: dict) -> float:
    """Convert market risk to 0-100 score (higher = better conditions)."""
    risk_score = float(market.get("risk_score") or 0.5)  # 0 = low risk, 1 = high risk
    modifier = (market.get("recommendation_modifier") or "").lower()

    # Invert: low risk = high score
    base = (1 - risk_score) * 100

    # Apply modifier adjustment
    mod_delta = {"boost": 10, "neutral": 0, "penalize": -15}.get(modifier, 0)
    return max(0.0, min(100.0, base + mod_delta))


def _score_to_recommendation(score: float) -> str:
    if score >= 80:
        return "STRONG SUBSCRIBE"
    elif score >= 65:
        return "SUBSCRIBE"
    elif score >= 50:
        return "NEUTRAL"
    elif score >= 35:
        return "AVOID"
    return "STRONG AVOID"
