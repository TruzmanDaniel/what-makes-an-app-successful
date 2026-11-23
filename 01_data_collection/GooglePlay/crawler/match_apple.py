"""Find César's App Store apps on Google Play: prepare the crawl list, and score the matches afterwards.

Usage, from the repo root:
    01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/match_apple.py \
        --apple-dir data/apple_app_store --snapshot 2026-11-22 [--limit 200]
    # then crawl the list (resumable; ~3 s per app):
    caffeinate -i 01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py \
        --snapshot 2026-11-22 --label apple --ids-file 01_data_collection/GooglePlay/output/crawl_2026-11-22_apple/apple_ids.txt

How an Apple app is looked up (the team's rule: Apple's sample is the base, Play adds its variables):
1. Its bundleId is tried as the Play package name (often the same, not always). If Play answers 404
   and the bundleId has capitals, the lower-case form is tried once (the spider does this).
2. A page found that way is only a candidate: build_tables.py scores it against the Apple record
   (title and developer similarity, developer website domain) and marks it verified or not.
   Play search is robots-disallowed, so there is no search fallback; developer pages are a later step.

Crawl order (priority tiers, so a run stopped early has done the most useful part):
  1 = chart apps, stratified random apps, apps with an Apple page sample
  2 = search, developer and similar-app samples
  3 = apps only in Apple's random screen, in shuffled order (a partial tier is still a random subset)
Pages already downloaded by earlier Play crawls are copied into the new cache, so they cost no request.
"""
import argparse
import gzip
import pickle
import re
import shutil
import sys
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_names import package_candidates, valid_package  # noqa: E402,F401  (valid_package: re-exported)
from spider import app_url  # noqa: E402

OUTPUT = Path(__file__).resolve().parents[1] / "output"
SEED = 42
COMPANY_SUFFIXES = re.compile(
    r"\b(inc|llc|ltd|limited|gmbh|s\.?l\.?|s\.?a\.?|co|corp|corporation|company|pty|ag|bv|oy|ab|srl|sas|plc|games|apps?)\b\.?")
VERIFY_THRESHOLD = 0.8


# ------------------------------------------------------------ matching scores (used by build_tables.py)

def normalize_title(title):
    """'Evernote: AI Notes & Notebook' -> 'evernote' (the brand before ':', ' - ', ' | ' or '–')."""
    if not isinstance(title, str):
        return ""
    brand = re.split(r"\s*[:|–—]\s*|\s+-\s+", title, maxsplit=1)[0]
    return re.sub(r"[^\w]+", " ", brand.lower()).strip()


def normalize_developer(name):
    if not isinstance(name, str):
        return ""
    text = re.sub(r"[^\w.]+", " ", name.lower())
    return re.sub(r"\s+", " ", COMPANY_SUFFIXES.sub(" ", text)).strip(" .")


def similarity(a, b):
    return round(SequenceMatcher(None, a, b).ratio(), 3) if a and b else None


def domain(url):
    host = urlparse(url if "://" in str(url) else f"http://{url}").netloc.lower() if isinstance(url, str) else ""
    return host[4:] if host.startswith("www.") else (host or None)


def score_match(apple, play):
    """Similarity of an Apple record (trackName, artistName, sellerName, sellerUrl) and a Play page record."""
    title = similarity(normalize_title(apple.get("trackName")), normalize_title(play.get("title")))
    developer = max(filter(None, [
        similarity(normalize_developer(apple.get("artistName")), normalize_developer(play.get("developer"))),
        similarity(normalize_developer(apple.get("sellerName")), normalize_developer(play.get("developer")))]),
        default=None)
    play_domain = play.get("developer_website_domain")
    play_domain = play_domain if isinstance(play_domain, str) and play_domain else None  # NaN from pandas
    apple_domain = domain(apple.get("sellerUrl"))
    same_domain = bool(apple_domain and play_domain and (apple_domain == play_domain
                                                         or apple_domain.endswith("." + play_domain)
                                                         or play_domain.endswith("." + apple_domain)))
    verified = same_domain or (title or 0) >= VERIFY_THRESHOLD or (developer or 0) >= VERIFY_THRESHOLD
    return {"title_similarity": title, "developer_similarity": developer, "same_website_domain": same_domain,
            "verified": verified}


# ------------------------------------------------------------ crawl list

def priority_tiers(analysis, rng_seed=SEED):
    """Apple apps in crawl order: tier 1, 2, 3, each shuffled with a fixed seed."""
    a = analysis.copy()
    tier1 = a.in_charts | a.in_random_stratified | a.page_sample.notna()
    tier2 = a.in_search | a.in_developer | a.in_similar
    a["tier"] = 3
    a.loc[tier2, "tier"] = 2
    a.loc[tier1, "tier"] = 1
    a = a.sample(frac=1, random_state=rng_seed)
    return a.sort_values("tier", kind="stable").reset_index(drop=True)


def title_numbers(title):
    return sorted(re.findall(r"\d+", normalize_title(title)))


def developer_candidates(apple, matches, play_apps, cards, threshold=0.9):
    """Unmatched Apple apps whose developer is already matched on Play, paired with that Play developer's app of
    the same title ("More by" cards and crawled pages, so finding them costs no request).

    apple: César's apps_metadata (trackId, trackName, artistId); matches: apple_matches table;
    play_apps: Play apps_metadata (trackId = package, artistName); cards: app_cards (trackId, trackName, artistName).
    Returns one row per Apple app (apple_trackId, package, title_similarity), each package used at most once.
    """
    verified = matches[matches.verified.fillna(False).astype(bool) & matches.trackId.notna()]
    package_developer = play_apps.set_index("trackId").artistName
    apple_developer = apple.drop_duplicates("trackId").set_index("trackId").artistId
    developer_map = {}  # Apple artistId -> Play developer names seen on its verified matches
    for r in verified.itertuples():
        if r.apple_trackId in apple_developer.index and r.trackId in package_developer.index:
            developer_map.setdefault(apple_developer[r.apple_trackId], set()).add(package_developer[r.trackId])

    play_titles = pd.concat([play_apps[["trackId", "trackName", "artistName"]],
                             cards[["trackId", "trackName", "artistName"]]]).drop_duplicates("trackId")
    taken = set(matches.trackId.dropna())
    by_developer = {d: g for d, g in play_titles[~play_titles.trackId.isin(taken)].groupby("artistName")}

    found = matches.dropna(subset=["trackId"]).apple_trackId
    unmatched = apple[~apple.trackId.isin(found)].drop_duplicates("trackId")
    rows = []
    for r in unmatched.itertuples():
        for play_developer in developer_map.get(r.artistId, ()):
            for c in by_developer.get(play_developer, pd.DataFrame()).itertuples():
                score = similarity(normalize_title(r.trackName), normalize_title(c.trackName)) or 0
                if score >= threshold and title_numbers(r.trackName) == title_numbers(c.trackName):
                    rows.append({"apple_trackId": r.trackId, "package": c.trackId, "title_similarity": score})
    out = pd.DataFrame(rows, columns=["apple_trackId", "package", "title_similarity"])
    out = out.sort_values("title_similarity", ascending=False, kind="stable")
    return out.drop_duplicates("apple_trackId").drop_duplicates("package").reset_index(drop=True)


def unzip(raw):
    while raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw


def reuse_cached_pages(ids, cache_dir):
    """Copy earlier crawls' cached pages of these ids into the new cache (same URL -> same fingerprint)."""
    wanted = {app_url(i) for i in ids}
    copied = 0
    for meta_path in OUTPUT.glob("crawl_*/httpcache/googleplay/*/*/pickled_meta"):
        if cache_dir in meta_path.parents:
            continue
        url = pickle.loads(unzip(meta_path.read_bytes())).get("url")
        target = cache_dir / "googleplay" / meta_path.parent.parent.name / meta_path.parent.name
        if url in wanted and not target.exists():
            shutil.copytree(meta_path.parent, target)
            copied += 1
    return copied


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apple-dir", type=Path, default=Path("data/apple_app_store"))
    parser.add_argument("--snapshot", default=date.today().isoformat())
    parser.add_argument("--limit", type=int, help="only the first N apps in priority order (pilot)")
    parser.add_argument("--developer-fallback", action="store_true",
                        help="after the main crawl and build_tables: list same-developer, same-title Play apps of the "
                             "Apple apps not found, for a second crawl (label apple_dev)")
    args = parser.parse_args()
    if args.developer_fallback:
        return developer_fallback(args)

    columns = ["trackId", "bundleId", "in_charts", "in_random_stratified", "in_search", "in_developer", "in_similar",
               "in_random_screen", "page_sample"]
    analysis = pd.read_csv(args.apple_dir / "analysis_apps.csv", usecols=columns)
    ordered = priority_tiers(analysis)
    bad = ordered.bundleId.map(package_candidates).str.len() == 0  # hyphens etc. are rewritten by the spider
    if bad.any():
        print(f"skipping {int(bad.sum())} bundleIds with no valid Play package-name candidate")
    ordered = ordered[~bad]
    if args.limit:
        ordered = ordered.head(args.limit)

    crawl_dir = OUTPUT / f"crawl_{args.snapshot}_apple"
    crawl_dir.mkdir(parents=True, exist_ok=True)
    ids_file = crawl_dir / "apple_ids.txt"
    ids_file.write_text("".join(f"{r.bundleId}\tapple:{r.trackId}\n" for r in ordered.itertuples()))
    copied = reuse_cached_pages(set(ordered.bundleId), crawl_dir / "httpcache")
    print(f"{len(ordered)} apps to look up (tiers: {ordered.tier.value_counts().sort_index().to_dict()}); "
          f"{copied} pages reused from earlier crawls; list in {ids_file}")


def developer_fallback(args):
    tables = OUTPUT / f"crawl_{args.snapshot}_apple" / "tables"
    apple = pd.read_csv(args.apple_dir / "apps_metadata.csv", usecols=["trackId", "trackName", "artistId"])
    candidates = developer_candidates(apple, pd.read_csv(tables / "apple_matches.csv"),
                                      pd.read_csv(tables / "apps_metadata.csv"), pd.read_csv(tables / "app_cards.csv"))
    crawl_dir = OUTPUT / f"crawl_{args.snapshot}_apple_dev"
    crawl_dir.mkdir(parents=True, exist_ok=True)
    ids_file = crawl_dir / "developer_ids.txt"
    ids_file.write_text("".join(f"{r.package}\tapple:{r.apple_trackId}\n" for r in candidates.itertuples()))
    copied = reuse_cached_pages(set(candidates.package), crawl_dir / "httpcache")
    print(f"{len(candidates)} developer-title candidates; {copied} pages reused; list in {ids_file}")


if __name__ == "__main__":
    main()
