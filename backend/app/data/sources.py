"""
API-Football data client.

Loads the API key from the project's .env file and provides simple functions
for the endpoints Phase 1 needs: account status, teams, and fixtures for the
2026 World Cup.

API-Football quirks worth knowing:
  - Every request is a GET to https://v3.football.api-sports.io
  - The key goes in the `x-apisports-key` header
  - The real data lives in the JSON `response` field
  - A request can return HTTP 200 but still contain an `errors` object
    (bad parameter, invalid key, or plan restriction), so we check for it
  - HTTP 429 means the daily request quota is used up
  - The free tier allows about 100 requests/day, so callers should cache
    results (store them in the database) rather than refetching every run
"""

import os
import requests
from dotenv import load_dotenv, find_dotenv

# Walk up the folder tree to find the nearest .env and load its variables.
# This finds backend/.env whether you run from backend/ or a subfolder.
load_dotenv(find_dotenv())

BASE_URL = "https://v3.football.api-sports.io"
API_KEY = os.getenv("API_FOOTBALL_KEY")

# World Cup 2026 identifiers in API-Football.
WORLD_CUP_LEAGUE_ID = 1
WORLD_CUP_SEASON = 2026


class APIFootballError(Exception):
    """Raised when the API returns an error or the key is missing."""


def _get(endpoint, params=None):
    """Make a GET request to API-Football and return its `response` payload.

    Raises APIFootballError with a readable message if anything goes wrong.
    """
    if not API_KEY:
        raise APIFootballError(
            "No API key found. Check that backend/.env exists and contains a "
            "line like API_FOOTBALL_KEY=your_key_here (no quotes, no spaces)."
        )

    headers = {"x-apisports-key": API_KEY}
    url = f"{BASE_URL}/{endpoint}"

    resp = requests.get(url, headers=headers, params=params, timeout=20)

    if resp.status_code == 429:
        raise APIFootballError(
            "Rate limit hit (HTTP 429). You have used today's request quota. "
            "The free tier allows about 100 requests per day."
        )

    resp.raise_for_status()  # raises on other HTTP errors (401, 500, etc.)

    data = resp.json()

    # API-Football can return 200 OK but still report problems in `errors`.
    errors = data.get("errors")
    if errors:
        raise APIFootballError(f"API returned errors: {errors}")

    return data.get("response", [])


def get_status():
    """Return account and quota info. Does NOT count against the daily quota."""
    return _get("status")


def get_teams(league=WORLD_CUP_LEAGUE_ID, season=WORLD_CUP_SEASON):
    """Return the teams competing in the given league and season."""
    return _get("teams", {"league": league, "season": season})


def get_fixtures(league=WORLD_CUP_LEAGUE_ID, season=WORLD_CUP_SEASON):
    """Return all fixtures (played and upcoming) for the league and season."""
    return _get("fixtures", {"league": league, "season": season})


def get_players(league=WORLD_CUP_LEAGUE_ID, season=WORLD_CUP_SEASON):
    """Return every player's tournament statistics, following pagination.

    The /players endpoint returns ~20 players per page and reports the total
    page count in `paging.total`. We loop until we've fetched them all. For the
    World Cup that's ~60+ pages (one request each) — trivial against the Pro
    plan's 7500/day quota, but it does mean this is the costliest ingest step.
    """
    all_rows = []
    page = 1
    while True:
        # _get returns only the `response` list, so request the raw payload here
        # to read `paging`. We replicate the same error handling _get applies.
        if not API_KEY:
            raise APIFootballError(
                "No API key found. Check that backend/.env exists and contains a "
                "line like API_FOOTBALL_KEY=your_key_here (no quotes, no spaces)."
            )
        headers = {"x-apisports-key": API_KEY}
        params = {"league": league, "season": season, "page": page}
        resp = requests.get(f"{BASE_URL}/players", headers=headers, params=params, timeout=20)
        if resp.status_code == 429:
            raise APIFootballError(
                "Rate limit hit (HTTP 429). You have used today's request quota."
            )
        resp.raise_for_status()
        data = resp.json()
        if data.get("errors"):
            raise APIFootballError(f"API returned errors: {data['errors']}")

        all_rows.extend(data.get("response", []))
        total_pages = (data.get("paging") or {}).get("total", 1)
        if page >= total_pages:
            break
        page += 1

    return all_rows


def get_standings(league=WORLD_CUP_LEAGUE_ID, season=WORLD_CUP_SEASON):
    """Return the group standings. We use these only to learn each team's group
    letter; the actual tables are recomputed from our own match data."""
    return _get("standings", {"league": league, "season": season})


if __name__ == "__main__":
    # Run `python sources.py` to check that the key loads and the API answers.
    # This uses the quota-free /status endpoint, so it costs you nothing.
    print("Checking API-Football connection...\n")
    try:
        status = get_status()  # /status returns a single info object
        subscription = status.get("subscription", {})
        quota = status.get("requests", {})

        print("Connection OK.")
        print(f"  Plan:     {subscription.get('plan')}")
        print(f"  Active:   {subscription.get('active')}")
        print(f"  Requests: {quota.get('current')} / {quota.get('limit_day')} used today")
    except APIFootballError as e:
        print(f"Something went wrong:\n  {e}")
