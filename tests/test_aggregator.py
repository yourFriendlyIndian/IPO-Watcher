"""Tests for scoring engine and report builder."""
import pytest
from aggregator.scoring_engine import compute_final_score, _score_to_recommendation


def _mock_rhp(recommendation="subscribe", sentiment="positive", red_flags=None, confidence=0.8):
    return {
        "ai_recommendation": recommendation,
        "ai_sentiment": sentiment,
        "red_flags": red_flags or [],
        "confidence_score": confidence,
    }


def _mock_youtube(consensus="subscribe", sentiment_score=0.6, videos=5):
    return {
        "consensus": consensus,
        "sentiment_score": sentiment_score,
        "videos_analyzed": videos,
    }


def _mock_market(risk_score=0.2, modifier="neutral", vix=13.0):
    return {
        "risk_score": risk_score,
        "recommendation_modifier": modifier,
        "india_vix": vix,
    }


def test_strong_subscribe_scenario():
    score = compute_final_score(
        _mock_rhp("subscribe", "positive"),
        _mock_youtube("subscribe", 0.8),
        _mock_market(0.1, "boost", 12.0),
    )
    assert score["recommendation"] in ("STRONG SUBSCRIBE", "SUBSCRIBE")
    assert score["weighted_total"] >= 65


def test_avoid_scenario():
    score = compute_final_score(
        _mock_rhp("avoid", "negative", ["High debt", "Losses"], 0.9),
        _mock_youtube("avoid", -0.8, 6),
        _mock_market(0.6, "penalize", 19.0),
    )
    assert score["recommendation"] in ("AVOID", "STRONG AVOID")


def test_vix_cap_override():
    """High VIX should cap recommendation at NEUTRAL regardless of other signals."""
    score = compute_final_score(
        _mock_rhp("subscribe", "positive", [], 0.9),
        _mock_youtube("subscribe", 0.9, 8),
        _mock_market(0.1, "boost", 25.0),  # VIX > 22
    )
    assert score["recommendation"] in ("NEUTRAL", "AVOID", "STRONG AVOID")
    assert score["weighted_total"] <= 64


def test_double_avoid_override():
    """Both RHP and YouTube saying avoid must force AVOID."""
    score = compute_final_score(
        _mock_rhp("avoid", "negative"),
        _mock_youtube("avoid", -0.5),
        _mock_market(0.15, "boost", 12.0),  # good market
    )
    assert score["recommendation"] in ("AVOID", "STRONG AVOID")
    assert score["weighted_total"] <= 48


def test_score_to_recommendation_boundaries():
    assert _score_to_recommendation(80) == "STRONG SUBSCRIBE"
    assert _score_to_recommendation(65) == "SUBSCRIBE"
    assert _score_to_recommendation(50) == "NEUTRAL"
    assert _score_to_recommendation(35) == "AVOID"
    assert _score_to_recommendation(0) == "STRONG AVOID"
