"""App Store web page (apps.apple.com): the 'You Might Also Like' section, which the API does not give.

Apple's website terms restrict automated access: keep it to the apps of the sample, one page at a time, slowly.
"""
import re
import time

import requests
from bs4 import BeautifulSoup

SLEEP = 5
HEADERS = {"User-Agent": "Mozilla/5.0 (UC3M Web Analytics student project)", "Accept-Language": "en-GB,en;q=0.9"}


def _section_ids(soup, title):
    h = soup.find(lambda t: t.name in ("h2", "h3") and title in t.get_text())
    sec = h.find_parent("section") if h else None
    return list(dict.fromkeys(re.findall(r"/id(\d+)", str(sec)))) if sec else []


def related_apps(app_id, country="es"):
    """Ids of 'You Might Also Like' and 'More by <developer>' for one app."""
    r = requests.get(f"https://apps.apple.com/{country}/app/id{app_id}", params={"l": "en-GB"}, headers=HEADERS, timeout=30)
    r.raise_for_status()
    time.sleep(SLEEP)
    soup = BeautifulSoup(r.text, "html.parser")
    return {"you_might_also_like": _section_ids(soup, "You Might Also Like"),
            "more_by_developer": _section_ids(soup, "More by")}
