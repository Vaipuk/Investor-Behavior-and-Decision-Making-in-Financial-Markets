
import json, requests

cookies = json.load(open("cookies.json"))
ct0 = cookies.get("ct0", "")

BEARER = (
    "AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs"
    "%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"
)

s = requests.Session()
s.cookies.update(cookies)
s.headers.update({
    "Authorization":                f"Bearer {BEARER}",
    "X-Csrf-Token":                 ct0,
    "User-Agent":                   "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "x-twitter-auth-type":          "OAuth2Session",
    "x-twitter-active-environment": "production",
    "x-twitter-client-language":    "en",
    "Accept":                       "*/*",
    "Accept-Language":              "en-US,en;q=0.9",
    "Referer":                      "https://x.com/",
    "Origin":                       "https://x.com",
})

# Check v1.1 headers
r = s.get("https://api.twitter.com/1.1/search/tweets.json",
          params={"q": "#Nifty50", "count": 5, "tweet_mode": "extended"}, timeout=10)
print(f"v1.1 search status: {r.status_code}")
print(f"Content-Length: {r.headers.get('content-length', 'n/a')}")
print(f"Content-Type: {r.headers.get('content-type', 'n/a')}")
print(f"Body: '{r.text[:300]}'")
print()

# Try GraphQL endpoint — query IDs from Twitter's bundled JS (stable for months)
# SearchTimeline query ID (as of late 2024/2025)
SEARCH_QID = "nK1dw4oV3k4w5TdtcAdSww"
import urllib.parse

variables = json.dumps({
    "rawQuery": "#Nifty50",
    "count": 5,
    "querySource": "typed_query",
    "product": "Latest"
})
features = json.dumps({
    "rweb_tipjar_consumption_enabled": True,
    "responsive_web_graphql_exclude_directive_enabled": True,
    "verified_phone_label_enabled": False,
    "creator_subscriptions_tweet_preview_api_enabled": True,
    "responsive_web_graphql_timeline_navigation_enabled": True,
    "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False,
    "communities_web_enable_tweet_community_results_fetch": True,
    "c9s_tweet_anatomy_moderator_badge_enabled": True,
    "articles_preview_enabled": True,
    "responsive_web_edit_tweet_api_enabled": True,
    "graphql_is_translatable_rweb_tweet_is_translatable_enabled": True,
    "view_counts_everywhere_api_enabled": True,
    "longform_notetweets_consumption_enabled": True,
    "responsive_web_twitter_article_tweet_consumption_enabled": True,
    "tweet_awards_web_tipping_enabled": False,
    "creator_subscriptions_quote_tweet_preview_enabled": False,
    "freedom_of_speech_not_reach_fetch_enabled": True,
    "standardized_nudges_misinfo": True,
    "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True,
    "rweb_video_timestamps_enabled": True,
    "longform_notetweets_rich_text_read_enabled": True,
    "longform_notetweets_inline_media_enabled": True,
    "responsive_web_enhance_cards_enabled": False
})

url = f"https://x.com/i/api/graphql/{SEARCH_QID}/SearchTimeline"
r2 = s.get(url, params={"variables": variables, "features": features}, timeout=15)
print(f"GraphQL SearchTimeline status: {r2.status_code}")
print(f"Content-Type: {r2.headers.get('content-type', 'n/a')}")
print(f"Body: '{r2.text[:500]}'")
