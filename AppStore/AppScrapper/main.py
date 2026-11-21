import requests 
import json
import re
from bs4 import BeautifulSoup
import time
from functions import get_server_data, extract_app_data, save_json, get_reviews, save_jsonl, load_jsonl
from datetime import date
import os
response = requests.get('https://apps.apple.com/us/iphone/today', headers={'User-Agent': 'WebAnalyticsCourseProject/1.0'}, timeout = 10)
response.encoding = "utf-8"
if response.status_code == 200:
    print("Request successful!")
else:
    print(f"Request failed with status code: {response.status_code}")
apps = {}
#Select first application from the list of applications

soup = BeautifulSoup(response.text, 'html.parser')
# Find the first application link

list_apps = soup.select('a[href*="/app/"]')
print(len(list_apps))  #How many apps were found with beautfifulSoup


for link in list_apps:
    href = link["href"]

    # App id: the digits after "/id" in the link
    match = re.search(r"/id(\d+)", href)
    if not match:
        continue  # not an app link with an id: skip it
    app_id = match.group(1)

    # The name is not in the same place on every card: try several options
    title = link.select_one("span.title")
    if title:
        name = title.get_text(strip=True)
    elif link.get("aria-label"):
        name = link["aria-label"]
    else:
        name = link.get_text(strip=True) or None

    # If the app was already saved with a name, don't overwrite it with an empty one
    if app_id in apps and apps[app_id]["name"] and not name:
        continue

    apps[app_id] = {"id": app_id, "name": name, "url": href}

print(f"{len(list_apps)} links -> {len(apps)} different apps")

# Save as JSON
with open("apps_today.json", "w", encoding="utf-8") as f:
    json.dump(apps, f, ensure_ascii=False, indent=2)

print("Saved to apps_today.json")

#here we are going to have a for loop in order to take all the info but for the moment we are searching for interesting variables

MAX_APPS = 5                         # small batch while testing
USE_REVIEW_FEED = False              # Apple's reviews feed is returning empty: off until it works again
TODAY = date.today().isoformat()      # date of this snapshot, e.g. "2026-11-17"
os.makedirs("html", exist_ok=True)    # folder for the downloaded pages (do not upload to GitHub)
output = f"appstore_apps_{TODAY}.json"

# Read the JSON of a previous run today BEFORE saving anything, so the reviews we already have are reused
previous = {}
if os.path.exists(output):
    with open(output, encoding="utf-8") as f:
        previous = json.load(f)

for i, (app_id, app) in enumerate(list(apps.items())[:MAX_APPS], start=1):
    app["store"] = "app_store"
    app["country"] = "us"
    app["snapshot_date"] = TODAY

    file_path = f"html/app_{app_id}.html"

    # Download the page only if we don't have it already
    if os.path.exists(file_path):
        with open(file_path, encoding="utf-8") as f:
            html = f.read()
    else:
        time.sleep(5)  # wait before each request
        app_response = requests.get(f"https://apps.apple.com/us/app/id{app_id}",
                                    headers={"User-Agent": "WebAnalyticsCourseProject/1.0"}, timeout=10)
        if app_response.status_code == 429:
            print("429 Too Many Requests: stopping here. Run it again later.")
            break
        if app_response.status_code != 200:
            print(f"[{i}] {app['name']}: failed (status {app_response.status_code})")
            app["error"] = app_response.status_code
            continue
        app_response.encoding = "utf-8"
        html = app_response.text
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(html)

    # Extract the data and add it to this app's entry
    page_data = get_server_data(BeautifulSoup(html, "html.parser"))
    if page_data is None:
        print(f"[{i}] {app['name']}: no server data on the page")
        app["error"] = "no_server_data"
        continue

    # Includes the ~8 reviews shown on the page ("reviews_page") and the Editors' Notes ("editorial")
    app.update(extract_app_data(page_data))
    print(f"[{i}] {app['name']}: ok ({app['reviews_page']['count']} page reviews)")
    save_json(apps, output)  # save after every app

save_json(apps, output)
print(f"Saved to {output}")

# ---------- Reviews from Apple's feed (more volume, inside each app) ----------
REVIEW_PAGES = 5  # 5 pages x 50 = up to 250 reviews per app (max 10)

for i, (app_id, app) in enumerate(list(apps.items())[:MAX_APPS], start=1):
    # Reuse only real results: a saved count of 0 comes from the old version and is retried
    if previous.get(app_id, {}).get("reviews", {}).get("count"):
        app["reviews"] = previous[app_id]["reviews"]  # already downloaded in a previous run
    elif not USE_REVIEW_FEED:
        continue  # feed switched off: keep only the page reviews
    else:
        reviews, status = get_reviews(app_id, country="us", pages=REVIEW_PAGES, wait = 6)
        if status != 200:
            print(f"[{i}] {app['name']}: failed ({status}), {len(reviews)} reviews")
            app["reviews_error"] = status  # not saved as "reviews", so it is retried next time
            if status in (429, "empty"):
                save_json(apps, output)
                break  # Apple is limiting us: stop and try later
            continue
        app["reviews"] = {"country": "us", "count": len(reviews), "items": reviews}

    print(f"[{i}] {app['name']}: {app['reviews']['count']} reviews")
    save_json(apps, output)  # save after every app

save_json(apps, output)
print(f"Saved to {output}")