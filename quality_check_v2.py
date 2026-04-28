

import pandas as pd
import numpy as np
from pathlib import Path

REDDIT_DIR = Path("data/raw/reddit")
STOCKS_DIR = Path("data/raw/stocks")

#  Load 
print("=" * 70)
print("REDDIT DATA QUALITY REPORT (v2)")
print("=" * 70)

df = pd.read_csv(REDDIT_DIR / "all_countries_reddit.csv", parse_dates=["created_utc"])
df["date"] = df["created_utc"].dt.tz_localize(None).dt.date.astype(str)

# 1. Sample sizes 
print("\n1. SAMPLE SIZES BY COUNTRY")
print("-" * 40)
counts = df["country"].value_counts()
targets = {"india": 3000, "indonesia": 400, "vietnam": 200, "us": 5000}
for country, target in targets.items():
    n = counts.get(country, 0)
    status = "OK" if n >= target else "!!"
    print(f"  {status} {country.upper():12s}  {n:>6,} posts  (target: {target:,}+)")
print(f"\n  TOTAL: {len(df):,} posts")

# 2. Date coverage 
print("\n2. DATE COVERAGE")
print("-" * 40)
for country in ["india", "indonesia", "vietnam", "us"]:
    sub = df[df["country"] == country]
    if len(sub) == 0:
        print(f"  {country.upper():12s}  NO DATA")
        continue
    print(f"  {country.upper():12s}  {sub['date'].min()}  to  {sub['date'].max()}"
          f"  ({len(sub['date'].unique())} unique days)")

# 3. Subreddit breakdown 
print("\n3. SUBREDDIT BREAKDOWN")
print("-" * 40)
sub_counts = df.groupby(["country", "subreddit"]).size().reset_index(name="posts")
for _, row in sub_counts.sort_values(["country", "posts"], ascending=[True, False]).iterrows():
    print(f"  {row['country']:12s}  r/{row['subreddit']:30s}  {row['posts']:>6,}")

#  4. Translation coverage (Indonesia/Vietnam) 
print("\n4. TRANSLATION COVERAGE")
print("-" * 40)
for country in ["indonesia", "vietnam"]:
    sub = df[df["country"] == country]
    if len(sub) == 0:
        print(f"  {country.upper():12s}  NO DATA")
        continue
    if "title_english" in df.columns:
        translated = (sub["title_english"].notna() & (sub["title_english"] != "")).sum()
        pct = translated / len(sub) * 100
        print(f"  {country.upper():12s}  {translated:,}/{len(sub):,} titles translated ({pct:.0f}%)")
    else:
        print(f"  {country.upper():12s}  title_english column missing")

#  5. Engagement summary 
print("\n5. ENGAGEMENT SUMMARY (median score / comments)")
print("-" * 40)
for country in ["india", "indonesia", "vietnam", "us"]:
    sub = df[df["country"] == country]
    if len(sub) == 0:
        continue
    print(f"  {country.upper():12s}  score={sub['score'].median():.0f}  "
          f"comments={sub['num_comments'].median():.0f}  "
          f"upvote_ratio={sub['upvote_ratio'].median():.2f}")

# 6. Duplicates 
dupes = df.duplicated(subset=["post_id"]).sum()
print(f"\n6. DUPLICATES: {dupes} (should be 0)")

# 7. Market overlap check
print("\n7. MARKET DATA OVERLAP (overlapping trading days)")
print("-" * 40)

COUNTRY_MAP = {"india": "india", "indonesia": "indonesia", "vietnam": "vietnam", "us": "us"}

for country in ["india", "indonesia", "vietnam", "us"]:
    try:
        stocks = pd.read_csv(STOCKS_DIR / f"{country}_stocks.csv",
                             index_col=0, parse_dates=True)
        market_dates = set(stocks.index.strftime("%Y-%m-%d"))

        reddit_sub = df[df["country"] == country]
        reddit_dates = set(reddit_sub["date"].astype(str).unique())

        overlap = market_dates & reddit_dates
        status = "OK" if len(overlap) >= 30 else ("~" if len(overlap) >= 10 else "!!")
        print(f"  {status} {country.upper():12s}  {len(overlap):>4} overlapping days  "
              f"(market={len(market_dates)}, reddit={len(reddit_dates)})")
    except Exception as e:
        print(f"  ? {country.upper():12s}  ERROR: {e}")

# 8. Critical thresholds
print("\n" + "=" * 70)
print("CRITICAL THRESHOLDS CHECK")
print("=" * 70)

indo = len(df[df["country"] == "indonesia"])
viet = len(df[df["country"] == "vietnam"])
india = len(df[df["country"] == "india"])
us = len(df[df["country"] == "us"])

checks = [
    (indo >= 400,  f"Indonesia ≥ 400 posts:   {indo:,}"),
    (viet >= 200,  f"Vietnam   ≥ 200 posts:   {viet:,}"),
    (india >= 1500, f"India     ≥ 1500 posts:  {india:,}"),
    (us >= 2000,   f"US        ≥ 2000 posts:  {us:,}"),
]

all_pass = True
for passed, msg in checks:
    symbol = "OK" if passed else "!!"
    print(f"  {symbol} {msg}")
    if not passed:
        all_pass = False

print()
if all_pass:
    print("  ALL CRITICAL THRESHOLDS MET — ready to re-run analysis.")
else:
    print("  SOME THRESHOLDS NOT MET — consider running full collection mode.")

print("=" * 70)
