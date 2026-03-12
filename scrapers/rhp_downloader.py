"""Downloads Red Herring Prospectus PDFs from SEBI EDGAR, NSE, or BSE."""
import re
import time
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import httpx

from config import config

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
}

SEBI_SEARCH_URL = "https://efts.sebi.gov.in/DOCS/search-index"


def _slug(company_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", company_name.lower()).strip("-")


def download_rhp(company_name: str, direct_url: Optional[str] = None) -> Optional[Path]:
    """
    Download the RHP PDF for `company_name`.
    Returns the local path on success, None on failure.
    """
    dest_dir = config.PDF_DOWNLOAD_DIR / _slug(company_name)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / "rhp.pdf"

    if dest_path.exists() and dest_path.stat().st_size > 500_000:
        return dest_path  # Already downloaded

    pdf_url = direct_url or _find_rhp_url(company_name)
    if not pdf_url:
        return None

    return _download_pdf(pdf_url, dest_path)


def _find_rhp_url(company_name: str) -> Optional[str]:
    """Try SEBI EDGAR first, then NSE filing search."""
    url = _search_sebi_edgar(company_name)
    if url:
        return url
    return _search_nse(company_name)


def _search_sebi_edgar(company_name: str) -> Optional[str]:
    params = {
        "query": company_name,
        "category": "PUBLIC ISSUE",
        "from": "0",
        "size": "5",
    }
    try:
        with httpx.Client(headers=HEADERS, timeout=20) as client:
            resp = client.get(SEBI_SEARCH_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
            hits = data.get("hits", {}).get("hits", [])
            for hit in hits:
                source = hit.get("_source", {})
                doc_type = source.get("docType", "").upper()
                file_path = source.get("filePath", "")
                if "HERRING" in doc_type or "PROSPECTUS" in doc_type:
                    if file_path.endswith(".pdf"):
                        return f"https://www.sebi.gov.in{file_path}"
    except Exception:
        pass
    return None


def _search_nse(company_name: str) -> Optional[str]:
    search_url = f"https://www.nseindia.com/api/search-autocomplete?q={quote(company_name)}"
    try:
        with httpx.Client(headers=HEADERS, timeout=20) as client:
            resp = client.get(search_url)
            resp.raise_for_status()
            # NSE returns company symbol; construct prospectus URL
            data = resp.json()
            symbols = data.get("data", [])
            if symbols:
                symbol = symbols[0].get("symbol", "")
                prospectus_url = f"https://www.nseindia.com/companies-listing/corporate-filings-prospectus?symbol={symbol}"
                return prospectus_url
    except Exception:
        pass
    return None


def _download_pdf(url: str, dest: Path) -> Optional[Path]:
    try:
        with httpx.Client(headers=HEADERS, timeout=120, follow_redirects=True) as client:
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "")
                if "pdf" not in content_type and not url.endswith(".pdf"):
                    return None
                with open(dest, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=8192):
                        f.write(chunk)

        # Validate: minimum 500KB, valid PDF header
        if dest.stat().st_size < 500_000:
            dest.unlink(missing_ok=True)
            return None
        with open(dest, "rb") as f:
            if f.read(4) != b"%PDF":
                dest.unlink(missing_ok=True)
                return None

        return dest
    except Exception:
        dest.unlink(missing_ok=True)
        return None
