"""
Poisson / Dixon-Coles match predictor.

Turns two Elo ratings into a full scoreline distribution, then collapses that
into W/D/L probabilities and a most-likely score.

How it works
------------
1. Expected goals from Elo. Each side's expected goals (lambda) is derived from
   the rating gap so that
       lambda_home / lambda_away = 10 ^ ((R_home - R_away) / SCALE)
   while their geometric mean stays at the tournament average MU. A bigger
   rating edge means more expected goals for the favourite and fewer for the
   underdog, with total scoring roughly preserved. World Cup games are at
   neutral venues, so the home-advantage term defaults to zero.

2. Score matrix. With independent Poisson marginals, P(home=i, away=j) is the
   outer product of the two PMFs over a 0..MAX_GOALS grid.

3. Dixon-Coles correction. Plain Poisson underweights the cluster of low
   scores (0-0, 1-0, 0-1, 1-1) and the draws within it. The Dixon-Coles tau
   factors (with dependence parameter rho) reweight exactly those four cells;
   we then renormalise so the matrix sums to 1.

4. Aggregate. Sum the lower triangle for a home win, the diagonal for a draw,
   the upper triangle for an away win; the largest single cell is the most
   likely exact score.

Strength is fed from the Elo engine, per the spec. With only a few group-stage
games per team, deriving goals from ratings is far more robust than fitting 96
attack/defence parameters from ~60 matches.
"""

import sys
from pathlib import Path

import numpy as np
from scipy.stats import poisson

# Allow running directly: `python app/models/poisson.py` from the backend/ folder.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.models.elo import BASE_RATING, get_current_ratings

# Average goals scored by one team in a World Cup match (~2.7 total per game).
MU = 1.35
# Rating points per factor-of-10 change in the goals ratio (ties to Elo's 400).
ELO_SCALE = 400.0
# Dixon-Coles low-score dependence parameter (their estimated value ~ -0.13).
RHO = -0.13
# Score grid runs 0..MAX_GOALS for each team; 10 captures essentially all mass.
MAX_GOALS = 10


def expected_goals(
    rating_home: float,
    rating_away: float,
    mu: float = MU,
    scale: float = ELO_SCALE,
    home_advantage: float = 0.0,
) -> tuple[float, float]:
    """Map two ratings to (lambda_home, lambda_away) expected goals.

    home_advantage is an additive rating bonus for the home side; leave it at 0
    for neutral-site World Cup matches.
    """
    diff = (rating_home + home_advantage) - rating_away
    lambda_home = mu * 10 ** (diff / (2 * scale))
    lambda_away = mu * 10 ** (-diff / (2 * scale))
    return lambda_home, lambda_away


def _dixon_coles_tau(lambda_home: float, lambda_away: float, rho: float) -> np.ndarray:
    """The 2x2 multiplicative corrections for the (0/1, 0/1) score cells."""
    return np.array(
        [
            [1.0 - lambda_home * lambda_away * rho, 1.0 + lambda_home * rho],
            [1.0 + lambda_away * rho, 1.0 - rho],
        ]
    )


def score_matrix(
    lambda_home: float,
    lambda_away: float,
    max_goals: int = MAX_GOALS,
    rho: float = RHO,
) -> np.ndarray:
    """Renormalised P(home=i, away=j) matrix with the Dixon-Coles correction."""
    goals = np.arange(max_goals + 1)
    home_pmf = poisson.pmf(goals, lambda_home)
    away_pmf = poisson.pmf(goals, lambda_away)

    matrix = np.outer(home_pmf, away_pmf)
    matrix[:2, :2] *= _dixon_coles_tau(lambda_home, lambda_away, rho)
    matrix /= matrix.sum()
    return matrix


def predict(
    rating_home: float,
    rating_away: float,
    home_advantage: float = 0.0,
    top_n: int = 5,
) -> dict:
    """Full prediction for a pairing given the two Elo ratings."""
    lambda_home, lambda_away = expected_goals(
        rating_home, rating_away, home_advantage=home_advantage
    )
    matrix = score_matrix(lambda_home, lambda_away)

    p_home = float(np.tril(matrix, -1).sum())  # home scored more (i > j)
    p_draw = float(np.trace(matrix))           # i == j
    p_away = float(np.triu(matrix, 1).sum())   # away scored more (i < j)

    # Rank exact scorelines by probability.
    flat = [
        ((i, j), float(matrix[i, j]))
        for i in range(matrix.shape[0])
        for j in range(matrix.shape[1])
    ]
    flat.sort(key=lambda kv: kv[1], reverse=True)

    return {
        "lambda_home": lambda_home,
        "lambda_away": lambda_away,
        "p_home": p_home,
        "p_draw": p_draw,
        "p_away": p_away,
        "most_likely_score": flat[0][0],
        "top_scores": flat[:top_n],
    }


def predict_by_ids(session, home_id: int, away_id: int, **kwargs) -> dict:
    """Predict a pairing by team id, using the latest stored Elo ratings."""
    ratings = get_current_ratings(session)
    r_home = ratings.get(home_id, BASE_RATING)
    r_away = ratings.get(away_id, BASE_RATING)
    return predict(r_home, r_away, **kwargs)


if __name__ == "__main__":
    from app.db.session import SessionLocal
    from app.db.models import Team

    session = SessionLocal()
    try:
        ratings = get_current_ratings(session)
        by_name = {t.name: t.id for t in session.query(Team).all()}

        def show(home: str, away: str):
            hid, aid = by_name.get(home), by_name.get(away)
            if hid is None or aid is None:
                print(f"  (skipped {home} vs {away}: not found)")
                return
            p = predict(ratings[hid], ratings[aid])
            i, j = p["most_likely_score"]
            print(f"{home} ({ratings[hid]:.0f}) vs {away} ({ratings[aid]:.0f})")
            print(f"  xG: {p['lambda_home']:.2f} - {p['lambda_away']:.2f}")
            print(f"  W/D/L: {p['p_home']*100:5.1f}% / "
                  f"{p['p_draw']*100:5.1f}% / {p['p_away']*100:5.1f}%")
            tops = ", ".join(f"{a}-{b} ({pr*100:.0f}%)" for (a, b), pr in p["top_scores"][:3])
            print(f"  most likely: {i}-{j}   |   top: {tops}\n")

        # Sanity matrix sums to 1 and symmetry holds for equal ratings.
        m = score_matrix(*expected_goals(1500, 1500))
        print(f"Matrix mass (should be 1.0): {m.sum():.6f}")
        even = predict(1500, 1500)
        print(f"Equal teams W/D/L (home==away?): "
              f"{even['p_home']*100:.1f}% / {even['p_draw']*100:.1f}% / "
              f"{even['p_away']*100:.1f}%\n")

        print("Sample predictions (current ratings):\n")
        show("Argentina", "Tunisia")   # strong vs weak
        show("Brazil", "France")       # two heavyweights
        show("Spain", "Netherlands")   # evenly matched
    finally:
        session.close()
