
# Enhanced Reddit scraper v2.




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
    REDDIT_SUBREDDITS, REDDIT_TARGET_POSTS, REDDIT_FINANCE_FILTER,
    FINANCE_KEYWORDS, REDDIT_SEARCH_KEYWORDS,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

OUT_DIR = DATA_RAW / "reddit"

HEADERS = {
    "User-Agent": "python:capstone_research:v2.0 (academic project, data collection)"
}

# Translation — lazy-loaded only if needed
_translators = {}

def _get_translator(src_lang: str):
    if src_lang not in _translators:
        try:
            from deep_translator import GoogleTranslator
            _translators[src_lang] = GoogleTranslator(source=src_lang, target="en")
        except ImportError:
            log.warning("deep-translator not installed; translation disabled")
            _translators[src_lang] = None
    return _translators[src_lang]


LANG_MAP = {"indonesia": "id", "vietnam": "vi"}


def translate(text: str, country: str) -> str:
    """Translate text to English; returns original on failure."""
    if not text or not text.strip():
        return text
    lang = LANG_MAP.get(country)
    if not lang:
        return text
    translator = _get_translator(lang)
    if translator is None:
        return text
    try:
        time.sleep(0.25)           # gentle rate limit on Google Translate
        return translator.translate(text[:4900]) or text
    except Exception as exc:
        log.debug("Translation failed: %s", exc)
        return text


# ── helpers    

def _is_finance(text: str) -> bool:
    t = text.lower()
    return any(kw in t for kw in FINANCE_KEYWORDS)


def _parse_post(post_data: dict, country: str) -> dict | None:
    d = post_data.get("data", {})
    if not d:
        return None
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
        "title_english":  "",
        "text_english":   "",
    }


def _reddit_get(url: str, params: dict, retries: int = 3) -> dict | None:
    """GET request with retry + rate-limit handling."""
    for attempt in range(retries):
        try:
            resp = requests.get(url, headers=HEADERS, params=params, timeout=15)
            if resp.status_code == 429:
                wait = 30 + attempt * 15
                log.warning("Rate limited – sleeping %ds", wait)
                time.sleep(wait)
                continue
            if resp.status_code == 403:
                log.warning("403 Forbidden for %s (private/quarantined)", url)
                return None
            if resp.status_code != 200:
                log.warning("HTTP %d for %s", resp.status_code, url)
                time.sleep(5)
                continue
            return resp.json()
        except requests.exceptions.RequestException as exc:
            log.warning("Request error (%s): %s", url, exc)
            time.sleep(5)
    return None


# ── collection strategies 

def collect_new(sub_name: str, country: str, target: int,
                finance_filter: bool) -> list[dict]:
    """Strategy A: paginate /new.json"""
    posts = []
    after = None
    url = f"https://www.reddit.com/r/{sub_name}/new.json"

    while len(posts) < target:
        params = {"limit": 100, "raw_json": 1}
        if after:
            params["after"] = after

        data = _reddit_get(url, params)
        if data is None:
            break

        children = data.get("data", {}).get("children", [])
        if not children:
            break

        for child in children:
            row = _parse_post(child, country)
            if row is None:
                continue
            if finance_filter:
                if not _is_finance(f"{row['title']} {row['text']}"):
                    continue
            posts.append(row)

        after = data.get("data", {}).get("after")
        if not after:
            break

        log.info("    /new r/%-22s  %d posts so far…", sub_name, len(posts))
        time.sleep(2)

    return posts[:target]


def collect_search(sub_name: str, country: str, target_per_kw: int) -> list[dict]:
    """Strategy B: search /search.json per keyword — yields finance-specific posts."""
    posts = []
    seen_ids: set[str] = set()
    search_kws = REDDIT_SEARCH_KEYWORDS.get(country, [])
    url = f"https://www.reddit.com/r/{sub_name}/search.json"

    for kw in search_kws:
        collected_kw = 0
        after = None

        while collected_kw < target_per_kw:
            params = {
                "q": kw,
                "restrict_sr": 1,
                "sort": "new",
                "limit": 100,
                "raw_json": 1,
            }
            if after:
                params["after"] = after

            data = _reddit_get(url, params)
            if data is None:
                break

            children = data.get("data", {}).get("children", [])
            if not children:
                break

            for child in children:
                row = _parse_post(child, country)
                if row is None or row["post_id"] in seen_ids:
                    continue
                seen_ids.add(row["post_id"])
                posts.append(row)
                collected_kw += 1

            after = data.get("data", {}).get("after")
            if not after:
                break

            time.sleep(2)

        log.info("    /search r/%-20s  kw='%s'  total posts=%d", sub_name, kw, len(posts))

    return posts


# ── translation pass   

def translate_posts(posts: list[dict], country: str) -> list[dict]:
    needs_translation = country in LANG_MAP
    if not needs_translation:
        # just copy original to _english fields
        for p in posts:
            p["title_english"] = p["title"]
            p["text_english"]  = p["text"]
        return posts

    log.info("  Translating %d posts for %s…", len(posts), country)
    for i, p in enumerate(posts):
        p["title_english"] = translate(p["title"], country)
        p["text_english"]  = translate(p["text"],  country)
        if (i + 1) % 50 == 0:
            log.info("    Translated %d / %d", i + 1, len(posts))
    return posts


# ── cleaning   

def clean(df: pd.DataFrame, country: str) -> pd.DataFrame:
    before = len(df)
    df = df.drop_duplicates(subset=["post_id"])
    df = df[~df["author"].isin(["[deleted]", "[removed]", "None", "AutoModerator"])]
    df = df[~((df["title"].str.strip() == "") & (df["text"].str.strip() == ""))]
    df["title_length"]    = df["title"].str.len()
    df["text_length"]     = df["text"].str.len()
    df["total_length"]    = df["title_length"] + df["text_length"]
    df["engagement_rate"] = (df["num_comments"] + df["score"]) / (df["score"].abs() + 1)
    log.info("%s: %d → %d rows after cleaning", country, before, len(df))
    return df


# ── main   

def run(test_mode: bool = False, do_translate: bool = False):
    all_frames = []

    for country, subs in REDDIT_SUBREDDITS.items():
        target        = 30 if test_mode else REDDIT_TARGET_POSTS[country]
        needs_filter  = REDDIT_FINANCE_FILTER[country]
        per_sub_new   = max(target // len(subs), 20)
        per_kw_search = 200 if not test_mode else 10

        log.info("=== %s  (%d subreddits) ===", country.upper(), len(subs))
        all_posts: list[dict] = []
        seen_ids: set[str] = set()

        for sub in subs:
            log.info("  Subreddit: r/%s", sub)

            # Strategy A: /new.json
            new_posts = collect_new(sub, country, per_sub_new, needs_filter)
            log.info("    /new  → %d posts", len(new_posts))

            # Strategy B: /search.json per keyword
            search_posts = collect_search(sub, country, per_kw_search)
            log.info("    /search → %d posts (before dedup)", len(search_posts))

            # Merge, dedup
            for p in (new_posts + search_posts):
                if p["post_id"] and p["post_id"] not in seen_ids:
                    seen_ids.add(p["post_id"])
                    all_posts.append(p)

            log.info("  r/%s done. Running total for %s: %d unique posts",
                     sub, country, len(all_posts))

            # Checkpoint per subreddit
            if not test_mode and all_posts:
                ckpt = OUT_DIR / f"checkpoint_{country}_{sub}.csv"
                pd.DataFrame(all_posts).to_csv(ckpt, index=False)
                log.info("  Checkpoint saved: %s", ckpt.name)

        if not all_posts:
            log.warning("%s: no posts collected", country)
            continue

        # Translate (only if --translate flag is set)
        if do_translate:
            all_posts = translate_posts(all_posts, country)
        else:
            for p in all_posts:
                p["title_english"] = ""
                p["text_english"]  = ""

        df = pd.DataFrame(all_posts)
        df_clean = clean(df, country)

        out_file = OUT_DIR / f"{country}_reddit_clean.csv"
        df_clean.to_csv(out_file, index=False)
        log.info("Saved → %s  (%d rows)", out_file.name, len(df_clean))
        all_frames.append(df_clean)

    if all_frames:
        combined = pd.concat(all_frames, ignore_index=True)
        combined.to_csv(OUT_DIR / "all_countries_reddit.csv", index=False)
        print("\n=== REDDIT COLLECTION SUMMARY (v2) ===")
        for c, g in combined.groupby("country"):
            print(f"  {c.upper():12s}  {len(g):>7,} posts")
        print(f"  {'TOTAL':12s}  {len(combined):>7,} posts")
    else:
        log.error("No Reddit data collected.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true",
                        help="Quick test: ~30 posts per subreddit")
    parser.add_argument("--translate", action="store_true",
                        help="Translate Indonesian/Vietnamese posts to English (slow)")
    args = parser.parse_args()
    run(test_mode=args.test, do_translate=args.translate)
