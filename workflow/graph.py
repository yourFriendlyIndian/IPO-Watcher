"""LangGraph StateGraph definition and pipeline entry point."""
import asyncio
import logging

from langgraph.graph import END, START, StateGraph

from workflow.nodes import (
    deliver_node,
    discover_ipos_node,
    error_handler_node,
    generate_report_node,
    parallel_analysis_node,
)
from workflow.state import IPOState

logger = logging.getLogger(__name__)


def build_graph():
    """Compile the IPO analysis graph."""
    graph = StateGraph(IPOState)

    graph.add_node("parallel_analysis", parallel_analysis_node)
    graph.add_node("generate_report", generate_report_node)
    graph.add_node("deliver", deliver_node)
    graph.add_node("error_handler", error_handler_node)

    graph.add_edge(START, "parallel_analysis")
    graph.add_edge("parallel_analysis", "generate_report")
    graph.add_edge("generate_report", "deliver")
    graph.add_edge("deliver", "error_handler")
    graph.add_edge("error_handler", END)

    return graph.compile()


async def run_pipeline(days_ahead: int = 21, min_issue_size_cr: int = 50) -> list[dict]:
    """Discover upcoming IPOs and run the full analysis pipeline for each."""
    ipos = discover_ipos_node(days_ahead=days_ahead, min_issue_size_cr=min_issue_size_cr)
    if not ipos:
        logger.info("No upcoming IPOs found matching filter criteria")
        return []

    app = build_graph()
    reports: list[dict] = []

    for ipo in ipos:
        company_name = ipo.get("company_name", "Unknown")
        logger.info(f"Processing IPO: {company_name}")

        initial_state: IPOState = {
            "ipo": ipo,
            "rhp_analysis": None,
            "youtube_analysis": None,
            "market_risk": None,
            "final_report": None,
            "errors": [],
        }

        final_state = await app.ainvoke(initial_state)

        if final_state.get("final_report"):
            reports.append(final_state["final_report"])

        if final_state.get("errors"):
            logger.warning(f"Errors for {company_name}: {final_state['errors']}")

    logger.info(f"Pipeline complete — {len(reports)}/{len(ipos)} reports generated")
    return reports


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    )
    asyncio.run(run_pipeline())
