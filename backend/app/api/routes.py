"""
FastAPI routes — the endpoints the React dashboard consumes.

Handlers stay thin: they read from the DB session and call the Elo/Poisson
models. Standings are recomputed from our own match rows (not proxied from the
API) so the tables stay consistent with everything else we derive.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.models import Match, Rating, Team
from app.db.session import get_session
from app.models.elo import get_current_ratings
from app.models.player_rank import MIN_MINUTES, WEIGHTS, rank_players
from app.models.poisson import predict, predict_by_ids
from app.models.simulator import simulate_tournament

router = APIRouter()

# Simulation is the one expensive endpoint, and its result only changes when new
# results are ingested. Cache it in memory and clear on /ingest/refresh.
_SIM_CACHE: dict = {}

# --- helpers ---------------------------------------------------------------


def _team_match_view(match: Match, team_id: int, names: dict[int, str]) -> dict:
    """Describe a match from one team's perspective (home/away, result, score)."""
    is_home = match.home_team_id == team_id
    opp_id = match.away_team_id if is_home else match.home_team_id
    gf = match.home_goals if is_home else match.away_goals
    ga = match.away_goals if is_home else match.home_goals

    result = None
    if match.is_played and gf is not None and ga is not None:
        result = "W" if gf > ga else "L" if gf < ga else "D"

    return {
        "match_id": match.id,
        "date": match.date.isoformat() if match.date else None,
        "round": match.round,
        "home_away": "H" if is_home else "A",
        "opponent_id": opp_id,
        "opponent": names.get(opp_id),
        "goals_for": gf,
        "goals_against": ga,
        "result": result,
        "status": match.status,
    }


def _compute_standings(session: Session) -> list[dict]:
    """Build group tables from played group-stage matches in our DB."""
    teams = session.query(Team).all()
    table = {
        t.id: {
            "team_id": t.id, "name": t.name, "group": t.group,
            "played": 0, "won": 0, "drawn": 0, "lost": 0,
            "gf": 0, "ga": 0, "gd": 0, "points": 0,
        }
        for t in teams
    }

    group_matches = (
        session.query(Match)
        .filter(Match.round.like("Group Stage%"))
        .filter(Match.status.in_(Match.FINISHED_STATUSES))
        .filter(Match.home_goals.isnot(None), Match.away_goals.isnot(None))
        .all()
    )
    for m in group_matches:
        h, a = table.get(m.home_team_id), table.get(m.away_team_id)
        if not h or not a:
            continue
        hg, ag = m.home_goals, m.away_goals
        h["played"] += 1
        a["played"] += 1
        h["gf"] += hg; h["ga"] += ag
        a["gf"] += ag; a["ga"] += hg
        if hg > ag:
            h["won"] += 1; h["points"] += 3; a["lost"] += 1
        elif hg < ag:
            a["won"] += 1; a["points"] += 3; h["lost"] += 1
        else:
            h["drawn"] += 1; a["drawn"] += 1
            h["points"] += 1; a["points"] += 1

    # Group the rows and sort each table by points, then goal difference, then GF.
    grouped: dict[str, list[dict]] = {}
    for row in table.values():
        if not row["group"]:
            continue
        row["gd"] = row["gf"] - row["ga"]
        grouped.setdefault(row["group"], []).append(row)

    for rows in grouped.values():
        rows.sort(key=lambda r: (r["points"], r["gd"], r["gf"]), reverse=True)

    return [{"group": g, "table": grouped[g]} for g in sorted(grouped)]


# --- teams -----------------------------------------------------------------


@router.get("/teams")
def list_teams(session: Session = Depends(get_session)):
    """All teams with their current Elo rating and group."""
    ratings = get_current_ratings(session)
    teams = session.query(Team).all()
    out = [
        {
            "id": t.id,
            "name": t.name,
            "code": t.code,
            "country": t.country,
            "logo": t.logo,
            "group": t.group,
            "elo": round(ratings.get(t.id), 1) if t.id in ratings else None,
        }
        for t in teams
    ]
    out.sort(key=lambda x: (x["elo"] is None, -(x["elo"] or 0)))
    return out


@router.get("/teams/{team_id}")
def team_detail(team_id: int, session: Session = Depends(get_session)):
    """Team detail: rating history, played results, and upcoming fixtures."""
    team = session.get(Team, team_id)
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found")

    names = {t.id: t.name for t in session.query(Team).all()}

    history = [
        {
            "date": r.date.isoformat() if r.date else None,
            "rating": round(r.rating, 1),
            "match_id": r.match_id,
        }
        for r in session.query(Rating)
        .filter(Rating.team_id == team_id)
        .order_by(Rating.id.asc())
        .all()
    ]

    involved = (
        session.query(Match)
        .filter((Match.home_team_id == team_id) | (Match.away_team_id == team_id))
        .order_by(Match.date.asc())
        .all()
    )
    results = [_team_match_view(m, team_id, names) for m in involved if m.is_played]
    upcoming = [_team_match_view(m, team_id, names) for m in involved if not m.is_played]

    ratings = get_current_ratings(session)
    return {
        "id": team.id,
        "name": team.name,
        "code": team.code,
        "country": team.country,
        "logo": team.logo,
        "group": team.group,
        "elo": round(ratings.get(team.id), 1) if team.id in ratings else None,
        "rating_history": history,
        "results": results,
        "upcoming": upcoming,
    }


# --- standings -------------------------------------------------------------


@router.get("/standings")
def standings(session: Session = Depends(get_session)):
    """Group tables computed from our own match data."""
    return _compute_standings(session)


# --- players ---------------------------------------------------------------

# Stats the leaderboard may be sorted by. "score" is the composite WC Index.
_ALLOWED_SORTS = {"score", "ga", "goals", "assists", "rating", "minutes", "shots", "key_passes"}


@router.get("/players/leaderboard")
def players_leaderboard(
    limit: int | None = None,
    sort: str = "score",
    team: int | None = None,
    position: str | None = None,
    session: Session = Depends(get_session),
):
    """Ranked players by composite WC Index (default) or a single stat.

    Pass limit=10 for the Top 10 headline; omit it for the full table. `team`
    filters by team id and `position` by "Attacker"/"Midfielder"/etc.
    """
    if sort not in _ALLOWED_SORTS:
        raise HTTPException(status_code=400, detail=f"sort must be one of {sorted(_ALLOWED_SORTS)}")
    if limit is not None:
        limit = max(1, min(limit, 500))

    players = rank_players(session, limit=limit, sort=sort, team_id=team, position=position)
    return {
        "scoring": {"weights": WEIGHTS, "min_minutes": MIN_MINUTES},
        "sort": sort,
        "count": len(players),
        "players": players,
    }


# --- predictions -----------------------------------------------------------


def _format_prediction(p: dict) -> dict:
    i, j = p["most_likely_score"]
    return {
        "expected_goals": {
            "home": round(p["lambda_home"], 2),
            "away": round(p["lambda_away"], 2),
        },
        "probabilities": {
            "home": round(p["p_home"], 4),
            "draw": round(p["p_draw"], 4),
            "away": round(p["p_away"], 4),
        },
        "most_likely_score": {"home": i, "away": j},
        "top_scores": [
            {"home": a, "away": b, "prob": round(pr, 4)}
            for (a, b), pr in p["top_scores"]
        ],
    }


@router.get("/predictions/upcoming")
def predictions_upcoming(session: Session = Depends(get_session)):
    """W/D/L + most-likely score for every scheduled match with known teams."""
    ratings = get_current_ratings(session)
    names = {t.id: t.name for t in session.query(Team).all()}

    upcoming = (
        session.query(Match)
        .filter(Match.status == "NS")
        .filter(Match.home_team_id.isnot(None), Match.away_team_id.isnot(None))
        .order_by(Match.date.asc())
        .all()
    )

    out = []
    for m in upcoming:
        from app.models.elo import BASE_RATING
        p = predict(
            ratings.get(m.home_team_id, BASE_RATING),
            ratings.get(m.away_team_id, BASE_RATING),
        )
        entry = {
            "match_id": m.id,
            "date": m.date.isoformat() if m.date else None,
            "round": m.round,
            "home": {"id": m.home_team_id, "name": names.get(m.home_team_id)},
            "away": {"id": m.away_team_id, "name": names.get(m.away_team_id)},
            "prediction": _format_prediction(p),
        }
        out.append(entry)
    return out


@router.get("/predictions/match/{home_id}/{away_id}")
def prediction_match(
    home_id: int, away_id: int, session: Session = Depends(get_session)
):
    """Full prediction for any pairing, real or hypothetical."""
    home = session.get(Team, home_id)
    away = session.get(Team, away_id)
    if home is None or away is None:
        raise HTTPException(status_code=404, detail="Team not found")

    p = predict_by_ids(session, home_id, away_id)
    return {
        "home": {"id": home.id, "name": home.name},
        "away": {"id": away.id, "name": away.name},
        "prediction": _format_prediction(p),
    }


# --- simulation ------------------------------------------------------------


@router.get("/simulation/tournament")
def simulation_tournament(
    n: int = 5000, refresh: bool = False, session: Session = Depends(get_session)
):
    """Monte Carlo tournament odds: each team's chance of reaching each round."""
    n = max(500, min(n, 50000))  # keep the request bounded
    if refresh or n not in _SIM_CACHE:
        _SIM_CACHE.clear()
        _SIM_CACHE[n] = simulate_tournament(session, n_sims=n)
    return _SIM_CACHE[n]


# --- ingest ----------------------------------------------------------------


@router.post("/ingest/refresh")
def ingest_refresh():
    """Pull fresh results from the API, then recompute Elo ratings."""
    from app.data import sources
    from app.scheduler import refresh_and_reprice

    try:
        n_teams, n_fixtures, n_groups, n_players = refresh_and_reprice()
    except sources.APIFootballError as e:
        raise HTTPException(status_code=502, detail=str(e))

    return {
        "teams": n_teams,
        "fixtures": n_fixtures,
        "grouped": n_groups,
        "players": n_players,
        "status": "ratings recomputed",
    }


# --- model comparison ------------------------------------------------------


@router.get("/models/comparison")
def models_comparison(session: Session = Depends(get_session)):
    """Accuracy of the Poisson model vs a scikit-learn classifier vs baseline."""
    from app.models.classifier import evaluate

    return evaluate(session)
