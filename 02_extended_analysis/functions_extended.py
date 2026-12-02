"""Feature builders for the extended analyses (notebooks 2.3-2.5, 2.8): reviews, update cadence, description text,
genre opportunity map (2.8).

Pure functions on DataFrames / strings, so they can be unit-tested; loading, frames, weights and models come from
`functions_data` (fd) and `functions_analysis` (fa) in ../02_exploratory_analysis. Findings are associations.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "02_exploratory_analysis"))
OUT = HERE / "output"

# ---------------------------------------------------------------- output


def save_results(section, values, path=None):
    """Merge one notebook's headline numbers into output/results.json (one key per notebook)."""
    path = Path(path or OUT / "results.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    results = json.loads(path.read_text()) if path.exists() else {}
    results[section] = values
    path.write_text(json.dumps(results, indent=2, default=lambda v: v.item() if hasattr(v, "item") else str(v)))
    return results


# ---------------------------------------------------------------- text basics

URL = re.compile(r"https?://\S+|www\.\S+", re.I)
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U00002B00-\U00002BFF]")


def emoji_count(text):
    return len(EMOJI.findall(text)) if isinstance(text, str) else 0


def clean_review_text(text):
    """Lower-case review text without URLs, emojis, digits or punctuation (input for TF-IDF)."""
    if not isinstance(text, str):
        return ""
    text = EMOJI.sub(" ", URL.sub(" ", text.lower()))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z' ]+", " ", text)).strip()


# ---------------------------------------------------------------- 2.3 reviews


def review_app_features(reviews):
    """One row per app from its on-page reviews: volume, mean stars, developer replies and reply delay.

    reviews: trackId, rating, updated, has_dev_reply, reply_date. The delay is reply_date - review date in days
    (negative values, i.e. a reply dated before an edited review, are set to 0).
    """
    r = reviews.copy()
    r["has_dev_reply"] = r["has_dev_reply"].astype("boolean").fillna(False).astype(bool)
    r["delay"] = (pd.to_datetime(r["reply_date"]) - pd.to_datetime(r["updated"])).dt.days.clip(lower=0)
    neg, pos = r["rating"] <= 2, r["rating"] >= 4
    g = r.groupby("trackId")
    out = pd.DataFrame({
        "n_reviews": g.size(),
        "mean_review_stars": g["rating"].mean(),
        "share_negative_reviews": g["rating"].apply(lambda s: (s <= 2).mean()),
        "reply_share": g["has_dev_reply"].mean(),
        "reply_share_negative": r[neg].groupby("trackId")["has_dev_reply"].mean(),
        "reply_share_positive": r[pos].groupby("trackId")["has_dev_reply"].mean(),
        "median_reply_delay_days": r[r["has_dev_reply"]].groupby("trackId")["delay"].median(),
    })
    out["replies_at_all"] = out["reply_share"] > 0
    return out


def topic_shares(doc_topic, track_ids, topic_names, min_reviews=5):
    """Share of each topic in an app's reviews: mean of the row-normalised NMF weights (apps with >= min_reviews)."""
    w = np.asarray(doc_topic, dtype=float)
    total = w.sum(axis=1, keepdims=True)
    w = np.divide(w, total, out=np.zeros_like(w), where=total > 0)
    df = pd.DataFrame(w, columns=topic_names)
    df["trackId"] = np.asarray(track_ids)
    g = df.groupby("trackId")
    shares = g[topic_names].mean()
    return shares[g.size() >= min_reviews]


def top_words(model, vocabulary, n=10):
    """{topic index: its n heaviest words} for a fitted NMF / LDA model."""
    vocab = np.asarray(vocabulary)
    return {k: list(vocab[np.argsort(row)[::-1][:n]]) for k, row in enumerate(model.components_)}


def name_topics(words, signatures):
    """Readable topic names: each (name, signature term) goes to the topic where the term ranks highest among its
    top words; topics without a signature keep their 3 first words. words: {topic: [top words]}."""
    names, free = {}, set(words)
    for name, term in signatures:
        ranked = [(ws.index(term), k) for k, ws in words.items() if k in free and term in ws]
        if ranked:
            k = min(ranked)[1]
            names[k] = name
            free.discard(k)
    for k in free:
        names[k] = " / ".join(words[k][:3])
    return [names[k] for k in sorted(words)]


def topic_coherence(word_lists, doc_term):
    """Mean UMass-style coherence of topics: how often their top words appear together in the same documents.

    word_lists: {topic: [word index, ...]}; doc_term: binary-izable sparse doc x term matrix. Higher (closer to 0)
    means more coherent; used to pick k.
    """
    present = (doc_term > 0).astype(np.int32).tocsc()
    df = np.asarray(present.sum(axis=0)).ravel()
    scores = []
    for words in word_lists.values():
        s = []
        for i in range(1, len(words)):
            for j in range(i):
                co = present[:, words[i]].multiply(present[:, words[j]]).sum()
                s.append(np.log((co + 1) / max(df[words[j]], 1)))
        scores.append(np.mean(s))
    return float(np.mean(scores))


# ---------------------------------------------------------------- 2.4 update cadence

FEATURE_NOTE = re.compile(
    r"\b(new|added|adds|introduc\w*|now (you )?can|you can now|feature\w*|redesign\w*|support for|supports|"
    r"widget|dark mode|added support|improved \w+ (screen|page|flow)|launch\w*)\b", re.I)
BOILERPLATE_NOTE = re.compile(
    r"\b(bug ?fix\w*|fix(e[sd]|ing)? (some |a few |minor |an? |the )?(bugs?|issues?|crash\w*|problems?|errors?)|"
    r"performance|improvements?|stability|minor|tweaks?|under the hood|we update|updated regularly|small fixes|"
    r"general fixes|maintenance|smoother|polish\w*|fine-?tun\w*|tuning|enhancements?)\b", re.I)
# Template wording that mentions "new features" without naming any: removed before looking for feature words.
GENERIC_NOTE = re.compile(
    r"(we('re| are)? (always|constantly|continuously|regularly) (working|updating|improving)[^.!\n]*|"
    r"(experience|enjoy|bring\w*|with) (you )?the (newest|latest) features[^.!\n]*|newest features|"
    r"feature enhancements?|new features?,? (and |&)?(bug ?fix\w*|improvements?)|"
    r"(make sure|be sure) (you |to )?(stay|keep)[^.!\n]*|behind the scenes[^.!\n]*|latest version[^.!\n]*|"
    r"(always|constantly) looking for ways[^.!\n]*|\bnew (version|update|release|build)\b|"
    r"introduc\w* (some |several |various |a few )?(bug ?)?(fix\w*|improvements?|enhancements?|changes)|"
    r"here are the new features)", re.I)
ENGLISH = re.compile(r"\b(the|and|to|you|we|for|with|of|in|is|now|bug|bugs|fix|fixes|fixed|new|app|update)\b", re.I)


def classify_release_note(text, short=60):
    """'feature' (names something new), 'boilerplate' (fixes, generic improvements, template text, very short),
    'unknown' (not English: the word lists are English) or 'empty'.

    Template sentences ("We're always working on new features…") are removed first, so they don't count as new.
    Generic wording loses to a named novelty: "Bug fixes and a new dark mode" is a feature note.
    """
    if not isinstance(text, str) or not text.strip():
        return "empty"
    if not ENGLISH.search(text):
        return "unknown"
    specific = GENERIC_NOTE.sub(" ", text)
    if FEATURE_NOTE.search(specific):
        return "feature"
    if BOILERPLATE_NOTE.search(text) or GENERIC_NOTE.search(text) or len(specific.strip()) < short:
        return "boilerplate"
    return "feature"


def major_version(version):
    m = re.match(r"\s*(\d+)", str(version)) if isinstance(version, str) else None
    return int(m.group(1)) if m else np.nan


def update_features(versions, snapshot, window_days=730, cap=25):
    """One row per app from its listed versions (Apple lists at most `cap`), within the last `window_days`.

    Rates use the observed window = min(window_days, days since the oldest listed version), because the cap cuts
    the history of frequent updaters: counts would be biased, rates are not.
    versions: trackId, version_string, version_date, version_notes.
    """
    v = versions.copy()
    v["version_date"] = pd.to_datetime(v["version_date"], utc=True).dt.tz_localize(None)
    snapshot = pd.Timestamp(snapshot)
    v = v[v["version_date"] <= snapshot]
    rows = {}
    for tid, g in v.groupby("trackId"):
        g = g.sort_values("version_date")
        oldest = g["version_date"].iloc[0]
        window = min(window_days, max((snapshot - oldest).days, 1))
        recent = g[g["version_date"] >= snapshot - pd.Timedelta(days=window)]
        gaps = recent["version_date"].diff().dt.days.dropna()
        kinds = recent["version_notes"].map(classify_release_note)
        majors = recent["version_string"].map(major_version).astype(float)   # empty window keeps "str" dtype otherwise
        noted = kinds[kinds.isin(["feature", "boilerplate"])]
        rows[tid] = {
            "n_versions_listed": len(g),
            "history_capped": len(g) >= cap,
            "cadence_window_days": window,
            "updates_per_year": len(recent) / window * 365.25,
            "gap_cv": gaps.std() / gaps.mean() if len(gaps) >= 2 and gaps.mean() > 0 else np.nan,
            "boilerplate_share": (noted == "boilerplate").mean() if len(noted) else np.nan,
            "mean_note_length": recent["version_notes"].fillna("").str.len().mean() if len(recent) else np.nan,
            "major_bumps_per_year": (majors.diff() > 0).sum() / window * 365.25,
        }
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis("trackId")


# ---------------------------------------------------------------- 2.5 description text

BULLET = re.compile(r"^\s*([-•*●▪►✓✔★☆◆■]|\d+[.)])\s+", re.M)
SOCIAL_PROOF = re.compile(
    r"(#\s?1\b|\bnumber one\b|\bmillions? of (users|players|people|downloads)\b|\b\d+\s?(m|million|k)\+? "
    r"(users|players|downloads)\b|\baward\w*\b|\bfeatured\b|\beditor'?s'? choice\b|\btop[- ]rated\b|\bbest\b)", re.I)
CALL_TO_ACTION = re.compile(r"\b(download (it )?now|install now|get it now|try it (now|today|free)|start now)\b", re.I)
SUBSCRIPTION = re.compile(r"\b(subscri\w+|free trial|per (month|year|week)|monthly|yearly|premium|in-app purchase\w*|"
                          r"auto-?renew\w*)\b", re.I)
CONTACT = re.compile(r"(https?://|www\.|@\w+\.\w+|\bcontact us\b|\bsupport@)", re.I)
SENTENCE = re.compile(r"[.!?]+(\s|$)|\n+")
WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?", re.U)


def description_features(text, title=None):
    """Listing-text signals beyond length (2.2 already uses description_length)."""
    text = text if isinstance(text, str) else ""
    words = WORD.findall(text)
    sentences = [s for s in SENTENCE.split(text) if s and s.strip() and WORD.search(s)]
    letters = [c for c in text if c.isalpha()]
    title_words = {w.lower() for w in WORD.findall(title or "") if len(w) > 3}
    lower_words = [w.lower() for w in words]
    return {
        "n_bullets": len(BULLET.findall(text)),
        "n_emojis": emoji_count(text),
        "n_social_proof": len(SOCIAL_PROOF.findall(text)),
        "has_call_to_action": bool(CALL_TO_ACTION.search(text)),
        "mentions_subscription": bool(SUBSCRIPTION.search(text)),
        "has_contact": bool(CONTACT.search(text)),
        "mean_sentence_words": len(words) / len(sentences) if sentences else np.nan,
        "mean_word_length": float(np.mean([len(w) for w in words])) if words else np.nan,
        "caps_share": sum(c.isupper() for c in letters) / len(letters) if letters else np.nan,
        "title_word_rate": (sum(w in title_words for w in lower_words) / len(words) * 100) if words and title_words
        else np.nan,
        "non_ascii_share": sum(ord(c) > 127 and c.isalpha() for c in text) / len(letters) if letters else np.nan,
    }


def description_table(df, text_col="description", title_col="trackName", id_col="trackId"):
    """description_features for every row -> DataFrame indexed by id."""
    rows = [description_features(t, ti) for t, ti in zip(df[text_col], df[title_col])]
    return pd.DataFrame(rows, index=df[id_col].to_numpy()).rename_axis(id_col)


def paired_cosine(texts_a, texts_b, min_df=2):
    """TF-IDF cosine similarity of row-aligned pairs of texts (same app, two stores); NaN where a text is missing."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    a = pd.Series(texts_a).fillna("").astype(str).to_numpy()
    b = pd.Series(texts_b).fillna("").astype(str).to_numpy()
    vec = TfidfVectorizer(min_df=min_df, sublinear_tf=True).fit(np.concatenate([a, b]))
    A, B = vec.transform(a), vec.transform(b)
    sim = np.asarray(A.multiply(B).sum(axis=1)).ravel()  # rows are L2-normalised -> dot product = cosine
    sim[(pd.Series(a).str.strip() == "").to_numpy() | (pd.Series(b).str.strip() == "").to_numpy()] = np.nan
    return sim


# ---- genre map (2.8)

MODES = ("users", "popularity")
COHORTS = {"all": None, "2016-2019": (2016, 2019), "2022-2025": (2022, 2025)}
THRESHOLDS = {"top10": 10, "top5": 5, "top1": 1}   # label -> store-wide top share (%)
DEFAULT_VIEW = ("users", "2022-2025", "top5")
MODE_LABEL = {"users": "Users", "popularity": "Popularity"}
SCORE_PARTS = ["pct_supply_active", "pct_demand_open_per_active_app", "pct_success_rate", "pct_concentration"]
QUADRANT_NAMES = {(True, True): "Blue ocean", (False, True): "Battlefield", (True, False): "Niche",
                  (False, False): "Saturated"}  # key: (low supply, high success)


def play_propensity(gp, min_installs=1000, min_apps=150):
    """Ratings per install by genre on Google Play, and the factor that turns Apple ratings into 'users'.

    gp: clean Play table (genre_common, installs_exact, userRatingCount_global). Only apps with more than
    `min_installs` installs and a rating count are used. p_g = median(ratings / installs) by genre;
    factor_g = p_overall / p_g (1 for genres with fewer than `min_apps` such apps). Columns: genre, n_play, p_g,
    factor_g, p_overall.
    """
    d = gp[(gp["installs_exact"] > min_installs) & gp["userRatingCount_global"].notna()].copy()
    d["ratio"] = d["userRatingCount_global"].astype(float) / d["installs_exact"].astype(float)
    p_all = d["ratio"].median()
    g = d.groupby("genre_common")["ratio"].agg(n_play="size", p_g="median").reset_index()
    g = g.rename(columns={"genre_common": "genre"})
    g["factor_g"] = np.where(g["n_play"] >= min_apps, p_all / g["p_g"], 1.0)
    g["p_overall"] = p_all
    return g


def pct_rank(values, invert=False):
    """Percentile rank across genres in (0, 1]; 1 = best. invert=True: lower values are better."""
    return pd.Series(values, dtype=float).rank(pct=True, ascending=not invert).to_numpy()


def assign_quadrant(x, y):
    """Quadrant by medians across genres: x = active supply (low = left), y = success rate (high = top).

    Blue ocean = low supply and high success; Battlefield = high and high; Niche = low and low;
    Saturated = high supply and low success. Values at the median count as low supply / high success.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    if np.isnan(x).all() or np.isnan(y).all():
        return np.full(len(x), None, dtype=object)
    mx, my = np.nanmedian(x), np.nanmedian(y)
    out = [QUADRANT_NAMES[(xi <= mx, yi >= my)] if not (np.isnan(xi) or np.isnan(yi)) else None
           for xi, yi in zip(x, y)]
    return np.array(out, dtype=object)


def store_cutoffs(cat, factors, quantiles=THRESHOLDS):
    """Store-wide success cutoffs per lens: weighted (1 - top %) quantile of the count over the WHOLE catalogue.

    cat: catalogue frame (genre_common, weight_screen, userRatingCount_us), all genres and launch years.
    Users lens count = ratings x genre factor (missing genres use 1); popularity = raw ratings. Returns
    {mode: {label: cutoff}}; the same cutoff then applies to every genre and cohort of that lens.
    """
    import functions_analysis as fa
    raw = cat["userRatingCount_us"].astype(float).fillna(0).to_numpy()
    w = cat["weight_screen"].astype(float).to_numpy()
    f = cat["genre_common"].map(factors).fillna(1.0).to_numpy()
    out = {}
    for mode, cnt in (("users", raw * f), ("popularity", raw)):
        out[mode] = {lab: float(fa.wquantile(cnt, w, 1 - pct / 100)[0]) for lab, pct in quantiles.items()}
    return out


def weighted_success(count, w, threshold):
    """Weighted share of apps whose count reaches the threshold."""
    count, w = np.asarray(count, float), np.asarray(w, float)
    return float(np.sum(w * (count >= threshold)) / np.sum(w)) if len(w) and np.sum(w) > 0 else np.nan


def bootstrap_success(count, w, thresholds, n_boot=200, seed=0):
    """Weighted success rate per threshold with a 95 % percentile bootstrap CI (apps resampled, weights carried).

    Returns {threshold: (rate, lo, hi)}. All thresholds share the same resamples.
    """
    count, w = np.asarray(count, float), np.asarray(w, float)
    n = len(w)
    if n == 0:
        return {t: (np.nan, np.nan, np.nan) for t in thresholds}
    idx = np.random.default_rng(seed).integers(0, n, size=(n_boot, n))
    wb, cb = w[idx], count[idx]
    out = {}
    for t in thresholds:
        boot = (wb * (cb >= t)).sum(axis=1) / wb.sum(axis=1)
        out[t] = (weighted_success(count, w, t), *np.percentile(boot, [2.5, 97.5]))
    return out


def launch_year_cohort(year, cohort):
    """Boolean mask: launch year inside the cohort ('all' keeps everything)."""
    rng = COHORTS[cohort]
    return np.ones(len(year), bool) if rng is None else ((year >= rng[0]) & (year <= rng[1])).to_numpy()


def genre_map_table(cat, factors, min_apps=200, n_boot=200, seed=0, active_days=365, stale_days=730):
    """Long opportunity table: one row per genre x mode x cohort x threshold (see notebook 2.8, section 9).

    cat: catalogue frame (genre_common, weight_screen, userRatingCount_us, days_since_update_us,
    averageUserRating_us, is_free_us, release_date). factors: Series genre -> factor_g for the 'users' mode
    (missing genres use 1). Genres with fewer than `min_apps` sample apps are dropped.
    Success = reaching the store-wide cutoff (`store_cutoffs`, computed on the whole `cat` before dropping genres):
    `threshold` is "top10" / "top5" / "top1", with `threshold_pct` and `threshold_count` (the cutoff of that lens).
    """
    import functions_analysis as fa
    d = cat.copy()
    d["w"] = d["weight_screen"].astype(float)
    d["raw"] = d["userRatingCount_us"].astype(float).fillna(0)
    d["year"] = d["release_date"].dt.year
    cuts = store_cutoffs(cat, factors)
    keep = d["genre_common"].value_counts()
    keep = keep[keep >= min_apps].index
    rows = []
    for genre in keep:
        g = d[d["genre_common"] == genre]
        w = g["w"].to_numpy()
        active = (g["days_since_update_us"] <= active_days).to_numpy()
        base = {
            "genre": genre, "n_sample": len(g), "n_eff": float(w.sum() ** 2 / (w ** 2).sum()),
            "supply_total": w.sum(), "supply_active": w[active].sum(),
            "share_active": w[active].sum() / w.sum(),
            "share_stale_2y": w[(g["days_since_update_us"] > stale_days).to_numpy()].sum() / w.sum(),
            "share_paid": w[(g["is_free_us"] == False).to_numpy()].sum() / w.sum(),  # noqa: E712
        }
        rated = (g["raw"] >= 10).to_numpy() & g["averageUserRating_us"].notna().to_numpy()
        base["quality_bar"] = (float(fa.wquantile(g["averageUserRating_us"].to_numpy()[rated], w[rated], 0.5)[0])
                               if rated.any() else np.nan)
        for mode in MODES:
            f = float(factors.get(genre, 1.0)) if mode == "users" else 1.0
            cnt = g["raw"].to_numpy() * f
            demand = float(np.sum(w * cnt))
            conc = fa.top_share(pd.DataFrame({"c": cnt}), "c", w, top=0.01)
            order = np.argsort(-cnt)                       # same weighted top 1 % as fa.top_share
            top_mask = (np.cumsum(w[order]) / w.sum()) <= 0.01
            demand_open = demand - float(np.sum((cnt[order] * w[order])[top_mask]))
            assert np.isclose(demand_open, demand * (1 - conc), rtol=1e-9, atol=1e-9) or np.isnan(conc)
            for cohort in COHORTS:
                m = launch_year_cohort(g["year"], cohort)
                boot = bootstrap_success(cnt[m], w[m], list(cuts[mode].values()), n_boot, seed)
                for t, pct in THRESHOLDS.items():
                    r, lo, hi = boot[cuts[mode][t]]
                    rows.append({**base, "mode": mode, "cohort": cohort, "threshold": t, "threshold_pct": pct,
                                 "threshold_count": cuts[mode][t], "n_cohort": int(m.sum()),
                                 "demand_total": demand, "demand_per_app": demand / w.sum(),
                                 "demand_per_active_app": demand / base["supply_active"],
                                 "demand_open": demand_open,
                                 "demand_open_per_active_app": demand_open / base["supply_active"],
                                 "success_rate": r, "success_lo": lo, "success_hi": hi, "concentration": conc})
    out = pd.DataFrame(rows)
    keys = ["mode", "cohort", "threshold"]
    grp = out.groupby(keys)
    out["pct_supply_active"] = grp["supply_active"].transform(lambda s: pct_rank(s, invert=True))
    out["pct_demand_open_per_active_app"] = grp["demand_open_per_active_app"].transform(pct_rank)
    out["pct_success_rate"] = grp["success_rate"].transform(pct_rank)
    out["pct_concentration"] = grp["concentration"].transform(lambda s: pct_rank(s, invert=True))
    out["opportunity_score"] = out[SCORE_PARTS].mean(axis=1, skipna=False)
    out["quadrant"] = None
    for _, ix in grp.groups.items():
        out.loc[ix, "quadrant"] = assign_quadrant(out.loc[ix, "supply_active"], out.loc[ix, "success_rate"])
    return out


def genre_launches(cat, genres, factors, active_days=365, top="top5", years=range(2008, 2027)):
    """Weighted launches per genre x launch year: all, still active, and reaching each lens's store-wide `top` cutoff."""
    cuts = store_cutoffs(cat, factors)
    d = cat[cat["genre_common"].isin(genres)].copy()
    d["w"] = d["weight_screen"].astype(float)
    d["year"] = d["release_date"].dt.year
    raw = d["userRatingCount_us"].astype(float).fillna(0)
    f = d["genre_common"].map(factors).fillna(1.0)
    d["launches"] = d["w"]
    d["launches_active"] = d["w"] * (d["days_since_update_us"] <= active_days)
    d[f"hits_{top}_users"] = d["w"] * ((raw * f) >= cuts["users"][top])
    d[f"hits_{top}_popularity"] = d["w"] * (raw >= cuts["popularity"][top])
    cols = ["launches", "launches_active", f"hits_{top}_users", f"hits_{top}_popularity"]
    t = d[d["year"].isin(list(years))].groupby(["genre_common", "year"])[cols].sum()
    t.index.names = ["genre", "year"]
    full = pd.MultiIndex.from_product([sorted(genres), list(years)], names=["genre", "year"])
    return t.reindex(full, fill_value=0.0).reset_index()


def launch_year_table(cat, cutoff, years=range(2016, 2027)):
    """Per launch year: weighted launches, weighted number of apps reaching `cutoff` (raw US ratings) and their share.

    cat: catalogue frame (weight_screen, userRatingCount_us, release_date). Columns: launches, successes, share.
    """
    d = cat.copy()
    d["year"] = d["release_date"].dt.year
    w = d["weight_screen"].astype(float)
    d["launches"] = w
    d["successes"] = w * (d["userRatingCount_us"].astype(float).fillna(0) >= cutoff)
    t = d[d["year"].isin(list(years))].groupby("year")[["launches", "successes"]].sum().reindex(list(years), fill_value=0.0)
    t["share"] = t["successes"] / t["launches"].where(t["launches"] > 0)
    return t


def label_positions(xy, labels, ax, radii_px, fontsize=8):
    """Greedy label placement: per bubble try offsets around it (outside its radius), keep the least overlapping.

    Overlap = area shared with already placed labels + penalty for covering any bubble (display coordinates).
    """
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    pts = ax.transData.transform(np.asarray(xy, float))
    radii = np.asarray(radii_px, float)
    boxes = []
    for i in np.argsort(-radii):  # big bubbles first
        r = radii[i] + 9
        offsets = [(0, r), (0, -r), (r + 25, 0), (-r - 25, 0), (r * 0.75 + 20, r * 0.75), (-r * 0.75 - 20, r * 0.75),
                   (r * 0.75 + 20, -r * 0.75), (-r * 0.75 - 20, -r * 0.75), (0, r + 14), (0, -r - 14)]
        best = None
        for dx, dy in offsets:
            t = ax.annotate(labels[i], xy=xy[i], xytext=(dx, dy), textcoords="offset pixels", fontsize=fontsize,
                            ha="center", va="center", zorder=6)
            bb = t.get_window_extent(renderer)
            overlap = sum(max(0, min(bb.x1, b.x1) - max(bb.x0, b.x0)) * max(0, min(bb.y1, b.y1) - max(bb.y0, b.y0))
                          for b in boxes)
            for j, p in enumerate(pts):  # distance from bubble centre to the label box
                cx, cy = min(max(p[0], bb.x0), bb.x1), min(max(p[1], bb.y0), bb.y1)
                if j != i and np.hypot(p[0] - cx, p[1] - cy) < radii[j] + 2:
                    overlap += 500
            if best is None or overlap < best[0]:
                if best is not None:
                    best[1].remove()
                best = (overlap, t, bb)
            else:
                t.remove()
            if overlap == 0:
                break
        boxes.append(best[2])
    return boxes


def plot_opportunity_map(view, ax, title=None):
    """Static bubble chart of one view (rows = genres): x active supply (log), y success rate, size demand per
    active app, colour quality bar, dashed median lines and quadrant names."""
    from matplotlib.ticker import FuncFormatter, MultipleLocator, PercentFormatter
    v = view.dropna(subset=["supply_active", "success_rate"]).reset_index(drop=True)
    mx, my = v["supply_active"].median(), v["success_rate"].median()
    dmax = v["demand_per_active_app"].max()
    size = 80 + 1400 * np.sqrt(v["demand_per_active_app"] / dmax)
    inner = np.maximum(6, 1400 * np.sqrt(v["demand_open_per_active_app"] / dmax))   # same scale, always <= outer
    sc = ax.scatter(v["supply_active"], v["success_rate"], s=size, c=v["quality_bar"], cmap="viridis", alpha=0.75,
                    edgecolor="white", linewidth=0.8, zorder=3)
    ax.scatter(v["supply_active"], v["success_rate"], s=inner, facecolor="white", alpha=0.6, edgecolor="#333333",
               linewidth=0.6, zorder=4)
    ax.set_xscale("log")
    ax.axvline(mx, color="#8e8e93", ls="--", lw=1, zorder=1)
    ax.axhline(my, color="#8e8e93", ls="--", lw=1, zorder=1)
    ax.margins(x=0.12)
    ax.set_ylim(-0.004, v["success_rate"].max() * 1.18)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:,.0f}"))
    ax.xaxis.set_minor_formatter(FuncFormatter(lambda x, _: f"{x:,.0f}" if x / 10 ** np.floor(np.log10(x)) in (2, 3, 5) else ""))
    xl, yl = ax.get_xlim(), ax.get_ylim()
    for (low, high), name in QUADRANT_NAMES.items():
        x = xl[0] * 1.05 if low else xl[1] / 1.05
        y = yl[1] - (yl[1] - yl[0]) * 0.03 if high else yl[0] + (yl[1] - yl[0]) * 0.03
        ax.text(x, y, name.upper(), color="#8e8e93", fontsize=10, fontweight="bold", ha="left" if low else "right",
                va="top" if high else "bottom", zorder=2)
    radii = np.sqrt(size / np.pi) * ax.figure.dpi / 72
    label_positions(list(zip(v["supply_active"], v["success_rate"])), list(v["genre"]), ax, radii)
    ax.text(0.5, -0.11, "Bubble = total demand per active app · white inner circle = open demand (without the top 1 % apps)",
            transform=ax.transAxes, ha="center", va="top", fontsize=8, color="#6e6e73")
    ax.set_xlabel("Active apps (updated in the last 12 months, log scale)")
    ax.set_ylabel("Chance of success (share of launches in the top of the store)")
    ax.yaxis.set_major_locator(MultipleLocator(0.02))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    if title:
        ax.set_title(title)
    return sc


def opportunity_html(long, path, default=DEFAULT_VIEW):
    """Interactive Plotly bubble chart (one dropdown: lens x cohort x store-wide top share) written to `path` (CDN plotly.js)."""
    import plotly.graph_objects as go
    combos = [(m, c, t) for m in MODES for c in COHORTS for t in THRESHOLDS]
    combos.sort(key=lambda k: k != default)  # default first (visible at load)
    fig = go.Figure()
    for (m, c, t) in combos:
        v = long[(long["mode"] == m) & (long["cohort"] == c) & (long["threshold"] == t)].dropna(
            subset=["supply_active", "success_rate"])
        dmax = v["demand_per_active_app"].max()
        size = 12 + 48 * np.sqrt(v["demand_per_active_app"] / dmax)
        inner = np.maximum(3, 48 * np.sqrt(v["demand_open_per_active_app"] / dmax))   # same scale, always <= outer
        cd = v[["quadrant", "n_sample", "supply_active", "share_active", "share_stale_2y", "demand_per_active_app",
                "success_rate", "success_lo", "success_hi", "quality_bar", "concentration", "share_paid",
                "opportunity_score", "demand_open_per_active_app"]].to_numpy()
        fig.add_trace(go.Scatter(
            x=v["supply_active"], y=v["success_rate"], mode="markers+text", text=v["genre"],
            textposition="top center", textfont=dict(size=10), customdata=cd, visible=(m, c, t) == default,
            marker=dict(size=size, sizemode="diameter", color=v["quality_bar"], coloraxis="coloraxis", opacity=0.8,
                        line=dict(color="white", width=1)),
            hovertemplate=("<b>%{text}</b> (%{customdata[0]})<br>"
                           "<b>opportunity score: %{customdata[12]:.2f}</b><br>"
                           "sample apps: %{customdata[1]:,.0f}<br>"
                           "active apps: %{customdata[2]:,.0f} (%{customdata[3]:.0%} of genre; stale 2y+: "
                           "%{customdata[4]:.0%})<br>demand per active app: %{customdata[5]:,.0f} (open, without the top 1%: "
                           "%{customdata[13]:,.0f})<br>"
                           "chance of success: %{customdata[6]:.1%} [%{customdata[7]:.1%}, %{customdata[8]:.1%}]<br>"
                           "quality bar (median rating): %{customdata[9]:.2f}<br>top-1% concentration: "
                           "%{customdata[10]:.0%}<br>paid apps: %{customdata[11]:.1%}<extra></extra>")))
        fig.add_trace(go.Scatter(   # inner circle: open demand, no hover (the outer bubble carries it)
            x=v["supply_active"], y=v["success_rate"], mode="markers", hoverinfo="skip", showlegend=False,
            visible=(m, c, t) == default,
            marker=dict(size=inner, sizemode="diameter", color="white", opacity=0.6,
                        line=dict(color="#333333", width=1))))

    def shapes(m, c, t):
        v = long[(long["mode"] == m) & (long["cohort"] == c) & (long["threshold"] == t)]
        my, mxx = v["success_rate"].median(), v["supply_active"].median()
        line = dict(color="#8e8e93", dash="dash", width=1)
        return [dict(type="line", xref="x", yref="paper", x0=mxx, x1=mxx, y0=0, y1=1, line=line),
                dict(type="line", xref="paper", yref="y", x0=0, x1=1, y0=my, y1=my, line=line)]

    def title(m, c, t):
        return f"Genre opportunity map: {MODE_LABEL[m]} lens, launched {c}, success = top {THRESHOLDS[t]} % of the store"

    buttons = []
    for i, (m, c, t) in enumerate(combos):
        vis = [j // 2 == i for j in range(2 * len(combos))]   # two traces per combination (bubble + inner circle)
        buttons.append(dict(label=f"{MODE_LABEL[m]} | launched {c} | top {THRESHOLDS[t]} % of store", method="update",
                            args=[{"visible": vis}, {"shapes": shapes(m, c, t), "title.text": title(m, c, t)}]))
    ymax = long["success_rate"].max() * 1.15
    fig.update_layout(
        title=title(*default),
        xaxis=dict(title="Active apps (updated in the last 12 months, log scale)", type="log"),
        yaxis=dict(title="Chance of success", tickformat=".0%", dtick=0.02, range=[0, ymax]),
        coloraxis=dict(colorscale="Viridis", colorbar=dict(title="Quality bar<br>(median rating)")),
        shapes=shapes(*default), template="plotly_white", height=720, margin=dict(t=120),
        updatemenus=[dict(buttons=buttons, direction="down", x=0, y=1.12, xanchor="left", yanchor="top",
                          active=0, showactive=True)],
        annotations=[dict(text="Bubble = total demand per active app; white inner circle = open demand (without the top 1 % apps). "
                               "Dashed lines = medians across genres.",
                          xref="paper", yref="paper", x=1, y=1.08, xanchor="right", showarrow=False,
                          font=dict(size=11, color="#6e6e73"))])
    fig.write_html(str(path), include_plotlyjs="cdn")
    return fig


def bubble_diameters(demand, open_demand, ref_px=72, cap_px=90, min_px=10):
    """Diameters (px) of the outer (demand) and inner (open demand) circles on ONE shared area scale, so circles
    compare across bubbles. The 90th percentile of demand is drawn at ref_px (not the maximum: one genre is ~30x the
    median and would shrink all others to dots). Bubbles larger than cap_px are drawn at cap_px with their inner
    circle shrunk by the same factor (the inner/outer proportion stays true); returns (outer, inner, capped)."""
    d, o = np.asarray(demand, float), np.asarray(open_demand, float)
    ref = np.nanquantile(d, 0.9)
    outer = ref_px * np.sqrt(d / ref)
    k = np.where(outer > cap_px, cap_px / outer, 1.0)
    capped = k < 1
    return np.maximum(min_px, outer * k), np.maximum(3, ref_px * np.sqrt(o / ref) * k), capped


def opportunity_figure(view, highlight=None):
    """Plotly bubble chart of ONE view (lens x cohort x threshold) of the 2.8 genre opportunity map.

    view: rows of output/2.8_genre_map.csv for one (mode, cohort, threshold), one row per genre. Mirrors
    `opportunity_html` (same encodings and hover) without dropdown, title, template or height; used by
    04_dashboard (Market page). highlight: a genre name to emphasise (others fade); None / "All genres" = no focus.
    """
    import plotly.graph_objects as go
    v = view.dropna(subset=["supply_active", "success_rate"]).reset_index(drop=True)
    size, inner, capped = bubble_diameters(v["demand_per_active_app"], v["demand_open_per_active_app"])
    open_share = (v["demand_open_per_active_app"] / v["demand_per_active_app"]).to_numpy()
    hl = highlight if highlight in set(v["genre"]) else None
    on = [hl is None or g == hl for g in v["genre"]]
    opac = [0.9 if hl and o else (0.8 if hl is None else 0.25) for o in on]
    inner_opac = [0.95 if o else 0.2 for o in on]
    width = [3 if hl and o else (2 if c else 1) for o, c in zip(on, capped)]
    lcol = ["#f0f3f6" if hl and o else ("#d95926" if c else "white") for o, c in zip(on, capped)]
    tcol = "#b7bec8" if hl is None else ["#f0f3f6" if o else "rgba(183,190,200,0.35)" for o in on]
    cd = v[["quadrant", "n_sample", "supply_active", "share_active", "share_stale_2y", "demand_per_active_app",
            "success_rate", "success_lo", "success_hi", "quality_bar", "concentration", "share_paid",
            "opportunity_score", "demand_open_per_active_app"]].to_numpy(dtype=object)
    cap_txt = np.where(capped, "<br><i>bubble drawn smaller than its real size</i>", "")
    cd = np.c_[cd, open_share, cap_txt]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=v["supply_active"], y=v["success_rate"], mode="markers+text", text=v["genre"],
        textposition="top center", textfont=dict(size=10, color=tcol), customdata=cd,
        marker=dict(size=size, sizemode="diameter", color=v["quality_bar"], coloraxis="coloraxis", opacity=opac,
                    line=dict(color=lcol, width=width)),
        hovertemplate=("<b>%{text}</b> (%{customdata[0]})<br>"
                       "<b>opportunity score: %{customdata[12]:.2f}</b><br>"
                       "sample apps: %{customdata[1]:,.0f}<br>"
                       "active apps: %{customdata[2]:,.0f} (%{customdata[3]:.0%} of genre; stale 2y+: "
                       "%{customdata[4]:.0%})<br>demand per active app: %{customdata[5]:,.0f} (open, without the top 1%: "
                       "%{customdata[13]:,.0f} = %{customdata[14]:.0%})<br>"
                       "chance of success: %{customdata[6]:.1%} [%{customdata[7]:.1%}, %{customdata[8]:.1%}]<br>"
                       "quality bar (median rating): %{customdata[9]:.2f}<br>top-1% concentration: "
                       "%{customdata[10]:.0%}<br>paid apps: %{customdata[11]:.1%}%{customdata[15]}<extra></extra>")))
    fig.add_trace(go.Scatter(
        x=v["supply_active"], y=v["success_rate"], mode="markers", hoverinfo="skip", showlegend=False,
        marker=dict(size=inner, sizemode="diameter", color="white", opacity=inner_opac,
                    line=dict(color="#0d1117", width=1.5))))
    mx, my = v["supply_active"].median(), v["success_rate"].median()
    line = dict(color="#7d8590", dash="dash", width=1)
    shapes = [dict(type="line", xref="x", yref="paper", x0=mx, x1=mx, y0=0, y1=1, line=line),
              dict(type="line", xref="paper", yref="y", x0=0, x1=1, y0=my, y1=my, line=line)]
    corner = dict(xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#7d8590"))
    annotations = [
        dict(text=QUADRANT_NAMES[(True, True)].upper(), x=0.01, y=0.99, xanchor="left", yanchor="top", **corner),
        dict(text=QUADRANT_NAMES[(False, True)].upper(), x=0.99, y=0.99, xanchor="right", yanchor="top", **corner),
        dict(text=QUADRANT_NAMES[(True, False)].upper(), x=0.01, y=0.01, xanchor="left", yanchor="bottom", **corner),
        dict(text=QUADRANT_NAMES[(False, False)].upper(), x=0.99, y=0.01, xanchor="right", yanchor="bottom", **corner),
        dict(text="Bubble area = demand per active app · white circle = open demand, without the top 1 % apps (same scale)"
                  "<br>Colour = quality bar · orange edge = bubble drawn smaller than its real size · dashed = medians",
             x=0, y=-0.12, xanchor="left", yanchor="top", xref="paper", yref="paper", showarrow=False,
             font=dict(size=11, color="#7d8590"))]
    fig.update_layout(
        xaxis=dict(title="Active apps (updated in the last 12 months, log scale)", type="log"),
        yaxis=dict(title="Chance of success", tickformat=".0%",
                   range=[-v["success_rate"].max() * 0.05, v["success_rate"].max() * 1.18]),
        coloraxis=dict(colorscale="Viridis", colorbar=dict(title="Quality bar<br>(median ★)", thickness=12, len=0.8)),
        shapes=shapes, annotations=annotations, showlegend=False, margin=dict(t=20, b=60))
    return fig
