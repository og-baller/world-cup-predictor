"""
Optional second model: a scikit-learn multinomial logistic-regression W/D/L
classifier, for comparison against the Poisson / Dixon-Coles predictor.

Both models read the same Elo features (home rating, away rating, and their
difference), so this is an apples-to-apples test of which mapping from ratings
to outcomes predicts played results better. The classifier is scored with
k-fold cross-validation (honest out-of-fold accuracy); the Poisson model and a
most-common-class baseline are scored on the same games.

Caveat: the ratings used are the current post-tournament Elo, so all the numbers
are somewhat in-sample — this is an illustrative comparison, not a true backtest.
"""

import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.db.models import Match
from app.models.elo import get_current_ratings
from app.models.poisson import predict


def _dataset(session):
    """Feature matrix X = [elo_home, elo_away, elo_diff] and labels y in H/D/A."""
    ratings = get_current_ratings(session)
    matches = (
        session.query(Match)
        .filter(Match.status.in_(Match.FINISHED_STATUSES))
        .filter(Match.home_goals.isnot(None), Match.away_goals.isnot(None))
        .all()
    )
    X, y = [], []
    for m in matches:
        rh = ratings.get(m.home_team_id)
        ra = ratings.get(m.away_team_id)
        if rh is None or ra is None:
            continue
        X.append([rh, ra, rh - ra])
        hg, ag = m.home_goals, m.away_goals
        y.append("H" if hg > ag else "A" if hg < ag else "D")
    return np.array(X, dtype=float), np.array(y)


def _poisson_label(rating_home: float, rating_away: float) -> str:
    p = predict(rating_home, rating_away)
    probs = {"H": p["p_home"], "D": p["p_draw"], "A": p["p_away"]}
    return max(probs, key=probs.get)


def evaluate(session) -> dict:
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_predict
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    X, y = _dataset(session)
    n = len(y)
    dist = Counter(y)

    # Classifier scored with stratified k-fold CV (folds <= smallest class size).
    smallest_class = min(dist.values()) if dist else 2
    folds = max(2, min(5, smallest_class))
    clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    cv_pred = cross_val_predict(clf, X, y, cv=folds)
    clf_acc = float((cv_pred == y).mean())

    # Poisson / Dixon-Coles on the same matches.
    poisson_pred = np.array([_poisson_label(row[0], row[1]) for row in X])
    poisson_acc = float((poisson_pred == y).mean())

    # Baseline: always predict the most common outcome.
    base_label = dist.most_common(1)[0][0]
    base_acc = float((y == base_label).mean())

    return {
        "n_matches": n,
        "cv_folds": folds,
        "class_distribution": {
            "home": dist.get("H", 0),
            "draw": dist.get("D", 0),
            "away": dist.get("A", 0),
        },
        "models": [
            {"name": "Poisson / Dixon-Coles", "accuracy": poisson_acc},
            {"name": f"Logistic Regression ({folds}-fold CV)", "accuracy": clf_acc},
            {"name": "Baseline (most common)", "accuracy": base_acc},
        ],
    }


if __name__ == "__main__":
    from app.db.session import SessionLocal

    session = SessionLocal()
    try:
        out = evaluate(session)
        print(f"Model comparison on {out['n_matches']} matches "
              f"(H/D/A = {out['class_distribution']['home']}/"
              f"{out['class_distribution']['draw']}/{out['class_distribution']['away']}):\n")
        for m in out["models"]:
            print(f"  {m['name']:<32} {m['accuracy']*100:5.1f}%")
    finally:
        session.close()
