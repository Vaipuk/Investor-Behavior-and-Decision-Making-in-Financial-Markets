
import argparse
import json
import sys
import time
import logging
from pathlib import Path
from urllib.parse import quote

import requests
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from config import DATA_RAW, TWITTER_QUERIES, TWITTER_TARGET_PER_QUERY

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

OUT_DIR      = DATA_RAW / "twitter"
COOKIES_FILE = Path(__file__).parent.parent / "cookies.json"

# Twitter's own app Bearer token 
BEARER_TOKEN = (
    "AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs"
    "%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"
)


# ── cookie loading     

def load_cookies() -> dict:
    """Load cookies from Cookie-Editor JSON export, return {name: value} dict."""
    if not COOKIES_FILE.exists():
        log.error(
            "cookies.json not found!\n"
            "  1. Log into x.com in Chrome/Edge\n"
            "  2. Install 'Cookie-Editor' extension\n"
            "  3. Click Export → Export as JSON\n"
            "  4. Paste into: %s", COOKIES_FILE
        )
        sys.exit(1)

    raw = json.loads(COOKIES_FILE.read_text(encoding="utf-8"))

    # Cookie-Editor exports a list of objects; extract name/value only
    if isinstance(raw, list):
        cookies = {}
        for c in raw:
            name  = c.get("name", "")
            value = c.get("value", "")
            if name:
                cookies[name] = str(value) if value is not None else ""
        log.info("Loaded %d cookies from %s", len(cookies), COOKIES_FILE.name)
        return cookies
    # Already a flat dict
    return {k: str(v) for k, v in raw.items()}


# ── session setup    

def make_session(cookies: dict) -> requests.Session:
    ct0 = cookies.get("ct0", "")
    session = requests.Session()
    session.cookies.update(cookies)
    session.headers.update({
        "Authorization":               f"Bearer {BEARER_TOKEN}",
        "X-Csrf-Token":                ct0,
        "User-Agent":                  (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Content-Type":                "application/json",
        "x-twitter-auth-type":         "OAuth2Session",
        "x-twitter-active-environment":"production",
        "x-twitter-client-language":   "en",
        "Referer":                     "https://x.com/search",
        "Accept-Language":             "en-US,en;q=0.9",
    })
    return session


# ── tweet search    

SEARCH_URL = "https://api.twitter.com/1.1/search/tweets.json"

def search_tweets(session: requests.Session, query: str,
                  max_results: int) -> list[dict]:
    """
    Use Twitter v1.1 search endpoint with cookie-based session auth.
    Paginates via max_id until we hit max_results or run out of results.
    """
    rows      = []
    max_id    = None
    failures  = 0

    while len(rows) < max_results:
        params = {
            "q":          query,
            "count":      100,
            "tweet_mode": "extended",
            "result_type":"recent",
        }
        if max_id:
            params["max_id"] = max_id

        try:
            resp = session.get(SEARCH_URL, params=params, timeout=15)

            if resp.status_code == 401:
                log.error("401 Unauthorized — cookies may be expired or invalid")
                break
            if resp.status_code == 429:
                log.warning("Rate limited — sleeping 60s")
                time.sleep(60)
                continue
            if resp.status_code != 200:
                log.warning("HTTP %d for query '%s'", resp.status_code, query)
                failures += 1
                if failures >= 3:
                    break
                time.sleep(5)
                continue

            failures = 0
            data     = resp.json()
            tweets   = data.get("statuses", [])

            if not tweets:
                break

            for t in tweets:
                user = t.get("user", {})
                rows.append({
                    "text":           t.get("full_text", t.get("text", "")),
                    "date":           t.get("created_at", ""),
                    "likes":          t.get("favorite_count", 0),
                    "retweets":       t.get("retweet_count", 0),
                    "replies":        t.get("reply_count", 0),
                    "views":          t.get("view_count", 0),
                    "user":           user.get("name", ""),
                    "username":       user.get("screen_name", ""),
                    "user_followers": user.get("followers_count", 0),
                    "user_following": user.get("friends_count", 0),
                    "query":          query,
                })

            # Paginate: next page needs max_id = lowest id seen - 1
            max_id = min(int(t["id"]) for t in tweets) - 1
            time.sleep(1)

        except requests.exceptions.RequestException as exc:
            log.warning("Request error for '%s': %s", query, exc)
            failures += 1
            if failures >= 3:
                break
            time.sleep(5)

    return rows[:max_results]


# ── cleaning   

def clean(df: pd.DataFrame, country: str) -> pd.DataFrame:
    before = len(df)
    df = df.drop_duplicates(subset=["text", "date"])
    df = df[df["text"].str.strip().str.len() >= 10]
    df["date"]        = pd.to_datetime(df["date"], errors="coerce")
    df                = df.dropna(subset=["date"])
    df["text_length"] = df["text"].str.len()
    df["word_count"]  = df["text"].str.split().str.len()
    df["has_cashtag"] = df["text"].str.contains(r"\$[A-Z]{1,5}", na=False)
    df["has_hashtag"] = df["text"].str.contains("#", na=False)
    df["country"]     = country
    log.info("%s: %d → %d rows after cleaning", country, before, len(df))
    return df


# ── main   

def run(test_mode: bool = False):
    cookies = load_cookies()
    session = make_session(cookies)
    limit   = 50 if test_mode else TWITTER_TARGET_PER_QUERY

    # Quick auth check
    check = session.get(
        "https://api.twitter.com/1.1/account/verify_credentials.json",
        timeout=10
    )
    if check.status_code == 200:
        handle = check.json().get("screen_name", "?")
        log.info("Authenticated as @%s", handle)
    else:
        log.warning("Auth check returned HTTP %d — cookies may be stale", check.status_code)

    all_frames = []

    for country, queries in TWITTER_QUERIES.items():
        log.info("=== %s  (%d queries, up to %d tweets each) ===",
                 country.upper(), len(queries), limit)
        all_rows = []

        for query in queries:
            log.info("  Searching: %s", query)
            rows = search_tweets(session, query, limit)
            log.info("  %s → %d tweets", query, len(rows))
            all_rows.extend(rows)
            time.sleep(2)

        if not all_rows:
            log.warning("%s: no tweets collected", country)
            continue

        df       = pd.DataFrame(all_rows)
        df_clean = clean(df, country)
        out_file = OUT_DIR / f"{country}_twitter_clean.csv"
        df_clean.to_csv(out_file, index=False)
        log.info("Saved → %s (%d rows)", out_file.name, len(df_clean))
        all_frames.append(df_clean)

    if all_frames:
        combined = pd.concat(all_frames, ignore_index=True)
        combined.to_csv(OUT_DIR / "all_countries_twitter.csv", index=False)
        print("\n=== TWITTER SUMMARY ===")
        for c, g in combined.groupby("country"):
            print(f"  {c.upper():12s}  {len(g):>7,} tweets")
        print(f"  {'TOTAL':12s}  {len(combined):>7,} tweets")
    else:
        log.error("No Twitter data collected.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true",
                        help="Quick test: 50 tweets per query")
    args = parser.parse_args()
    run(test_mode=args.test)
