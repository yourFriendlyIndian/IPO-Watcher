"""Appends IPO-Watcher analysis rows to Google Sheets."""
import gspread
from google.oauth2.service_account import Credentials
from config import config

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def _get_client() -> gspread.Client:
    creds = Credentials.from_service_account_file(config.GOOGLE_CREDENTIALS_JSON, scopes=SCOPES)
    return gspread.authorize(creds)


def append_row(report: dict) -> bool:
    """Append a summary row to the first sheet of the configured Google Sheet."""
    if not config.GOOGLE_SHEETS_ID or not config.GOOGLE_CREDENTIALS_JSON:
        print("Google Sheets not configured — skipping")
        return False

    row_data = report.get("sheets_row", {})
    if not row_data:
        return False

    columns = [
        "Report Date", "Company", "Open Date", "Close Date",
        "Price Band", "Lot Size", "Issue Size (Cr)",
        "RHP Score", "YouTube Score", "Market Score", "Final Score",
        "Recommendation", "India VIX", "Market Condition",
        "RHP Sentiment", "Red Flags Count",
    ]
    row = [str(row_data.get(col, "")) for col in columns]

    try:
        gc = _get_client()
        sheet = gc.open_by_key(config.GOOGLE_SHEETS_ID).sheet1

        # Add header row if sheet is empty
        if sheet.row_count == 0 or not sheet.row_values(1):
            sheet.append_row(columns)

        sheet.append_row(row)
        return True
    except Exception as e:
        print(f"Google Sheets write failed: {e}")
        return False
