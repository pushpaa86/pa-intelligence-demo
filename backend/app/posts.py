"""Reads the files that Instagram (Meta Business Suite), YouTube Studio or a person's own
sheet give, one row for each post, and keeps them for the floor."""

import re
from datetime import datetime

import pandas as pd

from app.db import Post, PostFile, SessionLocal
from app.importer import ImportProblem, _dates, _numbers
from app.rooms import room
from app.sectors import tidy
from app.team import LONDON

MAX_POSTS = 5_000
COLUMNS = {
    "posted": ["publish time", "video publish time", "publishing date", "published", "posted", "date posted", "post date", "upload date", "date", "day"],
    "title": ["video title", "title", "description", "caption", "post", "name"],
    "topic": ["topic", "series", "theme", "category", "playlist"],
    "seconds": ["duration", "length", "seconds", "video length"],
    "views": ["views", "plays", "video views", "impressions"],
    "likes": ["likes", "reactions"], "comments": ["comments", "comments added"], "saves": ["saves", "saved"], "shares": ["shares", "sends"],
    "follows": ["follows", "subscribers", "subscribers gained", "new followers", "followers gained"],
    "watched": ["average percentage viewed", "average watched", "watched", "percentage viewed", "retention"],
}
# Tags that say nothing about the topic.
PLAIN_TAGS = re.compile(r"viral|reel|short|trend|explore|fyp|foryou|follow|like|insta|youtube|video|share|telugu|hindi|india|love|20\d\d", re.I)


def _seconds(col: pd.Series) -> pd.Series:
    """38, 0:38 and 1:02:03 all work."""
    def one(v):
        parts = str(v).strip().split(":")
        try:
            return sum(float(p) * 60 ** i for i, p in enumerate(reversed(parts)))
        except ValueError:
            return None
    return pd.to_numeric(col.map(one), errors="coerce")


def _topics(titles: pd.Series) -> pd.Series:
    """Without a topic column: the most used hashtag of the page that a post carries."""
    tags = titles.map(lambda t: list(dict.fromkeys(x.lower() for x in re.findall(r"#(\w{3,40})", t) if not PLAIN_TAGS.search(x))))
    count = tags.explode().value_counts()
    return tags.map(lambda ts: max(ts, key=lambda t: count[t]) if ts and max(count[t] for t in ts) >= 3 else "")


def _platform(named: dict, asked: str | None) -> str:
    if asked:
        return asked
    if {"video title", "video publish time", "average percentage viewed", "watch time"} & set(named):
        return "YouTube"
    if {"permalink", "account username", "saves", "post type"} & set(named):
        return "Instagram"
    raise ImportProblem("Is this Instagram or YouTube? Please choose one, then pick the file again.")


def read(raw: pd.DataFrame, platform: str | None = None) -> tuple[str, pd.DataFrame, bool]:
    named = {}
    for c in raw.columns:
        named.setdefault(tidy(c), c)
    platform = _platform(named, platform)
    col = {k: next((named[n] for n in names if n in named), None) for k, names in COLUMNS.items()}
    missing = [n for k, n in (("posted", "the date each post went out"), ("views", "views")) if col[k] is None]
    if missing:
        raise ImportProblem(f"Missing column: {', '.join(missing)}. Found: {', '.join(map(str, raw.columns[:12]))}.")
    when, _ = _dates(raw[col["posted"]])
    title = raw[col["title"]].fillna("").astype(str).str.strip().str.slice(0, 500) if col["title"] is not None else pd.Series("", index=raw.index)
    df = pd.DataFrame({"posted": when, "title": title})
    for k in ("views", "likes", "comments", "saves", "shares", "follows", "watched"):
        df[k] = _numbers(raw[col[k]]) if col[k] is not None else float("nan")
    df["seconds"] = _seconds(raw[col["seconds"]]) if col["seconds"] is not None else float("nan")
    df["topic"] = raw[col["topic"]].fillna("").astype(str).str.strip().str.slice(0, 60) if col["topic"] is not None else _topics(title)
    df = df[df["posted"].notna() & df["views"].notna() & (df["views"] >= 0)]  # YouTube's first row is a total, with no date
    if df.empty:
        raise ImportProblem("No row had a readable date and number of views.")
    if len(df) > MAX_POSTS:
        raise ImportProblem(f"The file has more than {MAX_POSTS:,} posts. Please choose a shorter period.")
    timed = bool((df["posted"].dt.hour + df["posted"].dt.minute > 0).any())
    return platform, df.sort_values("posted").reset_index(drop=True), timed


def save(raw: pd.DataFrame, name: str, platform: str | None = None, sample: bool = False, counted: datetime | None = None) -> dict:
    """Replaces this floor's posts for that platform. A bad file changes nothing."""
    platform, df, timed = read(raw, platform)
    counted = counted or datetime.now(LONDON).replace(tzinfo=None, microsecond=0)
    clean = lambda v: None if pd.isna(v) else float(v)
    session = SessionLocal()
    try:
        for t in (Post, PostFile):
            session.query(t).filter(t.room == room(), t.platform == platform).delete()
            if not sample:  # an example never mixes with real posts
                names = [f.platform for f in session.query(PostFile).filter(PostFile.room == room(), PostFile.sample.is_(True))]
                session.query(t).filter(t.room == room(), t.platform.in_(names)).delete()
        session.add(PostFile(room=room(), platform=platform, name=re.sub(r"[\x00-\x1f]", " ", name)[:120], sample=sample, counted=counted, timed=timed))
        session.add_all(Post(room=room(), platform=platform, posted=r.posted.to_pydatetime(), title=r.title, topic=r.topic,
                             **{k: clean(getattr(r, k)) for k in ("seconds", "views", "likes", "comments", "saves", "shares", "follows", "watched")})
                        for r in df.itertuples(index=False))
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    return {"platform": platform, "posts": len(df)}


def files() -> list[dict]:
    session = SessionLocal()
    try:
        return [{"platform": f.platform, "name": f.name, "sample": f.sample, "counted": f.counted, "timed": f.timed}
                for f in session.query(PostFile).filter(PostFile.room == room()).order_by(PostFile.platform)]
    finally:
        session.close()


def load(platform: str) -> list[dict]:
    session = SessionLocal()
    try:
        return [{c.name: getattr(p, c.name) for c in Post.__table__.columns if c.name not in ("room", "platform")}
                for p in session.query(Post).filter(Post.room == room(), Post.platform == platform).order_by(Post.posted)]
    finally:
        session.close()
