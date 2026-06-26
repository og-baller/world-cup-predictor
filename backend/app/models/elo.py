"""
Elo rating engine.

Each team carries a single rating. After every played match we update both
teams from the result and their pre-match ratings:

    R_new = R_old + K * G * (actual - expected)

where
    expected = 1 / (1 + 10^((R_opp - R_team) / 400))
    actual   = 1.0 win / 0.5 draw / 0.0 loss
    G        = margin-of-victory multiplier (a 3-0 moves more than a 1-0)

World Cup matches are played at neutral venues, so there is no home-field
term in the expected score. This is the engine that makes the downstream
probabilities "update as games are played": re-run it after each ingest and
every rating shifts to reflect the new results.

The functions at the top are pure (easy to test); `compute_ratings` is the
stateful part that reads played matches from the DB and rewrites the rating
history table.
"""

import sys
from pathlib import Path

# Allow running directly: `python app/models/elo.py` from the backend/ folder.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.db.models import Match, Rating, Team
from app.db.session import SessionLocal, init_db

# Every team starts here. A flat prior keeps the engine honest — results, not
# our assumptions, separate the teams. (Seeding from FIFA rank is a later tweak.)
BASE_RATING = 1500.0

# K controls how fast ratings move. The World Football Elo system weights World
# Cup finals matches the most heavily; 60 is its value for this competition.
K_FACTOR = 60.0


def expected_score(rating_team: float, rating_opponent: float) -> float:
    """Probability-like expected result for `team` vs `opponent` (neutral site)."""
    return 1.0 / (1.0 + 10 ** ((rating_opponent - rating_team) / 400.0))


def mov_multiplier(goal_difference: int) -> float:
    """Margin-of-victory multiplier (World Football Elo convention).

    1 goal -> 1.0, 2 goals -> 1.5, 3 -> 1.75, 4 -> 1.875, ... so blowouts move
    ratings more than narrow wins, but with diminishing returns.
    """
    gd = abs(goal_difference)
    if gd <= 1:
        return 1.0
    if gd == 2:
        return 1.5
    return (11.0 + gd) / 8.0


def update_ratings(
    rating_home: float,
    rating_away: float,
    home_goals: int,
    away_goals: int,
    k: float = K_FACTOR,
) -> tuple[float, float]:
    """Return (new_home_rating, new_away_rating) for one played match."""
    if home_goals > away_goals:
        actual_home = 1.0
    elif home_goals < away_goals:
        actual_home = 0.0
    else:
        actual_home = 0.5
    actual_away = 1.0 - actual_home

    exp_home = expected_score(rating_home, rating_away)
    exp_away = 1.0 - exp_home

    swing = k * mov_multiplier(home_goals - away_goals)
    new_home = rating_home + swing * (actual_home - exp_home)
    new_away = rating_away + swing * (actual_away - exp_away)
    return new_home, new_away


def _played_matches(session) -> list[Match]:
    """All finished matches with a recorded score, in chronological order."""
    matches = (
        session.query(Match)
        .filter(Match.status.in_(Match.FINISHED_STATUSES))
        .filter(Match.home_goals.isnot(None), Match.away_goals.isnot(None))
        .order_by(Match.date.asc(), Match.id.asc())
        .all()
    )
    return matches


def compute_ratings(session) -> dict[int, float]:
    """Replay every played match in order, rebuilding the rating history table.

    Wipes and recreates the `ratings` rows so the engine is idempotent: running
    it after a fresh ingest always yields the one true history. Returns the
    final {team_id: rating} mapping.
    """
    matches = _played_matches(session)

    # Seed every team at the base rating.
    ratings: dict[int, float] = {
        team.id: BASE_RATING for team in session.query(Team).all()
    }

    # Full recompute: clear prior history before rewriting it.
    session.query(Rating).delete()

    # Anchor the timeline with a seed row per team (match_id=None) dated to the
    # first kickoff, so rating-over-time charts have a starting point.
    seed_date = matches[0].date if matches else None
    for team_id, rating in ratings.items():
        session.add(
            Rating(team_id=team_id, rating=rating, match_id=None, date=seed_date)
        )

    # Replay matches, recording the post-match rating for both teams each time.
    for match in matches:
        home_id, away_id = match.home_team_id, match.away_team_id
        if home_id is None or away_id is None:
            continue

        r_home = ratings.get(home_id, BASE_RATING)
        r_away = ratings.get(away_id, BASE_RATING)

        new_home, new_away = update_ratings(
            r_home, r_away, match.home_goals, match.away_goals
        )
        ratings[home_id] = new_home
        ratings[away_id] = new_away

        session.add(
            Rating(team_id=home_id, rating=new_home, match_id=match.id, date=match.date)
        )
        session.add(
            Rating(team_id=away_id, rating=new_away, match_id=match.id, date=match.date)
        )

    session.commit()
    return ratings


def get_current_ratings(session) -> dict[int, float]:
    """Latest rating per team, for the predictor and simulator to consume."""
    latest: dict[int, float] = {}
    for r in session.query(Rating).order_by(Rating.id.asc()).all():
        latest[r.team_id] = r.rating  # later (higher-id) rows overwrite earlier
    return latest


def run() -> dict[int, float]:
    init_db()
    session = SessionLocal()
    try:
        return compute_ratings(session)
    finally:
        session.close()


if __name__ == "__main__":
    print("Computing Elo ratings from played matches...\n")
    session = SessionLocal()
    try:
        init_db()
        ratings = compute_ratings(session)
        names = {t.id: t.name for t in session.query(Team).all()}
        history_rows = session.query(Rating).count()
        ranked = sorted(ratings.items(), key=lambda kv: kv[1], reverse=True)

        print(f"Processed {len(_played_matches(session))} played matches "
              f"-> {history_rows} rating-history rows.\n")
        print("Top 10:")
        for rank, (tid, r) in enumerate(ranked[:10], 1):
            print(f"  {rank:>2}. {names.get(tid, '?'):<20} {r:7.1f}")
        print("\nBottom 5:")
        for tid, r in ranked[-5:]:
            print(f"      {names.get(tid, '?'):<20} {r:7.1f}")
    finally:
        session.close()
