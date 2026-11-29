# Phase 2 · Graph analysis

**Idea.** Answer *"what makes an app successful?"* by looking at how apps **relate to each other**: apps built alike (kNN graphs), apps the stores recommend together ("Similar apps" networks), and what makes a successful app recommend yours (link prediction).

| File | Content |
|---|---|
| [`3.1_graph_analysis.ipynb`](3.1_graph_analysis.ipynb) | The whole analysis, explained step by step: success measures, graphs G1–G6, results |
| [`functions_graphs.py`](functions_graphs.py) | Helper functions (imported as `fg`), each explained in section 3 of the notebook |
| [`index.html`](index.html) | Results page with the interactive figures (open it in a browser; needs internet for plotly.js) |
| [`output/`](output/) | Figures (`.png`), interactive figures (`interactive/*.html`), community tables (`.csv`), `results.json`, Gephi network (`.gexf`) |
| [`assets/`](assets/) | Figures of this README (made by section 5.1 of the notebook) |

**How to run.** Generate `data/` first with [`../02_exploratory_analysis/2.1_preprocessing_store_datasets.ipynb`](../02_exploratory_analysis/2.1_preprocessing_store_datasets.ipynb), then run this notebook top to bottom (≈ 1 min). Everything in `output/` and `assets/` is rebuilt.

## The graphs

| | Graph | Node | Edge | Question |
|---|---|---|---|---|
| G1 | Cross-store kNN (main) | app on both stores | its 10 most similar apps (16 predictors) | Do successful apps share a profile? |
| G2 | Apple kNN | Apple random app | its 10 most similar apps | Does G1 hold on the whole catalogue? |
| G3 | Play "Similar apps" (main) | Play app | Play shows B on A's page (directed) | Does being recommended go with success? |
| G4 | Apple "You might also like" | Apple app | Apple shows B on A's page | Who beats its direct competitors? |
| G5 | Apple vs Play | — | — | Do both stores recommend and reward the same apps? |
| G6 | Link prediction (Play) | pair of apps | is B in A's "Similar apps"? | How do you get a successful app to recommend you? |

---

## Measuring success

**An app is successful when it is adopted *and* liked.** The number of ratings or installs alone would call successful an app that many people use and dislike; the average rating alone would crown an app with a single 5★ rating. So success combines two dimensions (the SotA's S1 reach and S2 perceived quality), each measured fairly first:

```mermaid
flowchart LR
    A[App] --> R["<b>S1 · Reach</b><br/>log ratings (Apple) / log installs (Play)"]
    A --> Q["<b>S2 · Quality</b><br/>average rating + number of ratings"]
    R --> RA["corrected for <b>age</b> and genre<br/>(residual)"]
    Q --> QA["<b>reliable rating</b><br/>Bayesian average − uncertainty penalty"]
    RA --> P1[percentile in its genre]
    QA --> P2[percentile in its genre]
    P1 --> S["<b>Truly successful</b><br/>top half in reach <b>AND</b> top half in reliable rating"]
    P2 --> S
```

| Label | Rule | Use |
|---|---|---|
| **Truly successful** | top half of its genre in reach **and** in reliable rating; apps with fewer than **10 ratings** cannot prove quality, so they never qualify (team rule, same as `2.2_success_drivers`) | **main label** (G1, G2, G6) |
| Reach only | top 10 % of its genre in reach | first version, kept for comparison |
| Geometric mean | top 10 % of its genre in √(reach percentile × quality percentile) | robustness check |

Why not `log(ratings × rating)`? Because `log(n × q) = log(n) + log(q)`: `log(n)` spans ~15 units and `log(q)` only ~1.3, so the rating barely counts (it ranks apps like `log(n)` alone, ρ 0.998). Percentiles put both dimensions on the same 0–1 scale first.

The three labels agree on which communities are the most successful (ρ 0.93–0.96), so the conclusions do not depend on this choice.

### S1 · Reach, corrected for age

Ratings and installs pile up over the years, so an old app looks successful just for being old. Reach is the **residual** of
`log(ratings or installs) ~ log(1+age) + log(1+age)² + genre`, fitted on the random sample: **positive = more reach than a typical app of its age and genre**. Age and genre explain 16 % of the differences on Apple and 44 % on Play.

### S2 · Quality: the reliable rating

**The problem.** The average rating alone cannot compare apps:

- an app with **one 5★ rating** looks better than Workday (**4.18★ from 270,257 ratings**), although one rating proves nothing;
- an app with **10,000 ratings at 2.1★** has a lot of evidence, all of it bad.

**The fix.** Two steps, `fg.reliable_rating`:

$$
\text{reliable rating} \;=\; \underbrace{\frac{n\,R + m\,C}{n + m}}_{\text{1 · Bayesian average}} \;-\; \underbrace{z\,\frac{\sigma}{\sqrt{n + m}}}_{\text{2 · penalty for few ratings}}
$$

| Symbol | Meaning | Value |
|---|---|---|
| $R$ | average rating of the app | `averageUserRating_us` |
| $n$ | number of ratings | `userRatingCount_us` (Apple) · `userRatingCount_global` (Play) |
| $C$ | mean rating of the app's **genre**, same store, random apps | e.g. Business on Play = 3.71 |
| $m$ | "ratings of trust": how much the genre mean weighs | 50 |
| $\sigma$ | spread of the app's individual ratings | from its 1★–5★ histogram (≥ 10 ratings); otherwise the store's typical value (Apple 0.87, Play 1.16) |
| $z$ | confidence | 1.645 → *"95 % sure the true rating is at least this"* |

1. **Bayesian average.** Every app starts with $m$ imaginary ratings equal to its genre mean. With few real ratings the imaginary ones dominate (the app stays near the genre mean); with many, its own rating dominates.
2. **Penalty.** The Bayesian average is a *best guess*, not *proven* quality. We subtract the uncertainty of that guess: large with few ratings, almost zero with thousands.

#### Worked example (Business genre, Google Play, $C$ = 3.71)

| App | Ratings $n$ | Average $R$ | Bayesian average | **Reliable rating** | Reading |
|---|---:|---:|---:|---:|---|
| C | 200 | 4.80 | 4.58 | **4.45** | 200 people rating 4.8 is solid evidence |
| Workday | 270,257 | 4.18 | 4.18 | **4.18** | so much evidence that the penalty is ~0 |
| D | 20 | 4.90 | 4.05 | **3.79** | promising, not proven yet |
| A | 1 | 5.00 | 3.73 | **3.43** | one rating proves nothing |
| B | 10,000 | 2.10 | 2.11 | **2.09** | many ratings, all bad |

![Worked example](assets/quality_example.png)

The penalty fades as ratings accumulate: an app rated 5★ needs about 55 ratings to overtake Workday, and one rated 4.5★ about 170.

![Penalty vs number of ratings](assets/quality_penalty.png)

#### Choices and checks

- **Genre mean $C$, per store:** ratings differ by genre and by store (Business averages 3.71 on Play, the whole store 4.06).
- **No ratings → no quality.** Giving them the genre mean would invent data.
- **Percentile within the genre.** Ratings are inflated (most apps get 4–5★), so quality is used as *"in the top X % of its genre"*.
- **Sensitivity.** Rankings with $m$ = 20 or 100 and $z$ = 1.28 or 1.96 agree with the default at ρ ≥ 0.99: the choice of parameters does not change the conclusions (the SotA asks to test sensitivity to the minimum number of ratings).

### Apple and Play do not show ratings the same way

**Scope of the numbers.** On Apple, ratings are **US only**; on Play they are **global** (Play's `averageUserRating_us` equals the global histogram mean, and the histogram adds up to the global count, 99.9 % on median). The formula is the same in both stores, but each store uses only its own data ($C$, $\sigma$, percentiles), so US and global numbers are never mixed or compared directly.

**Visibility threshold.** Apple shows a rating from the **first** rating; Play shows none until an app has **at least 5**. Random apps present in both stores (8,569):

| Ratings | Apple (US) | Play (global) |
|---|---:|---:|
| 0 / no rating shown | 58.7 % | 79.9 % |
| **1 – 4** | **17.8 %** | **0 %** (hidden by Play) |
| 5 – 19 | 9.1 % | 2.7 % |
| 20 – 99 | 6.1 % | 4.2 % |
| 100 – 999 | 4.7 % | 5.7 % |
| 1,000 + | 3.7 % | 7.6 % |
| **With a measurable quality** | **41.3 %** | **20.1 %** |
| **With 10 + ratings (rule applied)** | **18.1 %** | **18.7 %** |

The gap (41 % vs 20 %) comes almost entirely from the apps with 1–4 ratings, which Apple shows and Play hides. Apps without a Play rating are small (median 384 installs vs 50,486 for apps with a rating).

**Rule applied: an app has a measurable quality only with ≥ 10 ratings, in both stores** (`fg.CONFIG["MIN_RATINGS"]`, the same threshold the team uses in `2.2_success_drivers`). Below that it gets no quality and can never be *truly successful*.

**Why.** With "any rating counts", an Apple app with 2 ratings could compete while the same app on Play could not (Play hides it), so Play looked less successful (11 % vs 23.5 % truly successful in G1). With the common threshold both stores have the same share of apps with measurable quality (18 % vs 19 %) and **the shares become comparable**: 11.4 % truly successful on Apple, 10.7 % on Play. One to nine ratings are not evidence anyway.

### Reach × quality

Reach and quality are related but different (ρ = 0.20 on Play, 0.48 on Apple). Crossing the two percentiles gives four kinds of apps:

| | High quality | Low quality |
|---|---|---|
| **High reach** | **Truly successful** · 22 % | **Popular but poorly rated** · 33 % |
| **Low reach** | **Niche gem** · 12 % | **Unsuccessful** · 34 % |

![Reach × quality quadrants](assets/quality_quadrants.png)

*Play, random apps with ratings. The green quadrant is the main success label used in the graphs.*

#### Example: 4.6★ with 800 ratings vs 3.5★ with 70,000

| | App X | App Y |
|---|---|---|
| Ratings · average | 800 · 4.6★ | 70,000 · 3.5★ |
| Reliable rating (Business, Play) | **4.48** | **3.49** |
| Reach | high (top half) | very high (~87× more ratings) |
| Reach × quality | **Truly successful** | **Popular but poorly rated** |
| Geometric mean of percentiles (approx.) | √(0.75 × 0.85) ≈ **0.80** | √(0.97 × 0.35) ≈ **0.58** |

Y has far more users, X is far better liked; with success defined as **reach and quality**, X is more successful.

#### "If I have haters, I'm doing well"? Not in the data

A common objection: the bigger an app gets, the more negative reviews it collects, so a big app with a mediocre rating is just paying the price of success. The data says the opposite. Apps with ≥ 20 ratings, by size:

| Ratings | Play · average | Play · 1★ share | Apple · average | Apple · 1★ share |
|---|---:|---:|---:|---:|
| 20–100 | 3.85 | 21 % | 4.16 | 13 % |
| 100–1K | 4.01 | 17 % | 4.37 | 10 % |
| 1K–10K | 4.19 | 13 % | 4.56 | 7 % |
| 10K–100K | 4.33 | 10 % | 4.65 | 5 % |
| 100K–1M | 4.42 | 8 % | 4.70 | 3 % |
| 1M+ | 4.43 | 8 % | 4.76 | 3 % |

**Bigger apps have better ratings and a smaller share of 1★ ratings** in both stores. Haters exist in absolute numbers, but they weigh less, not more. Likely reasons:

1. **Survival:** bad apps get uninstalled and stop being recommended, so they rarely reach tens of thousands of ratings.
2. **Rating prompts:** both stores let apps ask for a rating at a chosen moment; large teams ask right after a positive experience, while small apps mostly get ratings from people who complain.
3. **Resources:** large apps fix bugs fast, so bug-driven 1★ ratings do not last.

So App Y is not "big, therefore criticised": with 3.5★ it sits below the worst quarter of apps of its own size on Play (10K–100K ratings: average 4.33, 25th percentile 4.18). Comparing quality *within apps of similar size* would make Y look even worse, not better. What the saying does capture: a big app cannot please everyone, so it will not reach the 4.9★ of a niche app with 30 fans. That is why quality is always compared **within the genre** as a percentile, where a 4.4★ for a very large app is already a very good score.

---

## Main results

| Question | Graph | Answer |
|---|---|---|
| Do successful apps share a profile? | G1, G2 | Yes: 2–30 % truly successful apps per community on Apple (mean 11.4 %), 3–31 % on Play (mean 10.7 %), far from chance; **the same communities win in both stores** (ρ 0.94); not the genres (NMI 0.09). With reach only the same communities are on top (ρ 0.92); the geometric mean agrees less (ρ 0.53) |
| Which profile? | G1, G2, G4 | More screenshots (ρ 0.76), larger apps (0.66), recently updated (−0.65), fewer permissions (−0.49 Apple, −0.57 Play), in-app purchases (weaker); the worst are small apps not updated for months |
| Does being recommended go with success? | G3 | 79 % of sample apps are in nobody's "Similar apps"; random apps that are have ~250× the installs expected for their age |
| Do stores group by popularity or quality? | G3, G4 | Popularity (homophily 0.58 Play, 0.80 Apple), not rating (0.12, 0.24) |
| Do both stores recommend alike? | G5 | No: only 5.5 % of comparable neighbours coincide, but success in one store goes with success in the other (ρ 0.75) |
| What goes with a truly successful app recommending yours? | G6 | Same developer (OR 5.1), more installs (2.1), similar description (1.6), same age rating (1.4), better reliable rating (1.3), similar size (installs gap 0.46 per SD), recent updates (0.73); ads go against (0.32) |

> All results are **associations from one snapshot** (November 2026), not causes. The Play network is seen from the 8,384 Apple-matched apps whose pages were scraped, not the whole store.
