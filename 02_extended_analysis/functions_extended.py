"""Feature builders for the extended analyses (notebooks 2.3-2.5): reviews, update cadence, description text.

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
        majors = recent["version_string"].map(major_version)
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
