# What makes an app successful?

Final project · Web Analytics · UC3M 2026–27 · Team 6
Daniel Truzman Ohayón, César Álvarez-Cascos Hervías, Sergio Yijian Du Liu, Rohan Ved Nihalani

Which app characteristics, and which position in store recommendations, go together with popularity and user ratings on Google Play and the App Store?

## Structure

```
src/
  googleplay/   parse.py (app page, similar apps), spider.py (Scrapy crawler)
  appstore/     itunes.py (iTunes API, RSS charts, reviews), web.py ("You Might Also Like")
data/
  raw/          original HTML/JSON per snapshot (not in git)
  processed/    clean tables: apps, metrics, links, ratings_by_country (not in git)
notebooks/      exploration and charts
docs/           recoleccion_datos.md: what each source gives and how
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Collect

Google Play (Scrapy):

```bash
python -m scrapy runspider src/googleplay/spider.py -a categories=HEALTH_AND_FITNESS,EDUCATION -a max_apps=500 -o data/raw/googleplay_YYYY-MM-DD.jsonl
```

App Store (from Python or a notebook):

```python
from src.appstore import itunes
ids = itunes.top_chart("es", genre=6013)       # Health & Fitness top free
apps = itunes.lookup(ids, country="es")
```

## Rules

- Respect robots.txt and keep the pauses set in the code.
- Keep the original HTML/JSON of every snapshot.
- Do not store reviewer names, and do not commit or share collected data.
