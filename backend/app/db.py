"""Database layer. SQLite by default, so nothing needs installing; Postgres when
DATABASE_URL points to one (see docker-compose.yml)."""

import os

from sqlalchemy import JSON, Boolean, Column, Date, DateTime, Float, Integer, String, Text, create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./pa_intelligence.db")

# SQLite needs this when used across threads (FastAPI's default); Postgres doesn't accept it.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class WeeklyRecord(Base):
    """One figure for one week. `measure` says which: sales, trips, waiting time..."""

    __tablename__ = "weekly_records"

    id = Column(Integer, primary_key=True)
    room = Column(String, nullable=False, default="practice", server_default="practice", index=True)
    date = Column(Date, nullable=False, index=True)
    region = Column(String, nullable=False)   # where: region, area, site
    product = Column(String, nullable=False)  # what: product, service, clinic
    measure = Column(String, nullable=False, index=True)
    value = Column(Float)  # empty when the file had no readable figure
    count = Column(Float)  # units or trips behind a money figure, if known


class AgentRun(Base):
    """One row per piece of work an agent did. This is the daily record."""

    __tablename__ = "agent_runs"

    id = Column(Integer, primary_key=True)
    room = Column(String, nullable=False, default="practice", server_default="practice")
    agent = Column(String, nullable=False, index=True)
    task = Column(String, nullable=False)
    started = Column(DateTime, nullable=False, index=True)  # London time
    status = Column(String, nullable=False)
    confidence = Column(String)
    mode = Column(String)
    ms = Column(Integer)


class LoadedData(Base):
    """Which file is loaded in a room, and how to talk about it (one row a room)."""

    __tablename__ = "loaded_data"

    id = Column(Integer, primary_key=True)
    room = Column(String, nullable=False, default="practice", server_default="practice")
    name = Column(String, nullable=False)
    sample = Column(Boolean, nullable=False, default=False)
    private = Column(Boolean, nullable=False, default=True)  # True: never sent to an outside AI
    profile = Column(Text, nullable=False)  # JSON: sector, words and measures
    watching = Column(String, nullable=False)  # key of the measure being watched


class Experiment(Base):
    """One action a person agreed to try, and what came of it."""

    __tablename__ = "actions"

    id = Column(Integer, primary_key=True)
    room = Column(String, nullable=False, index=True)
    agent = Column(String, nullable=False)
    focus = Column(String, nullable=False)
    action = Column(Text, nullable=False)
    product = Column(String, nullable=False)
    region = Column(String, nullable=False)
    measure = Column(String, nullable=False)  # empty when only the person can say
    target = Column(Float, nullable=False)
    better = Column(String, nullable=False)  # up or down
    started = Column(Date, nullable=False)
    status = Column(String, nullable=False, default="doing")  # doing, worked, missed
    note = Column(Text, nullable=False, default="")


class Review(Base):
    """One customer review, with private details already hidden."""

    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True)
    room = Column(String, nullable=False, index=True)
    text = Column(Text, nullable=False)
    rating = Column(Float)  # out of 5, if the file had one
    date = Column(Date)  # if the file had one


class QualityReport(Base):
    __tablename__ = "quality_reports"

    id = Column(Integer, primary_key=True)
    made = Column(DateTime, nullable=False)  # London time
    report = Column(Text, nullable=False)  # JSON


class Fault(Base):
    """One way the app broke, and how often. Never the error's own words."""

    __tablename__ = "faults"

    id = Column(Integer, primary_key=True)
    room = Column(String, nullable=False, index=True)
    kind = Column(String, nullable=False)
    place = Column(String, nullable=False)  # file and line
    doing = Column(String, nullable=False)
    first = Column(DateTime, nullable=False)  # London time
    last = Column(DateTime, nullable=False)
    times = Column(Integer, nullable=False, default=1)
    seen = Column(Boolean, nullable=False, default=False)


class DataVersion(Base):
    """One saved state of a room's figures, so any change can be undone."""

    __tablename__ = "data_versions"

    id = Column(Integer, primary_key=True)
    room = Column(String, nullable=False, index=True)
    made = Column(DateTime, nullable=False)  # London time
    note = Column(Text, nullable=False)
    weeks = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)  # compressed JSON


class Prediction(Base):
    """One forecast for one week, kept so it can be marked later."""

    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True)
    room = Column(String, nullable=False, index=True)
    measure = Column(String, nullable=False)
    region = Column(String, nullable=False)
    product = Column(String, nullable=False)
    week = Column(Date, nullable=False)
    value = Column(Float, nullable=False)
    confidence = Column(String)
    made = Column(DateTime, nullable=False)  # London time


class Person(Base):
    """Someone who may sign in. The password itself is never stored."""

    __tablename__ = "people"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False, unique=True)
    password = Column(String, nullable=False)  # salt$hash
    role = Column(String, nullable=False)  # owner, editor, viewer
    floors = Column(Text, nullable=False, default="[]")  # JSON list
    must_change = Column(Boolean, nullable=False, default=True)


class SignIn(Base):
    __tablename__ = "sign_ins"

    token = Column(String, primary_key=True)  # hash of the token in the browser's cookie
    person = Column(Integer, nullable=False, index=True)
    expires = Column(DateTime, nullable=False)  # UTC


class Attempt(Base):
    """A wrong password, kept for 15 minutes."""

    __tablename__ = "attempts"

    id = Column(Integer, primary_key=True)
    key = Column(String, nullable=False, index=True)
    at = Column(DateTime, nullable=False)  # UTC


class Note(Base):
    """Small facts about the app itself, such as when a backup was last downloaded."""

    __tablename__ = "notes"

    key = Column(String, primary_key=True)
    value = Column(Text, nullable=False)


class CustomerStudy(Base):
    """What the orders file said about customers as groups. No names, and not the file."""

    __tablename__ = "customer_studies"

    room = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    sample = Column(Boolean, nullable=False, default=False)
    made = Column(DateTime, nullable=False)  # London time
    report = Column(Text, nullable=False)  # JSON


class SideFigure(Base):
    """A weekly total from a second source, such as website visits beside a taxi company's trips."""

    __tablename__ = "side_figures"

    room = Column(String, primary_key=True)
    source = Column(String, primary_key=True)
    measure = Column(String, primary_key=True)
    week = Column(Date, primary_key=True)
    value = Column(Float, nullable=False)


class Connection(Base):
    """A business's own account, connected by its owner. Never part of a backup."""

    __tablename__ = "connections"

    room = Column(String, primary_key=True)
    provider = Column(String, primary_key=True)
    ticket = Column(Text, nullable=False)  # the permission they gave, locked
    made = Column(DateTime, nullable=False)  # London time
    account = Column(String)  # the name shown on the screen
    place = Column(String)  # which shop or website, when the account has several
    places = Column(JSON)
    last = Column(DateTime)  # last good reading
    tried = Column(DateTime)
    said = Column(Text)
    problem = Column(Text)
    alert = Column(Text)


class Post(Base):
    """One reel, video or post, as the platform counted it on the day of the file."""

    __tablename__ = "posts"

    id = Column(Integer, primary_key=True)
    room = Column(String, nullable=False, index=True)
    platform = Column(String, nullable=False)
    posted = Column(DateTime, nullable=False)
    title = Column(Text, nullable=False, default="")
    topic = Column(String, nullable=False, default="")
    seconds = Column(Float)
    views = Column(Float, nullable=False)
    likes = Column(Float)
    comments = Column(Float)
    saves = Column(Float)
    shares = Column(Float)
    follows = Column(Float)
    watched = Column(Float)  # average share of the video watched, in percent


class PostFile(Base):
    __tablename__ = "post_files"

    id = Column(Integer, primary_key=True)
    room = Column(String, nullable=False, index=True)
    platform = Column(String, nullable=False)
    name = Column(String, nullable=False)
    sample = Column(Boolean, nullable=False, default=False)
    counted = Column(DateTime, nullable=False)  # when the figures were taken
    timed = Column(Boolean, nullable=False, default=True)  # False: the file has dates but no times


class ReviewFile(Base):
    __tablename__ = "review_files"

    room = Column(String, primary_key=True)
    name = Column(String, nullable=False)


def init_db():
    Base.metadata.create_all(bind=engine)
    with engine.begin() as db:  # rooms came later: older rows belong to the practice room
        for table in ("weekly_records", "agent_runs", "loaded_data"):
            if "room" not in {c["name"] for c in inspect(db).get_columns(table)}:
                db.execute(text(f"ALTER TABLE {table} ADD COLUMN room VARCHAR NOT NULL DEFAULT 'practice'"))
        if "date" not in {c["name"] for c in inspect(db).get_columns("reviews")}:
            db.execute(text("ALTER TABLE reviews ADD COLUMN date DATE"))
