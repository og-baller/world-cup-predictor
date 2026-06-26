# World Cup 2026 Match Predictor — Project Spec

## Goal
A dashboard that predicts World Cup match outcomes, tracks team stats, and updates probabilities as results come in. The 2026 tournament is live right now: group stage is finishing and the knockout round of 32 starts June 28, so there is real data to build against and a bracket to simulate.

## Design philosophy
The modeling is the point of this project, not the web framework. Build the rating and prediction models from scratch (they are simpler than they sound) and pull only **raw match results** from an external API. Do not borrow a third party's pre-computed ratings — building them yourself is what demonstrates skill.

If you would rather get a working dashboard up fast and refine models later, tell Claude Code to swap the custom models for a simpler baseline first. Otherwise proceed as written.

## Tech stack
- **Backend:** Python, FastAPI
- **Models:** NumPy / SciPy for the math. scikit-learn only for the optional comparison classifier in Phase 7.
- **Database:** SQLite to start (zero setup, one file). Structure the data layer so it can move to Postgres later without rewriting query logic.
- **Frontend:** React (Vite)
- **Scheduler:** APScheduler for periodic result refresh + re-prediction

## Data source
Primary recommendation: **API-Football** (api-sports.io, free tier via their site or RapidAPI). It reliably covers the 2026 World Cup with fixtures, results, and team data.

Alternative: **football-data.org** (simpler API). Before committing to it, verify the free tier actually includes the 2026 World Cup competition, since free-tier competition coverage there is limited.

Whichever is chosen: the API key goes in a `.env` file that is gitignored and never committed. The key is the user's to obtain and paste in — do not hardcode it.

## The models (build these yourself)

### 1. Elo rating engine (`models/elo.py`)
Each team carries a rating. After every played match, update both teams based on the result and the pre-match ratings.
- Standard Elo update: `R_new = R_old + K * (actual - expected)`, where `expected = 1 / (1 + 10^((R_opp - R_team)/400))`.
- Use a World Cup-appropriate K-factor and a margin-of-victory multiplier (a 3-0 should move ratings more than a 1-0). Seed initial ratings from a reasonable prior (e.g. a fixed base, optionally nudged by pre-tournament FIFA ranking).
- This is the engine that makes probabilities "update as games are played."

### 2. Poisson / Dixon-Coles match predictor (`models/poisson.py`)
Predict scorelines and derive win/draw/loss probabilities.
- Model each team's expected goals as a function of an attack strength, the opponent's defense strength, and a home/neutral adjustment. World Cup games are mostly neutral-site, so handle that explicitly.
- Use the Poisson PMF to build a score matrix, then sum the relevant cells for P(home win), P(draw), P(away win).
- Add the **Dixon-Coles low-score correction** so 0-0, 1-0, 0-1, 1-1 are not underweighted (Poisson's known weakness in soccer).
- Feed team strength from the Elo ratings and/or fit attack/defense parameters from observed goals.

### 3. Monte Carlo bracket simulator (`models/simulator.py`)
This is the headline feature. Using the match predictor as the per-game engine, simulate the entire remaining bracket thousands of times to produce each team's probability of reaching each round and winning the tournament. Re-run whenever new results land.

## Repo structure
```
world-cup-predictor/
  backend/
    app/
      main.py              # FastAPI entrypoint
      models/
        elo.py
        poisson.py
        simulator.py
      data/
        ingest.py          # pull results from the API into the DB
        sources.py         # API client + .env key loading
      db/
        models.py          # SQLAlchemy tables: teams, matches, ratings, predictions
        session.py
      api/
        routes.py          # endpoints below
      scheduler.py         # APScheduler job: refresh + re-predict
    requirements.txt
    .env.example           # API_KEY=  (real .env is gitignored)
  frontend/                # React + Vite app
  data/
    matches.db             # SQLite
  README.md
  SPEC.md
```

## API endpoints (FastAPI)
- `GET /teams` — list teams with current Elo and group
- `GET /teams/{id}` — team detail: rating history, results, upcoming fixtures
- `GET /standings` — group tables
- `GET /predictions/upcoming` — W/D/L + most likely scoreline for scheduled matches
- `GET /predictions/match/{home_id}/{away_id}` — full prediction for any pairing
- `GET /simulation/tournament` — each team's round-by-round and championship probabilities
- `POST /ingest/refresh` — manually trigger a results pull (also runs on schedule)

## Dashboard views (React)
- **Overview:** group standings + each team's current championship probability
- **Match predictions:** upcoming fixtures with probability bars and likely scores
- **Team page:** Elo rating-over-time chart, recent form, remaining path
- **Bracket simulator:** the Monte Carlo tournament odds, refreshing as results update

Use Recharts for the rating-over-time and probability charts.

## Build phases (do these in order)
1. Scaffold repo + dependencies. Set up the DB schema and the API client. Ingest current World Cup results into SQLite. Verify data lands correctly before any modeling.
2. Elo engine. Process all played matches in order, produce current ratings, store rating history.
3. Poisson + Dixon-Coles predictor. Validate against a few known results (does it give sane probabilities?).
4. FastAPI backend exposing the endpoints above.
5. React dashboard consuming the API (standings, predictions, team pages first).
6. Monte Carlo bracket simulator + the bracket view.
7. Scheduler for automatic refresh + re-prediction. (Optional) scikit-learn W/D/L classifier as a second model, with a small page comparing its accuracy to the Poisson model — a nice analytical centerpiece.

## Notes
- Keep the data layer clean enough that SQLite -> Postgres is a config change, not a rewrite.
- Commit early and often. A clean, runnable repo on GitHub is the deliverable an employer can actually clone.
- Write a README with setup steps (install, add API key, run backend, run frontend) so it runs from a fresh clone.
