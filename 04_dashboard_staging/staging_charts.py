"""Streamlit-ready chart builders for the dashboard: each takes its table(s) and the filter values, returns a
plotly figure. They never read files: the dashboard loads the tables with core/data.py and passes them in,
then re-skins with theme.style(fig). Filter values follow core/filters.py ("Both" / "App Store" / "Google Play",
"All genres"); colours mirror core/theme.py (a test keeps them in sync).

Which table goes with which function, and the call that replaces each demo chart, are in README.md.
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go

ALL = "All genres"
# mirror of 04_dashboard/core/theme.py
APPLE, GOOGLE, ACCENT, ORANGE = "#3987e5", "#199e70", "#3987e5", "#d95926"
TEXT, MUTED, BORDER, DIM = "#f0f3f6", "#7d8590", "#2a313c", "#4b5563"
STORE_COLORS = {"App Store": APPLE, "Google Play": GOOGLE}
DASH = dict(color=MUTED, dash="dash", width=1)
NOGRID = dict(gridcolor="rgba(0,0,0,0)")
DEFAULT_VIEW_2_8 = ("users", "2022-2025", "top5")   # mirror of functions_extended.DEFAULT_VIEW (2.8)
# Market page filter labels (04_dashboard/views/market.py) -> 2.8 view keys
VIEW_LENS = {"Users": "users", "Popularity": "popularity"}
VIEW_COHORT = {"All apps": "all", "Launched last 2 years": "2022-2025", "Launched 2016-2019": "2016-2019"}
VIEW_THRESHOLD = {"Top 10 %": "top10", "Top 5 %": "top5", "Top 1 %": "top1"}
MIN_COHORT = 100                                    # 2.8 genres with fewer launches in the cohort are flagged
NEGLECT_COLORS = {"both current": MUTED, "Android neglected": GOOGLE, "iOS neglected": APPLE, "both stale": DIM}


def view_from_filters(lens="Users", cohort="Launched last 2 years", threshold="Top 5 %"):
    """2.8 view (mode, cohort, threshold) from the Market page's filter labels."""
    return VIEW_LENS[lens], VIEW_COHORT[cohort], VIEW_THRESHOLD[threshold]


def _view(genre_map, view):
    m, c, t = view or DEFAULT_VIEW_2_8
    return genre_map[(genre_map["mode"] == m) & (genre_map["cohort"] == c) & (genre_map["threshold"] == t)]


def _stores(store):
    return list(STORE_COLORS) if store in (None, "Both") else [store]


def _note(fig, text):
    fig.add_annotation(text=text, xref="paper", yref="paper", x=0, y=-0.02, xanchor="left", yanchor="top",
                       showarrow=False, font=dict(size=11, color=MUTED), align="left")
    return fig


# ---------------------------------------------------------------- Overview

def concentration_curve(concentration, store="Both"):
    """#1 · Lorenz curve: the bottom x % of apps hold y % of US ratings (App Store) / installs (Google Play)."""
    fig = go.Figure(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="Equal share", hoverinfo="skip", line=DASH))
    for name in _stores(store):
        c = concentration[concentration["store"] == name]
        unit = "ratings" if name == "App Store" else "installs"
        top1 = 1 - float(np.interp(0.99, c["share_apps"], c["share_total"]))
        fig.add_trace(go.Scatter(
            x=c["share_apps"], y=c["share_total"], mode="lines", name=f"{name} · top 1 % hold {top1:.0%} of {unit}",
            line=dict(color=STORE_COLORS[name], width=3),
            hovertemplate="Bottom %{x:.0%} of apps · %{y:.1%} of " + unit + "<extra>" + name + "</extra>"))
    fig.update_layout(xaxis=dict(title="Share of apps (fewest first)", tickformat=".0%"),
                      yaxis=dict(title="Share of ratings / installs", tickformat=".0%"))
    return fig


def top_share_curve(top_share, store="Both", labels=(0.001, 0.01)):
    """#1b · Share of US ratings (App Store) / installs (Google Play) held by the top x % of apps, on a log x axis so
    the top 0.1-10 % (where everything happens) gets the room. Table: output/top_share.csv."""
    t = top_share[top_share["top"] > 0]
    fig = go.Figure()
    for name in _stores(store):
        c = t[t["store"] == name].sort_values("top")
        unit = "ratings" if name == "App Store" else "installs"
        lab = [f"{v:.0%}" if any(np.isclose(x, labels)) else "" for x, v in zip(c["top"], c["share"])]
        fig.add_trace(go.Scatter(
            x=c["top"], y=c["share"], mode="lines+markers+text", name=name, text=lab,
            textposition="top center" if name == "App Store" else "bottom center",
            textfont=dict(size=11, color=STORE_COLORS[name]),
            line=dict(color=STORE_COLORS[name], width=3), marker=dict(size=6),
            hovertemplate="Top %{x:.1%} of apps · %{y:.1%} of " + unit + "<extra>" + name + "</extra>"))
    fig.update_layout(xaxis=dict(title="Top x % of apps (log scale)", type="log", range=[-3.25, 0.1],
                                 tickvals=[0.001, 0.01, 0.1, 1], ticktext=["0.1 %", "1 %", "10 %", "100 %"]),
                      yaxis=dict(title="Share of ratings / installs", tickformat=".0%", range=[0.2, 1.12]))
    return fig


def winners_vs_typical(winners, store="Both", top=12):
    """#6 · How over-represented each genre is among the winners (charts, search, developer, similar) vs the
    catalogue: ratio of shares (1 = same as the catalogue)."""
    w = winners[winners["store"].isin(_stores(store))]
    order = (w.groupby("genre")["catalogue_pct"].mean().sort_values(ascending=False).head(top).index[::-1])
    fig = go.Figure()
    for name in _stores(store):
        s = w[w["store"] == name].set_index("genre").reindex(order)
        fig.add_trace(go.Bar(
            x=s["ratio"], y=s.index, orientation="h", name=name, marker_color=STORE_COLORS[name],
            customdata=s[["winners_pct", "catalogue_pct"]].to_numpy(),
            hovertemplate=("%{y} · %{x:.2f}× · %{customdata[0]:.1f} % of winners vs %{customdata[1]:.1f} % of the "
                           "catalogue<extra>" + name + "</extra>")))
    fig.add_vline(x=1, line=DASH)
    fig.update_layout(barmode="group", xaxis=dict(title="Share among winners ÷ share in the catalogue"), yaxis=NOGRID)
    return fig


def success_by_genre(genre_map, store="Both", genre=ALL, view=None):
    """#29 · Chance of success by genre (share of launches that reach the top of the store) with 95 % CI, for a
    2.8 view (default: users · launched 2022-2025 · top 5 %). App Store sample, so the store filter does not apply;
    the selected genre is highlighted."""
    v = _view(genre_map, view).sort_values("success_rate", ascending=False)
    color = [ACCENT if genre in (ALL, g) else DIM for g in v["genre"]]
    fig = go.Figure(go.Bar(
        x=v["genre"], y=v["success_rate"], marker_color=color,
        error_y=dict(type="data", symmetric=False, array=v["success_hi"] - v["success_rate"],
                     arrayminus=v["success_rate"] - v["success_lo"], color=MUTED, thickness=1),
        customdata=v[["success_lo", "success_hi", "n_cohort"]].to_numpy(),
        hovertemplate=("%{x} · %{y:.1%} of launches reach the top of the store<br>95 % CI %{customdata[0]:.1%}–"
                       "%{customdata[1]:.1%} · %{customdata[2]:,.0f} launches in the cohort<extra></extra>")))
    fig.add_hline(y=float(v["success_rate"].median()), line=DASH, annotation_text="median genre",
                  annotation_position="top right", annotation_font=dict(size=10, color=MUTED))
    fig.update_layout(yaxis=dict(tickformat=".0%", title="Chance of success"),
                      xaxis=dict(NOGRID, tickangle=-40, tickfont=dict(size=10), automargin=True), bargap=0.25)
    return fig


def truly_by_genre(truly, store="Both", genre=ALL):
    """2.2 §9.5 · Share of truly successful apps (top half of the genre in age-corrected reach AND in reliable
    rating, >= 10 ratings) by genre, weighted catalogue; dashed line = the store's overall share.
    ⚠️ Not for comparing genres: the label ranks apps within their own genre, so every genre gets a similar share by
    construction. Use success_by_genre (2.8) to compare genres; this chart only describes the label."""
    t = truly[truly["store"].isin(_stores(store))]
    per = t[t["genre"] != ALL]
    order = per.groupby("genre")["share_truly"].mean().sort_values(ascending=False).index
    fig = go.Figure()
    for name in _stores(store):
        s = per[per["store"] == name].set_index("genre").reindex(order)
        color = [STORE_COLORS[name] if genre in (ALL, g) else DIM for g in s.index]
        fig.add_trace(go.Bar(x=s.index, y=s["share_truly"], name=name, marker_color=color, customdata=np.c_[s["apps"]],
                             hovertemplate="%{x} · %{y:.1%} truly successful · %{customdata[0]:,.0f} apps<extra>"
                                           + name + "</extra>"))
        overall = t[(t["store"] == name) & (t["genre"] == ALL)]["share_truly"]
        if len(overall):
            fig.add_hline(y=float(overall.iloc[0]), line=dict(color=STORE_COLORS[name], dash="dash", width=1))
    fig.update_layout(barmode="group", yaxis=dict(tickformat=".0%", title="Share of truly successful apps"),
                      xaxis=dict(NOGRID, tickangle=-40, tickfont=dict(size=10), automargin=True), bargap=0.25)
    return fig


# ---------------------------------------------------------------- Drivers

def importance_bars(importance, lens="Reach", store="Both", top=10):
    """#7 / #8 · Permutation importance of 2.2's boosting models, for the Drivers page's three outcomes:
    Reach = reach per year without app age (R² lost) · Quality = rating, >= 10 ratings (R² lost) ·
    Truly successful = 2.2 §9.5 label (AUC lost). Models no better than chance (Google Play quality, R² < 0)
    are left out with a note."""
    d = importance[(importance["lens"] == lens) & importance["store"].isin(_stores(store))]
    shown = d[d["shown"]].copy()
    # client-facing scale: the most important variable of each store = 100 (no R² / AUC on screen)
    shown["relative"] = 100 * shown["importance"] / shown.groupby("store")["importance"].transform("max")
    order = shown.groupby("predictor")["relative"].max().sort_values().tail(top).index
    outcome = OUTCOME_WORD.get(lens, lens.lower())
    fig = go.Figure()
    for name in _stores(store):
        s = shown[shown["store"] == name].set_index("predictor").reindex(order)
        if s["relative"].notna().any():
            arrows = [_arrow(v) if pd.notna(r) else "" for v, r in zip(s["direction"], s["relative"])]
            reading = [_reading(p, v, outcome) for p, v in zip(s.index, s["direction"])]
            fig.add_trace(go.Bar(
                x=s["relative"], y=s.index, orientation="h", name=name, marker_color=STORE_COLORS[name],
                text=arrows, textposition="outside", cliponaxis=False, textfont=dict(size=17, color=TEXT),
                customdata=np.array(reading, dtype=object).reshape(-1, 1),
                hovertemplate="%{y} · importance %{x:.0f}/100<br>%{customdata[0]}<extra>" + name + "</extra>"))
    hidden = d.loc[~d["shown"], "store"].unique()
    note = f"↑ more of it goes with more {outcome} · ↓ less of it goes with more {outcome} · – no single direction"
    if len(hidden):
        note += f"<br>Not shown: {', '.join(hidden)} (the model predicts {outcome} no better than chance)."
    _note(fig, note)
    fig.layout.annotations[-1].update(y=-0.13)            # below the axis title, not on the tick labels
    fig.update_layout(barmode="group", xaxis=dict(title="How important (most important = 100)", range=[0, 115]),
                      yaxis=NOGRID, margin=dict(b=90))
    return fig


OUTCOME_WORD = {"Reach": "reach", "Quality": "rating", "Truly successful": "real success"}


def _arrow(direction):
    """Direction of a variable from 2.2's SHAP sign (correlation between the value and its effect, -1 … 1)."""
    if pd.isna(direction) or abs(direction) < 0.2:
        return "–"
    return "↑" if direction > 0 else "↓"


def _reading(predictor, direction, outcome):
    a = _arrow(direction)
    if a == "↑":
        return f"more / larger {predictor} goes with more {outcome}"
    if a == "↓":
        return f"more / larger {predictor} goes with less {outcome}"
    return "no single direction (e.g. depends on which genre)"


def update_cadence(cadence, store="Both"):
    """#17 · Median updates per year by success stratum (E0 = < 10 ratings … E5 = > 10,000); App Store version
    history, so the store filter does not apply."""
    c = cadence.sort_values("rating_stratum")
    labels = [STRATUM_WORDS.get(s, s) for s in c["rating_stratum"]]
    top = float(c["updates_per_year"].max())
    fig = go.Figure(go.Bar(
        x=labels, y=c["updates_per_year"], marker_color=APPLE,
        text=[f"{v:.1f}" for v in c["updates_per_year"]], textposition="outside", cliponaxis=False,
        customdata=c[["capped_share", "apps"]].to_numpy(),
        hovertemplate=("%{x} US ratings · median %{y:.1f} updates a year<br>%{customdata[0]:.0%} fill Apple's "
                       "25-version list · %{customdata[1]} apps<extra></extra>")))
    fig.update_layout(xaxis=dict(NOGRID, title="US ratings of the app"),
                      yaxis=dict(title="Median updates per year", range=[0, top * 1.22]))
    return fig


# the success strata of the App Store sample (01_data_collection, strata.svg), in words
STRATUM_WORDS = {"E0": "none", "E1": "1–9", "E2": "10–99", "E3": "100–999", "E4": "1k–10k", "E5": "10k+"}


def _neglect_rows(groups, genre, threshold):
    """2.7 rows for a genre; genres without enough apps fall back to all genres (the caller adds a note)."""
    t = groups[(groups["genre"] == genre) & (groups["definition"] == threshold)]
    if t.empty:
        return groups[(groups["genre"] == ALL) & (groups["definition"] == threshold)], True
    return t, False


def neglect_slopegraph(groups, genre=ALL, threshold="> 6 months"):
    """#22 · Same apps, two stores: mean iOS → Android rating per maintenance group (2.7)."""
    t, fallback = _neglect_rows(groups, genre, threshold)
    fig = go.Figure()
    for r in t.itertuples():
        few = "" if r.reliable else " (few apps)"
        fig.add_trace(go.Scatter(
            x=["App Store", "Google Play"], y=[r.rating_ios, r.rating_android], mode="lines+markers",
            name=f"{r.group}{few}", opacity=1 if r.reliable else 0.45,
            line=dict(color=NEGLECT_COLORS.get(r.group, MUTED), width=4 if r.group != "both current" else 2.5,
                      dash="solid" if r.reliable else "dot"), marker=dict(size=9),
            hovertemplate=(f"<b>{r.group}</b><br>%{{x}}: %{{y:.2f}}★<br>gap Play − iOS {r.gap_mean:+.2f}★ "
                           f"[{r.gap_ci_low:+.2f}, {r.gap_ci_high:+.2f}] · {r.n:,} apps<extra></extra>")))
    fig.update_layout(yaxis=dict(title="Mean rating (★)"), xaxis=dict(NOGRID, range=[-0.25, 1.25]))
    return _note(fig, f"Not enough {genre} apps: showing all genres") if fallback else fig


def neglect_gap(groups, genre=ALL, threshold="> 6 months"):
    """#21 · Rating gap (Play − iOS) per maintenance group with 95 % CI; dashed line = both stores up to date."""
    t, fallback = _neglect_rows(groups, genre, threshold)
    fig = go.Figure(go.Bar(
        x=t["group"], y=t["gap_mean"], marker_color=[NEGLECT_COLORS.get(g, MUTED) for g in t["group"]],
        marker_opacity=[1 if r else 0.45 for r in t["reliable"]],
        error_y=dict(type="data", symmetric=False, array=t["gap_ci_high"] - t["gap_mean"],
                     arrayminus=t["gap_mean"] - t["gap_ci_low"], color=MUTED, thickness=1),
        customdata=t[["n", "change_vs_baseline"]].to_numpy(),
        hovertemplate="%{x} · gap %{y:+.2f}★ · vs up to date %{customdata[1]:+.2f}★ · %{customdata[0]:,} apps<extra></extra>"))
    base = t.loc[t["group"] == "both current", "gap_mean"]
    if len(base):
        fig.add_hline(y=float(base.iloc[0]), line=DASH, annotation_text="both up to date",
                      annotation_position="bottom right", annotation_font=dict(size=10, color=MUTED))
    fig.update_layout(yaxis=dict(title="Play rating − iOS rating (★)"), xaxis=NOGRID)
    return _note(fig, f"Not enough {genre} apps: showing all genres") if fallback else fig


def neglect_cost(groups, genre=ALL, threshold="> 6 months"):
    """#21 redone for clients · How much rating the neglected store loses, compared with keeping both stores up to
    date (2.7's change in the Play − iOS gap vs "both current", 95 % CI). Android neglected: the change itself
    (Play falls); iOS neglected: its sign flipped (the iOS rating is the one that falls)."""
    t, fallback = _neglect_rows(groups, genre, threshold)
    rows = []
    for group, store, sign, label in [("Android neglected", "Google Play", 1, "Google Play not updated"),
                                      ("iOS neglected", "App Store", -1, "App Store not updated")]:
        r = t[t["group"] == group]
        if r.empty:
            continue
        r = r.iloc[0]
        lo, hi = sorted([sign * r["change_ci_low"], sign * r["change_ci_high"]])
        rows.append(dict(label=label, store=store, value=sign * r["change_vs_baseline"], lo=lo, hi=hi, n=int(r["n"]),
                         reliable=bool(r["reliable"])))
    v = pd.DataFrame(rows)
    fig = go.Figure(go.Bar(
        x=v["label"], y=v["value"], marker_color=[STORE_COLORS[s] for s in v["store"]],
        marker_opacity=[1 if r else 0.45 for r in v["reliable"]],
        text=[f"{x:+.2f}★" for x in v["value"]], textposition="inside", insidetextanchor="end",
        textfont=dict(color=TEXT, size=13),
        error_y=dict(type="data", symmetric=False, array=v["hi"] - v["value"], arrayminus=v["value"] - v["lo"],
                     color=MUTED, thickness=1),
        customdata=v[["n", "lo", "hi"]].to_numpy(),
        hovertemplate=("<b>%{x}</b> for " + threshold + "<br>"
                       "Rating vs its other store: <b>%{y:+.2f}★</b><br>"
                       "(vs keeping both up to date)<br>"
                       "95 % range %{customdata[1]:+.2f} to %{customdata[2]:+.2f}★<br>"
                       "%{customdata[0]:,} apps"
                       "<extra></extra>")))
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    low = float(min(v["lo"].min(), 0))
    fig.update_layout(yaxis=dict(title="Rating of the neglected store (★)", range=[low * 1.35, 0.08]), xaxis=NOGRID)
    return _note(fig, f"Not enough {genre} apps: showing all genres") if fallback else fig


def rating_complaints(complaints):
    """#15 · Review topics that separate high-rated (>= 4.5★) from low-rated (< 4.0★) Play apps: topic share in
    high-rated minus low-rated apps, in percentage points (2.3)."""
    c = complaints.sort_values("difference")
    fig = go.Figure(go.Bar(
        x=c["difference"] * 100, y=c["topic"], orientation="h",
        marker_color=[ORANGE if v < 0 else "#9085e9" for v in c["difference"]],  # not ACCENT: blue = App Store
        customdata=(c[["share_low_rated", "share_high_rated"]] * 100).to_numpy(),
        hovertemplate=("%{y} · %{customdata[0]:.1f} % of reviews of low-rated apps vs %{customdata[1]:.1f} % of "
                       "high-rated<extra></extra>")))
    fig.add_vline(x=0, line=dict(color=MUTED, width=1))
    fig.update_layout(xaxis=dict(title="% of reviews in high-rated (≥ 4.5★) − low-rated (< 4★) apps<br>"
                                       "← More in low-rated  · More in high-rated →"),
                      yaxis=NOGRID)
    return fig


# ---------------------------------------------------------------- Market

def opportunity_map(genre_map, genre=ALL, view=None):
    """#31 simplified · x active apps (log), y chance of success, bubble = demand per active app; dashed medians.
    The quality bar and the other measures move to the hover; genres with < 100 launches in the cohort are hollow.
    `view` = 2.8 view, e.g. view_from_filters(lens, cohort, threshold) from the Market page filters."""
    v = _view(genre_map, view).dropna(subset=["supply_active", "success_rate"])
    size = 14 + 46 * np.sqrt(v["demand_per_active_app"] / v["demand_per_active_app"].max())
    few = v["n_cohort"] < MIN_COHORT
    color = [ACCENT if genre in (ALL, g) else DIM for g in v["genre"]]
    fig = go.Figure(go.Scatter(
        x=v["supply_active"], y=v["success_rate"], mode="markers+text", text=v["genre"], textposition="top center",
        textfont=dict(size=10),
        marker=dict(size=size, sizemode="diameter", color=[("rgba(0,0,0,0)" if f else col) for f, col in zip(few, color)],
                    line=dict(color=color, width=1.5), opacity=0.85),
        customdata=v[["quadrant", "n_cohort", "demand_per_active_app", "quality_bar", "concentration",
                      "success_lo", "success_hi"]].to_numpy(),
        hovertemplate=("<b>%{text}</b> · %{customdata[0]}<br>chance of success %{y:.1%} [%{customdata[5]:.1%}, "
                       "%{customdata[6]:.1%}]<br>active apps %{x:,.0f} · demand per active app %{customdata[2]:,.0f}<br>"
                       "quality bar %{customdata[3]:.2f}★ · top-1 % concentration %{customdata[4]:.0%}<br>"
                       "%{customdata[1]:,.0f} launches in the cohort<extra></extra>")))
    fig.add_vline(x=float(v["supply_active"].median()), line=DASH)
    fig.add_hline(y=float(v["success_rate"].median()), line=DASH)
    for x, y, xa, ya, name in ((0.01, 0.99, "left", "top", "BLUE OCEAN"), (0.99, 0.99, "right", "top", "BATTLEFIELD"),
                               (0.01, 0.01, "left", "bottom", "NICHE"), (0.99, 0.01, "right", "bottom", "SATURATED")):
        fig.add_annotation(x=x, y=y, xref="paper", yref="paper", text=name, showarrow=False, xanchor=xa, yanchor=ya,
                           font=dict(size=10, color=MUTED))
    fig.update_layout(xaxis=dict(type="log", title="Active apps (updated in the last 12 months, log scale)"),
                      yaxis=dict(tickformat=".0%", title="Chance of success"), showlegend=False)
    return _note(fig, "Bubble = demand per active app · hollow = fewer than 100 launches (uncertain)")


def store_gap_by_genre(gap, genre=ALL, only_robust=False, top_android=0):
    """#63 · Where the same apps do relatively better: Android percentile − iOS percentile by genre (median, 95 %
    CI, 2.10). Solid = robust (holds with random apps only); faded = not robust. `only_robust`: keep the robust
    genres plus the filtered one (so every label fits in a half-width card). `top_android`: also keep the n
    genres with the largest Android lead (robust or faded), so the Android side is not empty."""
    g = gap.sort_values("median_gap")
    if only_robust:
        keep = g["robust"] | (g["genre"] == genre)
        if top_android:
            keep |= g["genre"].isin(g[g["median_gap"] > 0].nlargest(top_android, "median_gap")["genre"])
        g = g[keep]
    base = [GOOGLE if v > 0 else APPLE for v in g["median_gap"]]
    color = [c if genre in (ALL, n) else DIM for c, n in zip(base, g["genre"])]
    fig = go.Figure(go.Bar(
        x=g["median_gap"], y=g["genre"], orientation="h", marker_color=color,
        marker_opacity=[1 if r else 0.4 for r in g["robust"]],
        error_x=dict(type="data", symmetric=False, array=g["ci_high"] - g["median_gap"],
                     arrayminus=g["median_gap"] - g["ci_low"], color=MUTED, thickness=1),
        customdata=np.c_[g["n"], g["median_gap_random"].fillna(np.nan), g["robust"].map({True: "yes", False: "no"})],
        hovertemplate=("%{y} · median %{x:+.1f} points · %{customdata[0]} apps<br>random apps only: "
                       "%{customdata[1]:+.1f} · robust: %{customdata[2]}<extra></extra>")))
    fig.add_vline(x=0, line=dict(color=MUTED, width=1))
    fig.update_layout(xaxis=dict(title="← stronger on iOS · percentile gap · stronger on Android →"), yaxis=NOGRID)
    return _note(fig, "Faded = does not hold with random apps only · \"Android\" partly means \"outside the US\" "
                      "(Play counts global ratings)")


# ---------------------------------------------------------------- Simulator

def store_fit(gap, genre_x_iap, genre_x_video, genre, iap=False, video=False):
    """'Better on iOS or Android?' for the user's app, looked up in 2.10's tables (no model): the genre's median
    gap with CI, and the median gap of the genre's apps with the same in-app purchases / promo video choice."""
    rows = []
    g = gap.set_index("genre")
    if genre in g.index:
        r = g.loc[genre]
        rows.append((f"{genre}: all apps", r["median_gap"], r["ci_low"], r["ci_high"]))
    for table, flag, label in ((genre_x_iap, iap, "in-app purchases"), (genre_x_video, video, "promo video")):
        t = table.set_index("genre")
        col = "Yes" if flag else "No"
        if genre in t.index and col in t and pd.notna(t.loc[genre, col]):
            rows.append((f"{genre}, {'with' if flag else 'without'} {label}", t.loc[genre, col], np.nan, np.nan))
    if not rows:
        fig = go.Figure()
        fig.add_annotation(text="Not enough apps in this genre", showarrow=False, font=dict(color=MUTED))
        return fig
    labels, med, lo, hi = zip(*rows)
    med, lo, hi = np.array(med, float), np.array(lo, float), np.array(hi, float)
    fig = go.Figure(go.Bar(
        x=med, y=list(labels), orientation="h", marker_color=[GOOGLE if v > 0 else APPLE for v in med],
        error_x=dict(type="data", symmetric=False, array=np.nan_to_num(hi - med), arrayminus=np.nan_to_num(med - lo),
                     color=MUTED, thickness=1, visible=bool(np.isfinite(lo).any())),
        hovertemplate="%{y} · median %{x:+.1f} percentile points<extra></extra>"))
    fig.add_vline(x=0, line=dict(color=MUTED, width=1))
    fig.update_layout(xaxis=dict(title="← iOS · percentile gap · Android →"), yaxis=dict(NOGRID, autorange="reversed"))
    return fig
