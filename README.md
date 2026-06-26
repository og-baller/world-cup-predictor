# World Cup 2026 Match Predictor

A dashboard that predicts World Cup 2026 match outcomes, tracks team strength, and
updates probabilities as results come in. The rating and prediction models are built
from scratch — only **raw match results** are pulled from an external API.

- **Elo rating engine** — every played match updates both teams, with a margin-of-victory
  multiplier so blowouts move ratings more than narrow wins.
- **Poisson / Dixon-Coles predictor** — turns ratings into a full scoreline distribution
  and W/D/L probabilities, with the Dixon-Coles low-score correction.
- **Monte Carlo bracket simulator** — plays out the rest of the tournament thousands of
  times to produce each team's odds of reaching each round and winning it all.
- **scikit-learn classifier** — an optional second model, with a page comparing its
  accuracy to the Poisson model.

## Dashboard

| View | What it shows |
|------|---------------|
| **Overview** | Group standings + each team's current Elo and championship odds |
| **Predictions** | Upcoming fixtures with W/D/L probability bars and most-likely scores |
| **Team page** | Elo rating-over-time chart, recent form, and upcoming fixtures |
| **Simulation** | Monte Carlo tournament odds — round-by-round, refreshing as results land |
| **Models** | Poisson vs logistic-regression accuracy comparison |

## Tech stack

- **Backend:** Python 3.10+, FastAPI, SQLAlchemy, APScheduler
- **Models:** NumPy / SciPy (and scikit-learn for the comparison classifier)
- **Database:** SQLite (one file; the data layer is structured so a move to Postgres is
  a `DATABASE_URL` change, not a rewrite)
- **Frontend:** React + Vite + React Router + Recharts
- **Data source:** [API-Football](https://www.api-sports.io/) (v3)

## Repo structure

```
world-cup-predictor/
  backend/
    app/
      main.py              # FastAPI entrypoint (+ scheduler lifecycle)
      scheduler.py         # APScheduler job: refresh results + re-run models
      api/routes.py        # all HTTP endpoints
      models/
        elo.py             # Elo rating engine
        poisson.py         # Poisson / Dixon-Coles predictor
        simulator.py       # Monte Carlo bracket simulator
        classifier.py      # scikit-learn W/D/L classifier (comparison)
      data/
        sources.py         # API-Football client + .env key loading
        ingest.py          # pull teams/fixtures/standings into the DB
      db/
        models.py          # SQLAlchemy tables: teams, matches, ratings, predictions
        session.py         # engine + session (SQLite by default)
    requirements.txt
    .env.example           # API_FOOTBALL_KEY=  (real .env is gitignored)
  frontend/                # React + Vite app
  data/
    matches.db             # SQLite database (created on first run)
  README.md
  SPEC.md
```

## Setup

### 1. Get an API key

Create a free account at [api-sports.io](https://www.api-sports.io/) (or via RapidAPI) and
copy your key. **Note:** accessing the **current** season (2026) requires a paid tier; the
free tier only covers seasons 2022–2024.

### 2. Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Add your key
cp .env.example .env
# then edit .env and set:  API_FOOTBALL_KEY=your_key_here

# Verify the connection (uses the quota-free /status endpoint)
python app/data/sources.py

# Pull the data into SQLite
python app/data/ingest.py

# Compute the Elo ratings
python app/models/elo.py

# Run the API
uvicorn app.main:app --reload
```

The API now serves at `http://localhost:8000` (interactive docs at `/docs`).

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. In development the frontend proxies `/api` to the backend on
port 8000, so no CORS setup is needed.

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/teams` | Teams with current Elo and group |
| GET | `/teams/{id}` | Team detail: rating history, results, upcoming fixtures |
| GET | `/standings` | Group tables (computed from match data) |
| GET | `/predictions/upcoming` | W/D/L + most-likely score for scheduled matches |
| GET | `/predictions/match/{home_id}/{away_id}` | Full prediction for any pairing |
| GET | `/simulation/tournament?n=5000` | Monte Carlo round-by-round + championship odds |
| GET | `/models/comparison` | Poisson vs classifier vs baseline accuracy |
| POST | `/ingest/refresh` | Manually pull fresh results and re-run the models |

## Configuration

Environment variables (in `backend/.env` or the shell):

| Variable | Default | Purpose |
|----------|---------|---------|
| `API_FOOTBALL_KEY` | — | API-Football key (required) |
| `DATABASE_URL` | SQLite at `data/matches.db` | Swap in Postgres without code changes |
| `ENABLE_SCHEDULER` | `1` | Set `0` to disable the periodic refresh |
| `REFRESH_INTERVAL_MINUTES` | `180` | How often the scheduler refreshes results |

## Notes

- **Bracket structure:** the API does not expose FIFA's official position-slot pairings or
  the best-thirds lookup table, and the 2026 bracket isn't finalised, so the simulator uses
  a strength-tiered seeding (group winners > runners-up > best thirds, by Elo). This logic is
  isolated in `simulator._build_bracket`, so pinning the real pairings later is a small change.
- **Model comparison** is illustrative, not a true backtest — both models read the current
  post-tournament Elo, so the accuracy figures are somewhat in-sample.
