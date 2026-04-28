"""
Central configuration for all scripts.
Edit values here rather than in individual scrapers.
"""

from pathlib import Path
from datetime import datetime, timedelta

# ── Paths ──────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
DATA_RAW     = ROOT / "data" / "raw"
DATA_PROC    = ROOT / "data" / "processed"
RESULTS_DIR  = ROOT / "results" / "figures"

for _p in [DATA_RAW / "twitter", DATA_RAW / "reddit", DATA_RAW / "stocks",
           DATA_PROC, RESULTS_DIR]:
    _p.mkdir(parents=True, exist_ok=True)

# ── Twitter ────────────────────────────────────────────────────────────────
TWITTER_QUERIES = {
    "india":     ["#Nifty50", "#Sensex", "#NSE", "#IndianStocks"],
    "indonesia": ["#SahamIndonesia", "#IHSG", "#BursaEfek"],
    "vietnam":   ["#VNIndex", "#VietnamStocks", "#CổPhiếu"],
    "us":        ["#SPY", "#StockMarket", "#Stocks", "#Nasdaq"],
}
TWITTER_TARGET_PER_QUERY = 5000   # tweets per hashtag
TWITTER_RATE_DELAY = 2            # seconds between requests

# ── Reddit ─────────────────────────────────────────────────────────────────
# No API credentials needed — uses Reddit's public JSON endpoints

REDDIT_SUBREDDITS = {
    "india":     ["IndiaInvestments", "IndianStockMarket", "IndianStreetBets",
                  "FIREIndia", "personalfinanceindia"],
    "indonesia": ["indonesia", "finansial"],
    "vietnam":   ["VietNam", "Vietnam"],
    "us":        ["wallstreetbets", "stocks", "investing", "StockMarket",
                  "options", "Daytrading", "ValueInvesting"],
}

# Whether to apply finance keyword filter per country
REDDIT_FINANCE_FILTER = {
    "india":     False,   # subreddits are already finance-specific
    "indonesia": True,    # mixed subreddits
    "vietnam":   True,    # mixed subreddits
    "us":        False,   # subreddits are already finance-specific
}

REDDIT_TARGET_POSTS = {
    "india":     6000,
    "indonesia": 3000,
    "vietnam":   2500,
    "us":        6000,
}

# Finance keywords for filtering general subreddits
FINANCE_KEYWORDS = [
    # English
    "stock", "stocks", "invest", "investing", "investment",
    "market", "trade", "trading", "portfolio", "shares", "equity",
    "fund", "mutual fund", "dividend", "broker", "ipo", "etf",
    "bond", "bonds", "earnings", "valuation", "fundamental",
    # Indian
    "nifty", "sensex", "nse", "bse", "sebi", "zerodha", "groww",
    # Indonesian
    "saham", "investasi", "bursa", "reksadana", "obligasi",
    "dividen", "ihsg", "idx", "bei", "emiten",
    # Vietnamese
    "cổ phiếu", "đầu tư", "chứng khoán", "thị trường",
    "vnindex", "hose", "hnx", "cổ tức",
    # US
    "spy", "nasdaq", "dow", "s&p", "calls", "puts",
]

# Native-language search keywords for Indonesian/Vietnamese subreddits
REDDIT_SEARCH_KEYWORDS = {
    "indonesia": [
        "saham", "investasi", "ihsg", "bursa", "reksadana",
        "trading", "portofolio", "dividen", "emiten", "idx",
    ],
    "vietnam": [
        "cổ phiếu", "đầu tư", "chứng khoán", "vnindex",
        "thị trường chứng khoán", "hose", "hnx",
        "vietnam stock", "vn index", "investing vietnam",
        "stock market vietnam", "chứng khoán việt nam",
    ],
    "india": [
        "nifty", "sensex", "stock market", "investing india",
        "zerodha", "groww", "ipo india",
    ],
    "us": [
        "stock market", "investing", "spy", "earnings",
        "wallstreetbets", "options trading",
    ],
}

# ── Stock market ───────────────────────────────────────────────────────────
END_DATE   = datetime.now()
START_DATE = END_DATE - timedelta(days=180)  # 6 months

STOCK_MARKETS = {
    "india": {
        "index": "^NSEI",
        "index_name": "Nifty 50",
        "stocks": [
            "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
            "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
        ],
    },
    "indonesia": {
        "index": "^JKSE",
        "index_name": "Jakarta Composite (IHSG)",
        "stocks": [
            "BBRI.JK", "BBCA.JK", "BMRI.JK", "TLKM.JK", "ASII.JK",
            "UNVR.JK", "BBNI.JK", "INDF.JK", "SMGR.JK", "KLBF.JK",
        ],
    },
    "vietnam": {
        "index": "VNM",          # VanEck Vietnam ETF as proxy
        "index_name": "VN-Index (VNM ETF proxy)",
        "stocks": ["VNM"],       # Limited direct availability on Yahoo Finance
    },
    "us": {
        "index": "^GSPC",
        "index_name": "S&P 500",
        "stocks": [
            "AAPL", "MSFT", "GOOGL", "AMZN", "NVDA",
            "TSLA", "META", "BRK-B", "JPM", "V",
        ],
    },
}

# ── Visualization ──────────────────────────────────────────────────────────
COUNTRY_COLORS = {
    "india":     "#FF9933",
    "indonesia": "#E63946",
    "vietnam":   "#DA251D",
    "us":        "#3C3B6E",
}
FIGURE_DPI = 300
