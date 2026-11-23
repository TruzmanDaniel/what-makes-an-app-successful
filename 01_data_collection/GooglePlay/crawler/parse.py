"""Parse Google Play pages (requested with hl=en&gl=es) into flat records. Pure functions, no I/O.

Where the data lives: every page embeds its data in <script> tags calling
AF_initDataCallback({key: 'ds:N', data: [...]}). They are nested lists without field names, so each
variable is a path of indexes. The paths come from Sergio's inventory
(01_data_collection/GooglePlay/google_play_inventory.py, variables_google_play.md), checked again on 21-11-2026.
Google can move an index at any time: every reader returns None instead of raising, and the crawl
report flags fields whose completeness drops.

Page types:
- app page      /store/apps/details?id=...      ds:5 = the app, ds:8 = "Similar apps" + "More by", ds:10 = reviews
- category page /store/apps/category/CAT        ds:3[0][1] = sections, each with up to 20 app cards
- cluster page  /store/apps/collection/cluster  ds:3[0][1][0][21][0] = up to 50 app cards ("see more")

Personal data is never returned: reviewer names/avatars, developer e-mail, phone, legal name and
street address are left out (only the developer's country is kept).
"""
import html as html_lib
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

DATA_BLOCK = re.compile(
    r"AF_initDataCallback\(\{key: '(ds:\d+)', hash: '\d+', data:(.*?), sideChannel: \{\}\}\);</script>", re.S)
SIMILAR_TITLES = ("Similar apps", "Similar games")
MORE_BY_PREFIX = "More by"


def data_blocks(html):
    """{'ds:5': [...], ...}: the JSON inside each AF_initDataCallback script of a page."""
    blocks = {}
    for key, data in DATA_BLOCK.findall(html):
        try:
            blocks[key] = json.loads(data)
        except json.JSONDecodeError:
            continue  # one malformed block must not lose the rest of the page
    return blocks


def at(obj, *path):
    """obj[p0][p1]... or None when any step is missing."""
    for step in path:
        try:
            obj = obj[step]
        except (IndexError, KeyError, TypeError):
            return None
    return obj


def card(item):
    """The fields every app card carries in a list (Similar apps, More by, category and cluster pages)."""
    price_micros = at(item, 8, 1, 0, 0)
    return {
        "app_id": at(item, 0, 0),
        "title": at(item, 3),
        "developer": at(item, 14),
        "score": at(item, 4, 1),
        "category_name": at(item, 5),
        "installs_label": at(item, 15),
        "price": price_micros / 1e6 if isinstance(price_micros, (int, float)) else None,
        "content_rating": at(item, 24, 0),
        "in_app_range_text": at(item, 29, 0),
    }


def _section_cards(section):
    return [c for c in (card(i) for i in at(section, 21, 0) or []) if c["app_id"]]


def app_sections(ds8):
    """{'Similar apps': [card, ...], 'More by Duolingo': [...]} from block ds:8 of an app page."""
    sections = {}
    for section in at(ds8, 1, 1) or []:
        title = at(section, 21, 1, 0)
        if title:
            sections[title] = _section_cards(section)
    return sections


def similar_and_more_by(ds8):
    """(similar cards, more-by cards), selecting each section by its title, never by position.

    Libraries that take "the first cluster" sometimes return "More by <developer>" instead of
    "Similar apps" (see existing_sources/scrapers.md); matching the title avoids that.
    """
    similar, more_by = [], []
    for title, cards in app_sections(ds8).items():
        if title in SIMILAR_TITLES:
            similar = cards
        elif title.startswith(MORE_BY_PREFIX):
            more_by = cards
    return similar, more_by


def parse_category_page(html):
    """Sections of a category page: [{'title', 'see_more', 'cards'}], skipping empty sections."""
    sections = []
    for section in at(data_blocks(html).get("ds:3"), 0, 1) or []:
        cards = _section_cards(section)
        if cards:
            sections.append({"title": at(section, 21, 1, 0), "see_more": at(section, 21, 1, 2, 4, 2),
                             "cards": cards})
    return sections


def parse_cluster_page(html):
    """App cards of a "see more" cluster page (up to ~50)."""
    return _section_cards(at(data_blocks(html).get("ds:3"), 0, 1, 0))


def _timestamp(pair):
    """[seconds, nanos] -> seconds (int) or None."""
    seconds = at(pair, 0)
    return seconds if isinstance(seconds, int) else None


def android_versions(d):
    """(target_sdk, min_sdk, min_android) from ds:5[1][2][140][1].

    The block holds [[target]] and [[[min_sdk, "x.y"]]], but for some apps the target entry is
    missing and the min entry moves to position 0 with one less level of nesting ([[24, "7.0"]]),
    so entries are read by shape, not by position: an [int, str] pair is the minimum, a lone int
    is the target.
    """
    def sdk_pair(value):
        return isinstance(value, list) and len(value) >= 2 and isinstance(value[0], int) and isinstance(value[1], str)

    target_sdk = min_sdk = min_android = None
    for entry in at(d, 140, 1) or []:
        for candidate in (at(entry, 0, 0), at(entry, 0)):
            if sdk_pair(candidate):
                min_sdk, min_android = candidate[0], candidate[1]
                break
        else:
            if isinstance(at(entry, 0, 0), int):
                target_sdk = at(entry, 0, 0)
    return target_sdk, min_sdk, min_android


def in_app_range(text):
    """'€0.99 - €239.99 if billed through Play' -> (0.99, 239.99); (None, None) if no prices."""
    prices = [float(p.replace(",", "")) for p in re.findall(r"(\d[\d,]*(?:\.\d+)?)", text or "")]
    return (min(prices), max(prices)) if prices else (None, None)


def domain(url):
    """'https://www.spotify.com/es/' -> 'spotify.com' (kept for cross-store matching)."""
    host = urlparse(url).netloc.lower() if url else ""
    return host[4:] if host.startswith("www.") else (host or None)


def developer_country(d):
    """Last line of the trader address (the country); None for developers without trader info."""
    address = at(d, 69, 4, 2, 0)
    return address.strip().split("\n")[-1].strip() if isinstance(address, str) and address.strip() else None


def chart(d):
    """('top grossing strategy', 8) from ['top grossing strategy', [], '#8']; (None, None) off-chart."""
    name, rank = at(d, 58, 0), at(d, 58, 2)
    rank_number = int(rank.lstrip("#")) if isinstance(rank, str) and rank.lstrip("#").isdigit() else None
    return name, rank_number


def plain_text(markup):
    """Play's description HTML -> plain text (<br> becomes a newline); None when empty."""
    if not isinstance(markup, str):
        return None
    text = html_lib.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", markup))).strip()
    return text or None


EDITORIAL_LINK = re.compile(r'<a [^>]*href="/store/apps/editorial\?id=([^"&]+)[^"]*"[^>]*>(.*?)</a>', re.S)


def editorial_stories(html):
    """'From the editors' stories linked from an app page: [{'story_id', 'story_heading', 'story_title'}].

    These links are only in the rendered HTML, not in the ds blocks. The link text is
    'From the editors', then the story heading, then its subtitle.
    """
    stories = []
    for story_id, inner in EDITORIAL_LINK.findall(html):
        texts = [html_lib.unescape(t).strip() for t in re.split(r"<[^>]+>", inner)]
        texts = [t for t in texts if t not in ("", ">", "From the editors")]
        stories.append({"story_id": story_id, "story_heading": texts[0] if texts else None,
                        "story_title": texts[1] if len(texts) > 1 else None})
    return stories


UPDATED_ON = re.compile(r"Updated on(?:\s|<[^>]+>)*([A-Z][a-z]{2} \d{1,2}, \d{4})<")


def visible_last_updated(html):
    """('Nov 6, 2026', unix time at 00:00 UTC) from the visible 'Updated on' line, or (None, None).

    Many small apps carry the update date only in the rendered HTML, not in ds:5[145].
    """
    match = UPDATED_ON.search(html)
    if not match:
        return None, None
    try:
        day = datetime.strptime(match.group(1), "%b %d, %Y").replace(tzinfo=timezone.utc)
    except ValueError:
        return None, None
    return match.group(1), int(day.timestamp())


def parse_app_page(html, app_id):
    """Flat record with every app-level variable of the inventory (None where the page lacks it)."""
    blocks = data_blocks(html)
    d = at(blocks.get("ds:5"), 1, 2)
    if d is None:
        return None  # not an app page (removed app, consent page, layout change)

    histogram = [at(d, 51, 1, stars, 1) for stars in range(1, 6)]
    iap_text = at(d, 19, 0)
    iap_min, iap_max = in_app_range(iap_text)
    target_sdk, min_sdk, min_android = android_versions(d)
    chart_name, chart_rank = chart(d)
    price_micros = at(d, 57, 0, 0, 0, 0, 1, 0, 0)
    permission_groups = [at(g, 0) for g in at(d, 74, 2, 0) or [] if at(g, 0)]
    data_safety = [at(row, 1) for row in at(d, 136, 1) or [] if at(row, 1)]
    similar, more_by = similar_and_more_by(blocks.get("ds:8"))
    description = plain_text(at(d, 72, 0, 1))
    whats_new = plain_text(at(d, 144, 1, 1))
    version = at(d, 140, 0, 0, 0)
    screenshot_urls = [u for u in (at(s, 3, 2) for s in at(d, 78, 0) or []) if u]
    last_updated, last_updated_ts = at(d, 145, 0, 0), _timestamp(at(d, 145, 0, 1))
    if last_updated is None:
        last_updated, last_updated_ts = visible_last_updated(html)

    return {
        # identity
        "app_id": app_id,
        "title": at(d, 0, 0),
        "developer": at(d, 68, 0),
        "developer_id": at(d, 68, 2),
        "developer_page": at(d, 68, 1, 4, 2),
        "developer_country": developer_country(d),
        "developer_has_trader_info": at(d, 69, 4) is not None,
        "developer_website_domain": domain(at(d, 69, 0, 5, 2)),
        "has_privacy_policy": at(d, 99, 0, 5, 2) is not None,
        "category": at(d, 79, 0, 0, 2),
        "category_name": at(d, 79, 0, 0, 0),
        # success
        "installs_label": at(d, 13, 0),
        "min_installs": at(d, 13, 1),
        "installs_exact": at(d, 13, 2),
        "score": at(d, 51, 0, 1),
        "rating_count": at(d, 51, 2, 1),
        "written_review_count": at(d, 51, 3, 1),
        **{f"hist_{stars}": count for stars, count in zip(range(1, 6), histogram)},
        "score_by_device": {at(x, 0): at(x, 1, 1) for x in at(d, 150, 1) or []} or None,
        "chart_name": chart_name,
        "chart_rank": chart_rank,
        # monetisation
        "price": price_micros / 1e6 if isinstance(price_micros, (int, float)) else None,
        "currency": at(d, 57, 0, 0, 0, 0, 1, 0, 1),
        "contains_ads": at(d, 48) is not None,
        "in_app_purchases": at(d, 19) is not None,
        "in_app_min": iap_min,
        "in_app_max": iap_max,
        # content, age and updates
        "content_rating": at(d, 9, 0),
        "content_descriptors": at(d, 9, 3, 1),
        "released": at(d, 10, 0),
        "released_ts": _timestamp(at(d, 10, 1)),
        "last_updated": last_updated,
        "last_updated_ts": last_updated_ts,
        "target_sdk": target_sdk,
        "min_sdk": min_sdk,
        "min_android": min_android,
        "version": version if isinstance(version, str) else None,  # often absent ("varies with device")
        "whats_new": whats_new,
        "whats_new_length": len(whats_new) if whats_new else None,
        # listing
        "summary": at(d, 73, 0, 1),
        "description": description,
        "description_length": len(description) if description else None,
        "screenshot_count": len(at(d, 78, 0) or []),
        "icon_url": at(d, 95, 0, 3, 2),
        "screenshot_urls": screenshot_urls or None,
        "video_url": at(d, 100, 0, 0, 3, 2),
        "has_video": at(d, 100, 0, 0, 3, 2) is not None,
        "editorial_stories": editorial_stories(html) or None,
        # privacy
        "permission_groups": permission_groups or None,
        "permission_group_count": len(permission_groups),
        "data_safety": data_safety or None,
        # live operations
        "events_count": len(at(blocks.get("ds:6"), 1, 1) or []),
        # network sizes (the edges themselves are separate records)
        "similar_count": len(similar),
        "more_by_count": len(more_by),
    }


def page_reviews(ds10):
    """Reviews embedded in the app page (~20, 'most relevant'), WITHOUT reviewer name or avatar.

    Layout of each review: [0] id, [1] reviewer (name, avatar) - dropped, [2] stars, [4] text,
    [5] [seconds, nanos], [6] thumbs up, [7] developer reply, [9] reviewer again - dropped,
    [10] app version.
    """
    reviews = []
    for r in at(ds10, 0) or []:
        reviews.append({
            "review_id": at(r, 0),
            "score": at(r, 2),
            "text": at(r, 4),
            "date_ts": _timestamp(at(r, 5)),
            "thumbs_up": at(r, 6),
            "app_version": at(r, 10),
            "has_reply": at(r, 7) is not None,
            "reply_ts": _timestamp(at(r, 7, 2)),
        })
    return reviews
