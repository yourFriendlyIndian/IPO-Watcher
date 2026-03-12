"""Sends IPO-Watcher analysis reports to Telegram."""
import httpx
from config import config


def send_report(message: str, parse_mode: str = "Markdown") -> bool:
    """Send a message to the configured Telegram chat. Returns True on success."""
    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        print("Telegram not configured — skipping notification")
        return False

    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": config.TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": parse_mode,
    }

    try:
        with httpx.Client(timeout=30) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            return True
    except httpx.HTTPError as e:
        print(f"Telegram send failed: {e}")
        return False


def send_error_alert(node_name: str, error: str) -> bool:
    message = f"*IPO-Watcher Automation Error*\nNode: `{node_name}`\nError: {error}"
    return send_report(message)
