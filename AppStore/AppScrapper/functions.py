import requests 
import json
import re
from bs4 import BeautifulSoup


def get_server_data(soup):
    """Return the page data stored in <script id="serialized-server-data">, or None."""
    script = soup.find("script", id="serialized-server-data")
    if script is None or not script.string:
        return None
    return json.loads(script.string)["data"][0]["data"]


def get_in_app_purchases(page_data):
    """Whether the app has in-app purchases, and the list of them with prices."""
    has_iap = page_data.get("titleOfferDisplayProperties", {}).get("hasInAppPurchases")

    iap_list = []
    information = page_data.get("shelfMapping", {}).get("information") or {}
    for item in information.get("items", []):
        if item.get("title") == "In-App Purchases":
            for purchase in item.get("items", []):
                iap_list.append({"name": purchase.get("leadingText"),
                                 "price": purchase.get("trailingText")})

    return {"has_in_app_purchases": has_iap, "in_app_purchases": iap_list}

def get_shelf_items(page_data, shelf_name):
    """Items of one section of the page (e.g. "similarItems"); [] if the section is missing."""
    shelf = page_data.get("shelfMapping", {}).get(shelf_name) or {}
    return shelf.get("items") or []

def get_histogram(page_data):
    """Number of ratings with 5, 4, 3, 2 and 1 stars."""
    items = get_shelf_items(page_data, "productRatings")
    counts = items[0].get("ratingCounts") if items else None

    if not counts or len(counts) != 5:
        return {f"ratings_{stars}": None for stars in (5, 4, 3, 2, 1)}

    # Apple computes some counts from percentages (e.g. 722684.9999), so we round them
    return {f"ratings_{stars}": round(n) for stars, n in zip((5, 4, 3, 2, 1), counts)}

def get_similar_apps(page_data):
    """Ids of the "You Might Also Like" apps, in the order shown (empty list if missing)."""
    items = get_shelf_items(page_data, "similarItems")
    return {"similar_apps": [item.get("adamId") for item in items]} 

def get_featured(page_data):
    """Whether Apple features the app in its editorial stories ("Featured In")."""
    items = get_shelf_items(page_data, "featuredIn")
    return {
        "is_featured": len(items) > 0,
        "n_featured": len(items),
        "featured_titles": [item.get("title") for item in items],
    }


def get_privacy(page_data):
    """Number of data categories in each App Privacy type (track / linked / not linked)."""
    privacy = {"privacy_track": 0, "privacy_linked": 0, "privacy_not_linked": 0, "privacy_other": {}}
    names = {
        "DATA_USED_TO_TRACK_YOU": "privacy_track",
        "DATA_LINKED_TO_YOU": "privacy_linked",
        "DATA_NOT_LINKED_TO_YOU": "privacy_not_linked",
    }

    items = get_shelf_items(page_data, "privacyTypes")
    if not items:
        return {key: None for key in privacy}  # section missing: unknown, not zero

    for item in items:
        identifier = item.get("identifier")
        n_categories = len(item.get("categories") or [])
        if identifier in names:
            privacy[names[identifier]] = n_categories
        else:
            privacy["privacy_other"][identifier] = n_categories  # types we have not seen yet
    return privacy


def get_page_reviews(page_data):
    """Reviews shown on the app page (about 8, chosen by Apple) and the App Store Editors' Notes.

    No extra request: they come in the page we already downloaded. The reviewer name is NOT kept.
    """
    reviews = []
    editors_notes = None
    editors_choice = False

    for item in get_shelf_items(page_data, "allProductReviews"):
        review = item.get("review") or {}
        if item.get("sourceType") == "user":
            reviews.append({
                "review_id": review.get("id"),
                "rating": review.get("rating"),
                "title": review.get("title"),
                "text": review.get("contents"),
                "date": review.get("date"),
            })
        elif item.get("sourceType") == "editorsChoice":
            editors_notes = review.get("notes")
            editors_choice = bool(review.get("showsBadge"))  # the "Editors' Choice" badge

    return {
        "editorial": {"editors_choice": editors_choice, "editors_notes": editors_notes},
        "reviews_page": {"count": len(reviews), "items": reviews},
    }


def get_external_purchases(page_data):
    """Whether the app offers purchases outside the App Store."""
    offer = page_data.get("titleOfferDisplayProperties") or {}
    return {"has_external_purchases": offer.get("hasExternalPurchases")}

import os
import time
from datetime import date

HEADERS = {"User-Agent": "WebAnalyticsCourseProject/1.0"}


def get_page(url, file_path, wait=5):
    """Return (html, status). Reads the page from disk if saved; otherwise downloads and saves it."""
    if os.path.exists(file_path):
        with open(file_path, encoding="utf-8") as f:
            return f.read(), 200

    time.sleep(wait)  # only wait when we really make a request
    response = requests.get(url, headers=HEADERS, timeout=10)
    if response.status_code != 200:
        return None, response.status_code  # never save error pages

    response.encoding = "utf-8"
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(response.text)
    return response.text, 200


def extract_app_data(page_data):
    """All the variables we take from the app page that the iTunes API does not give."""
    iap = get_in_app_purchases(page_data)
    page_reviews = get_page_reviews(page_data)
    return {
        "monetization": {
            "has_in_app_purchases": iap["has_in_app_purchases"],
            "has_external_purchases": get_external_purchases(page_data)["has_external_purchases"],
            "in_app_purchases": iap["in_app_purchases"],
        },
        "ratings_histogram": get_histogram(page_data),
        "network": get_similar_apps(page_data),
        "featured": get_featured(page_data),
        "editorial": page_reviews["editorial"],
        "privacy": get_privacy(page_data),
        "reviews_page": page_reviews["reviews_page"],
    }


def save_json(data, file_path):
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_reviews(app_id, country="us", pages=10, wait=3):
    """Most recent reviews of an app from Apple's customer reviews feed (up to 50 per page, 10 pages).

    Returns (reviews, status). The author is NOT kept (personal data).
    """
    reviews = []
    for page in range(1, pages + 1):
        url = f"https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_id}/sortby=mostrecent/json"
        time.sleep(wait)
        response = requests.get(url, headers={"User-Agent": "WebAnalyticsCourseProject/1.0"}, timeout=10)
        if response.status_code != 200:
            return reviews, response.status_code  # keep what we have so far

        entries = response.json().get("feed", {}).get("entry", [])
        if isinstance(entries, dict):  # only one review: the feed returns a dict, not a list
            entries = [entries]
        print(f"    page {page}: status {response.status_code}, {len(entries)} reviews")
        if not entries:
            if page == 1:
                return reviews, "empty"  # page 1 empty: almost surely throttled, not a real 0
            break  # later page empty: no more reviews

        for e in entries:
            if "im:rating" not in e:
                continue  # not a review
            reviews.append({
                "review_id": e.get("id", {}).get("label"),
                "rating": int(e["im:rating"]["label"]),
                "title": e.get("title", {}).get("label"),
                "text": e.get("content", {}).get("label"),
                "app_version": e.get("im:version", {}).get("label"),
                "date": e.get("updated", {}).get("label"),
                "vote_count": int(e.get("im:voteCount", {}).get("label", 0)),
                "vote_sum": int(e.get("im:voteSum", {}).get("label", 0)),
            })
    return reviews, 200


def save_jsonl(rows, file_path):
    """One JSON object per line."""
    with open(file_path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_jsonl(file_path):
    with open(file_path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]