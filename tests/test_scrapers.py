"""Tests for scrapers (no AI calls, no API keys needed for most)."""
import pytest
from scrapers.chittorgarh_scraper import ChittorgarhScraper, IPOListing
from scrapers.rhp_downloader import _slug


def test_slug():
    assert _slug("Ather Energy Ltd") == "ather-energy-ltd"
    assert _slug("NTPC Green Energy") == "ntpc-green-energy"


def test_ipo_listing_dataclass():
    ipo = IPOListing(
        company_name="Test IPO-Watcher",
        open_date="15-Mar-2026",
        close_date="18-Mar-2026",
        listing_date=None,
        price_band="100-110",
        lot_size=150,
        issue_size_cr=500.0,
        gmp="12",
        category="Mainboard",
        source_url="https://example.com",
    )
    assert ipo.company_name == "Test IPO-Watcher"
    assert ipo.lot_size == 150


def test_chittorgarh_scraper_instantiates():
    scraper = ChittorgarhScraper()
    assert scraper.BASE_URL == "https://www.chittorgarh.com"
