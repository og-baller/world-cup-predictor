"""
APScheduler job: periodically refresh results from the API and re-run the
models, so the dashboard's ratings, predictions, and simulation stay current
without manual intervention.

The interval is REFRESH_INTERVAL_MINUTES (default 180). Set ENABLE_SCHEDULER=0
to turn it off (e.g. in tests, or to avoid spending API requests in dev). The
job runs in a background thread, so its synchronous DB/HTTP work never blocks
the FastAPI event loop.
"""

import os

from apscheduler.schedulers.background import BackgroundScheduler

_scheduler = BackgroundScheduler()


def refresh_and_reprice() -> tuple[int, int, int, int]:
    """Pull fresh results, recompute Elo, and invalidate the simulation cache.

    This is the single source of truth shared by the scheduled job and the
    POST /ingest/refresh endpoint.
    """
    from app.data import ingest
    from app.db.session import SessionLocal
    from app.models.elo import compute_ratings

    counts = ingest.run()
    session = SessionLocal()
    try:
        compute_ratings(session)
    finally:
        session.close()

    # Drop cached simulation odds so the next request recomputes on fresh data.
    try:
        from app.api import routes
        routes._SIM_CACHE.clear()
    except Exception:
        pass

    return counts


def _job() -> None:
    try:
        teams, fixtures, groups, players = refresh_and_reprice()
        print(f"[scheduler] refreshed: {teams} teams, {fixtures} fixtures, {groups} grouped, {players} players")
    except Exception as e:  # a transient API error must not kill the scheduler
        print(f"[scheduler] refresh failed: {e}")


def start_scheduler() -> None:
    if os.getenv("ENABLE_SCHEDULER", "1").lower() not in ("1", "true", "yes"):
        print("[scheduler] disabled via ENABLE_SCHEDULER")
        return
    if _scheduler.running:
        return
    minutes = int(os.getenv("REFRESH_INTERVAL_MINUTES", "180"))
    _scheduler.add_job(_job, "interval", minutes=minutes, id="refresh", replace_existing=True)
    _scheduler.start()
    print(f"[scheduler] started; refreshing every {minutes} min")


def shutdown_scheduler() -> None:
    if _scheduler.running:
        _scheduler.shutdown(wait=False)
