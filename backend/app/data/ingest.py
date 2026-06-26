"""
Phase 1 ingest: pull World Cup 2026 teams and fixtures from API-Football and
store them in the local database.

Idempotent: rows are upserted by their API id, so re-running refreshes scores
and statuses without creating duplicates. This is the function the scheduler
(Phase 7) and the POST /ingest/refresh endpoint will call.
"""

import sys
from datetime import datetime
from pathlib import Path

# Allow running directly (`python app/data/ingest.py` from backend/) by putting
# the backend/ folder on the import path so `app...` packages resolve.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.data import sources
from app.db.models import Match, Team
from app.db.session import SessionLocal, init_db


def _parse_dt(value):
    """Parse API-Football's ISO-8601 timestamps (e.g. 2026-06-11T16:00:00+00:00)."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def ingest_teams(session) -> int:
    """Fetch and upsert all teams for the tournament. Returns rows written."""
    rows = sources.get_teams()
    count = 0
    for row in rows:
        t = row.get("team") or {}
        tid = t.get("id")
        if not tid:
            continue

        team = session.get(Team, tid)
        if team is None:
            team = Team(id=tid)
            session.add(team)

        team.name = t.get("name")
        team.code = t.get("code")
        team.country = t.get("country")
        team.logo = t.get("logo")
        count += 1

    session.commit()
    return count


def ingest_fixtures(session) -> int:
    """Fetch and upsert all fixtures (played + upcoming). Returns rows written."""
    rows = sources.get_fixtures()
    count = 0
    for row in rows:
        fx = row.get("fixture") or {}
        league = row.get("league") or {}
        teams = row.get("teams") or {}
        goals = row.get("goals") or {}
        score = row.get("score") or {}
        halftime = score.get("halftime") or {}

        fid = fx.get("id")
        if not fid:
            continue

        match = session.get(Match, fid)
        if match is None:
            match = Match(id=fid)
            session.add(match)

        match.date = _parse_dt(fx.get("date"))
        match.season = league.get("season")
        match.league_id = league.get("id")
        match.round = league.get("round")
        match.status = (fx.get("status") or {}).get("short")
        match.home_team_id = (teams.get("home") or {}).get("id")
        match.away_team_id = (teams.get("away") or {}).get("id")
        match.home_goals = goals.get("home")
        match.away_goals = goals.get("away")
        match.home_goals_ht = halftime.get("home")
        match.away_goals_ht = halftime.get("away")
        count += 1

    session.commit()
    return count


def ingest_standings(session) -> int:
    """Set each team's group letter from the standings endpoint.

    Best-effort: the group tables themselves are recomputed from match data, so
    a standings hiccup must not break the results ingest. Returns teams tagged.
    """
    try:
        data = sources.get_standings()
    except sources.APIFootballError as e:
        print(f"  (standings skipped: {e})")
        return 0

    if not data:
        return 0

    groups = ((data[0] or {}).get("league") or {}).get("standings") or []
    count = 0
    for group in groups:
        for entry in group:
            tid = (entry.get("team") or {}).get("id")
            if not tid:
                continue
            team = session.get(Team, tid)
            if team is None:
                continue

            # Only accept real group labels like "Group A".."Group L". The API
            # also returns ranking lists (e.g. "Group Stage" for third-placed
            # teams) that we must not let overwrite a team's actual group.
            raw = (entry.get("group") or "").strip()
            if not raw.lower().startswith("group "):
                continue
            label = raw[len("group "):].strip()
            if not label.isalpha() or len(label) > 2:
                continue

            team.group = label
            count += 1

    session.commit()
    return count


def run() -> tuple[int, int, int]:
    """Create tables if needed, then ingest teams, fixtures, and group labels."""
    init_db()
    session = SessionLocal()
    try:
        n_teams = ingest_teams(session)
        n_fixtures = ingest_fixtures(session)
        n_groups = ingest_standings(session)
        return n_teams, n_fixtures, n_groups
    finally:
        session.close()


if __name__ == "__main__":
    print("Ingesting World Cup 2026 data from API-Football...\n")
    try:
        n_teams, n_fixtures, n_groups = run()
        print(f"  Teams ingested:    {n_teams}")
        print(f"  Fixtures ingested: {n_fixtures}")
        print(f"  Teams grouped:     {n_groups}")
        print("\nDone. Data written to the local SQLite database.")
    except sources.APIFootballError as e:
        print(f"Ingest failed:\n  {e}")
