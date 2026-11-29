# Phase 2 · Does neglecting one platform cost you? (2.7)

For apps on **both** stores, we compare each app **with itself**: Google Play rating − App Store rating (the **gap**), depending on how current each store's version is. Comparing an app with itself removes its own quality, genre and brand. The result is still an **association, not an effect**.

**Sample:** the 7,065 apps on both stores with **≥ 10 ratings in each** (unweighted). The weighted random catalogue is used as a robustness check.

**Groups:**

| Group | Definition |
|---|---|
| both current | both stores updated within 90 days |
| Android neglected | Play not updated for > 6 months (or > 1 year), App Store updated within 90 days |
| iOS neglected | the reverse |
| both stale | neither store updated for > 6 months (or > 1 year) |

## Results

| | Gap (Play − iOS) | vs both current | Apps |
|---|---|---|---|
| **Both current** (baseline) | **−0.24★** | — | 5,078 |
| **Android neglected > 6 months** | −0.43★ | **−0.19★** (95 % CI −0.32 to −0.07) | 86 |
| **Android neglected > 1 year** | −0.53★ | **−0.29★** (CI −0.49 to −0.09) | 43 |
| **iOS neglected > 6 months** | −0.11★ | **+0.13★** (CI 0.07 to 0.19): the iOS rating falls | 260 |
| **Both stale > 6 months** | −0.23★ | +0.01★: both ratings ~0.24★ lower | 843 |

- **The neglected store is the one whose rating falls.** Android neglected: Android −0.27★, iOS −0.07★, compared with up-to-date apps. iOS neglected: iOS −0.16★, Android −0.03★.
- **Dose-response on the Android side:** as the Android version falls 1–3 months, 3–6 months, 6–12 months and over a year behind, the gap moves −0.03, −0.06, −0.08 and −0.22★.
- **With controls** (genre, app age, size): Android neglected −0.21★ (p = 0.002), iOS neglected +0.12★ (p < 0.001).
  - Also controlling for each store's relative reach, the check for "developers abandon the store where they're weaker", Android shrinks to −0.15★ (p = 0.02). That alternative explains about a quarter of the Android effect.
- **Robustness:** the same direction in the weighted catalogue and with ≥ 50 ratings per store.
- **By genre:** only **Games** has enough neglected apps (25 Android, 143 iOS). Other genre cells are small and are flagged as such.

**In one line:** the store that stops getting updates rates the app lower *in that store*, by about **0.1–0.3★**, growing with time and clearest for Android.

## Files

| File | Content |
|---|---|
| [`2.7_platform_neglect.ipynb`](2.7_platform_neglect.ipynb) | The analysis, with interactive previews of the charts |
| [`functions_neglect.py`](functions_neglect.py) | Sample, groups, bootstrap intervals, regression, table export |
| [`charts.py`](charts.py) | **Plotly chart builders for the dashboard.** They need only the tables below. |
| `output/groups.csv/.json` | Per threshold × genre × group: n, mean iOS / Android rating, gap with 95 % CI, change vs baseline with CI, `reliable` (≥ 20 apps) |
| `output/lag_curve.csv/.json` | The gap across 9 update-lag bins, per genre (baseline: versions within 1 month) |
| `output/genre_counts.csv/.json` | Apps per genre × group, to judge each genre filter |
| `output/regression.csv/.json` | Controlled estimates (models A and B) |
| `output/robustness.csv/.json` | Weighted catalogue and ≥ 50-rating checks |
| `output/results.json` | Headline numbers |
| `output/preview/*.html` | Standalone previews of the charts (open in a browser) |

## For the dashboard

```python
import sys; sys.path.insert(0, "02_platform_neglect")
import charts

t = charts.load_tables()                                   # reads 02_platform_neglect/output/
genre = st.selectbox("Genre", charts.genres(t))            # "All genres" + the genres with enough apps
threshold = st.radio("Neglected after", ["> 6 months", "> 1 year"])
st.plotly_chart(charts.slopegraph(t["groups"], genre, threshold))   # iOS → Android rating per group
st.plotly_chart(charts.gap_chart(t["groups"], genre, threshold))    # gap per group, 95 % CI, baseline line
st.plotly_chart(charts.lag_curve(t["lag_curve"], genre))            # gap across the update lag
st.plotly_chart(charts.counts_table(t["genre_counts"], threshold))  # how many apps behind each filter
```

- Colours follow the project's store colours: Apple `#0a84ff`, Google `#34a853`.
- Cells with fewer than 20 apps are drawn faded and dotted, and labelled "few apps".

## Running it

From the repo root, with the clean tables of [2.1](../02_exploratory_analysis/) in `data/` and the analysis environment (`.venv`: pandas, statsmodels, plotly, nbconvert):

```bash
.venv/bin/python -m pytest 02_platform_neglect/tests
cd 02_platform_neglect && ../.venv/bin/jupyter nbconvert --to notebook --execute --inplace \
    --ExecutePreprocessor.kernel_name=python3 2.7_platform_neglect.ipynb      # ~10 s
```

Seeds are fixed (bootstrap with 2,000 resamples), so reruns give identical tables.
