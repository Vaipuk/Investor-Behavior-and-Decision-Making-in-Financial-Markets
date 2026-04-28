
import sys
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

sys.path.insert(0, str(Path(__file__).parent))
from config import DATA_RAW, STOCK_MARKETS, START_DATE, END_DATE

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

OUT_DIR = DATA_RAW / "stocks"


# ── helpers    

def download_ticker(ticker: str, label: str = "") -> pd.DataFrame | None:
    name = label or ticker
    try:
        df = yf.download(ticker, start=START_DATE, end=END_DATE,
                         progress=False, auto_adjust=True)
        if df.empty:
            log.warning("  %s – no data returned", name)
            return None
        # Flatten MultiIndex columns if present (yfinance sometimes returns them)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df["ticker"] = ticker
        log.info("  %-20s  %d trading days", name, len(df))
        return df
    except Exception as exc:
        log.warning("  %s – download failed: %s", name, exc)
        return None


def calculate_csad(stocks_df: pd.DataFrame,
                   index_df: pd.DataFrame) -> pd.DataFrame:
    """
    Add daily return, market return, CSAD, and 30-day rolling volatility.

    CSAD_t = (1/N) * Σ |R_i,t  −  R_m,t|
    """
    # Daily returns per stock
    stocks_df = stocks_df.copy()
    stocks_df = stocks_df.sort_index()
    stocks_df["return"] = (
        stocks_df.groupby("ticker")["Close"].pct_change()
    )

    # Market (index) daily return
    index_df = index_df.copy().sort_index()
    index_df["market_return"] = index_df["Close"].pct_change()

    # Merge market return onto stocks by date
    stocks_df = stocks_df.join(index_df[["market_return"]], how="left")

    # CSAD per date (average absolute deviation from market return)
    def _csad(group):
        mr = group["market_return"].iloc[0] if not group.empty else np.nan
        return (group["return"] - mr).abs().mean()

    csad_series = stocks_df.groupby(stocks_df.index).apply(_csad)
    csad_series.name = "CSAD"
    stocks_df = stocks_df.join(csad_series, how="left", rsuffix="_agg")

    # 30-day rolling volatility per stock
    stocks_df["volatility_30d"] = (
        stocks_df.groupby("ticker")["return"]
        .transform(lambda x: x.rolling(30, min_periods=10).std())
    )

    return stocks_df


# ── main   

def run():
    log.info("Date range: %s → %s",
             START_DATE.strftime("%Y-%m-%d"), END_DATE.strftime("%Y-%m-%d"))

    for country, info in STOCK_MARKETS.items():
        log.info("=== %s  (%s) ===", country.upper(), info["index_name"])

        # Download index
        index_df = download_ticker(info["index"], info["index_name"])
        if index_df is not None:
            index_df.to_csv(OUT_DIR / f"{country}_index.csv")
            log.info("  Saved %s_index.csv", country)

        # Download individual stocks
        stock_frames = []
        for ticker in info["stocks"]:
            df = download_ticker(ticker)
            if df is not None:
                stock_frames.append(df)

        if not stock_frames:
            log.warning("%s: no stock data downloaded", country)
            continue

        stocks_df = pd.concat(stock_frames)

        # Add returns + CSAD (only if we have an index)
        if index_df is not None:
            stocks_df = calculate_csad(stocks_df, index_df)
        else:
            stocks_df["return"]       = stocks_df.groupby("ticker")["Close"].pct_change()
            stocks_df["market_return"] = np.nan
            stocks_df["CSAD"]         = np.nan
            stocks_df["volatility_30d"] = (
                stocks_df.groupby("ticker")["return"]
                .transform(lambda x: x.rolling(30, min_periods=10).std())
            )

        out_file = OUT_DIR / f"{country}_stocks.csv"
        stocks_df.to_csv(out_file)
        log.info("Saved %s (%d rows, %d stocks)",
                 out_file.name, len(stocks_df),
                 stocks_df["ticker"].nunique())

    # Quick summary
    print("\n=== STOCK DOWNLOAD SUMMARY ===")
    for country in STOCK_MARKETS:
        f = OUT_DIR / f"{country}_stocks.csv"
        if f.exists():
            df = pd.read_csv(f, index_col=0, parse_dates=True)
            n_stocks = df["ticker"].nunique() if "ticker" in df.columns else "?"
            print(f"  {country.upper():12s}  {n_stocks} stocks  |  {len(df):>5,} rows")
        else:
            print(f"  {country.upper():12s}  MISSING")


if __name__ == "__main__":
    run()
