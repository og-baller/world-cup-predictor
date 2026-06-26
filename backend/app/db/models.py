"""
SQLAlchemy table definitions for the World Cup predictor.

Tables: teams, matches, ratings (Elo history), predictions.

Design note: we use plain, portable column types and a single declarative
Base so the same models work against SQLite now and Postgres later — moving
databases is a connection-URL change in session.py, not a schema rewrite.
"""

from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class Team(Base):
    __tablename__ = "teams"

    # Primary key is the API-Football team id, so re-ingesting upserts cleanly.
    id = Column(Integer, primary_key=True, autoincrement=False)
    name = Column(String, nullable=False)
    code = Column(String)          # e.g. "FRA"
    country = Column(String)
    logo = Column(String)          # URL to crest image
    group = Column(String)         # populated later from standings (e.g. "A")

    home_matches = relationship(
        "Match", foreign_keys="Match.home_team_id", back_populates="home_team"
    )
    away_matches = relationship(
        "Match", foreign_keys="Match.away_team_id", back_populates="away_team"
    )
    ratings = relationship("Rating", back_populates="team")


class Match(Base):
    __tablename__ = "matches"

    # Primary key is the API-Football fixture id (idempotent re-ingest).
    id = Column(Integer, primary_key=True, autoincrement=False)
    date = Column(DateTime)
    season = Column(Integer)
    league_id = Column(Integer)
    round = Column(String)         # e.g. "Group Stage - 1", "Round of 32"
    status = Column(String)        # short status code: "NS", "FT", "AET", "PEN"

    home_team_id = Column(Integer, ForeignKey("teams.id"))
    away_team_id = Column(Integer, ForeignKey("teams.id"))

    # Goals are null until the match is played.
    home_goals = Column(Integer)
    away_goals = Column(Integer)
    home_goals_ht = Column(Integer)
    away_goals_ht = Column(Integer)

    home_team = relationship(
        "Team", foreign_keys=[home_team_id], back_populates="home_matches"
    )
    away_team = relationship(
        "Team", foreign_keys=[away_team_id], back_populates="away_matches"
    )

    # Status codes API-Football uses for a completed match.
    FINISHED_STATUSES = {"FT", "AET", "PEN"}

    @property
    def is_played(self) -> bool:
        return self.status in self.FINISHED_STATUSES


class Rating(Base):
    """One row per team per rating change — the Elo history timeline."""

    __tablename__ = "ratings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    rating = Column(Float, nullable=False)
    # The match after which this rating was set; null marks a seed/initial rating.
    match_id = Column(Integer, ForeignKey("matches.id"))
    date = Column(DateTime)

    team = relationship("Team", back_populates="ratings")


class Player(Base):
    """One row per player with their cumulative tournament statistics.

    Stats are upserted on each ingest from API-Football's /players endpoint, so
    re-running refreshes totals (goals, minutes, rating) without duplicating.
    The composite ranking is computed at query time (see models/player_rank.py)
    rather than stored, so its weights stay tunable without re-ingesting.
    """

    __tablename__ = "players"

    # Primary key is the API-Football player id (idempotent re-ingest).
    id = Column(Integer, primary_key=True, autoincrement=False)
    name = Column(String, nullable=False)
    photo = Column(String)             # URL to player headshot
    position = Column(String)          # "Attacker", "Midfielder", "Defender", "Goalkeeper"

    team_id = Column(Integer, ForeignKey("teams.id"))

    # Cumulative tournament stats (null until the player has featured).
    appearances = Column(Integer)
    minutes = Column(Integer)
    rating = Column(Float)             # API-Football's average match rating (~6–8)
    goals = Column(Integer)
    assists = Column(Integer)
    shots = Column(Integer)
    shots_on = Column(Integer)
    key_passes = Column(Integer)
    yellow = Column(Integer)
    red = Column(Integer)

    team = relationship("Team")


class Prediction(Base):
    """A stored W/D/L + scoreline prediction for a match or hypothetical pairing."""

    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(Integer, ForeignKey("matches.id"))
    home_team_id = Column(Integer, ForeignKey("teams.id"))
    away_team_id = Column(Integer, ForeignKey("teams.id"))

    p_home = Column(Float)
    p_draw = Column(Float)
    p_away = Column(Float)
    exp_home_goals = Column(Float)
    exp_away_goals = Column(Float)
    likely_home_goals = Column(Integer)
    likely_away_goals = Column(Integer)

    created_at = Column(DateTime, default=datetime.utcnow)
