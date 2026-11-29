"""Helper functions for the phase 2 graph analysis (imported by 2.2_graph_analysis.ipynb).

Groups
  setup        CONFIG, setup(), save()
  statistics   rho(), r2()
  success      age_adjust(), top10_label()
  graphs       knn_graph(), concentration(), label_assortativity(), community_profile_drivers()
  drawing      community_graph(), ego_networks()        (static matplotlib, for the report)
  play data    installs_from_label()
  summaries    name_by_traits(), decile_table()
  interactive  fmt_count(), top_shares(), community_quotient(), plotly_network(), plotly_ego_selector(),
               save_html(), export()                    (plotly: hover a node to read its data)
"""
import re
import time
from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

# ------------------------------------------------------------------ setup
CONFIG = {
    "OUT": Path(__file__).resolve().parent / "output",  # figures, CSV, results.json
    "SEED": 42,            # same seed -> same communities and permutations every run
    "K": 10,               # neighbours per app in the kNN graphs
    "MIN_AGE_DAYS": 180,   # apps younger than this get no success label (too new to judge)
    "N_PERM": 300,         # permutations in the concentration test
    "MIN_RATINGS": 10,     # team rule: measurable quality only with >= 10 ratings (both stores)
}
RNG = np.random.default_rng(CONFIG["SEED"])


def setup(**values):
    """Change any CONFIG value (e.g. setup(K=20)) and reset the random generator."""
    global RNG
    CONFIG.update(values)
    CONFIG["OUT"] = Path(CONFIG["OUT"])
    CONFIG["OUT"].mkdir(parents=True, exist_ok=True)
    RNG = np.random.default_rng(CONFIG["SEED"])
    return CONFIG


def save(fig, name):
    """Save a figure in OUT. Retries because OneDrive sometimes locks a file for a moment."""
    CONFIG["OUT"].mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    for _ in range(5):
        try:
            fig.savefig(CONFIG["OUT"] / name, dpi=150)
            return
        except OSError:
            time.sleep(1.5)


# ------------------------------------------------------------------ statistics
def r2(x):
    """Round to 2 decimals for the results file (None if missing)."""
    return None if x is None or pd.isna(x) else round(float(x), 2)


def rho(x, y):
    """Spearman correlation (rho, p-value, n) on the rows where both values are known.

    Spearman uses ranks, so it works with skewed data (ratings, installs) and outliers."""
    x = pd.to_numeric(pd.Series(x).reset_index(drop=True), errors="coerce")
    y = pd.to_numeric(pd.Series(y).reset_index(drop=True), errors="coerce")
    m = x.notna() & y.notna()
    if m.sum() < 10:
        return np.nan, np.nan, int(m.sum())
    r, p = spearmanr(x[m], y[m])
    return r, p, int(m.sum())


# ------------------------------------------------------------------ success
def age_adjust(y, age_days, genre, fit_mask):
    """Success corrected for app age: residual of  y ~ log(1+age) + log(1+age)^2 + genre.

    y        log ratings (Apple) or log installs (Play)
    fit_mask rows used to learn what is "normal" (random sample only, not the chart winners)
    Returns (residual series, R^2). Positive = more reach than expected for its age and genre."""
    la = np.log1p(age_days.where(age_days >= 0))
    levels = sorted(genre[fit_mask].dropna().unique())

    def design(rows):
        d = pd.get_dummies(pd.Categorical(genre[rows], categories=levels), drop_first=True).to_numpy(float)
        return np.column_stack([np.ones(rows.sum()), la[rows], la[rows] ** 2, d])

    fit = fit_mask & la.notna() & y.notna()
    beta = np.linalg.lstsq(design(fit), y[fit].to_numpy(float), rcond=None)[0]
    rows = la.notna() & y.notna()
    out = pd.Series(np.nan, index=y.index)
    out[rows] = y[rows].to_numpy(float) - design(rows) @ beta
    resid = y[fit].to_numpy(float) - design(fit) @ beta
    return out, 1 - resid.var() / y[fit].var()


def top10_label(score, genre, age_days):
    """1 = top 10 % of `score` within its genre, 0 = rest, NaN = younger than MIN_AGE_DAYS or no score."""
    ok = score.notna() & (age_days >= CONFIG["MIN_AGE_DAYS"])
    lab = pd.Series(np.nan, index=score.index)
    lab[ok] = score[ok].groupby(genre[ok]).transform(lambda s: s >= s.quantile(.9)).astype(float)
    return lab


# ------------------------------------------------------------------ graphs
def feature_matrix(df, features):
    """Predictor matrix for a kNN graph. `features` = {column: "log" or ""}; booleans become 0/1."""
    return pd.DataFrame({c: (np.log1p(df[c].astype(float)) if t == "log" else df[c].astype(float))
                         for c, t in features.items()})


def knn_graph(X, ids):
    """kNN graph + Louvain communities.

    1. Standardise every column (mean 0, sd 1) so no variable dominates the distance.
    2. Link each app to its K nearest apps (Euclidean distance).
    3. Louvain: split the graph into communities (many links inside, few outside).
    Returns (graph, communities sorted by size, {node: community id})."""
    Xs = StandardScaler().fit_transform(X)
    _, idx = NearestNeighbors(n_neighbors=CONFIG["K"] + 1).fit(Xs).kneighbors(Xs)
    g = nx.Graph()
    g.add_nodes_from(ids)
    g.add_edges_from((ids[i], ids[j]) for i in range(len(ids)) for j in idx[i, 1:])
    comms = sorted(nx.community.louvain_communities(g, seed=CONFIG["SEED"]), key=len, reverse=True)
    return g, comms, {n: i for i, c in enumerate(comms) for n in c}


def concentration(comm, label, min_size=100):
    """Is success concentrated in some communities? Permutation test.

    Statistic: size-weighted variance of the success share across communities (>= min_size apps).
    Null: shuffle the 0/1 labels N_PERM times. p = share of shuffles at least as uneven as reality."""
    m = label.notna().to_numpy()
    c, y = comm.to_numpy()[m].astype(int), label.to_numpy()[m].astype(float)
    k = c.max() + 1
    sizes = np.bincount(c, minlength=k)
    big = sizes >= min_size

    def spread(yy):
        share = np.bincount(c, weights=yy, minlength=k)[big] / sizes[big]
        return np.average((share - yy.mean()) ** 2, weights=sizes[big])

    obs = spread(y)
    perm = np.array([spread(RNG.permutation(y)) for _ in range(CONFIG["N_PERM"])])
    share = np.bincount(c, weights=y, minlength=k)[big] / sizes[big]
    p = (perm >= obs).mean()
    return {"min_pct": round(100 * share.min()), "max_pct": round(100 * share.max()),
            "mean_pct": round(100 * y.mean(), 1), "perm_p": float(p),
            "perm_p_text": f"< {1 / CONFIG['N_PERM']:.3f}" if p == 0 else f"{p:.3f}"}


def label_assortativity(g, label):
    """Do successful apps link to successful apps? (-1 avoid each other, 0 random, 1 always together)."""
    lab = label.dropna()
    sub = g.subgraph(lab.index)
    nx.set_node_attributes(sub, lab.astype(int).to_dict(), "s")
    return nx.attribute_assortativity_coefficient(sub, "s")


def community_profile_drivers(profile, features, outcomes):
    """Spearman between each community feature (median / share) and each community success share."""
    rows = []
    for f in features:
        row = {"feature": f}
        for o in outcomes:
            r, p, _ = rho(profile[f], profile[o])
            row[f"rho_{o}"], row[f"p_{o}"] = r2(r), (None if pd.isna(p) else round(p, 3))
        rows.append(row)
    return pd.DataFrame(rows).set_index("feature")


# ------------------------------------------------------------------ drawing
def community_graph(g, cid, colour, title, cbar, labels=None, ax=None, min_size=100):
    """Draw a graph of communities: node = community (size = apps), colour = `colour[community]`,
    edge width = links between the two communities (only the stronger half is drawn)."""
    q = nx.Graph()
    q.add_nodes_from(set(cid.values()))
    for u, v in g.edges():
        a, b = cid[u], cid[v]
        if a != b:
            q.add_edge(a, b, weight=q[a][b]["weight"] + 1 if q.has_edge(a, b) else 1)
    sizes = pd.Series(cid).value_counts()
    q = q.subgraph([n for n in q if sizes[n] >= min_size]).copy()
    if q.number_of_edges():
        thr = np.quantile([d["weight"] for *_, d in q.edges(data=True)], .5)
        q.remove_edges_from([(u, v) for u, v, d in q.edges(data=True) if d["weight"] < thr])
    if ax is None:
        _, ax = plt.subplots(figsize=(9, 8))
    pos = nx.spring_layout(q, seed=CONFIG["SEED"], weight="weight", k=1.3)
    w = np.array([q[u][v]["weight"] for u, v in q.edges()] or [1])
    nx.draw_networkx_edges(q, pos, ax=ax, width=0.4 + 5 * w / w.max(), alpha=.3)
    vals = [colour.get(n, np.nan) for n in q]
    sc = nx.draw_networkx_nodes(q, pos, ax=ax, node_size=[sizes[n] / 4 for n in q], node_color=vals,
                                cmap="RdYlGn", vmin=np.nanmin(vals), vmax=np.nanmax(vals))
    nx.draw_networkx_labels(q, pos, ax=ax, font_size=7, labels={n: (labels or {}).get(n, f"C{n}") for n in q})
    plt.colorbar(sc, ax=ax, label=cbar, shrink=.8)
    ax.set_title(title, fontsize=10)
    ax.axis("off")
    return ax


def ego_networks(G, centres, value, names, counts, title):
    """Draw one ego network per centre app: the app (red border) and the apps it recommends.
    value = node colour (e.g. log ratings), names / counts = labels."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 11))
    for ax, t in zip(axes.flat, centres):
        ego = nx.ego_graph(G, t).to_undirected()
        p = nx.spring_layout(ego, seed=CONFIG["SEED"])
        vals = [value.get(n, np.nan) for n in ego]
        nx.draw_networkx_edges(ego, p, ax=ax, alpha=.4)
        nx.draw_networkx_nodes(ego, p, ax=ax, node_size=[700 if n == t else 250 for n in ego],
                               node_color=[v if v == v else 0 for v in vals], cmap="viridis", vmin=0, vmax=16,
                               edgecolors=["red" if n == t else "none" for n in ego], linewidths=2)
        lab = {n: str(names.get(n, "?"))[:18] + (f"\n{int(counts[n]):,} ratings" if pd.notna(counts.get(n, np.nan))
                                                  else "\n(no data)") for n in ego}
        nx.draw_networkx_labels(ego, p, labels=lab, ax=ax, font_size=6)
        ax.set_title(f"'{str(names.get(t, t))[:32]}'", fontsize=9)
        ax.axis("off")
    fig.suptitle(title)
    return fig


# ------------------------------------------------------------------ play data
def installs_from_label(s):
    """Play installs bucket '1,000,000+' -> 1000000 (lower bound of the bucket)."""
    if pd.isna(s):
        return np.nan
    d = re.sub(r"[^0-9]", "", str(s))
    return float(d) if d else np.nan


# ------------------------------------------------------------------ naming and summaries
def name_by_traits(profile, traits, k=2):
    """Describe each community by its k most distinctive traits.

    profile: one row per community, one column per trait (median or share).
    traits:  {column: (text if higher than the other communities, text if lower)}.
    A trait is distinctive when it is far from the average community (z-score)."""
    t = profile[list(traits)].astype(float)
    z = (t - t.mean()) / t.std(ddof=0).replace(0, np.nan)
    out = {}
    for c, row in z.iterrows():
        top = row.abs().sort_values(ascending=False).dropna().index[:k]
        out[c] = " + ".join(traits[f][0] if row[f] > 0 else traits[f][1] for f in top)
    return pd.Series(out)


def decile_table(x, y, q=10):
    """Split apps into q groups by x (e.g. PageRank) and give the median y of each group."""
    d = pd.DataFrame({"x": pd.to_numeric(pd.Series(x), errors="coerce").to_numpy(),
                      "y": pd.to_numeric(pd.Series(y), errors="coerce").to_numpy()}).dropna()
    d["group"] = pd.qcut(d["x"].rank(method="first"), q, labels=range(1, q + 1))
    return d.groupby("group", observed=True).agg(n=("y", "size"), median_y=("y", "median"), x_min=("x", "min"))


# ------------------------------------------------------------------ interactive (plotly)
# Same idea as the folium tooltips of the visualization lab: hover a node to read its information,
# zoom and pan to separate crowded nodes. Figures are also saved as .html in OUT.
LOG10_TICKS = {"tickvals": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
               "ticktext": ["1", "10", "100", "1K", "10K", "100K", "1M", "10M", "100M", "1B"]}


def fmt_count(x):
    """12345 -> '12.3K', 2500000 -> '2.5M' (for hover text)."""
    if x is None or pd.isna(x):
        return "no data"
    x = float(x)
    for div, suf in [(1e9, "B"), (1e6, "M"), (1e3, "K")]:
        if abs(x) >= div:
            return f"{x / div:.1f}{suf}"
    return f"{x:.0f}"


def top_shares(values, k=3):
    """'Productivity 61% · Tools 18% · Business 7%': the k most frequent values and their share."""
    s = pd.Series(values).dropna()
    if s.empty:
        return "unknown"
    vc = s.value_counts(normalize=True).head(k)
    return " · ".join(f"{name} {share:.0%}" for name, share in vc.items())


def community_quotient(g, cid, min_size=100):
    """Graph of communities: node = community (attribute n = apps), edge weight = links between them."""
    q = nx.Graph()
    sizes = pd.Series(cid).value_counts()
    q.add_nodes_from((c, {"n": int(sizes[c])}) for c in sizes.index if sizes[c] >= min_size)
    for u, v in g.edges():
        a, b = cid[u], cid[v]
        if a != b and a in q and b in q:
            q.add_edge(a, b, weight=q[a][b]["weight"] + 1 if q.has_edge(a, b) else 1)
    return q


def _edge_traces(G, pos, n_bins=3, color="#9aa5b1"):
    """Edges as up to n_bins line traces (thicker = heavier links), one trace per weight band."""
    import plotly.graph_objects as go
    edges = [(u, v, d.get("weight", 1)) for u, v, d in G.edges(data=True) if u in pos and v in pos]
    if not edges:
        return []
    w = np.array([e[2] for e in edges], float)
    cuts = np.quantile(w, np.linspace(0, 1, n_bins + 1)[1:-1]) if w.max() > w.min() else []
    band = np.searchsorted(cuts, w, side="right")
    traces = []
    for b in sorted(set(band)):
        xs, ys = [], []
        for (u, v, _), bb in zip(edges, band):
            if bb == b:
                xs += [pos[u][0], pos[v][0], None]
                ys += [pos[u][1], pos[v][1], None]
        traces.append(go.Scatter(x=xs, y=ys, mode="lines", hoverinfo="skip", showlegend=False,
                                 line={"width": 0.6 + 2.2 * b, "color": color}, opacity=.5))
    return traces


def plotly_network(G, pos, nodes, color, size, hover, title, colorbar="", label=None,
                   highlight=None, colorscale="RdYlGn", log_ticks=False, size_scale=40):
    """Interactive graph (hover a node to see its data).

    nodes      DataFrame indexed by node id with the columns below
    color      column for the node colour; size = column for the node size (scaled up to size_scale px)
    hover      columns shown when hovering a node (like the folium tooltip of the lab)
    label      column written next to each node (keep it short) or None
    highlight  node ids drawn with a black star and always labelled (e.g. the top PageRank app)
    log_ticks  the colour column is log10(count): the colour bar shows 1, 10, 100, 1K…"""
    import plotly.graph_objects as go
    nodes = nodes.loc[[n for n in nodes.index if n in pos]]
    sz = nodes[size].astype(float)
    sz = 8 + size_scale * np.sqrt((sz - sz.min()) / (sz.max() - sz.min() + 1e-9))
    hov = nodes[hover].astype(str).apply(lambda r: "<br>".join(f"<b>{c}</b>: {v}" for c, v in r.items()), axis=1)
    cbar = {"title": colorbar, **(LOG10_TICKS if log_ticks else {})}
    known = nodes[color].notna()
    traces = _edge_traces(G, pos)
    if (~known).any():  # nodes without data: grey, drawn below the coloured ones
        traces.append(go.Scatter(
            x=[pos[n][0] for n in nodes.index[~known]], y=[pos[n][1] for n in nodes.index[~known]],
            mode="markers", marker={"size": sz[~known], "color": "#d0d5dc", "line": {"width": .5, "color": "#888"}},
            customdata=hov[~known], hovertemplate="%{customdata}<extra></extra>", name="no data"))
    traces.append(go.Scatter(
        x=[pos[n][0] for n in nodes.index[known]], y=[pos[n][1] for n in nodes.index[known]],
        mode="markers+text" if label else "markers",
        text=nodes.loc[known, label] if label else None, textposition="top center", textfont={"size": 10},
        customdata=hov[known], hovertemplate="%{customdata}<extra></extra>",
        marker={"size": sz[known], "color": nodes.loc[known, color], "colorscale": colorscale, "showscale": True,
                "colorbar": cbar, "line": {"width": .8, "color": "#555"}}, showlegend=False))
    if highlight:
        h = [n for n in highlight if n in nodes.index]
        traces.append(go.Scatter(
            x=[pos[n][0] for n in h], y=[pos[n][1] for n in h], mode="markers+text",
            text=[f"<b>{nodes.at[n, label] if label else n}</b>" for n in h], textposition="bottom center",
            customdata=hov[h], hovertemplate="%{customdata}<extra></extra>",
            marker={"symbol": "star", "size": sz[h] + 14, "color": "rgba(0,0,0,0)",
                    "line": {"width": 2.5, "color": "black"}}, name="highlighted"))
    fig = go.Figure(traces)
    fig.update_layout(title=title, template="plotly_white", height=650, hovermode="closest",
                      xaxis={"visible": False}, yaxis={"visible": False, "scaleanchor": "x"},
                      legend={"orientation": "h", "y": -0.02}, margin={"l": 10, "r": 10, "t": 70, "b": 10})
    return fig


def plotly_ego_selector(G, centres, nodes, color, hover, title, colorbar="", log_ticks=True):
    """One ego network per centre app with a dropdown to switch between them.

    nodes needs the columns `color`, `hover`, plus "_size" (node size), "_label" (short name) and "name".
    Centre = red star; grey = no data."""
    import plotly.graph_objects as go
    fig, spans = go.Figure(), []
    for t in centres:
        ego = nx.ego_graph(G, t).to_undirected()
        pos = nx.spring_layout(ego, seed=CONFIG["SEED"])
        part = plotly_network(ego, pos, nodes.reindex(list(ego)), color, "_size", hover, "", colorbar,
                              label="_label", colorscale="Viridis", log_ticks=log_ticks, size_scale=18)
        start = len(fig.data)
        for tr in part.data:
            fig.add_trace(tr)
        fig.add_trace(go.Scatter(x=[pos[t][0]], y=[pos[t][1]], mode="markers", hoverinfo="skip", showlegend=False,
                                 marker={"symbol": "star", "size": 36, "color": "rgba(0,0,0,0)",
                                         "line": {"width": 3, "color": "red"}}))
        spans.append((start, len(fig.data)))
    n = len(fig.data)
    buttons = [{"label": str(nodes.at[t, "_label"])[:30], "method": "update",
                "args": [{"visible": [a <= i < b for i in range(n)]},
                         {"title": f"{title}<br><sup>centre: {nodes.at[t, 'name']}</sup>"}]}
               for (a, b), t in zip(spans, centres)]
    for i, tr in enumerate(fig.data):
        tr.visible = spans[0][0] <= i < spans[0][1]
    fig.update_layout(updatemenus=[{"buttons": buttons, "x": 0, "y": 1.13, "xanchor": "left", "direction": "down"}],
                      title=f"{title}<br><sup>centre: {nodes.at[centres[0], 'name']}</sup>", template="plotly_white",
                      height=650, xaxis={"visible": False}, yaxis={"visible": False, "scaleanchor": "x"},
                      margin={"l": 10, "r": 10, "t": 100, "b": 10}, showlegend=False)
    return fig


def save_html(fig, name):
    """Save an interactive figure as a standalone .html in OUT (opens in any browser)."""
    CONFIG["OUT"].mkdir(parents=True, exist_ok=True)
    fig.write_html(CONFIG["OUT"] / name, include_plotlyjs="cdn")


def export(fig, name):
    """Save an interactive figure as HTML (open it in a browser) and as JSON (used by the results page)."""
    for sub in ("interactive", "web"):
        (CONFIG["OUT"] / sub).mkdir(parents=True, exist_ok=True)
    fig.write_html(CONFIG["OUT"] / "interactive" / f"{name}.html", include_plotlyjs="cdn")
    (CONFIG["OUT"] / "web" / f"{name}.json").write_text(fig.to_json(), encoding="utf-8")
    return fig


def circle_map(q, info, color, hover, title, colorbar="", label="label", keep_edges=0.3, edge_text=None,
               colorscale="RdYlGn", highlight=None, arrow_dir=None):
    """Readable graph of communities: nodes on a circle ordered by `color` (best at the top, clockwise),
    only the strongest `keep_edges` share of edges, edge width = weight, and hover on each edge
    (a dot at its middle) with `edge_text(a, b, weight)`.

    Use it instead of a force layout when nodes overlap: on a circle no node hides another and
    every edge is visible. arrow_dir(a, b, weight) may return (from, to) to draw an arrow on that edge
    (e.g. when most recommendations go one way), or None for no arrow."""
    import plotly.graph_objects as go
    info = info.loc[[c for c in info.index if c in q]]
    order = info[color].sort_values(ascending=False).index
    # 320-degree arc: the best community sits at the top and the worst ends before reaching it again
    ang = np.pi / 2 - np.radians(320) * np.arange(len(order)) / max(len(order) - 1, 1)
    pos = {c: (np.cos(a), np.sin(a)) for c, a in zip(order, ang)}
    edges = sorted(((u, v, d["weight"]) for u, v, d in q.edges(data=True) if u in pos and v in pos),
                   key=lambda e: -e[2])
    edges = edges[:max(1, int(len(edges) * keep_edges))]
    wmax = max(e[2] for e in edges)
    traces, mx, my, mt = [], [], [], []
    for u, v, w in edges:
        traces.append(go.Scatter(x=[pos[u][0], pos[v][0]], y=[pos[u][1], pos[v][1]], mode="lines", hoverinfo="skip",
                                 line={"width": 0.8 + 6 * w / wmax, "color": "rgba(90,104,120,0.45)"}, showlegend=False))
        mx.append((pos[u][0] + pos[v][0]) / 2)
        my.append((pos[u][1] + pos[v][1]) / 2)
        mt.append(edge_text(u, v, w) if edge_text else f"{w} links")
    traces.append(go.Scatter(x=mx, y=my, mode="markers", marker={"size": 9, "color": "rgba(90,104,120,0.25)"},
                             hovertext=mt, hoverinfo="text", showlegend=False))
    sz = info["n"].astype(float)
    sz = 16 + 34 * np.sqrt(sz / sz.max())
    hov = info[hover].astype(str).apply(lambda r: "<br>".join(f"<b>{c}</b>: {v}" for c, v in r.items()), axis=1)
    lx = [1.13 * pos[c][0] for c in order]
    ly = [1.13 * pos[c][1] for c in order]
    side = ["middle right" if x > 0.15 else "middle left" if x < -0.15 else ("top center" if y > 0 else "bottom center")
            for x, y in zip(lx, ly)]
    traces.append(go.Scatter(x=[pos[c][0] for c in order], y=[pos[c][1] for c in order], mode="markers",
                             marker={"size": sz[order], "color": info.loc[order, color], "colorscale": colorscale,
                                     "showscale": True, "colorbar": {"title": colorbar, "thickness": 12},
                                     "line": {"width": [3 if highlight and c in highlight else 1 for c in order],
                                              "color": ["black" if highlight and c in highlight else "#555" for c in order]}},
                             hovertext=hov[order], hoverinfo="text", showlegend=False))
    traces.append(go.Scatter(x=lx, y=ly, mode="text", text=info.loc[order, label], textposition=side, textfont={"size": 10},
                             hoverinfo="skip", showlegend=False))
    fig = go.Figure(traces)
    if arrow_dir:
        arrows = [arrow_dir(u, v, w) for u, v, w in edges]
        add_arrows(fig, pos, [a for a in arrows if a], shorten=0.12, color="rgba(60,70,85,0.75)", width=1.6)
    fig.update_layout(title=title, template="plotly_white", height=720, hovermode="closest",
                      xaxis={"visible": False, "range": [-2.3, 2.3]},
                      yaxis={"visible": False, "range": [-1.35, 1.35]},
                      margin={"l": 10, "r": 10, "t": 80, "b": 10}, hoverlabel={"align": "left"})
    return fig


def show(fig, height=None):
    """Show an interactive figure in a way that survives exporting the notebook (File > Export as HTML,
    nbconvert, VS Code): the figure is embedded as plain HTML + JavaScript that loads plotly.js from its CDN.

    Why not fig.show(): the default Jupyter renderer leaves exported notebooks blank, and the exported page
    loads require.js, which makes plotly.js register as an AMD module instead of the global `Plotly`.
    Here `define` is hidden while plotly.js loads, and all figures share one download."""
    import json
    import uuid
    from IPython.display import HTML, display
    from plotly.offline import get_plotlyjs_version
    div = "fig-" + uuid.uuid4().hex[:10]
    h = height or fig.layout.height or 520
    src = f"https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js"
    js = f"""
<div id="{div}" style="width:100%;height:{h}px"></div>
<script>
(function () {{
  var fig = {fig.to_json()};
  function draw() {{ Plotly.newPlot("{div}", fig.data, fig.layout, {{displaylogo: false, responsive: true}}); }}
  if (window.Plotly) {{ draw(); return; }}
  if (!window.__plotlyLoading) {{
    window.__plotlyLoading = new Promise(function (ok) {{
      var amd = window.define; window.define = undefined;   // avoid the require.js / AMD clash
      var s = document.createElement("script"); s.src = "{src}";
      s.onload = function () {{ window.define = amd; ok(); }};
      document.head.appendChild(s);
    }});
  }}
  window.__plotlyLoading.then(draw);
}})();
</script>"""
    display(HTML(js))


# ------------------------------------------------------------------ quality: reliable rating (S2)
def hist_sd(hist, min_n=10):
    """Standard deviation of the individual star ratings of each app, from its histogram.

    hist: DataFrame with columns ratings_1 … ratings_5 (counts). NaN when the app has < min_n ratings."""
    h = hist[[f"ratings_{i}" for i in range(1, 6)]].astype(float)
    n = h.sum(axis=1)
    stars = np.arange(1, 6)
    mu = (h * stars).sum(axis=1) / n
    var = (h * (stars - mu.to_numpy()[:, None]) ** 2).sum(axis=1) / n
    return np.sqrt(var).where(n >= min_n)


def reliable_rating(R, n, C, m=50, sigma=1.0, z=1.645):
    """Rating you can trust: Bayesian average minus a penalty for having few ratings.

        bayes    = (n*R + m*C) / (n + m)          pulls apps with few ratings to their genre mean C
        reliable = bayes - z * sigma / sqrt(n+m)  "with 95 % confidence the true rating is at least this"

    R average rating, n number of ratings, C genre mean rating (same store), m ratings of trust,
    sigma spread of individual ratings (per app from its histogram, or a store-typical value), z confidence.
    Returns (reliable, bayes). Apps with no ratings get NaN (no evidence, no quality)."""
    R, n, C, sigma = (pd.Series(x) if not np.isscalar(x) else x for x in (R, n, C, sigma))
    n = n.astype(float)
    bayes = (n * R + m * C) / (n + m)
    reliable = bayes - z * sigma / np.sqrt(n + m)
    has = n > 0
    return reliable.where(has), bayes.where(has)


def quadrant(reach_pct, quality_pct, cut=0.5):
    """Reach x quality quadrant from two percentiles (0-1): 'Truly successful', 'Popular but poorly rated',
    'Niche gem', 'Unsuccessful'; NaN when quality is unknown (no ratings)."""
    out = pd.Series(np.nan, index=reach_pct.index, dtype=object)
    ok = reach_pct.notna() & quality_pct.notna()
    hi_r, hi_q = reach_pct[ok] >= cut, quality_pct[ok] >= cut
    out[ok] = np.select([hi_r & hi_q, hi_r & ~hi_q, ~hi_r & hi_q], ["Truly successful", "Popular but poorly rated", "Niche gem"],
                        "Unsuccessful")
    return out


# ------------------------------------------------------------------ link prediction
def logit_odds(X, y):
    """Logistic regression (no penalty) with odds ratios, 95 % CI and p-values from the Hessian.

    Numeric columns should be standardised before (odds ratio per 1 SD); 0/1 columns give the odds ratio
    of having the trait. Returns a DataFrame sorted by odds ratio."""
    from scipy.stats import norm
    from sklearn.linear_model import LogisticRegression
    X = pd.DataFrame(X).astype(float)
    mdl = LogisticRegression(penalty=None, max_iter=5000).fit(X, y)
    Xd = np.column_stack([np.ones(len(X)), X.to_numpy()])
    p = mdl.predict_proba(X)[:, 1]
    cov = np.linalg.pinv(Xd.T @ (Xd * (p * (1 - p))[:, None]))
    beta = np.r_[mdl.intercept_, mdl.coef_[0]]
    se = np.sqrt(np.diag(cov))
    t = pd.DataFrame({"odds_ratio": np.exp(beta), "ci_low": np.exp(beta - 1.96 * se), "ci_high": np.exp(beta + 1.96 * se),
                      "p": 2 * (1 - norm.cdf(np.abs(beta / se)))}, index=["(intercept)"] + list(X.columns))
    return t.drop(index="(intercept)").sort_values("odds_ratio", ascending=False)


# ------------------------------------------------------------------ arrows (directed graphs in plotly)
def add_arrows(fig, pos, edges, shorten=0.07, color="rgba(70,80,95,0.6)", width=1.2):
    """Draw directed edges u -> v as arrows (annotation per edge; the head stops `shorten` before v)."""
    for u, v in edges:
        (x0, y0), (x1, y1) = pos[u], pos[v]
        d = np.hypot(x1 - x0, y1 - y0) or 1
        xe, ye = x1 - shorten * (x1 - x0) / d, y1 - shorten * (y1 - y0) / d
        fig.add_annotation(x=xe, y=ye, ax=x0, ay=y0, xref="x", yref="y", axref="x", ayref="y", text="",
                           showarrow=True, arrowhead=3, arrowsize=1.2, arrowwidth=width, arrowcolor=color)
    return fig


# ------------------------------------------------------------------ success labels combining reach and quality
def success_labels(reach, quality, genre, age_days, cut=0.5, top=0.9):
    """Three 0/1 success labels for the same apps, percentiles computed within genre on the apps given.

    reach_only  top 10 % of age-adjusted reach (the first definition, kept for comparison)
    truly       MAIN: top half in reach AND top half in reliable rating ("adopted and liked")
    geometric   robustness: top 10 % of sqrt(reach percentile x quality percentile)
    Apps without measurable quality (NaN: fewer than MIN_RATINGS ratings) get quality percentile 0: never 'truly' successful.
    Apps younger than MIN_AGE_DAYS get NaN in every label (too new to judge)."""
    ok = reach.notna() & (age_days >= CONFIG["MIN_AGE_DAYS"])
    r = reach[ok].groupby(genre[ok]).rank(pct=True)
    q = quality[ok].groupby(genre[ok]).rank(pct=True).fillna(0.0)
    geo = np.sqrt(r * q)
    out = pd.DataFrame(index=reach.index, columns=["reach_only", "truly", "geometric"], dtype=float)
    out.loc[ok, "reach_only"] = (r >= top).astype(float)
    out.loc[ok, "truly"] = ((r >= cut) & (q >= cut)).astype(float)
    out.loc[ok, "geometric"] = geo.groupby(genre[ok]).transform(lambda s: s >= s.quantile(top)).astype(float)
    return out
