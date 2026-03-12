"""Fetches FII/DII data from NSE India API."""
import httpx

NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://www.nseindia.com/",
    "Accept": "application/json",
}

FII_DII_URL = "https://www.nseindia.com/api/fiidiiTradeReact"


def get_fii_dii_data(days: int = 10) -> dict:
    """
    Fetch FII and DII net buy/sell data for the last `days` trading days.
    Returns dict with fii_net_cr and dii_net_cr (positive = net buying).
    """
    try:
        # NSE requires a session cookie — first hit the main page
        with httpx.Client(headers=NSE_HEADERS, timeout=30, follow_redirects=True) as client:
            client.get("https://www.nseindia.com/")  # seed cookies
            resp = client.get(FII_DII_URL)
            resp.raise_for_status()
            data = resp.json()

        records = data if isinstance(data, list) else data.get("data", [])
        records = records[:days]

        fii_net = sum(
            float(r.get("netPurchasesSalesFII", 0) or 0)
            for r in records
        )
        dii_net = sum(
            float(r.get("netPurchasesSalesDII", 0) or 0)
            for r in records
        )

        return {
            "fii_net_cr": round(fii_net, 2),
            "dii_net_cr": round(dii_net, 2),
            "days": len(records),
            "raw": records[:5],  # include last 5 days for context
        }
    except Exception as e:
        return {
            "fii_net_cr": 0.0,
            "dii_net_cr": 0.0,
            "days": 0,
            "error": str(e),
        }
