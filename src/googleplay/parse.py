"""Parse a Google Play app page (https://play.google.com/store/apps/details?id=...&hl=en&gl=es).

Everything is in the HTML returned by the server, so requests/Scrapy + BeautifulSoup is enough:
- visible text and the JSON-LD block (category, rating, rating count, price);
- the embedded data block `ds:5` (exact installs, histogram, release date...).
Request pages with hl=en so the section titles and dates are in English.
"""
import json
import re

from bs4 import BeautifulSoup

DS5 = re.compile(r"AF_initDataCallback\(\{key: 'ds:5'.*?data:(.*?), sideChannel", re.S)
APP_ID = re.compile(r"details\?id=([\w.]+)")


def _get(data, path):
    """Walk a nested list by indexes; None if the path does not exist."""
    try:
        for p in path:
            data = data[p]
        return data
    except (IndexError, KeyError, TypeError):
        return None


def _section(soup, title):
    """The <section> whose heading text is exactly `title` (e.g. 'Similar apps')."""
    node = soup.find(string=re.compile(rf"^{re.escape(title)}$"))
    return node.find_parent("section") if node else None


def parse_app(html, app_id):
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)
    app = {"store": "google_play", "app_id": app_id}

    ld = soup.find("script", type="application/ld+json")
    if ld:
        j = json.loads(ld.string)
        app["name"] = j.get("name")
        app["category"] = j.get("applicationCategory")
        app["content_rating"] = j.get("contentRating")
        app["developer"] = (j.get("author") or {}).get("name")
        app["rating"] = float(_get(j, ["aggregateRating", "ratingValue"]) or "nan")
        app["rating_count"] = int(_get(j, ["aggregateRating", "ratingCount"]) or 0)
        offer = (j.get("offers") or [{}])[0]
        app["price"] = float(offer.get("price") or 0)
        app["currency"] = offer.get("priceCurrency")

    app["contains_ads"] = "Contains ads" in text
    app["in_app_purchases"] = "In-app purchases" in text
    m = re.search(r"Updated on\s+([A-Z][a-z]{2} \d{1,2}, \d{4})", text)
    app["updated"] = m.group(1) if m else None

    m = DS5.search(html)
    if m:
        a = _get(json.loads(m.group(1)), [1, 2])
        app["installs_bucket"] = _get(a, [13, 0])        # "100,000,000+"
        app["min_installs"] = _get(a, [13, 1])           # 100000000
        app["real_installs"] = _get(a, [13, 2])          # exact number (not shown on the page)
        app["review_count"] = _get(a, [51, 3, 1])        # ratings with written text
        app["histogram"] = [_get(a, [51, 1, i, 1]) for i in range(1, 6)]  # 1 to 5 stars
        app["released"] = _get(a, [10, 0])               # "Jun 9, 2011"
    return app


def parse_similar(html):
    """App ids in the 'Similar apps' section (not 'More by ...') and the link to the full list."""
    soup = BeautifulSoup(html, "html.parser")
    sec = _section(soup, "Similar apps")
    if not sec:
        return [], None
    ids = list(dict.fromkeys(APP_ID.findall(str(sec))))
    a = sec.find("a", href=re.compile(r"/store/apps/collection/cluster"))
    return ids, (a["href"] if a else None)


def parse_app_ids(html):
    """All app ids linked from a page (category page or 'Similar apps' full list)."""
    return list(dict.fromkeys(APP_ID.findall(html)))
