"""
Composite player ranking — a single "WC Index" built from each player's
tournament stats, in the same from-scratch spirit as the Elo and Poisson models.

No single stat captures "best player": a clinical striker, a creative playmaker,
and a metronomic deep midfielder all stand out in different columns. So we blend
several, each normalised so they're comparable, into one weighted score.

How the index is built (over the pool of players who clear a minutes floor):
  1. Each input metric is turned into a z-score (how many standard deviations a
     player sits above/below the pool average for that metric). z-scores put
     goals, assists, rating, and involvement on the same scale before weighting.
  2. The z-scores are combined with the WEIGHTS below into one composite number.
  3. That composite is min-max rescaled to a friendly 0–100 "index" for display.

The minutes floor matters: a player with one lucky 10-minute cameo can post a
gaudy average rating or a goal-per-90 off the charts. Requiring a real sample
(MIN_MINUTES) keeps the leaderboard honest. The floor is only applied to the
composite ranking — explicit single-stat sorts (e.g. "most goals") show everyone.

All of this is computed at query time, so the weights are tunable here without
re-ingesting any data.
"""

from app.db.models import Player, Team

# --- tunable knobs ---------------------------------------------------------

# Weights sum to 1.0. Rating is the API's holistic per-match grade (rewards
# defenders/keepers too); goals and assists capture end product; involvement
# (shots + key passes per 90) rewards players who consistently create danger.
WEIGHTS = {
    "rating": 0.35,
    "goals": 0.30,
    "assists": 0.20,
    "involvement": 0.15,
}

# Below this we don't trust per-90 rates or average ratings. Set to 120 (roughly
# 1.5 matches) while the tournament is still in the group stage, so emerging top
# scorers qualify before everyone has racked up two full games.
MIN_MINUTES = 120

# Sort keys the leaderboard accepts -> the player attribute they map to.
# "score" and "ga" (goals+assists) are computed, not stored.
_STAT_SORTS = {
    "goals": "goals",
    "assists": "assists",
    "rating": "rating",
    "minutes": "minutes",
    "shots": "shots",
    "key_passes": "key_passes",
}


# --- scoring ---------------------------------------------------------------


def _zscores(values: list[float]) -> list[float]:
    """Standardise a list of numbers to z-scores (mean 0, sd 1).

    If every value is identical (sd 0), everyone scores 0 on that metric.
    """
    n = len(values)
    if n == 0:
        return []
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / n
    sd = var ** 0.5
    if sd == 0:
        return [0.0] * n
    return [(v - mean) / sd for v in values]


def _per90(total: float, minutes: float) -> float:
    """A rate per 90 minutes; 0 when the player has no minutes."""
    return (total / minutes) * 90 if minutes else 0.0


def _composite(eligible: list[Player]) -> dict[int, float]:
    """Return {player_id: 0–100 index} for the eligible (above-floor) pool."""
    if not eligible:
        return {}

    ratings = [p.rating or 0.0 for p in eligible]
    goals = [float(p.goals or 0) for p in eligible]
    assists = [float(p.assists or 0) for p in eligible]
    involvement = [
        _per90((p.shots or 0) + (p.key_passes or 0), p.minutes or 0) for p in eligible
    ]

    z_rating = _zscores(ratings)
    z_goals = _zscores(goals)
    z_assists = _zscores(assists)
    z_invol = _zscores(involvement)

    raw = [
        WEIGHTS["rating"] * zr
        + WEIGHTS["goals"] * zg
        + WEIGHTS["assists"] * za
        + WEIGHTS["involvement"] * zi
        for zr, zg, za, zi in zip(z_rating, z_goals, z_assists, z_invol)
    ]

    # Rescale the composite to 0–100 so the index reads nicely in the UI.
    lo, hi = min(raw), max(raw)
    span = hi - lo
    return {
        p.id: round(((r - lo) / span) * 100, 1) if span else 50.0
        for p, r in zip(eligible, raw)
    }


def rank_players(
    session,
    limit: int | None = None,
    sort: str = "score",
    team_id: int | None = None,
    position: str | None = None,
) -> list[dict]:
    """Rank players by the composite index (default) or by a single stat.

    - sort="score": only players above MIN_MINUTES, ordered by the WC Index.
    - sort=<stat>:   all players, ordered by that stat; index still shown when
                     the player clears the floor (else null).

    `team_id` and `position` narrow the pool *before* ranking. `limit` trims the
    result (e.g. limit=10 for the Top 10 headline view).
    """
    query = session.query(Player)
    if team_id is not None:
        query = query.filter(Player.team_id == team_id)
    if position is not None:
        query = query.filter(Player.position == position)
    players = query.all()

    # The index is always computed over the eligible pool of the *filtered* set,
    # so e.g. a team-filtered view ranks that team's players against each other.
    eligible = [p for p in players if (p.minutes or 0) >= MIN_MINUTES]
    index = _composite(eligible)

    names = {t.id: t.name for t in session.query(Team).all()}

    rows = []
    for p in players:
        rows.append(
            {
                "id": p.id,
                "name": p.name,
                "photo": p.photo,
                "position": p.position,
                "team_id": p.team_id,
                "team": names.get(p.team_id),
                "appearances": p.appearances,
                "minutes": p.minutes,
                "rating": p.rating,
                "goals": p.goals,
                "assists": p.assists,
                "ga": (p.goals or 0) + (p.assists or 0),
                "shots": p.shots,
                "key_passes": p.key_passes,
                "yellow": p.yellow,
                "red": p.red,
                "score": index.get(p.id),
            }
        )

    if sort == "score":
        # Top-players view: drop sub-floor players, best index first.
        rows = [r for r in rows if r["score"] is not None]
        rows.sort(key=lambda r: r["score"], reverse=True)
    elif sort == "ga":
        rows.sort(key=lambda r: (r["ga"], r["score"] or 0), reverse=True)
    else:
        attr = _STAT_SORTS.get(sort, "goals")
        rows.sort(key=lambda r: (r[attr] is None, -(r[attr] or 0)))

    # Stamp the displayed rank after sorting.
    for i, r in enumerate(rows, start=1):
        r["rank"] = i

    if limit is not None:
        rows = rows[:limit]
    return rows
