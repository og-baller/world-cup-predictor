"""
Monte Carlo bracket simulator — the headline feature.

For each of N simulations we:
  1. Play out the remaining group-stage matches by sampling a scoreline from the
     Dixon-Coles score matrix (so simulated results carry realistic goal counts).
  2. Compute final group tables from the real played results plus the simulated
     ones, and rank each group (points, goal difference, goals for, random
     tie-break).
  3. Take the 12 group winners, 12 runners-up, and the 8 best third-placed teams
     into a 32-team knockout bracket.
  4. Seed the bracket in strength tiers — winners, then runners-up, then thirds,
     ordered by Elo within each tier — and lay them out with the standard
     single-elimination seeding so strong teams meet late. Knockout matches are
     resolved by P(team advances) = P(win) + 0.5 * P(draw) (a draw goes to a
     coin-flip penalty shootout).
  5. Walk the bracket to a champion, tallying how far every team gets.

Averaged over many runs this yields each team's probability of qualifying and of
reaching each subsequent round, up to lifting the trophy. Re-run it after every
ingest and the odds shift with the new results.

Note on the bracket: the API does not expose FIFA's full position-slot pairings
or the best-thirds lookup table, and the 2026 bracket isn't finalised yet, so we
use a strength-tiered seeding rather than the exact official slotting. The
matchup-construction step is isolated in `_build_bracket`, so pinning the real
pairings later is a localized change.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.db.models import Match, Team
from app.models.elo import get_current_ratings
from app.models.poisson import MAX_GOALS, expected_goals, score_matrix

GROUP_LIKE = "Group Stage%"


def _seed_slots(n: int) -> list[int]:
    """Standard single-elimination seeding order for a bracket of size n.

    Returns seed numbers (1-based) in slot order; adjacent pairs are matchups.
    For n=4 -> [1, 4, 2, 3] so seeds 1 and 2 can only meet in the final.
    """
    slots = [1, 2]
    while len(slots) < n:
        size = len(slots) * 2
        nxt = []
        for s in slots:
            nxt.append(s)
            nxt.append(size + 1 - s)
        slots = nxt
    return slots


def _ko_winprob(rating_a: float, rating_b: float) -> float:
    """P(team A advances past B) in a knockout (draw -> 50/50 shootout)."""
    matrix = score_matrix(*expected_goals(rating_a, rating_b))
    p_a = float(np.tril(matrix, -1).sum())
    p_draw = float(np.trace(matrix))
    return p_a + 0.5 * p_draw


def _build_bracket(winners, runners, thirds, ratings, seed_slots) -> list[int]:
    """Seed 32 qualifiers into bracket slot order, by strength tier then Elo."""
    by_elo = lambda tid: ratings.get(tid, 0.0)
    seeds = (
        sorted(winners, key=by_elo, reverse=True)
        + sorted(runners, key=by_elo, reverse=True)
        + sorted(thirds, key=by_elo, reverse=True)
    )
    return [seeds[s - 1] for s in seed_slots]


def simulate_tournament(session, n_sims: int = 5000, seed: int | None = None) -> dict:
    rng = np.random.default_rng(seed)
    ratings = get_current_ratings(session)
    teams = session.query(Team).all()

    groups: dict[str, list[int]] = {}
    for t in teams:
        if t.group:
            groups.setdefault(t.group, []).append(t.id)

    # Base standings (points / goals) from the real, already-played group games.
    base = {t.id: {"pts": 0, "gf": 0, "ga": 0} for t in teams}
    played = (
        session.query(Match)
        .filter(Match.round.like(GROUP_LIKE))
        .filter(Match.status.in_(Match.FINISHED_STATUSES))
        .filter(Match.home_goals.isnot(None), Match.away_goals.isnot(None))
        .all()
    )
    for m in played:
        h, a = base.get(m.home_team_id), base.get(m.away_team_id)
        if not h or not a:
            continue
        hg, ag = m.home_goals, m.away_goals
        h["gf"] += hg; h["ga"] += ag
        a["gf"] += ag; a["ga"] += hg
        if hg > ag:
            h["pts"] += 3
        elif hg < ag:
            a["pts"] += 3
        else:
            h["pts"] += 1; a["pts"] += 1

    # Pre-sample scorelines for each remaining group match (fixed pairings), so
    # the per-simulation loop is just array indexing.
    remaining = (
        session.query(Match)
        .filter(Match.round.like(GROUP_LIKE))
        .filter(Match.status == "NS")
        .filter(Match.home_team_id.isnot(None), Match.away_team_id.isnot(None))
        .all()
    )
    dim = MAX_GOALS + 1
    presampled = []
    for m in remaining:
        flat = score_matrix(
            *expected_goals(ratings.get(m.home_team_id, 1500.0),
                            ratings.get(m.away_team_id, 1500.0))
        ).flatten()
        idx = rng.choice(flat.size, size=n_sims, p=flat)
        presampled.append((m.home_team_id, m.away_team_id, idx // dim, idx % dim))

    # Precompute knockout advance probabilities for every pairing (symmetric).
    ids = [t.id for t in teams]
    winprob: dict[tuple[int, int], float] = {}
    for x in range(len(ids)):
        for y in range(x + 1, len(ids)):
            i, j = ids[x], ids[y]
            p = _ko_winprob(ratings.get(i, 1500.0), ratings.get(j, 1500.0))
            winprob[(i, j)] = p
            winprob[(j, i)] = 1.0 - p

    stages = ["qualify", "r16", "qf", "sf", "final", "champion"]
    counts = {t.id: {s: 0 for s in stages} for t in teams}
    seed_slots = _seed_slots(32)
    gd = lambda s: s["gf"] - s["ga"]

    for sim in range(n_sims):
        st = {tid: dict(v) for tid, v in base.items()}
        for (h, a, hg_arr, ag_arr) in presampled:
            hg, ag = int(hg_arr[sim]), int(ag_arr[sim])
            st[h]["gf"] += hg; st[h]["ga"] += ag
            st[a]["gf"] += ag; st[a]["ga"] += hg
            if hg > ag:
                st[h]["pts"] += 3
            elif hg < ag:
                st[a]["pts"] += 3
            else:
                st[h]["pts"] += 1; st[a]["pts"] += 1

        winners, runners, thirds = [], [], []
        for members in groups.values():
            ranked = sorted(
                members,
                key=lambda tid: (st[tid]["pts"], gd(st[tid]), st[tid]["gf"], rng.random()),
                reverse=True,
            )
            winners.append(ranked[0])
            runners.append(ranked[1])
            thirds.append(ranked[2])

        best_thirds = sorted(
            thirds,
            key=lambda tid: (st[tid]["pts"], gd(st[tid]), st[tid]["gf"], rng.random()),
            reverse=True,
        )[:8]

        bracket = _build_bracket(winners, runners, best_thirds, ratings, seed_slots)
        for tid in bracket:
            counts[tid]["qualify"] += 1

        current = bracket
        for label in ["r16", "qf", "sf", "final", "champion"]:
            nxt = []
            for k in range(0, len(current), 2):
                a, b = current[k], current[k + 1]
                winner = a if rng.random() < winprob[(a, b)] else b
                counts[winner][label] += 1
                nxt.append(winner)
            current = nxt

    results = []
    for t in teams:
        c = counts[t.id]
        results.append({
            "team_id": t.id,
            "name": t.name,
            "group": t.group,
            "elo": round(ratings.get(t.id, 0.0), 1),
            "p_qualify": c["qualify"] / n_sims,
            "p_r16": c["r16"] / n_sims,
            "p_qf": c["qf"] / n_sims,
            "p_sf": c["sf"] / n_sims,
            "p_final": c["final"] / n_sims,
            "p_champion": c["champion"] / n_sims,
        })
    results.sort(key=lambda r: r["p_champion"], reverse=True)
    return {"simulations": n_sims, "teams": results}


if __name__ == "__main__":
    from app.db.session import SessionLocal

    session = SessionLocal()
    try:
        out = simulate_tournament(session, n_sims=3000, seed=42)
        print(f"Monte Carlo tournament odds ({out['simulations']} sims)\n")
        print(f"{'Team':<18}{'Grp':>4}{'Elo':>8}{'Champ':>8}{'Final':>8}{'SF':>8}{'QF':>8}")
        for r in out["teams"][:14]:
            print(f"{r['name']:<18}{r['group'] or '':>4}{r['elo']:>8.0f}"
                  f"{r['p_champion']*100:>7.1f}%{r['p_final']*100:>7.1f}%"
                  f"{r['p_sf']*100:>7.1f}%{r['p_qf']*100:>7.1f}%")
        total = sum(r["p_champion"] for r in out["teams"])
        print(f"\nSum of champion probabilities (should be ~1.0): {total:.3f}")
    finally:
        session.close()
