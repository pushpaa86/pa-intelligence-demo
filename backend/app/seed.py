"""The example files. `python -m app.seed` goes back to the made-up shop."""

from datetime import datetime
from pathlib import Path

import pandas as pd

from app import orders, posts, reviews, side
from app.db import LoadedData, SessionLocal, WeeklyRecord, init_db
from app.demo import DEMO
from app.importer import Imported, convert, read_csv, save
from app.rooms import _current
from app.sectors import PRESETS, RETAIL_SALES

FOLDER = Path(__file__).resolve().parent.parent.parent / "data"

# key: (file, sector, name shown, made up?, keep away from the outside AI?)
EXAMPLES = {
    "shop": ("sample_sales.csv", "retail", "Small shop (made up)", True, False),
    "taxi": ("sample_transport.csv", "transport", "Taxi company (made up)", True, False),
    "hospital": ("sample_hospital.csv", "health", "Hospital clinics (made up)", True, False),
    "website": ("sample_website.csv", "website", "Clothes website (made up)", True, False),
    "real_shop": ("online_retail_weekly_shop.csv", "retail", "UK online shop, 2011 (real)", False, False),
}


def examples() -> list[dict]:
    """Practice files stay in the practice room, so they never overwrite real figures."""
    mine = {"practice": ["shop", "taxi", "hospital", "website", "real_shop"], "web": ["website"]}.get(_current.get(), [])
    return [{"key": k, "name": EXAMPLES[k][2]} for k in mine if (FOLDER / EXAMPLES[k][0]).exists()]


def seed(which: str = "shop") -> list[str]:
    file, sector, name, sample, private = EXAMPLES[which]
    init_db()
    if which == "shop":  # kept as it is, with one missing figure, to show how gaps are handled
        df = pd.read_csv(FOLDER / file, parse_dates=["date"]).rename(columns={"units_sold": "count", "revenue": "value"})
        profile = {"sector": sector, "label": PRESETS[sector]["label"], "item": "product", "place": "region",
                   "measures": [RETAIL_SALES]}
        data = Imported(df.assign(measure="sales"), profile, [])
    else:
        data = convert(read_csv((FOLDER / file).read_text(encoding="utf-8")), sector)
    save(data, name, sample, private)
    return data.notes


def sample_reviews() -> int:
    """Real public reviews of a clothes shop."""
    text = (FOLDER / "sample_reviews.csv").read_text(encoding="utf-8")
    return reviews.save(read_csv(text), "Clothes shop reviews (public data)")


def sample_orders() -> None:
    """A made-up gift shop's orders. Mugs and tea are bought together on purpose, and some customers drift away."""
    orders.save(read_csv((FOLDER / "sample_orders.csv").read_text(encoding="utf-8")), "Gift shop orders (made up)", True)


def sample_visits() -> None:
    """Made-up website visits beside the made-up taxi company, so the joined report has two sources to compare."""
    session = SessionLocal()
    try:
        found = sorted(w for (w,) in session.query(WeeklyRecord.date).filter(WeeklyRecord.room == _current.get()).distinct())
    finally:
        session.close()
    side.save("Website visits (made up)", {"visits": {w: 410.0 + (i * 37) % 23 for i, w in enumerate(found)}})


def sample_posts() -> int:
    """A made-up cooking page. Snack recipes do better in it on purpose; everything else is luck."""
    text = (FOLDER / "sample_posts.csv").read_text(encoding="utf-8")
    return posts.save(read_csv(text), "Cooking page (made up)", "Instagram", True, datetime(2026, 12, 14, 12))["posts"]


def seed_if_empty():
    """Only rooms with no data, so restarting the app never wipes an upload."""
    init_db()
    first = {"shop": "real_shop", "taxi": "taxi", "hospital": "hospital", "online": "website"} if DEMO else {"practice": "shop", "web": "website"}
    for name, which in first.items():
        if which == "real_shop" and not (FOLDER / EXAMPLES[which][0]).exists():
            which = "shop"
        session = SessionLocal()
        try:
            empty = session.query(LoadedData).filter(LoadedData.room == name).first() is None
        finally:
            session.close()
        if empty and (FOLDER / EXAMPLES[which][0]).exists():
            token = _current.set(name)
            try:
                seed(which)
                if name == "online":
                    sample_reviews()
                if name == "shop" and DEMO:
                    sample_orders()
                if name == "taxi":
                    sample_visits()
            finally:
                _current.reset(token)
    token = _current.set("social")
    try:
        if not posts.files() and (FOLDER / "sample_posts.csv").exists():
            sample_posts()
    finally:
        _current.reset(token)


if __name__ == "__main__":
    seed()
