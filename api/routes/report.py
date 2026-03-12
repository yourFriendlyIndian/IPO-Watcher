from fastapi import APIRouter
from pydantic import BaseModel
from aggregator.report_builder import build_report
from output.telegram_sender import send_report
from output.notion_writer import write_report
from output.sheets_writer import append_row

router = APIRouter()


class ReportRequest(BaseModel):
    ipo: dict
    rhp_analysis: dict
    youtube_analysis: dict
    market_risk: dict
    send_telegram: bool = True
    write_notion: bool = True
    write_sheets: bool = True


@router.post("/generate-report")
def generate_report(req: ReportRequest):
    report = build_report(req.ipo, req.rhp_analysis, req.youtube_analysis, req.market_risk)

    delivery_status = {}

    if req.send_telegram:
        delivery_status["telegram"] = send_report(report.get("telegram_message", ""))

    if req.write_notion:
        delivery_status["notion"] = write_report(report)

    if req.write_sheets:
        delivery_status["sheets"] = append_row(report)

    report["delivery_status"] = delivery_status
    return report
