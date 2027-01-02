"""Customer reviews, kept for each room. Names are never read from the file, and emails,
links, phone numbers and @names inside a review are hidden before it is saved."""

import pandas as pd

from app.agents.voice import hide_private
from app.db import Review, ReviewFile, SessionLocal
from app.importer import ImportProblem, _dates
from app.rooms import room
from app.sectors import DATE, tidy

MAX_REVIEWS = 20_000
TEXT = ["review text", "review", "reviews", "review body", "comment", "comments", "feedback", "customer feedback", "text", "content", "body"]
STARS = ["rating", "stars", "star rating", "overall rating", "review rating", "score"]


def save(raw: pd.DataFrame, name: str) -> int:
    """Replaces this room's reviews. A bad file changes nothing."""
    named = {}
    for c in raw.columns:
        named.setdefault(tidy(c), c)
    text = next((named[n] for n in TEXT if n in named), None)
    stars = next((named[n] for n in STARS if n in named), None)
    when = next((named[n] for n in ["review date", "date reviewed", "posted", "create time", *DATE] if n in named), None)
    if text is None:
        raise ImportProblem(f"Missing column: review. Found: {', '.join(map(str, raw.columns[:12]))}.")
    df = pd.DataFrame({"text": raw[text], "rating": pd.to_numeric(raw[stars], errors="coerce") if stars is not None else None})
    df["date"] = _dates(raw[when])[0] if when is not None else pd.NaT
    df = df[df["text"].notna() & (df["text"].astype(str).str.strip() != "")].head(MAX_REVIEWS)
    if df.empty:
        raise ImportProblem("No row had a review to read.")
    top = df["rating"].max() if stars is not None else None
    if pd.notna(top) and top > 5:  # scores out of 10 or 100
        df["rating"] = df["rating"] / (2 if top <= 10 else 20)
    session = SessionLocal()
    try:
        session.query(Review).filter(Review.room == room()).delete()
        session.query(ReviewFile).filter(ReviewFile.room == room()).delete()
        session.add(ReviewFile(room=room(), name=name[:120]))
        session.add_all(Review(room=room(), text=hide_private(str(t))[:3000], rating=float(r) if pd.notna(r) else None, date=d.date() if pd.notna(d) else None)
                        for t, r, d in zip(df["text"], df["rating"], df["date"]))
        session.commit()
    finally:
        session.close()
    return len(df)


def load() -> tuple[str | None, list[dict]]:
    session = SessionLocal()
    try:
        file = session.query(ReviewFile).filter(ReviewFile.room == room()).first()
        rows = session.query(Review).filter(Review.room == room()).all()
        return (file.name if file else None), [{"text": r.text, "rating": r.rating} for r in rows]
    finally:
        session.close()
