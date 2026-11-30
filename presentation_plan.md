# Presentation plan: 15–20 minutes

**Goal:** answer *"What makes an app successful?"* convincingly, and end by **selling the product**: a tool that tells
a developer (or a buyer) where an app stands.

**The pitch in one sentence:** *"The app market is brutal. We measured what separates the apps that make it, and turned
it into a tool that tells you where your app stands."*

---

## The story: 4 acts that end in the product

| # | Slide | Message (key number) | Source | Min |
|---|---|---|---|---|
| **1** | **The problem** | The top 1 % of apps hold **95 % of all US ratings**. Yearly launches tripled (**71k → 217k**) while the apps that reach the top stay at **~5–7k a year** | 2.2 §7.2 + 2.8 | 1.5 |
| **2** | **What success means** | Three measures: **reach**, **reliable rating** (only **~1 in 10** apps has both) and **money** (top-grossing). Quadrant chart | 3.1 quadrants + 2.9 | 2 |
| **3** | **Why you can trust the data** | **45,220 apps**, of which **25,131 random**, weighted to **1.6 M active apps**, plus **17k** matched on Google Play | 01 data collection | 1 |
| | **ACT 1 · Where to compete** | | | |
| **4** | **Genre matters** | Games is **2–3×** over-represented among winners; **12.8 %** of the games launched in 2022–25 reach the top 5 % of the store; no other genre goes above 5 % | 2.2 §8.7 + 2.8 (bars with confidence intervals, not the bubble map) | 2 |
| **5** | **iOS or Android first?** | Depends on the genre: Health & Fitness, Finance, Shopping and Food & Drink lean iOS; Games leans Android. **Only the 5 genres that survive the random-sample check** | 2.10 (slimmed) | 1 |
| | **ACT 2 · How to win users and good ratings** | | | |
| **6** | **Rating = the app works** | What sinks a rating is **"broken after update" (−0.36★ per SD)** and "doesn't work". **Ads do not** | 2.3 | 2 |
| **7** | **Don't neglect one store** | Android not updated for > 6 months: **−0.19★**, and it is that store's rating that falls (same app compared with itself). Top apps update **monthly** | 2.7 + 2.4 (descriptive only) | 2 |
| | **ACT 3 · How to make money** | | | |
| **8** | **★ Two ways to earn** | Apps that only earn have **7× fewer ratings** than apps that are only downloaded, yet sit high (**81 % vs 11 %** like the earners). **It is how you charge, not how big you are** | 2.9.4 | 2 |
| **9** | **What moves an app up or down** | In-app purchases **×175**, ads **×0.43**, a higher price ladder. The model tells an earner from a download-only app in **9 of 10 pairs** | 2.9.4 / 2.9.2 | 1.5 |
| | **ACT 4 · The product** | | | |
| **10** | **Live demo: "Benchmark your app"** | A developer types their app: genre, store, how much it looks like the earners. An investor types an app they want to buy: bottom right = **"monetisation to unlock"** | 04_dashboard (with 2.9.4, 2.8, 2.10 inside) | 3 |
| **11** | **Close** | 3 sentences: compete where there is room · make it work and keep both stores alive · charge inside the app. Who it is for: developers, studios, acquirers (Bending Spoons-style). Limits in one line | all | 1 |
| | | | **Total** | **~19** |

---

## What stays out (appendix only, if someone asks)

| Analysis | Why it is out |
|---|---|
| 2.5 Description NLP | Tiny effect (+0.03 R²), and its top variable is really the **language** of the text (a market effect) |
| 2.6 Developer portfolio | Empty: a plan with no code |
| 2.4 "More updates = better rating" | **Checked:** ratings are flat at 4.31–4.34★ from 1 to 12 updates a year; the jump (4.67★) is only in the > 12 group, which holds the big apps (median reach 10.4 vs 2–5). It is app size, not update frequency. Only the descriptive "top apps update monthly" stays |
| 2.10 store-fit model | AUC 0.63 (barely better than a coin), and genre carries almost all of it |
| 2.10 genres that do not survive | **Checked:** with random apps only, Medical goes from −12.2 to −1.8, Business from −7.3 to −0.4, Travel flips sign |
| 2.8 opportunity score and quadrant names | **Checked:** Navigation ranks 2nd and Book 3rd on ~65 apps each; Medical and News are called "blue ocean" with ~99 % concentration. A client would catch it |
| 3.1 G2, G4, G5 | Robustness checks, tiny samples or curiosities |
| 3.1 G6 link prediction | **Checked:** no AUC anywhere, so we cannot say how well it predicts. Only usable if we add one |
| 2.9 network, subscriptions, per-variable gaps, dashboard beta blocks | Detail behind 2.9.4 |

---

## Three rules to make it hit hard

1. **One big number per slide, in real units:** 95 %, 7× fewer, −0.19★, 12.8 %. No standard deviations, no R².
2. **Say "goes with", not "causes".** Ready answer: *"the apps that make it look like this; we checked it several ways,
   but one day of data cannot prove cause."*
3. **The dashboard must tell the same story as the slides.** Today `04_dashboard` has other pages, and its Simulator
   shows a toy rule as "chance of success". Proposed pages = the 4 acts:
   **The market · Where to compete · How to win users · How to make money · Benchmark your app.**

---

## Suggested split (≈ 5 min each)

| Who | Part |
|---|---|
| César | 1–4: the problem, the data, where to compete (his 2.8) |
| Rohan | 6–7: quality and maintenance (his 2.3, 2.7, 2.4) |
| Dani | 8–9: money (2.9.4) |
| Sergio | 5 and 10: iOS vs Android (his 2.10) and the live demo |

---

## To decide as a team

- [ ] Agree on what stays out (above). Nothing gets deleted; it just goes to the appendix.
- [ ] Rebuild `04_dashboard` pages around the 4 acts, and replace the Simulator's toy rule with "Benchmark your app"
      (2.9.4 score + the genre's 2.8 row + the 2.10 store hint).
- [ ] 2.8: build the success-rate bar chart with confidence intervals and the launches-vs-successes-per-year chart
      (today only tables).
- [ ] 2.2: save its key charts to an `output/` folder (today they only live inside the notebook).
- [ ] Glossary box for the three success measures (truly successful · top 5 % reach · top-grossing).
- [ ] Clean-up: `03_graph_analysis/fig/` and `img/` are tracked in git and used by nothing.
