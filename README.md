# Fantasy Baseball Optimizer

A production-ready ESPN Fantasy Baseball lineup optimizer with AI-powered analysis, deployed on Streamlit Community Cloud.

## Features

- **Live ESPN Data** — pulls roster, free agents, and matchup data from ESPN's internal API
- **Projection Enrichment** — applies park factors, schedule density, batting order multipliers, injury discounts, and two-start bonuses
- **MIP Lineup Optimizer** — uses PuLP + CBC solver to find the mathematically optimal active lineup
- **Waiver Wire Analysis** — ranks add/drop moves by projected value, schedule, and ownership
- **AI Analysis** — generates weekly briefs, lineup explanations, and waiver recommendations via Ollama Cloud (qwen3:32b-cloud)
- **Historical Tracking** — saves snapshots to SQLite and renders trend charts

## Quickstart

### 1. Clone & Install

```bash
git clone https://github.com/yourname/fantasy_optimizer
cd fantasy_optimizer
pip install -r requirements.txt
```

System dependency (Ubuntu/Debian):
```bash
sudo apt-get install coinor-cbc
```

### 2. Configure Secrets

Copy `.env.example` to `.env` and fill in your credentials:

```bash
cp .env.example .env
```

You'll need:
- **ESPN_S2** and **ESPN_SWID** — grab from browser cookies on espn.com (must be logged in)
- **ESPN_LEAGUE_ID** — the numeric ID in your ESPN league URL
- **OLLAMA_API_KEY** — from [ollama.com](https://ollama.com) for cloud inference

### 3. Run

```bash
streamlit run fantasy_optimizer/app.py
```

## Streamlit Community Cloud Deployment

1. Push to GitHub
2. Connect repo on [share.streamlit.io](https://share.streamlit.io)
3. Set `fantasy_optimizer/app.py` as the entry point
4. Add secrets in the Streamlit Cloud secrets manager (see `.streamlit/secrets.toml.example`)
5. `packages.txt` installs `coinor-cbc` automatically

## Finding ESPN Credentials

1. Log in to espn.com in Chrome
2. Open DevTools → Application → Cookies → espn.com
3. Copy `espn_s2` and `SWID` cookie values

## Architecture

```
espn_client.py    → ESPN internal API (roster, FAs, matchup)
projections.py    → Enrich proj_points with park/schedule/injury factors
optimizer.py      → PuLP MIP optimizer
waivers.py        → Rank FA pickups by value-add
ai_analyst.py     → Ollama Cloud LLM analysis
storage.py        → SQLite snapshot history
cache_utils.py    → st.cache_data TTL wrapper
app.py            → Streamlit UI
```

## Tests

```bash
pytest -q
```
