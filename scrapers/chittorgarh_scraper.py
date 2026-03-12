"""Scrapes upcoming IPO-Watcher listings from Chittorgarh — the most complete free Indian IPO-Watcher source."""
import json
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import httpx
from bs4 import BeautifulSoup

from config import config


@dataclass
class IPOListing:
    company_name: str
    open_date: Optional[str]
    close_date: Optional[str]
    listing_date: Optional[str]
    price_band: Optional[str]
    lot_size: Optional[int]
    issue_size_cr: Optional[float]
    gmp: Optional[str]          # Grey Market Premium
    category: str               # "Mainboard" or "SME"
    source_url: str


class ChittorgarhScraper:
    BASE_URL = "https://www.chittorgarh.com"
    UPCOMING_URL = f"{BASE_URL}/report/ipo-in-india-upcoming-list/88/"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    }

    def get_upcoming_ipos(self, days_ahead: int = 21, min_issue_size_cr: int = 50) -> list[dict]:
        """Fetch upcoming IPOs opening within `days_ahead` days."""
        cache_file = config.CACHE_DIR / "chittorgarh_upcoming.json"
        cache_file.parent.mkdir(parents=True, exist_ok=True)

        # Return cached result if fresh (< 6 hours)
        if cache_file.exists():
            age_hours = (time.time() - cache_file.stat().st_mtime) / 3600
            if age_hours < 6:
                return json.loads(cache_file.read_text())

        ipos = self._scrape_upcoming(days_ahead, min_issue_size_cr)
        cache_file.write_text(json.dumps(ipos, indent=2, default=str))
        return ipos

    def _scrape_upcoming(self, days_ahead: int, min_issue_size_cr: int) -> list[dict]:
        try:
            with httpx.Client(headers=self.HEADERS, timeout=30, follow_redirects=True) as client:
                response = client.get(self.UPCOMING_URL)
                response.raise_for_status()
        except httpx.HTTPError as e:
            raise RuntimeError(f"Failed to fetch Chittorgarh IPO-Watcher list: {e}") from e

        soup = BeautifulSoup(response.text, "lxml")
        ipos = []
        cutoff_date = datetime.now() + timedelta(days=days_ahead)

        # Chittorgarh uses a table with class "table" for IPO-Watcher listings
        tables = soup.find_all("table", class_=lambda c: c and "table" in c)
        for table in tables:
            rows = table.find_all("tr")[1:]  # skip header
            for row in rows:
                cells = row.find_all("td")
                if len(cells) < 5:
                    continue

                ipo = self._parse_row(cells)
                if not ipo:
                    continue

                # Filter by date range
                if ipo.open_date:
                    try:
                        open_dt = datetime.strptime(ipo.open_date, "%d-%b-%Y")
                        if open_dt > cutoff_date:
                            continue
                    except ValueError:
                        pass

                # Filter by issue size
                if ipo.issue_size_cr and ipo.issue_size_cr < min_issue_size_cr:
                    continue

                ipos.append(asdict(ipo))
                time.sleep(0.1)  # polite delay between row processing

        return ipos

    def _parse_row(self, cells) -> Optional[IPOListing]:
        try:
            name_cell = cells[0]
            company_name = name_cell.get_text(strip=True)
            source_link = name_cell.find("a")
            source_url = self.BASE_URL + source_link["href"] if source_link else self.UPCOMING_URL

            open_date = cells[1].get_text(strip=True) if len(cells) > 1 else None
            close_date = cells[2].get_text(strip=True) if len(cells) > 2 else None

            # Price band e.g. "321-338"
            price_band = cells[3].get_text(strip=True) if len(cells) > 3 else None

            # Lot size
            lot_text = cells[4].get_text(strip=True) if len(cells) > 4 else ""
            lot_size = int(lot_text.replace(",", "")) if lot_text.isdigit() else None

            # Issue size (in Cr) — may be in column 5 or 6 depending on table variant
            issue_text = cells[5].get_text(strip=True) if len(cells) > 5 else ""
            issue_size_cr = None
            try:
                issue_size_cr = float(issue_text.replace(",", "").replace("₹", "").strip())
            except ValueError:
                pass

            gmp = cells[-1].get_text(strip=True) if len(cells) > 6 else None

            if not company_name or company_name.lower() in ("company", "ipo name", "name"):
                return None

            return IPOListing(
                company_name=company_name,
                open_date=open_date,
                close_date=close_date,
                listing_date=None,
                price_band=price_band,
                lot_size=lot_size,
                issue_size_cr=issue_size_cr,
                gmp=gmp,
                category="Mainboard",
                source_url=source_url,
            )
        except (IndexError, TypeError, AttributeError):
            return None
