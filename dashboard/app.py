"""Simple web dashboard to view IPO-Watcher analysis reports."""
import json
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from config import config

app = FastAPI(title="IPO-Watcher Dashboard")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    reports = _load_reports()
    return templates.TemplateResponse("index.html", {"request": request, "reports": reports})


@app.get("/report/{report_id}", response_class=HTMLResponse)
def report_detail(request: Request, report_id: str):
    report = _find_report(report_id)
    if not report:
        return HTMLResponse("<h1>Report not found</h1>", status_code=404)
    return templates.TemplateResponse("report.html", {"request": request, "report": report})


@app.get("/api/reports")
def list_reports():
    return _load_reports()


def _load_reports() -> list[dict]:
    reports = []
    reports_dir = config.REPORTS_DIR
    if not reports_dir.exists():
        return reports
    for f in sorted(reports_dir.glob("*.json"), reverse=True)[:50]:
        try:
            data = json.loads(f.read_text())
            reports.append({
                "report_id": data.get("report_id", f.stem),
                "company": data.get("ipo", {}).get("company_name", f.stem),
                "recommendation": data.get("final_score", {}).get("recommendation", "N/A"),
                "score": data.get("final_score", {}).get("weighted_total", 0),
                "generated_at": data.get("generated_at", ""),
                "open_date": data.get("ipo", {}).get("open_date", ""),
            })
        except Exception:
            continue
    return reports


def _find_report(report_id: str) -> dict | None:
    for f in config.REPORTS_DIR.glob("*.json"):
        try:
            data = json.loads(f.read_text())
            if data.get("report_id") == report_id or f.stem == report_id:
                return data
        except Exception:
            continue
    return None


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("dashboard.app:app", host="0.0.0.0", port=8080, reload=True)
