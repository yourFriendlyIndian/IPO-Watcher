"""Shared state TypedDict for the IPO analysis LangGraph pipeline."""
import operator
from typing import Annotated, Optional, TypedDict


class IPOState(TypedDict):
    # Input — single IPO being processed
    ipo: dict

    # Analysis results populated by the parallel analysis node
    rhp_analysis: Optional[dict]
    youtube_analysis: Optional[dict]
    market_risk: Optional[dict]

    # Output
    final_report: Optional[dict]

    # Error messages accumulated from any node (operator.add merges lists)
    errors: Annotated[list[str], operator.add]
