
# Targeted Vietnam Reddit booster.
# Runs additional search queries with expanded keywords to boost Vietnam post count.


import sys
import time
import logging
from pathlib import Path

import requests
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from config import DATA_RAW

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

OUT_DIR = DATA_RAW / "reddit"
HEADERS = {"User-Agent": "python:capstone_research:v2.1 (academic project)"}

# Expanded keyword list combining native and English terms
VIETNAM_KEYWORDS = [
    # Native Vietnamese
    "cổ phiếu", "đầu tư", "chứng khoán", "vnindex",
    "thị trường chứng khoán", "hose", "hnx", "cổ tức",
    "chứng khoán việt nam", "thị trường",
    # English
    "vietnam stock", "vn index", "investing vietnam",
    "stock market vietnam", "vnm", "vietnam etf",
    "vietnam economy", "ho chi minh stock",
]

SUBREDDITS = ["VietNam", "investing", "stocks", "asean"]

FINANCE_KEYWORDS_EN = [
    "stock", "invest", "market", "trading", "portfolio",
    "vnindex", "vn index", "vietnam stock", "hose", "hnx",
]


def _is_finance(text: str) -> bool:
    t = text.lower()
    return any(kw in t for kw in
               FINANCE_KEYWORDS_EN + ["cổ phiếu", "đầu tư", "chứng khoán",
                                       "vnindex", "hose", "hnx"])


def _parse_post(child: dict) -> dict | None:
    d = child.get("data", {})
    if not d or not d.get("id"):
        return None
    created = d.get("created_utc", 0)
    return {
        "post_id":       d.get("id", ""),
        "title":         d.get("title", ""),
        "text":          d.get("selftext", ""),
        "score":         d.get("score", 0),
        "upvote_ratio":  d.get("upvote_ratio", None),
        "num_comments":  d.get("num_comments", 0),
        "created_utc":   pd.to_datetime(created, unit="s", utc=True),
        "author":        d.get("author", ""),
        "url":           d.get("url", ""),
        "subreddit":     d.get("subreddit", ""),
        "country":       "vietnam",
        "title_english": "",
        "text_english":  "",
    }


def _reddit_get(url: str, params: dict) -> dict | None:
    for _ in range(3):
        try:
            r = requests.get(url, headers=HEADERS, params=params, timeout=15)
            if r.status_code == 429:
                log.warning("Rate limited – sleeping 30s")
                time.sleep(30)
                continue
            if r.status_code in (403, 404):
                return None
            if r.status_code == 200:
                return r.json()
            time.sleep(5)
        except Exception as e:
            log.warning("Request error: %s", e)
            time.sleep(5)
    return None


def search_subreddit(sub: str, keyword: str, max_posts: int = 300) -> list[dict]:
    posts = []
    after = None
    url = f"https://www.reddit.com/r/{sub}/search.json"
    collected = 0

    while collected < max_posts:
        params = {"q": keyword, "restrict_sr": 1, "sort": "new",
                  "limit": 100, "raw_json": 1}
        if after:
            params["after"] = after

        data = _reddit_get(url, params)
        if not data:
            break

        children = data.get("data", {}).get("children", [])
        if not children:
            break

        for child in children:
            row = _parse_post(child)
            if row:
                posts.append(row)
                collected += 1

        after = data.get("data", {}).get("after")
        if not after:
            break
        time.sleep(2)

    return posts


def run():
    # Load existing Vietnam posts
    existing_file = OUT_DIR / "vietnam_reddit_clean.csv"
    if existing_file.exists():
        existing = pd.read_csv(existing_file)
        existing_ids = set(existing["post_id"].astype(str).tolist())
        log.info("Loaded %d existing Vietnam posts", len(existing))
    else:
        existing = pd.DataFrame()
        existing_ids = set()

    new_posts = []
    seen_ids = set(existing_ids)

    for sub in SUBREDDITS:
        log.info("=== r/%s ===", sub)
        for kw in VIETNAM_KEYWORDS:
            posts = search_subreddit(sub, kw, max_posts=300)
            added = 0
            for p in posts:
                if p["post_id"] not in seen_ids:
                    # For non-VietNam subreddits, require finance relevance
                    if sub != "VietNam":
                        combined = f"{p['title']} {p['text']}"
                        if not _is_finance(combined):
                            continue
                    seen_ids.add(p["post_id"])
                    new_posts.append(p)
                    added += 1
            log.info("  kw='%s' → +%d new posts (total new: %d)", kw, added, len(new_posts))
            time.sleep(2)

    if not new_posts:
        log.info("No new posts found.")
        return

    new_df = pd.DataFrame(new_posts)
    new_df = new_df[~new_df["author"].isin(["[deleted]", "[removed]", "None", "AutoModerator"])]
    new_df = new_df[~((new_df["title"].str.strip() == "") & (new_df["text"].str.strip() == ""))]

    # Merge with existing
    if len(existing) > 0:
        combined = pd.concat([existing, new_df], ignore_index=True)
    else:
        combined = new_df

    combined = combined.drop_duplicates(subset=["post_id"])
    combined["title_length"]    = combined["title"].str.len()
    combined["text_length"]     = combined["text"].str.len()
    combined["total_length"]    = combined["title_length"] + combined["text_length"]
    combined["engagement_rate"] = (combined["num_comments"] + combined["score"]) / \
                                   (combined["score"].abs() + 1)

    combined.to_csv(existing_file, index=False)
    log.info("Vietnam posts saved: %d total (was %d, added %d)",
             len(combined), len(existing), len(new_posts))

    # Rebuild all_countries_reddit.csv
    all_frames = []
    for country in ["india", "indonesia", "vietnam", "us"]:
        f = OUT_DIR / f"{country}_reddit_clean.csv"
        if f.exists():
            all_frames.append(pd.read_csv(f))

    if all_frames:
        all_df = pd.concat(all_frames, ignore_index=True)
        all_df.to_csv(OUT_DIR / "all_countries_reddit.csv", index=False)
        log.info("Rebuilt all_countries_reddit.csv: %d total posts", len(all_df))
        print("\n=== UPDATED TOTALS ===")
        for c, g in all_df.groupby("country"):
            print(f"  {c.upper():12s}  {len(g):>6,} posts")


if __name__ == "__main__":
    run()
