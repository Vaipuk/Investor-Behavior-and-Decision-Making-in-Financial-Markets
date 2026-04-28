
import argparse
import sys
import time
import logging
from pathlib import Path

import requests
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from config import (
    DATA_RAW,
    REDDIT_SUBREDDITS, REDDIT_TARGET_POSTS, FINANCE_KEYWORDS,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

OUT_DIR = DATA_RAW / "reddit"

# Reddit requires a descriptive User-Agent (not a browser string)
HEADERS = {
    "User-Agent": "python:capstone_research:v1.0 (academic project, data collection)"
}


# ── helpers    

def _is_finance(text: str) -> bool:
    t = text.lower()
    return any(kw in t for kw in FINANCE_KEYWORDS)


def _parse_post(post_data: dict, country: str) -> dict:
    d = post_data.get("data", {})
    created = d.get("created_utc", 0)
    return {
        "post_id":      d.get("id", ""),
        "title":        d.get("title", ""),
        "text":         d.get("selftext", ""),
        "score":        d.get("score", 0),
        "upvote_ratio": d.get("upvote_ratio", None),
        "num_comments": d.get("num_comments", 0),
        "created_utc":  pd.to_datetime(created, unit="s", utc=True),
        "author":       d.get("author", ""),
        "url":          d.get("url", ""),
        "subreddit":    d.get("subreddit", ""),
        "country":      country,
    }


def _clean(df: pd.DataFrame, country: str) -> pd.DataFrame:
    before = len(df)
    df = df.drop_duplicates(subset=["post_id"])
    df = df[~df["author"].isin(["[deleted]", "[removed]", "None", "AutoModerator"])]
    df = df[~((df["title"].str.strip() == "") & (df["text"].str.strip() == ""))]
    df["title_length"]   = df["title"].str.len()
    df["text_length"]    = df["text"].str.len()
    df["total_length"]   = df["title_length"] + df["text_length"]
    df["engagement_rate"] = (df["num_comments"] + df["score"]) / (df["score"].abs() + 1)
    log.info("%s: %d → %d rows after cleaning", country, before, len(df))
    return df


# ── core scrape function   

def scrape_subreddit(sub_name: str, country: str, target: int,
                     finance_filter: bool = False) -> list:
    """
    Collect up to `target` posts from r/{sub_name} using Reddit's JSON API.
    Paginates using 'after' token (100 posts per page, max Reddit allows).
    """
    log.info("  r/%-25s  target=%d  filter=%s", sub_name, target, finance_filter)
    posts = []
    after = None
    consecutive_failures = 0

    while len(posts) < target:
        url = f"https://www.reddit.com/r/{sub_name}/new.json"
        params = {"limit": 100, "raw_json": 1}
        if after:
            params["after"] = after

        try:
            resp = requests.get(url, headers=HEADERS, params=params, timeout=15)

            if resp.status_code == 429:
                log.warning("  Rate limited – sleeping 30s")
                time.sleep(30)
                continue

            if resp.status_code == 403:
                log.warning("  r/%s is private or quarantined – skipping", sub_name)
                break

            if resp.status_code != 200:
                log.warning("  HTTP %d for r/%s", resp.status_code, sub_name)
                consecutive_failures += 1
                if consecutive_failures >= 3:
                    break
                time.sleep(5)
                continue

            consecutive_failures = 0
            data = resp.json()
            children = data.get("data", {}).get("children", [])

            if not children:
                log.info("  r/%s: no more posts", sub_name)
                break

            for child in children:
                row = _parse_post(child, country)

                if finance_filter:
                    combined = f"{row['title']} {row['text']}"
                    if not _is_finance(combined):
                        continue

                posts.append(row)

            # get pagination token for next page
            after = data.get("data", {}).get("after")
            if not after:
                log.info("  r/%s: reached end of listing", sub_name)
                break

            log.info("  r/%-20s  %d posts collected…", sub_name, len(posts))
            time.sleep(2)   # 1 req / 2s – polite to Reddit

        except requests.exceptions.RequestException as exc:
            log.warning("  Request failed for r/%s: %s", sub_name, exc)
            consecutive_failures += 1
            if consecutive_failures >= 3:
                break
            time.sleep(5)

    log.info("  r/%s: final count = %d posts", sub_name, len(posts))
    return posts[:target]


# ── main   

def run(test_mode: bool = False):
    all_frames = []

    for country, subs in REDDIT_SUBREDDITS.items():
        target     = 20 if test_mode else REDDIT_TARGET_POSTS[country]
        per_sub    = max(target // len(subs), 10)
        needs_filter = country in ("indonesia", "vietnam")

        log.info("=== %s  (%d subreddits, ~%d posts each) ===",
                 country.upper(), len(subs), per_sub)

        all_posts = []
        for sub in subs:
            posts = scrape_subreddit(sub, country, per_sub, needs_filter)
            all_posts.extend(posts)

        if not all_posts:
            log.warning("%s: no posts collected", country)
            continue

        df = pd.DataFrame(all_posts)
        df_clean = _clean(df, country)
        out_file = OUT_DIR / f"{country}_reddit_clean.csv"
        df_clean.to_csv(out_file, index=False)
        log.info("Saved → %s  (%d rows)", out_file.name, len(df_clean))
        all_frames.append(df_clean)

    if all_frames:
        combined = pd.concat(all_frames, ignore_index=True)
        combined.to_csv(OUT_DIR / "all_countries_reddit.csv", index=False)
        print("\n=== REDDIT SUMMARY ===")
        for c, g in combined.groupby("country"):
            print(f"  {c.upper():12s}  {len(g):>7,} posts")
        print(f"  {'TOTAL':12s}  {len(combined):>7,} posts")
    else:
        log.error("No Reddit data collected.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true",
                        help="Quick test: 20 posts per subreddit")
    args = parser.parse_args()
    run(test_mode=args.test)
