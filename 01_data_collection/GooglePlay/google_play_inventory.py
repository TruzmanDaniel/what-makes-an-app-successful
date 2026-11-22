"""Google Play: inventory of every variable we can read from an app page and a category page.

Not a collector: it fetches a few contrasting apps, extracts each variable from where it lives
(JSON-LD, visible text or the data blocks inside the <script> tags) and writes, per variable,
an example and in how many of the sample apps it was found.

Where the data lives on an app page (https://play.google.com/store/apps/details?id=...&hl=en&gl=es):
- JSON-LD: one <script type="application/ld+json"> with name, category, rating, price, content rating.
- Data blocks: <script> tags calling AF_initDataCallback({key: 'ds:N', data: [...]}). They are nested
  JSON lists with no field names, so each variable is a path of indices, e.g. installs = ds:5[1][2][13].
  ds:5 = the app itself, ds:8 = "More by" and "Similar apps", ds:10 = 20 reviews, ds:6 = events & offers.
- Visible text: the same values as rendered text ("500M+ Downloads", "Updated on ...").

Rules: obeys robots.txt (no search pages), 3 s between requests, no reviewer names kept,
output goes to GooglePlay/output/, which git ignores (no downloaded data in the repo).

Run from the repo root:  python GooglePlay/google_play_inventory.py
"""
import csv
import json
import re
import time
from pathlib import Path
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

BASE = "https://play.google.com"
LANG = "hl=en&gl=es"  # English text, prices and charts from Spain
DELAY = 3  # seconds between requests
HEADERS = {"User-Agent": "Mozilla/5.0 (UC3M Web Analytics student project)"}
OUT = Path(__file__).parent / "output"

# Contrasting apps, only to check that each field works
SAMPLE_APPS = [
    "com.duolingo",               # free, ads and in-app purchases
    "com.mojang.minecraftpe",     # paid
    "com.whatsapp",               # free, no ads
    "com.supercell.clashroyale",  # game, top grossing
    "org.wikipedia",              # free, no ads, no purchases
    "com.ichi2.anki",             # small open-source app
]
SAMPLE_CATEGORIES = ["EDUCATION", "GAME_STRATEGY"]

robots = RobotFileParser(BASE + "/robots.txt")
robots.read()


def get(url):
    """GET a Play page if robots.txt allows it, waiting DELAY seconds before each request."""
    if not robots.can_fetch("*", url):
        raise PermissionError(f"robots.txt disallows {url}")
    time.sleep(DELAY)
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def data_blocks(html):
    """{'ds:5': [...], ...}: the JSON inside each AF_initDataCallback script."""
    pattern = r"AF_initDataCallback\(\{key: '(ds:\d+)', hash: '\d+', data:(.*?), sideChannel: \{\}\}\);</script>"
    return {key: json.loads(data) for key, data in re.findall(pattern, html, re.S)}


def at(obj, *path):
    """obj[p0][p1]... or None when any step is missing."""
    for p in path:
        try:
            obj = obj[p]
        except (IndexError, KeyError, TypeError):
            return None
    return obj


def json_ld(soup):
    tag = soup.find("script", type="application/ld+json")
    return json.loads(tag.string) if tag else {}


def app_sections(ds8):
    """{'Similar apps': [item, ...], 'More by Duolingo': [...]} from block ds:8."""
    sections = {}
    for sec in at(ds8, 1, 1) or []:
        title = at(sec, 21, 1, 0)
        if title:
            sections[title] = at(sec, 21, 0) or []
    return sections


def list_item(item):
    """The fields every app card carries in a list (Similar apps, More by, category pages)."""
    return {
        "app_id": at(item, 0, 0), "title": at(item, 3), "developer": at(item, 14),
        "score": at(item, 4, 1), "category": at(item, 5), "installs": at(item, 15),
        "price": (at(item, 8, 1, 0, 0) or 0) / 1e6, "content_rating": at(item, 24, 0),
        "in_app_range": at(item, 29, 0),
    }


def data_safety(d):
    """The Data safety summary as {statement: detail}."""
    rows = at(d, 136, 1) or []
    return {at(r, 1): at(r, 2, 1) for r in rows if at(r, 1)}


def in_app_range(text):
    """'€0.99 - €239.99 if billed through Play' -> (0.99, 239.99)."""
    prices = [float(p.replace(",", "")) for p in re.findall(r"(\d[\d,]*\.?\d*)", text or "")]
    return (min(prices), max(prices)) if prices else None


# One row per variable: name, source, where it is, how to read it from a parsed page, useful?, why.
# p = {"ld": JSON-LD dict, "d": ds:5[1][2], "ds": all data blocks, "text": visible text}
D5 = "ds:5[1][2]"
FIELDS = [
    # --- identity
    ("app_id", "HTML", f"URL ?id= / {D5}[77][0]", lambda p: at(p["d"], 77, 0), "Yes", "Key to join pages, lists and the network"),
    ("title", "HTML", f"JSON-LD name / {D5}[0][0]", lambda p: p["ld"].get("name"), "Yes", "Matching with the App Store"),
    ("developer", "HTML", f"JSON-LD author.name / {D5}[68][0]", lambda p: at(p["d"], 68, 0), "Yes", "Developer portfolio; matching across stores"),
    ("developer_id", "HTML", f"{D5}[68][2]", lambda p: at(p["d"], 68, 2), "Yes", "Groups apps by developer (portfolio size)"),
    ("developer_legal_name", "HTML", f"{D5}[69][4][0] (App support)", lambda p: at(p["d"], 69, 4, 0), "Maybe", "Company vs individual; only for traders (EU)"),
    ("developer_country", "HTML", f"{D5}[69][4][2][0] (address, last line)", lambda p: (at(p["d"], 69, 4, 2, 0) or "").split("\n")[-1] or None, "Maybe", "Developer's country from the address"),
    ("developer_email", "HTML", f"{D5}[69][1][0]", lambda p: at(p["d"], 69, 1, 0), "No", "Contact only"),
    ("developer_website", "HTML", f"{D5}[69][0][5][2]", lambda p: at(p["d"], 69, 0, 5, 2), "No", "Contact only"),
    ("privacy_policy_url", "HTML", f"{D5}[99][0][5][2]", lambda p: at(p["d"], 99, 0, 5, 2), "No", "Has a policy (almost all do)"),
    ("category", "HTML", f"JSON-LD applicationCategory / {D5}[79][0][0][2]", lambda p: at(p["d"], 79, 0, 0, 2), "Yes", "Main control and driver"),
    ("summary", "HTML", f"{D5}[73][0][1]", lambda p: at(p["d"], 73, 0, 1), "Maybe", "Short pitch; text features"),
    ("description", "HTML", f"{D5}[72][0][1] (HTML)", lambda p: at(p["d"], 72, 0, 1), "Maybe", "Length and keywords as features"),
    ("icon_url", "HTML", f"JSON-LD image / {D5}[95][0][3][2]", lambda p: at(p["d"], 95, 0, 3, 2), "No", "Only for the dashboard"),
    ("screenshot_count", "HTML", f"{D5}[78][0]", lambda p: len(at(p["d"], 78, 0) or []) or None, "Maybe", "Effort in the store listing"),
    ("has_video", "HTML", f"{D5}[100][0][0][3][2]", lambda p: at(p["d"], 100, 0, 0, 3, 2) is not None, "Maybe", "Effort in the store listing"),
    # --- success
    ("installs_label", "HTML", f"visible 'Downloads' / {D5}[13][0]", lambda p: at(p["d"], 13, 0), "Yes", "Success measure (bucket, e.g. 500,000,000+)"),
    ("installs_exact", "HTML", f"{D5}[13][2] (not shown on the page)", lambda p: at(p["d"], 13, 2), "Yes", "Main success measure: exact install count"),
    ("score", "HTML", f"JSON-LD aggregateRating.ratingValue / {D5}[51][0][1]", lambda p: at(p["d"], 51, 0, 1), "Yes", "Success measure"),
    ("rating_count", "HTML", f"JSON-LD aggregateRating.ratingCount / {D5}[51][2][1] (the page calls it 'reviews')", lambda p: at(p["d"], 51, 2, 1), "Yes", "Success measure; comparable with Apple"),
    ("written_review_count", "HTML", f"{D5}[51][3][1] (not shown on the page)", lambda p: at(p["d"], 51, 3, 1), "Maybe", "Ratings that come with text: engagement"),
    ("histogram_1_to_5", "HTML", f"{D5}[51][1][1..5][1]", lambda p: [at(p["d"], 51, 1, i, 1) for i in range(1, 6)] if at(p["d"], 51, 1) else None, "Yes", "Polarisation of ratings, not just the mean"),
    ("score_by_device", "HTML", f"{D5}[150][1] (device code, score)", lambda p: {at(x, 0): at(x, 1, 1) for x in at(p["d"], 150, 1) or []} or None, "Maybe", "Phone vs tablet etc.; device codes still to map"),
    ("chart_rank", "HTML", f"visible '#1 top for €0 education' / {D5}[58]", lambda p: f"{at(p['d'], 58, 2)} {at(p['d'], 58, 0)}" if at(p["d"], 58) else None, "Yes", "Success measure; only for apps in a chart"),
    # --- monetisation
    ("price", "HTML", f"JSON-LD offers.price / {D5}[57][0][0][0][0][1][0][0] / 1e6", lambda p: (at(p["d"], 57, 0, 0, 0, 0, 1, 0, 0) or 0) / 1e6, "Yes", "Free vs paid driver"),
    ("currency", "HTML", "JSON-LD offers.priceCurrency", lambda p: at(p["ld"], "offers", 0, "priceCurrency"), "No", "Always EUR with gl=es"),
    ("contains_ads", "HTML", f"visible 'Contains ads' / {D5}[48]", lambda p: at(p["d"], 48) is not None, "Yes", "Monetisation driver"),
    ("in_app_purchases", "HTML", f"visible 'In-app purchases' / {D5}[19]", lambda p: at(p["d"], 19) is not None, "Yes", "Monetisation driver"),
    ("in_app_price_range", "HTML", f"{D5}[19][0] ('€0.99 - €239.99 ...')", lambda p: in_app_range(at(p["d"], 19, 0)), "Yes", "How much users can spend"),
    # --- content, age and updates
    ("content_rating", "HTML", f"JSON-LD contentRating / {D5}[9][0]", lambda p: at(p["d"], 9, 0), "Yes", "Audience driver (PEGI 3 ... 18)"),
    ("content_descriptors", "HTML", f"{D5}[9][3][1]", lambda p: at(p["d"], 9, 3, 1), "Maybe", "'Users Interact', 'In-App Purchases', violence..."),
    ("released", "HTML", f"{D5}[10][0] (timestamp at [10][1][0])", lambda p: at(p["d"], 10, 0), "Yes", "App age driver"),
    ("last_updated", "HTML", f"visible 'Updated on' / {D5}[145][0][0]", lambda p: at(p["d"], 145, 0, 0), "Yes", "Maintenance driver; recency"),
    ("version", "HTML", f"{D5}[140][0][0][0]", lambda p: at(p["d"], 140, 0, 0, 0), "No", "Often 'varies with device'"),
    ("min_android", "HTML", f"{D5}[140][1][1][0][0][1]", lambda p: at(p["d"], 140, 1, 1, 0, 0, 1), "Maybe", "Reach to old phones; often missing"),
    ("target_sdk", "HTML", f"{D5}[140][1][0][0][0]", lambda p: at(p["d"], 140, 1, 0, 0, 0), "Maybe", "How up to date the app is"),
    ("whats_new", "HTML", f"visible 'What's new' / {D5}[144][1][1]", lambda p: at(p["d"], 144, 1, 1), "Maybe", "Text of the last update"),
    ("permission_groups", "HTML", f"{D5}[74][2][0] (groups, each with its permissions)", lambda p: [at(g, 0) for g in at(p["d"], 74, 2, 0) or []] or None, "Maybe", "How intrusive the app is"),
    ("data_safety", "HTML", f"visible 'Data safety' / {D5}[136][1]", lambda p: data_safety(p["d"]) or None, "Maybe", "Privacy: data shared, collected, encrypted, deletable"),
    ("events_offers", "HTML", "visible 'Events & offers' / ds:6", lambda p: len(at(p["ds"].get("ds:6"), 1, 1) or []) or None, "Maybe", "Live operations: an active app"),
    # --- network
    ("similar_apps", "HTML", "visible 'Similar apps' or 'Similar games' / ds:8[1][1][k][21][0]", lambda p: next(([at(i, 0, 0) for i in v] for k, v in app_sections(p["ds"].get("ds:8")).items() if k.startswith("Similar")), None), "Yes", "Edges of the recommendation network"),
    ("more_by_developer", "HTML", "visible 'More by ...' / ds:8[1][1][k][21][0]", lambda p: next(([at(i, 0, 0) for i in v] for k, v in app_sections(p["ds"].get("ds:8")).items() if k.startswith("More by")), None), "Yes", "Developer portfolio; second network"),
    # --- reviews (extra)
    ("reviews_on_page", "HTML", "ds:10[0]: score [2], text [4], date [5][0], thumbs up [6], app version [10], reply [7]", lambda p: len(at(p["ds"].get("ds:10"), 0) or []) or None, "Extra", "20 'most relevant' reviews without Selenium; usernames NOT kept"),
]


def parse_app(html):
    soup = BeautifulSoup(html, "html.parser")
    ds = data_blocks(html)
    return {"ld": json_ld(soup), "d": at(ds.get("ds:5"), 1, 2), "ds": ds}


def first_review(ds10):
    """One review from the page, without the reviewer's name or picture."""
    r = at(ds10, 0, 0)
    return r and {"score": at(r, 2), "text": (at(r, 4) or "")[:80], "date_ts": at(r, 5, 0),
                  "thumbs_up": at(r, 6), "app_version": at(r, 10), "dev_reply": at(r, 7, 1) is not None}


def category_page(cat):
    """Sections of a category page and the apps listed in each."""
    ds = data_blocks(get(f"{BASE}/store/apps/category/{cat}?{LANG}"))
    sections = []
    for sec in at(ds.get("ds:3"), 0, 1) or []:
        title = at(sec, 21, 1, 0)
        if title:
            sections.append({"title": title, "see_more": at(sec, 21, 1, 2, 4, 2),
                             "apps": [list_item(i) for i in at(sec, 21, 0) or []]})
    return sections


def short(v, n=70):
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    s = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))
    return s[:n] + ("…" if len(s) > n else "")


def main():
    OUT.mkdir(exist_ok=True)
    pages = {}
    for app_id in SAMPLE_APPS:
        print("app", app_id)
        pages[app_id] = parse_app(get(f"{BASE}/store/apps/details?id={app_id}&{LANG}"))

    # One row per variable with an example and how many sample apps have it
    rows = []
    for name, source, where, read, useful, why in FIELDS:
        values = {a: read(p) for a, p in pages.items()}
        found = [a for a, v in values.items() if v not in (None, "", [], False)]
        example = next((values[a] for a in found), None)
        rows.append({"Variable": name, "Store": "Google Play", "Source": source, "Where it is": where,
                     "Example": short(example) if example is not None else "",
                     "Works?": f"{len(found)}/{len(pages)} apps", "Useful?": useful, "Why": why})
    with open(OUT / "google_play_variables.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    # Every value per app, to check by eye (raw data, stays out of git)
    detail = {a: {name: read(p) for name, _, _, read, *_ in FIELDS} for a, p in pages.items()}
    for a, p in pages.items():
        detail[a]["first_review"] = first_review(p["ds"].get("ds:10"))
    (OUT / "sample_apps.json").write_text(json.dumps(detail, ensure_ascii=False, indent=1), encoding="utf-8")

    cats = {}
    for cat in SAMPLE_CATEGORIES:
        print("category", cat)
        cats[cat] = category_page(cat)
    (OUT / "sample_categories.json").write_text(json.dumps(cats, ensure_ascii=False, indent=1), encoding="utf-8")

    for r in rows:
        print(f"{r['Variable']:<22} {r['Works?']:<10} {r['Example']}")
    for cat, sections in cats.items():
        ids = {a["app_id"] for s in sections for a in s["apps"]}
        print(f"{cat}: {len(sections)} sections, {len(ids)} distinct apps:", [s["title"] for s in sections])


if __name__ == "__main__":
    main()
