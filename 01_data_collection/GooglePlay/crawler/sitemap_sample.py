"""Random sample of the Google Play catalogue from Play's sitemaps (same design as César's section 6.0).

Usage, from the repo root:
    01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/sitemap_sample.py --snapshot 2026-11-22 --k 200 --n-screen 4000
    # then crawl the drawn apps:
    01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py --snapshot 2026-11-22 \
        --ids-file 01_data_collection/GooglePlay/output/crawl_2026-11-22_sitemap/sitemap/screen_ids.txt

Design (mirrors the App Store notebook so both stores' weights mean the same thing):
1. robots.txt lists two sitemap index files; together they name ~88,000 leaf files
   ("play_sitemaps_<date>_<id>-NNNNN-of-MMMMM.xml.gz"). Leaves are sorted by NNNNN and cut into
   `k` contiguous groups; one leaf per group is drawn at random (systematic sample over the catalogue).
2. Each chosen leaf is downloaded and its app ids are read: only /store/apps/details URLs, first
   <loc> of each <url> (leaves also list books and authors, which are not apps).
3. `m_target` ids are drawn per leaf. weight_screen = group_size * n_ids / n_chosen, so the weights
   of the drawn apps add up to the estimated number of apps in the sitemaps (N_FRAME_EST).

Writes into 01_data_collection/GooglePlay/output/crawl_<snapshot>_sitemap/sitemap/:
  sitemap_leaves.csv, sitemap_frame.csv.gz, screen_ids.txt, and cache/ (index files + ids per leaf,
  so a rerun of the same snapshot downloads nothing twice and draws the same sample).
Rules: robots.txt checked, one request at a time, 3 s apart, honest User-Agent.
"""
import argparse
import gzip
import json
import math
import random
import re
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests
from protego import Protego

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spider import GooglePlaySpider  # noqa: E402

ROBOTS_URL = "https://play.google.com/robots.txt"
USER_AGENT = GooglePlaySpider.custom_settings["USER_AGENT"]
DELAY_SECONDS = 3
OUTPUT = Path(__file__).resolve().parents[1] / "output"
SEED = 42
LEAF_NAME = re.compile(r"play_sitemaps_[^/]*?-(\d+)-of-(\d+)\.xml\.gz$")
FRAME_COLS = ["trackId", "sitemap_leaf", "leaf_group", "position_in_leaf", "leaf_n_ids",
              "selected_for_screen", "weight_screen", "snapshot_date"]


# ------------------------------------------------------------ pure functions

def sitemap_urls_from_robots(robots_text):
    return re.findall(r"(?im)^sitemap:\s*(\S+)", robots_text)


def leaf_table(index_xmls):
    """All leaves named by the index files, sorted by shard number: leaf, leaf_url, shard, n_shards."""
    rows = []
    for xml in index_xmls:
        for url in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", xml):
            match = LEAF_NAME.search(url)
            if match:
                rows.append({"leaf": match.group(0), "leaf_url": url,
                             "shard": int(match.group(1)), "n_shards": int(match.group(2))})
    return pd.DataFrame(rows).drop_duplicates("leaf").sort_values("shard").reset_index(drop=True)


def select_leaves(leaves, k, rng):
    """Cut the sorted leaves into k contiguous groups and mark one random leaf per group."""
    leaves = leaves.copy()
    total = len(leaves)
    leaves["leaf_group"] = [i * k // total for i in range(total)]
    leaves["group_size"] = leaves.groupby("leaf_group")["leaf"].transform("size")
    leaves["selected"] = False
    for group in range(k):
        leaves.loc[rng.choice(list(leaves.index[leaves.leaf_group == group])), "selected"] = True
    return leaves


def leaf_app_ids(xml):
    """App ids of one leaf, in order and unique: the first <loc> of each <url>, apps only."""
    ids = re.findall(r"<url>\s*<loc>\s*https://play\.google\.com/store/apps/details\?id=([^<&\s]+)", xml)
    return list(dict.fromkeys(ids))


def draw_frame(selected, ids_by_leaf, m_target, rng, snapshot):
    """Frame of every id read from the chosen leaves; m_target drawn per leaf, with their weight."""
    rows = []
    for _, leaf in selected.iterrows():
        ids = ids_by_leaf.get(leaf.leaf) or []
        if not ids:
            continue  # a failed or empty leaf contributes nothing (as in the App Store notebook)
        chosen = set(rng.sample(ids, min(m_target, len(ids))))
        weight = leaf.group_size * len(ids) / len(chosen)
        for position, app_id in enumerate(ids, 1):
            rows.append((app_id, leaf.leaf, leaf.leaf_group, position, len(ids), app_id in chosen,
                         weight if app_id in chosen else None, snapshot))
    return pd.DataFrame(rows, columns=FRAME_COLS)


# ------------------------------------------------------------ polite downloads

class PoliteClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.last_call = 0.0
        self.robots = None

    def get(self, url, attempts=3):
        """Body bytes (gzip already undone), or None after `attempts` failures."""
        if self.robots is not None and not self.robots.can_fetch(url, USER_AGENT):
            raise SystemExit(f"robots.txt disallows {url}")
        for attempt in range(attempts):
            time.sleep(max(0.0, DELAY_SECONDS - (time.time() - self.last_call)))
            self.last_call = time.time()
            try:
                response = self.session.get(url, timeout=60)
            except requests.RequestException as error:
                print(f"  {url}: {error!r} (attempt {attempt + 1})")
                continue
            if response.status_code == 200:
                body = response.content
                return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
            print(f"  {url}: HTTP {response.status_code} (attempt {attempt + 1})")
            if response.status_code in (429, 503):
                time.sleep(30 * (attempt + 1))
        return None


def cached_text(path, fetch):
    if path.exists():
        return path.read_text(encoding="utf-8")
    body = fetch()
    if body is None:
        return None
    text = body.decode("utf-8", "replace")
    path.write_text(text, encoding="utf-8")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot", default=date.today().isoformat())
    parser.add_argument("--k", type=int, default=200, help="leaf groups = leaves downloaded")
    parser.add_argument("--n-screen", type=int, default=4000, help="apps wanted after removing dead ids")
    parser.add_argument("--dead-rate", type=float, default=0.15, help="expected share of ids with no ES page")
    args = parser.parse_args()

    out = OUTPUT / f"crawl_{args.snapshot}_sitemap" / "sitemap"
    cache = out / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    client = PoliteClient()

    robots_text = cached_text(cache / "robots.txt", lambda: client.get(ROBOTS_URL))
    if robots_text is None:
        raise SystemExit("could not read robots.txt")
    client.robots = Protego.parse(robots_text)
    index_urls = sitemap_urls_from_robots(robots_text)
    index_xmls = []
    for i, url in enumerate(index_urls):
        xml = cached_text(cache / f"index_{i}.xml", lambda url=url: client.get(url))
        if xml is None:
            raise SystemExit(f"could not read sitemap index {url}")
        index_xmls.append(xml)

    rng = random.Random(SEED)  # one RNG for the leaf choice and the id draw, as in the App Store notebook
    leaves = select_leaves(leaf_table(index_xmls), args.k, rng)
    selected = leaves[leaves.selected]
    print(f"{len(leaves)} leaves in {len(index_urls)} index files; {len(selected)} chosen")

    ids_by_leaf = {}
    for n, (_, leaf) in enumerate(selected.iterrows(), 1):
        ids_file = cache / f"{leaf.leaf}.ids.json"
        if not ids_file.exists():
            body = client.get(leaf.leaf_url)
            if body is None:
                print(f"  FAILED leaf {leaf.leaf}: its group contributes nothing; rerun to retry")
                continue
            ids_file.write_text(json.dumps(leaf_app_ids(body.decode("utf-8", "replace"))))
        ids_by_leaf[leaf.leaf] = json.loads(ids_file.read_text())
        if n % 20 == 0:
            print(f"  {n}/{len(selected)} leaves read")

    leaves["n_ids"] = leaves.leaf.map(lambda name: len(ids_by_leaf[name]) if name in ids_by_leaf else None)
    leaves["snapshot_date"] = args.snapshot
    m_target = math.ceil(args.n_screen * (1 + args.dead_rate) / args.k)
    frame = draw_frame(selected, ids_by_leaf, m_target, rng, args.snapshot)

    duplicates = int(frame.trackId.duplicated().sum())
    if duplicates:
        print(f"WARN: {duplicates} ids appear in more than one chosen leaf; first occurrence kept")
        frame = frame.drop_duplicates("trackId")
    ok = leaves[leaves.selected & (leaves.n_ids > 0)]
    n_frame_est = float((ok.group_size * ok.n_ids).sum())
    if not math.isclose(n_frame_est, frame.weight_screen.sum(), rel_tol=1e-9) and not duplicates:
        print("WARN: screening weights do not add up to N_FRAME_EST")

    leaves.to_csv(out / "sitemap_leaves.csv", index=False)
    frame.to_csv(out / "sitemap_frame.csv.gz", index=False, compression="gzip")
    screen = frame[frame.selected_for_screen]
    (out / "screen_ids.txt").write_text(
        "".join(f"{r.trackId}\tsitemap:{r.sitemap_leaf}\t{r.position_in_leaf}\n" for r in screen.itertuples()))
    print(f"frame: {len(frame)} ids · drawn: {len(screen)} ({m_target} per leaf) · "
          f"N_FRAME_EST ≈ {n_frame_est:,.0f} apps · written to {out}")


if __name__ == "__main__":
    main()
