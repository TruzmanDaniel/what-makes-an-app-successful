"""Test open-source store scrapers against a few real apps and report which fields come back.

Part of the "existing sources" survey (Team 6, What makes an app successful?). Not a collector:
each library is called on a small, contrasting sample of apps, and for every returned field we
record whether it is empty and an example value. Raw outputs go to 01_data_collection/GooglePlay/existing_sources/_raw/, which
git ignores.

Rules followed:
- No search / suggest functions (store search pages are disallowed by robots.txt).
- Functions whose endpoint robots.txt disallows get ONE minimal call on ONE app, flagged
  robots_disallowed, only so we know whether they work today:
    Play:  /_/PlayStoreUi/data/batchexecute (reviews, permissions, lists), /store/apps/datasafety
    Apple: itunes.apple.com/*/rss/* (customer-reviews RSS), amp-api.apps.apple.com/v1/* (mirrors
           the /v1/* and /api/* disallow on apps.apple.com)
- At least 3 s between Play / iTunes requests and 5 s before apps.apple.com pages. Some library
  calls make 2 requests internally (e.g. details page + cluster page); we cannot space those.
- Reviewer usernames, avatars and profile links are dropped before anything is written.

Each Python library runs in its own venv (their pinned dependencies conflict) and the Node
libraries run through test_scrapers_node.mjs.

Usage, from the repo root:
    python3 01_data_collection/GooglePlay/existing_sources/test_scrapers.py setup          # venvs + npm install, all in _raw/
    python3 01_data_collection/GooglePlay/existing_sources/test_scrapers.py all            # every library, then the field matrix
    python3 01_data_collection/GooglePlay/existing_sources/test_scrapers.py all --only gps-py ass-node
"""
import argparse
import csv
import json
import subprocess
import sys
import time
import traceback
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "_raw"
VENVS = RAW / "venvs"
NODE_DIR = RAW / "node"
COUNTRY, LANG = "es", "en"

# Contrasting samples: paid vs free, IAP vs none, ads vs none, game vs not, huge vs small
PLAY_APPS = [
    "com.spotify.music",          # free, IAP, ads
    "com.duolingo",               # free, IAP, ads
    "com.mojang.minecraftpe",     # paid + IAP, game
    "org.wikipedia",              # free, no IAP, no ads
    "com.supercell.clashroyale",  # game, top grossing IAP
    "com.ichi2.anki",             # small, open source, free, no IAP
]
IOS_APPS = [
    "324684580",   # Spotify: free, IAP
    "570060128",   # Duolingo: free, IAP
    "479516143",   # Minecraft: paid + IAP, game
    "324715238",   # Wikipedia: free, no IAP, ~370 ratings in ES
    "1053012308",  # Clash Royale: game, top grossing IAP
    "373493387",   # AnkiMobile: paid (29.99 EUR), no IAP, ~110 ratings in ES
]
SIMILAR_PROBES_PLAY = ["com.spotify.music", "com.ichi2.anki"]
SIMILAR_PROBES_IOS = ["324684580", "373493387"]
# Play has two developer page types: by name (/store/apps/developer?id=Spotify+AB) and numeric
# (/store/apps/dev?id=...). Libraries return the id URL-encoded ("Spotify+AB"); passing it back
# unchanged fails, so we pass the decoded name.
DEVELOPER_PROBES_PLAY = ["Spotify AB", "6715068722362591614"]  # Spotify (name), Supercell (numeric)

REVIEWER_IDENTITY_FIELDS = {"userName", "userImage", "userUrl", "author", "user_name", "avatar",
                            "authorName", "authorImage", "authorUrl"}

# pip/npm package -> venv name; the key is also the CLI name of the test
PYTHON_LIBS = {
    "gps-py": "google-play-scraper",
    "gplay-py": "gplay-scraper",
    "ass-py": "app-store-scraper",
    "asws-py": "app-store-web-scraper",
    "itunes-dmi-py": "itunes-app-scraper-dmi",
}
NODE_LIBS = {"gps-node": "google-play-scraper", "ass-node": "app-store-scraper"}


# ---------------------------------------------------------------- helpers shared by every test

class Pacer:
    """Keeps a minimum gap between requests to the same host group."""
    GAPS = {"play": 3, "itunes": 3, "apps.apple.com": 5}

    def __init__(self):
        self.last = {}

    def wait(self, host):
        gap = self.GAPS[host] - (time.time() - self.last.get(host, 0))
        if gap > 0:
            time.sleep(gap)
        self.last[host] = time.time()


def describe(value):
    """Classify a returned value as empty or not, and shorten it for the report."""
    empty = value is None or value == "" or value == [] or value == {}
    if isinstance(value, str):
        example = value[:80].replace("\n", " ")
    elif isinstance(value, list):
        example = f"list[{len(value)}]" + (f" e.g. {str(value[0])[:60]}" if value else "")
    elif isinstance(value, dict):
        example = f"dict{list(value)[:6]}"
    else:
        example = repr(value)[:80]
    return {"empty": empty, "type": type(value).__name__, "example": example}


def strip_identity(item):
    if isinstance(item, dict):
        return {k: strip_identity(v) for k, v in item.items() if k not in REVIEWER_IDENTITY_FIELDS}
    if isinstance(item, list):
        return [strip_identity(v) for v in item]
    return item


def to_plain(obj):
    """Turn library objects (dataclasses, pydantic, datetimes) into JSON-friendly values."""
    if isinstance(obj, dict):
        return {str(k): to_plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_plain(v) for v in obj]
    if hasattr(obj, "__dict__") and not isinstance(obj, type):
        return {k: to_plain(v) for k, v in vars(obj).items() if not k.startswith("_")}
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


class Recorder:
    """Runs library calls and keeps one record per call plus a field report per result."""

    def __init__(self, library):
        self.library = library
        self.calls, self.fields = [], []

    def call(self, function, target, fn, robots_disallowed=False, review_like=False):
        started = time.time()
        record = {"library": self.library, "function": function, "target": target,
                  "robots_disallowed": robots_disallowed}
        try:
            payload = to_plain(fn())
            if review_like:
                payload = strip_identity(payload)
            items = payload if isinstance(payload, list) else None
            record.update(ok=True, seconds=round(time.time() - started, 1),
                          n_items=len(items) if items is not None else None)
            sample = items[0] if items else payload
            if isinstance(sample, dict):
                self.fields.append({"function": function, "target": target,
                                    "fields": {k: describe(v) for k, v in sample.items()}})
            if items is not None and not items:
                record["note"] = "returned an empty list"
        except Exception as error:  # every library failure belongs in the report, not a crash
            payload = None
            record.update(ok=False, seconds=round(time.time() - started, 1),
                          error=f"{type(error).__name__}: {str(error)[:300]}",
                          traceback=traceback.format_exc(limit=4))
        self.calls.append(record)
        safe_target = str(target).replace("/", "_")
        if payload is not None:
            (RAW / "outputs").mkdir(exist_ok=True)
            (RAW / "outputs" / f"{self.library}__{function}__{safe_target}.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=1, default=str))
        return payload

    def result(self):
        return {"library": self.library, "date": str(date.today()), "country": COUNTRY,
                "lang": LANG, "calls": self.calls, "fields": self.fields}


# ---------------------------------------------------------------- one test per Python library

def test_gps_py():
    """google-play-scraper (JoMingyu): app, reviews, permissions (search skipped)."""
    from google_play_scraper import Sort, app, permissions, reviews

    rec, pace = Recorder("gps-py"), Pacer()
    for app_id in PLAY_APPS:
        pace.wait("play")
        rec.call("app", app_id, lambda: app(app_id, lang=LANG, country=COUNTRY))

    probe = PLAY_APPS[0]
    pace.wait("play")
    rec.call("reviews(count=3)", probe,
             lambda: reviews(probe, lang=LANG, country=COUNTRY, sort=Sort.NEWEST, count=3)[0],
             robots_disallowed=True, review_like=True)
    pace.wait("play")
    rec.call("permissions", probe, lambda: permissions(probe, lang=LANG, country=COUNTRY),
             robots_disallowed=True)
    return rec.result()


def test_gplay_py():
    """gplay-scraper (mohammedcha): app, similar, developer, reviews, list (search/suggest skipped)."""
    from gplay_scraper import GPlayScraper

    scraper = GPlayScraper()
    rec, pace = Recorder("gplay-py"), Pacer()
    for app_id in PLAY_APPS:
        pace.wait("play")
        rec.call("app_analyze", app_id, lambda: scraper.app_analyze(app_id, lang=LANG, country=COUNTRY))

    for app_id in SIMILAR_PROBES_PLAY:
        pace.wait("play")
        rec.call("similar_analyze(count=10)", app_id,
                 lambda: scraper.similar_analyze(app_id, count=10, lang=LANG, country=COUNTRY))
    for developer_id in DEVELOPER_PROBES_PLAY:
        pace.wait("play")
        rec.call("developer_analyze(count=10)", developer_id,
                 lambda: scraper.developer_analyze(developer_id, count=10, lang=LANG, country=COUNTRY))

    probe = PLAY_APPS[0]
    pace.wait("play")
    rec.call("reviews_analyze(count=3)", probe,
             lambda: scraper.reviews_analyze(probe, count=3, lang=LANG, country=COUNTRY),
             robots_disallowed=True, review_like=True)
    pace.wait("play")
    rec.call("list_analyze(TOP_FREE, count=5)", "APPLICATION",
             lambda: scraper.list_analyze("TOP_FREE", "APPLICATION", count=5, lang=LANG, country=COUNTRY),
             robots_disallowed=True)
    return rec.result()


def test_ass_py():
    """app-store-scraper (cowboy-bebug, Python): reviews only, via amp-api.apps.apple.com."""
    from app_store_scraper import AppStore

    rec, pace = Recorder("ass-py"), Pacer()
    pace.wait("apps.apple.com")

    def fetch():
        store = AppStore(country=COUNTRY, app_name="spotify-music-and-podcasts", app_id=IOS_APPS[0])
        store.review(how_many=3)
        return store.reviews[:3]

    rec.call("review(how_many=3)", IOS_APPS[0], fetch, robots_disallowed=True, review_like=True)
    return rec.result()


def test_asws_py():
    """app-store-web-scraper (Python): reviews only, via the customer-reviews RSS feed."""
    from itertools import islice

    from app_store_web_scraper import AppStoreEntry

    rec, pace = Recorder("asws-py"), Pacer()
    pace.wait("itunes")
    rec.call("reviews(limit=3)", IOS_APPS[0],
             lambda: list(islice(AppStoreEntry(app_id=IOS_APPS[0], country=COUNTRY).reviews(limit=3), 3)),
             robots_disallowed=True, review_like=True)
    return rec.result()


def test_itunes_dmi_py():
    """itunes-app-scraper-dmi: lookup details, similar ids, developer ids, ratings, collections."""
    from itunes_app_scraper.scraper import AppStoreScraper

    scraper = AppStoreScraper()
    rec, pace = Recorder("itunes-dmi-py"), Pacer()
    developer_id = None
    for app_id in IOS_APPS:
        pace.wait("itunes")
        details = rec.call("get_app_details", app_id,
                           lambda: scraper.get_app_details(app_id, country=COUNTRY, lang=LANG))
        if app_id == IOS_APPS[0] and isinstance(details, dict):
            developer_id = details.get("artistId")

    for app_id in SIMILAR_PROBES_IOS:
        pace.wait("apps.apple.com")
        rec.call("get_similar_app_ids_for_app", app_id,
                 lambda: scraper.get_similar_app_ids_for_app(app_id, country=COUNTRY, lang=LANG))
    if developer_id:
        pace.wait("itunes")
        rec.call("get_app_ids_for_developer", developer_id,
                 lambda: scraper.get_app_ids_for_developer(developer_id, country=COUNTRY))
    pace.wait("itunes")
    rec.call("get_app_ratings", IOS_APPS[0],
             lambda: scraper.get_app_ratings(IOS_APPS[0], countries=[COUNTRY], sleep=0))
    pace.wait("itunes")
    rec.call("get_app_ids_for_collection(topfreeapplications, 5)", "all",
             lambda: scraper.get_app_ids_for_collection(collection="topfreeapplications", num=5,
                                                        country=COUNTRY))
    return rec.result()


PYTHON_TESTS = {"gps-py": test_gps_py, "gplay-py": test_gplay_py, "ass-py": test_ass_py,
                "asws-py": test_asws_py, "itunes-dmi-py": test_itunes_dmi_py}


# ---------------------------------------------------------------- orchestration

def setup():
    for package in PYTHON_LIBS.values():
        venv = VENVS / package
        if not venv.exists():
            subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        subprocess.run([str(venv / "bin" / "pip"), "install", "-q", package], check=True)
    NODE_DIR.mkdir(parents=True, exist_ok=True)
    if not (NODE_DIR / "package.json").exists():
        subprocess.run(["npm", "init", "-y"], cwd=NODE_DIR, check=True, capture_output=True)
    subprocess.run(["npm", "install", "--silent", *sorted(set(NODE_LIBS.values()))],
                   cwd=NODE_DIR, check=True)


def run_one(name):
    """Run a single library test in its own interpreter / runtime and return its result dict."""
    if name in PYTHON_LIBS:
        python = VENVS / PYTHON_LIBS[name] / "bin" / "python"
        command = [str(python), str(Path(__file__).resolve()), "_run", name]
    else:
        command = ["node", str(HERE / "test_scrapers_node.mjs"), name]
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode != 0:
        return {"library": name, "calls": [{"library": name, "function": "(harness)", "ok": False,
                                            "error": completed.stderr[-1500:]}], "fields": []}
    return json.loads(completed.stdout)


def write_field_matrix(results):
    """One row per (library, function, field): in how many targets it came back non-empty."""
    rows = {}
    for result in results:
        for report in result["fields"]:
            for field, d in report["fields"].items():
                key = (result["library"], report["function"].split("(")[0], field)
                row = rows.setdefault(key, {"targets": 0, "non_empty": 0, "type": d["type"], "example": ""})
                row["targets"] += 1
                if not d["empty"]:
                    row["non_empty"] += 1
                    row["type"] = d["type"]
                    row["example"] = row["example"] or d["example"]
    with open(RAW / "field_matrix.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["library", "function", "field", "non_empty", "targets", "type", "example"])
        for (library, function, field), row in rows.items():
            writer.writerow([library, function, field, row["non_empty"], row["targets"],
                             row["type"], row["example"]])


def print_summary(results):
    for result in results:
        print(f"\n### {result['library']}")
        for c in result["calls"]:
            flag = " [robots-disallowed]" if c.get("robots_disallowed") else ""
            if c["ok"]:
                items = f", {c['n_items']} items" if c.get("n_items") is not None else ""
                status = f"OK {c['seconds']} s{items}" + (f" ({c['note']})" if c.get("note") else "")
            else:
                status = "ERROR " + c["error"].strip().splitlines()[-1][:200]
            print(f"- {c['function']} {c.get('target', '')}{flag}: {status}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("setup")
    run_all = sub.add_parser("all")
    run_all.add_argument("--only", nargs="+", choices=[*PYTHON_LIBS, *NODE_LIBS])
    internal = sub.add_parser("_run")  # used by run_one inside each library's venv
    internal.add_argument("name", choices=list(PYTHON_TESTS))
    args = parser.parse_args()

    RAW.mkdir(exist_ok=True)
    if args.command == "setup":
        setup()
    elif args.command == "_run":
        print(json.dumps(PYTHON_TESTS[args.name](), ensure_ascii=False, default=str))
    else:
        results = []
        for name in args.only or [*PYTHON_LIBS, *NODE_LIBS]:
            print(f"running {name} ...", file=sys.stderr, flush=True)
            result = run_one(name)
            (RAW / f"results_{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
            results.append(result)
        all_results = [json.loads(p.read_text()) for p in sorted(RAW.glob("results_*.json"))]
        write_field_matrix(all_results)
        print_summary(results)


if __name__ == "__main__":
    main()
