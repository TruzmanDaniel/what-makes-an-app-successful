"""Helpers for notebook 2.9 (what makes an app earn money).

Pure functions on DataFrames: building the revenue groups from the US charts and joining the
monetisation variables of both stores. Loading and weights come from `functions_data` (fd) in
../02_exploratory_analysis. Findings are associations, not effects.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "02_exploratory_analysis"))
OUT = HERE / "output"

# The 12 genres that have a US top-grossing chart (legacy RSS, top 100 each).
CHART_GENRES = {
    6000: "Business", 6003: "Travel", 6005: "Social Networking", 6007: "Productivity",
    6008: "Photo & Video", 6011: "Music", 6013: "Health & Fitness", 6014: "Games",
    6015: "Finance", 6016: "Entertainment", 6017: "Education", 6024: "Shopping",
}

GROUPS = {
    "A": "Only earn",          # top-grossing, not top-free
    "B": "Earn and download",  # in both charts
    "C": "Only download",      # top-free, not top-grossing
    "D": "Catalogue",          # weighted random sample of the same 12 genres (reference)
}
GROUP_COLOR = {"A": "#bf5af2", "B": "#0a84ff", "C": "#34c759", "D": "#8e8e93"}


def revenue_groups(charts, country="us"):
    """One row per chart app with its grossing / free rank and its group (A, B or C).

    `charts` is the raw `chart_ranks` table. Only the legacy per-genre charts are used, because
    they are the only ones with a grossing version (12 genres x top 100).
    """
    c = charts[charts["country"].eq(country)]
    gross = (c[c["chart"].eq("legacy_top_grossing")]
             .set_index("trackId")[["genre_id", "rank"]].rename(columns={"rank": "rank_grossing"}))
    free = (c[c["chart"].eq("legacy_top_free")]
            .set_index("trackId")[["genre_id", "rank"]].rename(columns={"rank": "rank_free"}))
    g = gross.join(free[["rank_free"]], how="outer")
    g["genre_id"] = g["genre_id"].fillna(free["genre_id"]).astype(int)
    g["group"] = np.select(
        [g["rank_grossing"].notna() & g["rank_free"].isna(),
         g["rank_grossing"].notna() & g["rank_free"].notna()],
        ["A", "B"], default="C")
    g["genre"] = g["genre_id"].map(CHART_GENRES)
    return g.reset_index()


def catalogue_reference(catalogue, chart_ids):
    """Group D: the weighted random sample of the same 12 genres, without the chart apps."""
    d = catalogue[catalogue["primaryGenreId"].isin(CHART_GENRES) & ~catalogue["trackId"].isin(chart_ids)]
    d = d[["trackId", "primaryGenreId"]].rename(columns={"primaryGenreId": "genre_id"})
    d["genre"] = d["genre_id"].map(CHART_GENRES)
    d["group"] = "D"
    return d


# Monetisation variables: (column in the joined table, source, meaning)
MONEY_VARS = {
    "is_free_us": ("Apple, all apps", "free to download"),
    "price_us": ("Apple, all apps", "download price (USD)"),
    "has_iap_apple": ("Apple page", "has in-app purchases"),
    "n_iap_items": ("Apple page", "number of in-app purchase items listed"),
    "has_iap_google": ("Play match", "has in-app purchases"),
    "has_ads_google": ("Play match", "shows ads"),
    "iap_min_google": ("Play match", "cheapest in-app purchase (USD)"),
    "iap_max_google": ("Play match", "most expensive in-app purchase (USD)"),
}


def add_monetisation(groups, apple, cross):
    """Join Apple listing + page variables and the Play match variables to the groups table."""
    a = apple[["trackId", "is_free_us", "price_us", "has_page", "has_in_app_purchases", "n_iap_items"]].rename(
        columns={"has_in_app_purchases": "has_iap_apple"})
    p = cross[["trackId", "has_in_app_purchases_google", "contains_ads_google",
               "iap_min_price_google", "iap_max_price_google"]].rename(columns={
                   "has_in_app_purchases_google": "has_iap_google", "contains_ads_google": "has_ads_google",
                   "iap_min_price_google": "iap_min_google", "iap_max_price_google": "iap_max_google"})
    out = groups.merge(a, on="trackId", how="left").merge(p, on="trackId", how="left")
    out["on_play"] = out["trackId"].isin(cross["trackId"])
    return out


MODELS = ["Paid download", "IAP + ads", "IAP only", "Ads only", "Free, no IAP or ads"]
MODEL_COLOR = {"Paid download": "#ff9f0a", "IAP + ads": "#5e5ce6", "IAP only": "#bf5af2",
               "Ads only": "#64d2ff", "Free, no IAP or ads": "#c7c7cc"}


def money_model(df):
    """Monetisation model of each app: paid download (Apple price > 0), else the mix of in-app
    purchases and ads on its Play listing. Missing when the app is free and not found on Play."""
    iap = df["has_iap_google"].astype("boolean")
    ads = df["has_ads_google"].astype("boolean")
    model = pd.Series(pd.NA, index=df.index, dtype="object")
    known = iap.notna() & ads.notna()
    model[known & iap & ads] = "IAP + ads"
    model[known & iap & ~ads] = "IAP only"
    model[known & ~iap & ads] = "Ads only"
    model[known & ~iap & ~ads] = "Free, no IAP or ads"
    model[df["price_us"].fillna(0) > 0] = "Paid download"
    return model


def catalogue_monetisation(ref, cross):
    """Group D with the Play monetisation and the catalogue weight (`weight_screen`).
    Only catalogue apps that are also on Play have it."""
    p = cross[["trackId", "price_apple", "has_in_app_purchases_google", "contains_ads_google",
               "iap_min_price_google", "iap_max_price_google", "weight_screen"]].rename(columns={
                   "price_apple": "price_us", "has_in_app_purchases_google": "has_iap_google",
                   "contains_ads_google": "has_ads_google", "iap_min_price_google": "iap_min_google",
                   "iap_max_price_google": "iap_max_google"})
    return ref.merge(p, on="trackId", how="inner")


def model_shares(df, by="group", weight=None):
    """Share of each monetisation model per `by` (weighted if `weight` is given), plus n."""
    d = df.dropna(subset=["model"]).copy()
    d["_w"] = d[weight] if weight else 1.0
    t = d.pivot_table(index=by, columns="model", values="_w", aggfunc="sum", fill_value=0)
    t = t.div(t.sum(axis=1), axis=0).reindex(columns=MODELS, fill_value=0)
    t["n"] = d.groupby(by).size()
    return t


# Words that name a billing period: a purchase with one of them is a subscription.
SUB_WORDS = r"week|month|year|annual|quarter|subscri|membership|\btrial\b|\b\d+\s?(?:days?|mo|yr)\b|/mo\b|/yr\b"


def subscription_flags(iap):
    """Per app (Apple page apps only): does any listed in-app purchase look like a subscription?"""
    names = iap["iap_name"].fillna("").str.lower()
    is_sub = names.str.contains(SUB_WORDS, regex=True)
    return is_sub.groupby(iap["trackId"]).any().rename("has_subscription")


# Profile variables (Apple listing, every chart app). log = compared on log(1 + x) because they are skewed.
PROFILE_VARS = {
    "app_age_years": ("years on the store", True),
    "log_ratings": ("number of US ratings (log)", False),
    "rating_10": ("average rating (≥ 10 ratings)", False),
    "days_since_update_us": ("days since last update", True),
    "size_mb": ("app size (MB)", True),
    "n_languages": ("languages", True),
    "n_screenshots_iphone": ("iPhone screenshots", False),
    "description_length": ("description length", True),
    "title_length": ("title length", False),
    "age_rating_num": ("age rating (4+ … 18+)", False),
    "game_center": ("Game Center enabled", False),
}


def add_profile(df, apple, min_ratings=10):
    """Join the listing variables used in the profile (one row per chart app)."""
    cols = ["trackId", "app_age_days_us", "userRatingCount_us", "averageUserRating_us", "days_since_update_us",
            "size_mb", "n_languages", "n_screenshots_iphone", "description_length", "title_length",
            "contentAdvisoryRating", "isGameCenterEnabled", "artistId", "trackName"]
    out = df.merge(apple[cols], on="trackId", how="left")
    out["app_age_years"] = out["app_age_days_us"] / 365.25
    out["log_ratings"] = np.log10(1 + out["userRatingCount_us"].astype(float))
    out["rating_10"] = out["averageUserRating_us"].where(out["userRatingCount_us"].astype(float) >= min_ratings)
    out["age_rating_num"] = out["contentAdvisoryRating"].str.rstrip("+").astype(float)
    out["game_center"] = out["isGameCenterEnabled"].astype(float)
    return out


def within_genre_gap(df, var, g1, g2, log=False, n_boot=500, seed=0):
    """Standardised gap g1 − g2 in `var`, compared inside each genre.

    Values are centred on their genre mean (so genre differences do not count), then the gap of
    the means is divided by the pooled SD: 0.2 small, 0.5 medium, 0.8 large (Cohen's d).
    95 % CI by bootstrapping apps within group.
    """
    d = df[df["group"].isin([g1, g2])].dropna(subset=[var])[["genre", "group", var]].copy()
    x = np.log1p(d[var].astype(float)) if log else d[var].astype(float)
    d["x"] = x - x.groupby(d["genre"]).transform("mean")

    def gap(a, b):
        sd = np.sqrt((a.var() + b.var()) / 2)
        return (a.mean() - b.mean()) / sd if sd > 0 else np.nan

    a, b = d.loc[d.group == g1, "x"].to_numpy(), d.loc[d.group == g2, "x"].to_numpy()
    rng = np.random.default_rng(seed)
    boots = [gap(rng.choice(a, len(a)), rng.choice(b, len(b))) for _ in range(n_boot)]
    lo, hi = np.nanpercentile(boots, [2.5, 97.5])
    return {"gap": gap(a, b), "lo": lo, "hi": hi, f"n_{g1}": len(a), f"n_{g2}": len(b)}


def profile_table(df, g1, g2, variables=PROFILE_VARS):
    rows = {label: within_genre_gap(df, v, g1, g2, log=log) for v, (label, log) in variables.items()}
    return pd.DataFrame(rows).T.sort_values("gap")


# ---------------------------------------------------------------- network (block 4)


def network_measures(similar, apps, page_sample):
    """In-degree and PageRank of every app in the App Store 'You might also like' network.

    `similar`: edges trackId -> similar_trackId (each scraped page lists its similar apps).
    `page_sample`: Series trackId -> page_sample of the scraped pages. `indeg_random` counts only
    the links from randomly sampled pages (random_fill), so it is not driven by which apps we chose
    to scrape.
    """
    import networkx as nx
    G = nx.from_pandas_edgelist(similar, "trackId", "similar_trackId", create_using=nx.DiGraph)
    pr = pd.Series(nx.pagerank(G, alpha=0.85), name="pagerank")
    random_src = similar[similar["trackId"].map(page_sample).eq("random_fill")]
    out = pd.DataFrame(index=pd.Index(apps, name="trackId"))
    out["indeg"] = similar.groupby("similar_trackId").size().reindex(out.index).fillna(0)
    out["indeg_random"] = random_src.groupby("similar_trackId").size().reindex(out.index).fillna(0)
    out["pagerank"] = pr.reindex(out.index).fillna(pr.min())
    out["log_pagerank"] = np.log10(out["pagerank"])
    return out.reset_index()


def mixing(edges, label):
    """Count of links source group -> target group."""
    return pd.crosstab(edges["trackId"].map(label), edges["similar_trackId"].map(label))


def mixing_test(edges, label, genre, n_perm=1000, seed=0):
    """Observed / expected links between groups, expected = group labels shuffled inside each genre
    (so links that stay inside a genre do not count as homophily). Returns ratio and two-sided p."""
    rng = np.random.default_rng(seed)
    obs = mixing(edges, label)
    perms = []
    idx = label.index
    for _ in range(n_perm):
        shuffled = label.groupby(genre.reindex(idx)).transform(lambda s: rng.permutation(s.to_numpy()))
        perms.append(mixing(edges, shuffled).reindex_like(obs).fillna(0).to_numpy())
    perms = np.array(perms)
    exp = perms.mean(axis=0)
    p = ((np.abs(perms - exp) >= np.abs(obs.to_numpy() - exp)).sum(axis=0) + 1) / (n_perm + 1)
    ratio = pd.DataFrame(obs.to_numpy() / exp, index=obs.index, columns=obs.columns)
    return obs, ratio, pd.DataFrame(p, index=obs.index, columns=obs.columns)


# ---------------------------------------------------------------- money by genre (block 5)


def genre_money(prof, catalogue_all, ref_money):
    """One row per genre with the numbers behind the money map.

    - catalogue_apps: estimated apps of the genre in the US App Store (sum of catalogue weights);
    - charging_share: share of catalogue apps (also on Play) with in-app purchases or a price (weighted);
    - grossing_not_free: share of the top-grossing 100 that are not top-free (A / (A + B));
    - entry_ratings: median US ratings of the apps at grossing ranks 76-100 (what it takes to enter);
    - top5_dev_share: share of the top-grossing 100 held by the 5 developers with most apps in it;
    - median_max_iap: median most expensive in-app purchase of the top-grossing apps (Play).
    """
    cat = catalogue_all[catalogue_all["primaryGenreId"].isin(CHART_GENRES)].copy()
    cat["genre"] = cat["primaryGenreId"].map(CHART_GENRES)
    out = pd.DataFrame({"catalogue_apps": cat.groupby("genre")["weight_screen"].sum()})
    r = ref_money.dropna(subset=["model"]).copy()
    r["charges"] = r["model"].isin(["IAP + ads", "IAP only", "Paid download"]).astype(float)
    out["charging_share"] = r.groupby("genre").apply(lambda d: np.average(d["charges"], weights=d["weight_screen"]))
    gross = prof[prof["rank_grossing"].notna()]
    out["grossing_not_free"] = gross.groupby("genre")["group"].apply(lambda s: s.eq("A").mean())
    out["entry_ratings"] = gross[gross["rank_grossing"] > 75].groupby("genre")["userRatingCount_us"].median().astype(float)
    out["top5_dev_share"] = gross.groupby("genre")["artistId"].apply(lambda s: s.value_counts().head(5).sum() / len(s))
    out["median_max_iap"] = gross.groupby("genre")["iap_max_google"].median()
    return out


def show(fig, name=None):
    """Display a plotly figure as embedded HTML (survives notebook export) and, with `name`,
    save it as JSON in output/ so the dashboard can load it with plotly.io.read_json."""
    from IPython.display import HTML, display
    if name:
        OUT.mkdir(exist_ok=True)
        (OUT / f"2.9_{name}.json").write_text(fig.to_json(), encoding="utf-8")   # app names have non-Latin text
    display(HTML(fig.to_html(include_plotlyjs="cdn", full_html=False)))


def coverage_table(df):
    """How many apps of each group have each monetisation variable (non-missing)."""
    cols = ["is_free_us", "has_iap_apple", "has_iap_google", "has_ads_google", "iap_max_google"]
    t = df.groupby("group")[cols].agg(lambda s: s.notna().sum())
    t.insert(0, "apps", df.groupby("group").size())
    t.index = [f"{g} · {GROUPS[g]}" for g in t.index]
    return t
