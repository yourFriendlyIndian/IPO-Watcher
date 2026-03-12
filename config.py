"""Central configuration loader. Import `config` from here everywhere."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

def _require(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise ValueError(f"Required environment variable '{key}' is not set. Copy .env.example to .env and fill it in.")
    return value

def _get(key: str, default: str = "") -> str:
    return os.getenv(key, default)


class Config:
    # AI Provider
    AI_PROVIDER: str = _get("AI_PROVIDER", "claude")  # "claude" or "openai"
    ANTHROPIC_API_KEY: str = _get("ANTHROPIC_API_KEY")
    CLAUDE_MODEL: str = _get("CLAUDE_MODEL", "claude-sonnet-4-6")
    OPENAI_API_KEY: str = _get("OPENAI_API_KEY")
    OPENAI_MODEL: str = _get("OPENAI_MODEL", "gpt-4o")

    # Data sources
    YOUTUBE_API_KEY: str = _get("YOUTUBE_API_KEY")

    # Telegram
    TELEGRAM_BOT_TOKEN: str = _get("TELEGRAM_BOT_TOKEN")
    TELEGRAM_CHAT_ID: str = _get("TELEGRAM_CHAT_ID")

    # Notion
    NOTION_API_KEY: str = _get("NOTION_API_KEY")
    NOTION_DATABASE_ID: str = _get("NOTION_DATABASE_ID")

    # Google Sheets
    GOOGLE_SHEETS_ID: str = _get("GOOGLE_SHEETS_ID")
    GOOGLE_CREDENTIALS_JSON: str = _get("GOOGLE_CREDENTIALS_JSON", "./google-creds.json")

    # Internal API
    API_SECRET_KEY: str = _get("API_SECRET_KEY", "changeme")
    API_HOST: str = _get("API_HOST", "0.0.0.0")
    API_PORT: int = int(_get("API_PORT", "8001"))

    # Tuning
    MAX_PDF_PAGES: int = int(_get("MAX_PDF_PAGES", "500"))
    CHUNK_SIZE_TOKENS: int = int(_get("CHUNK_SIZE_TOKENS", "3000"))
    MIN_ISSUE_SIZE_CR: int = int(_get("MIN_ISSUE_SIZE_CR", "50"))
    DAYS_AHEAD_SCAN: int = int(_get("DAYS_AHEAD_SCAN", "21"))

    # Storage paths
    BASE_DIR: Path = Path(__file__).parent
    PDF_DOWNLOAD_DIR: Path = Path(_get("PDF_DOWNLOAD_DIR", "./storage/pdfs"))
    CACHE_DIR: Path = Path(_get("CACHE_DIR", "./storage/cache"))
    REPORTS_DIR: Path = Path(_get("REPORTS_DIR", "./storage/reports"))
    LOGS_DIR: Path = Path(_get("LOGS_DIR", "./storage/logs"))

    def validate_ai_provider(self):
        if self.AI_PROVIDER not in ("claude", "openai"):
            raise ValueError(f"AI_PROVIDER must be 'claude' or 'openai', got: '{self.AI_PROVIDER}'")
        if self.AI_PROVIDER == "claude" and not self.ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY is required when AI_PROVIDER=claude")
        if self.AI_PROVIDER == "openai" and not self.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY is required when AI_PROVIDER=openai")


config = Config()
