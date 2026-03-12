"""Tests for workflow nodes — no live API calls, all dependencies mocked."""
import asyncio
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from workflow.state import IPOState


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state(**overrides) -> IPOState:
    base: IPOState = {
        "ipo": {"company_name": "TestCo IPO", "open_date": "10-Apr-2026", "close_date": "12-Apr-2026"},
        "rhp_analysis": None,
        "youtube_analysis": None,
        "market_risk": None,
        "final_report": None,
        "errors": [],
    }
    base.update(overrides)
    return base


def _mock_rhp():
    return {
        "ai_recommendation": "subscribe",
        "ai_sentiment": "positive",
        "red_flags": [],
        "key_risks": ["competition"],
        "positive_factors": ["high margins"],
        "confidence_score": 0.8,
    }


def _mock_youtube():
    return {
        "consensus": "subscribe",
        "sentiment_score": 0.7,
        "videos_analyzed": 4,
        "top_concerns": [],
        "key_themes": ["growth"],
    }


def _mock_market():
    return {
        "risk_level": "low",
        "risk_score": 0.2,
        "india_vix": 13.0,
        "market_condition": "bullish",
        "recommendation_modifier": "boost",
        "nifty_30d_change_pct": 2.5,
    }


def _mock_report():
    return {
        "report_id": "test-id",
        "generated_at": "2026-03-12T07:00:00",
        "ipo": {"company_name": "TestCo IPO"},
        "final_score": {"recommendation": "SUBSCRIBE", "weighted_total": 72},
        "telegram_message": "*TestCo IPO* SUBSCRIBE",
        "report_path": "/tmp/testco-20260312.json",
    }


# ---------------------------------------------------------------------------
# parallel_analysis_node
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_parallel_analysis_node_success():
    """All three async analyses complete and populate state correctly."""
    from workflow.nodes import parallel_analysis_node

    with (
        patch("workflow.nodes.download_rhp", return_value=Path("/tmp/test.pdf")),
        patch("workflow.nodes.analyze_rhp", return_value=_mock_rhp()),
        patch("workflow.nodes.analyze_youtube", return_value=_mock_youtube()),
        patch("workflow.nodes.get_market_risk", return_value=_mock_market()),
    ):
        result = await parallel_analysis_node(_make_state())

    assert result["rhp_analysis"]["ai_recommendation"] == "subscribe"
    assert result["youtube_analysis"]["consensus"] == "subscribe"
    assert result["market_risk"]["risk_level"] == "low"
    assert result["errors"] == []


@pytest.mark.asyncio
async def test_parallel_analysis_node_rhp_pdf_missing():
    """Missing RHP PDF produces a neutral fallback, not a crash."""
    from workflow.nodes import parallel_analysis_node

    with (
        patch("workflow.nodes.download_rhp", return_value=None),
        patch("workflow.nodes.analyze_youtube", return_value=_mock_youtube()),
        patch("workflow.nodes.get_market_risk", return_value=_mock_market()),
    ):
        result = await parallel_analysis_node(_make_state())

    assert result["rhp_analysis"]["error"] == "RHP PDF not found"
    assert result["rhp_analysis"]["ai_recommendation"] == "neutral"
    assert "RHP: RHP PDF not found" in result["errors"]


@pytest.mark.asyncio
async def test_parallel_analysis_node_exception_recovery():
    """An exception in any sub-analysis is caught; other analyses still run."""
    from workflow.nodes import parallel_analysis_node

    with (
        patch("workflow.nodes.download_rhp", side_effect=RuntimeError("network timeout")),
        patch("workflow.nodes.analyze_youtube", return_value=_mock_youtube()),
        patch("workflow.nodes.get_market_risk", return_value=_mock_market()),
    ):
        result = await parallel_analysis_node(_make_state())

    assert "error" in result["rhp_analysis"]
    assert result["youtube_analysis"]["consensus"] == "subscribe"
    assert result["market_risk"]["risk_level"] == "low"
    assert len(result["errors"]) == 1


# ---------------------------------------------------------------------------
# generate_report_node
# ---------------------------------------------------------------------------

def test_generate_report_node_success():
    from workflow.nodes import generate_report_node

    state = _make_state(
        rhp_analysis=_mock_rhp(),
        youtube_analysis=_mock_youtube(),
        market_risk=_mock_market(),
    )

    with patch("workflow.nodes.build_report", return_value=_mock_report()):
        result = generate_report_node(state)

    assert result["final_report"]["report_id"] == "test-id"
    assert "errors" not in result


def test_generate_report_node_build_error():
    from workflow.nodes import generate_report_node

    state = _make_state(
        rhp_analysis=_mock_rhp(),
        youtube_analysis=_mock_youtube(),
        market_risk=_mock_market(),
    )

    with patch("workflow.nodes.build_report", side_effect=RuntimeError("AI timeout")):
        result = generate_report_node(state)

    assert result.get("final_report") is None
    assert len(result["errors"]) == 1
    assert "AI timeout" in result["errors"][0]


# ---------------------------------------------------------------------------
# deliver_node
# ---------------------------------------------------------------------------

def test_deliver_node_success():
    from workflow.nodes import deliver_node

    state = _make_state(final_report=_mock_report())

    with (
        patch("workflow.nodes.send_report", return_value=True),
        patch("workflow.nodes.notion_write", return_value=True),
        patch("workflow.nodes.append_row", return_value=True),
    ):
        result = deliver_node(state)

    assert result["errors"] == []


def test_deliver_node_no_report():
    from workflow.nodes import deliver_node

    result = deliver_node(_make_state())  # final_report is None
    assert result["errors"] == ["Delivery skipped: no report to deliver"]


def test_deliver_node_partial_failure():
    from workflow.nodes import deliver_node

    state = _make_state(final_report=_mock_report())

    with (
        patch("workflow.nodes.send_report", return_value=True),
        patch("workflow.nodes.notion_write", return_value=False),   # Notion fails
        patch("workflow.nodes.append_row", return_value=True),
    ):
        result = deliver_node(state)

    assert "Notion write failed" in result["errors"]
    assert len(result["errors"]) == 1


# ---------------------------------------------------------------------------
# error_handler_node
# ---------------------------------------------------------------------------

def test_error_handler_sends_alert_on_errors():
    from workflow.nodes import error_handler_node

    state = _make_state(errors=["RHP: timeout", "Sheets write failed"])

    with patch("workflow.nodes.send_error_alert") as mock_alert:
        error_handler_node(state)

    mock_alert.assert_called_once()
    call_args = mock_alert.call_args[0]
    assert "TestCo IPO" in call_args[0]
    assert "timeout" in call_args[1]


def test_error_handler_silent_on_no_errors():
    from workflow.nodes import error_handler_node

    with patch("workflow.nodes.send_error_alert") as mock_alert:
        error_handler_node(_make_state())

    mock_alert.assert_not_called()


# ---------------------------------------------------------------------------
# IPOState — Annotated errors list merging
# ---------------------------------------------------------------------------

def test_state_errors_accumulate():
    """Annotated[list, operator.add] means LangGraph merges error lists across nodes."""
    import operator

    errors_a = ["RHP failed"]
    errors_b = ["Notion failed"]
    merged = operator.add(errors_a, errors_b)
    assert merged == ["RHP failed", "Notion failed"]
