# 2.9.1 · Dashboard: what makes an app earn money

The client-facing layer of notebook 2.9. It turns the analysis ("what makes an app earn money in the US App Store")
into answers for two kinds of client:

| Tab | Client | Their question | What they type |
|---|---|---|---|
| **Developer** | Has (or is about to launch) an app | "Does my app look like the apps that earn in my genre, or like the ones that are only downloaded? What should I change?" | Only what is known **before launch**: genre, how it charges, prices, store page |
| **Investor** | Thinks of **buying** an app that is already on the store (a Bending Spoons-style buyer) | "What does this app's data say? Is there room to improve it? Who are its rivals?" | The app's data, including what only exists **after launch** (chart ranks, ratings, years, days since update). The app does not need to be in our database |

Built for **Streamlit** (`app_streamlit.py`); until Streamlit is set up, `preview.html` shows exactly the same page in
any browser.

**Both tabs open with the main chart of 2.9, "Two ways to earn"** (section 4.0): every chart app by audience and by how
much it looks like the earners (model 2.9.2), with the user's app in orange. Everything below it is **"more detail ·
beta"**: simple rules that look at one thing at a time.

---

## 1. How to run it

From this folder:

```bash
# run ../2.9.2_ml_model/2.9.2_ml_model.ipynb first (it writes the scores and the model of the main chart)
python build_dashboard_data.py     # once: dashboard_apps.csv (+ score), dashboard_genres.csv, dashboard_model.json
python build_preview.py            # writes preview.html (open it in a browser; needs internet the first time)
streamlit run app_streamlit.py     # the real dashboard (needs: pip install streamlit)
```

`preview.html` runs the **real** `functions_dashboard.py` inside the browser (Pyodide, Python compiled for the web), so
the preview and Streamlit always say the same. To change a sentence, a rule or a chart: edit `functions_dashboard.py`
and re-run `build_preview.py`. The first load takes about 15 seconds (it downloads Python and plotly).

## 2. The data behind it

The reference apps are the **1,996 apps of the US genre charts** (Apple legacy RSS, 12 genres × top 100) of notebook
2.9, split in three groups. Your app (or the app you look at) is always **orange**.

| Group | Colour | Meaning | Apps |
|---|---|---|---|
| **A · Only earn** | purple | in the top-grossing chart of its genre, not in the top-free one | 797 |
| **B · Earn and download** | blue | in both charts | 403 |
| **C · Only download** | green | in the top-free chart, not in the top-grossing one | 796 |

The comparison that matters is **A vs C**: within every genre both groups have the same size (100 − B), so the
comparison is fair. B is shown for context.

| Variable | Source | Coverage |
|---|---|---|
| Genre, chart ranks, US ratings, years on the store, days since the last update, title and description length, screenshots, languages, size | Apple (API listing) | ~100 % |
| How it charges (in-app purchases, ads), cheapest and most expensive purchase | the app's **Google Play** listing (cross-store match, 2.1) | ~70 % of chart apps |
| Download price | Apple | 100 % |
| Genre facts: apps in the genre, ratings to enter the grossing chart, top-5 developers' share, share that charges, price ceiling | `../output/2.9_genre_money.csv` (notebook 2.9, section 8) | 12 genres |

**Not used on purpose:** subscription (known for only 2–6 % of A and C apps), and the richer Apple page variables
(external purchases, list of purchases, privacy, events, video, editors' choice), which exist for only ~6 % of A apps.
See *Future work*.

## 3. How it is built

```
build_dashboard_data.py  ->  dashboard_apps.csv (+ score) + dashboard_genres.csv + dashboard_model.json
                                   |
functions_dashboard.py   ->  market_stats()            all the numbers, computed once (cached by Streamlit)
                         ->  where_is_your_app(stats, profile, lang)    developer tab
                         ->  investor_view(stats, app_data, lang)       investor tab
                                   |
             app_streamlit.py (Streamlit)        build_preview.py -> preview.html (browser)
```

Every block the two views return has the same shape, so Streamlit and the preview render it the same way:

| Key | What it is |
|---|---|
| `headline` | the answer in one sentence |
| `details` | 2–5 plain sentences (advice, context, caveats) |
| `fig` | the main plotly chart (or none) |
| `table` / `extra_table` | tables `{title, columns, rows}` (sortable where it helps) |
| `fig_more` + `more_label` | a second chart shown **folded** (expander) |
| `signals` | developer tab: the 🟢/🔴/⚪ signals that feed the summary |

Everything is in **Spanish and English** (`lang="es"` / `"en"`), including chart labels and numbers (11.784 / 11,784).

---

## 4.0 Main chart (both tabs): "Two ways to earn"

`block_main` + `fig_two_ways`. One dot per chart app of the chosen genre:
- **x = audience**: US ratings (log scale); dotted vertical line = ratings to enter the genre's grossing chart.
- **y = how much the app looks like the earners** (%): the developer model of 2.9.2 (logistic regression on how it
  charges + store page). A and C apps carry their out-of-fold score, B the score of the model fit on A + C.
- Big dots: the typical app of each group. Quadrants: *earns small* (top left), *earns big* (top right), *big audience,
  does not charge like the earners* (bottom right), *neither* (bottom left).
- **The user's app** is scored in plain Python with the same model (`model_score`, matches scikit-learn):
  - developer tab (no ratings yet) → an **orange horizontal line** at its height, verdict: with the earners (≥ 60 %),
    halfway (40–60 %), with the download-only apps (< 40 %);
  - investor tab → an **orange star** at its ratings and height, and its quadrant in words (bottom right = "monetisation
    to unlock", the buyer's opportunity).
- Details: what pushes it towards the earners and what pulls it away (pushes grouped: how it charges, ads, size,
  description, title, languages, screenshots), and the note that the height is a likeness, not a chance of earning
  (the model tells an earner from a download-only app in 88 of 100 pairs).

Example: *Finance app that charges* → 91 % ("with the earners"); *Game with ads only* → 1 %; *Budget app in no chart*
→ 4 % with 20,000 ratings: "a big audience that does not charge like the earners: monetisation to unlock".

## 4. Developer tab (beta): "Does my app look like the apps that earn?"

**Inputs:** genre · download price · in-app purchases (yes/no) and cheapest / most expensive purchase · ads (yes/no) ·
title characters · description characters · iPhone screenshots · languages · size (MB).

### Summary: your signals
A table with one row per signal: 🟢 *like the earners*, 🔴 *like the apps that are only downloaded*, ⚪ *no clear
difference between the two groups, or too few apps*, and **why** (e.g. "your top purchase $59.99; usual among
earners $69.99–$299.99"). Headline: "2 signals in favour, 1 against, 3 without a clear difference".
- **★ How you charge** is marked as the main signal: in the whole analysis it separates the groups the most (95 of 100
  earners charge inside the app vs 21 of 100 only-downloaded apps).
- Signals are **counted, not weighted**, and the count is **not a probability**: that is what the ML model (step 3)
  will give.

### 1 · Your genre: what do you aim at?
- **Chart (the ladder):** for each step of the genre's grossing chart (ranks 76–100, 51–75, 26–50, 11–25, 1–10), the
  US ratings of the **typical app** of that step = the **median** (half the apps have fewer, half more; the mean
  would be pulled up by a few giants). The entry step is orange. *Ratings are not money*: they say how big an app at
  that position usually is, i.e. a **target**.
- **Advice sentences:**
  - one or two markets: out of 100 earners, how many are *not* top-free (≥ 80 → "you can earn without being huge";
    ≤ 55 → "earning and downloads go together, you will need volume"; in between → "room for both paths"; our
    cut-offs, stated on the page);
  - concentration: share of the top-grossing 100 held by the 5 developers with most apps (≤ 10 % "there is room",
    ≥ 20 % "concentrated");
  - if entering takes fewer than 1,000 ratings (Shopping, Travel): a warning that much of the money is paid outside
    the App Store, so the grossing chart sees only part of it.
- **Table:** up to 5 apps that earn in the genre's top 50 with the fewest ratings — benchmarks "that earn without
  being huge".
- **Folded:** the map of all genres (competition × ratings to enter; colour = share that charges; size = price
  ceiling), your genre outlined in orange.

### 2 · Do you charge like the earners?
- Your inputs become one of five models: **paid download** (price > 0), **IAP + ads**, **IAP only**, **ads only**,
  **free, no IAP or ads** (same as notebook 2.9).
- **Chart:** one horizontal bar per group, split into the five models (out of 100); your model in full colour with an
  orange border, the rest faded.
- **Headline:** the most common model among the earners of your genre, and how many earners / only-downloaded apps
  use yours.
- **Signal 🟢** if your model is more common among earners (A) than among only-downloaded apps (C).
- Notes: almost no chart app charges to download (7 of ~2,000); subscription cannot be told apart from one-off
  purchases for most apps; number of apps found on Google Play.

### 3 · Are your prices normal?
- **Chart:** for each group, a line from the typical (median) cheapest purchase to the typical most expensive one;
  your range in orange; the **purple band** = the earners' usual most expensive purchase (the middle half, 25 %–75 %).
- **Headline:** your most expensive purchase costs more than the most expensive one of *X of 100* earners.
- **Signal 🟢** if your most expensive purchase is inside the band. Below it: "their most expensive purchase is often
  an annual subscription or a lifetime purchase: do you offer one?".
- Only compared with the earners: only-downloaded apps rarely have in-app purchases. Your cheapest purchase is
  compared with the earners' typical cheapest one (information, not a signal).

### 4 · Does your page look like the earners'?
- **Table:** for each feature, your value, the typical earner, the typical only-downloaded app (medians of your genre)
  and what it suggests.
- A verdict is given **only where earners and only-downloaded apps clearly differ in your genre** (Mann–Whitney test,
  p < 0.05: the gap is too big to be chance). Then 🟢 if your value is closer to the typical earner than to the
  typical only-downloaded app (log scale for description length and languages), 🔴 otherwise. Elsewhere: "no clear
  difference", and nothing is concluded.
- **Size** is shown as context, never as a signal: it is not a store-page decision.
- Sentences are descriptive, never orders ("only-downloaded apps in your genre usually have more languages", not
  "remove languages"). Title tip: Apple cuts titles at 30 characters; what usually matters is using them for keywords.
- **Folded:** one panel per feature with the middle half (thick line) and the typical value (dot) of each group and
  your value (orange line).

**General rule:** a group with fewer than 10 apps in a genre is left out of every comparison.

---

## 5. Investor tab (beta below the main chart): "Should I buy this app? What does its data say?"

**Inputs** (any app; "0" = not in that chart, "I don't know" allowed for purchases and ads): name (optional) ·
genre · rank in its genre's US top-grossing chart · rank in the top-free chart · US ratings · years on the store ·
days since the last update · download price · in-app purchases (yes / no / don't know) and cheapest / most expensive
purchase · ads (yes / no / don't know) · title and description characters · screenshots · languages · size.

### The app: what does its data say?
- **Headline — where it stands:**
  - grossing rank only → "earns without being among the most downloaded" (like group A);
  - both ranks → "earns and is also among the most downloaded" (B);
  - top-free only → "an audience the App Store does not turn into money" (C);
  - no rank → placed **by size**: the step of the ladder whose typical ratings are closest to the app's (log scale),
    e.g. "it is the size of the apps at ranks 26–50"; or "smaller than the typical app that enters the grossing
    chart" if it is below half of every step.
- **What a buyer could improve** (sentences):

| Check | Rule | Sentence |
|---|---|---|
| Size for its rank | its ratings ÷ the typical ratings of its rank step | < 0.5 → "earns a lot from few users"; > 2 → "big audience for what it earns, room to charge better"; else normal |
| Maintenance | days since update vs the typical earner of the genre | > max(60, 3 × typical) → "looks neglected" |
| Monetisation | no in-app purchases while most earners have them | "untapped monetisation" |
| Prices | most expensive purchase vs the earners' usual band | below → "room on price"; above / inside said as such |
| Unknown | purchases = "I don't know" | says it cannot judge how it charges, instead of guessing |

- **Tables:** its facts (including the *usual ratings for its rank*), and the same signals as the developer tab
  against the earners of its genre.

### Its genre: what is the business like?
The ladder of the genre with the app as an **orange dashed line** (below the bar of its rank = it earns with fewer
users than usual), one or two markets, concentration, how the earners charge (out of 100) and their usual price
range. Folded: the map of all genres with its genre outlined.

### Its direct rivals
- In a chart: the apps up to **5 ranks above and below** the rank typed (grossing chart first, else top-free).
- In no chart: the **10 earners of its genre with the most similar number of ratings** ("the earners of its size").
- Columns: rank, US ratings, years, days since update, how they charge, most expensive purchase; the app itself is
  the highlighted row ▶. Sortable.

### App factories in its genre
Developers with **2 or more apps in the US grossing charts** that are present in the app's genre (Mosaic, MWM,
Deep Flow, Municorn, Next Vision… across the whole charts): the strategy of repeating a formula, and the app's natural
buyers or competitors.

---

## 6. Try it: example inputs

**Developer tab** (buttons on the left): *Finance app that charges* (2 signals in favour, 1 against, 3 without a clear
difference; price below the earners' band), *Game with ads only* (charging 🔴), *Big photo editor*, *Free shopping app* (no prices to
compare). Things to try: raise the Finance app's most expensive purchase from 59.99 to 150 (price turns 🟢); switch
the game to in-app purchases without ads; keep the app and change the genre.

**Investor tab:** *Old, neglected finance app* (Zacks: rank 46 with 3,995 ratings vs 12,872 usual, 300 days without
update), *Top-10 finance app* (YNAB), *Heavily downloaded game* (8 Ball Pool, top-free only), *Budget app in no chart*
(20,000 ratings, ads only, 200 days without update → "untapped monetisation", "looks neglected"). Try lowering the last
one's ratings to 900.

## 7. Files

| File | What it is |
|---|---|
| `build_dashboard_data.py` | Builds `dashboard_apps.csv` (one row per chart app: group, ranks, ratings, age, updates, monetisation, prices, store page, developer) and `dashboard_genres.csv` |
| `functions_dashboard.py` | Everything: texts (es/en), `market_stats`, the developer blocks (`block_*`, `where_is_your_app`), the investor blocks (`inv_*`, `app_record`, `investor_view`) and the shared charts (`fig_ladder`, `fig_genre_map`, `fig_models`, `fig_listing`) |
| `app_streamlit.py` | Draft Streamlit page with the two tabs |
| `preview_template.html`, `build_preview.py` | Build `preview.html`: the same page in a browser, with example buttons |
| `dashboard_apps.csv`, `dashboard_genres.csv`, `dashboard_model.json` | The small data files the dashboard reads (scores and model copied from 2.9.2) |

## 8. Caveats (also shown on the page)

- **Relations, not causes.** "Earners do X" does not mean "doing X makes you earn".
- **One day, US App Store only.** We see chart positions, not dollars: the grossing chart only counts money paid
  through the App Store.
- How an app charges comes from its Google Play listing; having in-app purchases does not mean people buy them.
- Ratings are a **target** (developer tab) or a **description** (investor tab), never a reason to say an app is good.
- The investor tab is a starting point for a deeper look, not a valuation or investment advice.

## 9. Future work

- **Step 3 — ML model: done** in [`../2.9.2_ml_model/`](../2.9.2_ml_model/README.md); it drives the main chart. Still
  open: weight the beta signals by the model instead of counting them.
- **Scan for acquisition targets** (`inv_candidates`, already in the code, not shown): earning apps that look
  neglected (old, no updates, few ratings). Only makes sense with a **regularly updated database**, not one day.
- **Richer variables** (for the 2.9 revision): scraping the Apple pages of the ~2,000 chart apps would unlock
  subscriptions, purchases outside the store, privacy and events for all of them; Google Play adds data sharing,
  permissions and developer country for ~70 %; the description text could give keywords (subscription, free trial,
  premium, AI).
