"""The senior data analyst's page: right totals, plain about gaps, and stopped if one number is wrong."""
import copy
import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.agents import analyst
from app.agents.checker import check_report
from app.agents.forecaster import forecast_next_period
from app.main import app
from app.sectors import PRESETS
from tests.test_api import client as practice, no_key  # noqa: F401

FARES = {**PRESETS["transport"]["measures"][0], "counted": "trips"}
WAIT = {**PRESETS["health"]["measures"][0], "counted": "appointments"}


@pytest.fixture(autouse=True)
def clean():
    yield
    practice.post("/data/sample")


def _rows(items):
    weeks = pd.date_range("2026-10-05", periods=8, freq="7D")
    return pd.DataFrame([{"date": w, "product": "Ride", "region": r, "value": float(v), "count": float(c)}
                         for r, pairs in items.items() for w, (v, c) in zip(weeks, pairs)])


def _page(rows, m):
    return analyst.write(rows, rows, m, forecast_next_period(analyst.totals(rows, m, True)["series"]), None, [])


def _raw(rows):
    return [{**r, "date": r["date"].date()} for r in rows.to_dict("records")]


RIDES = _rows({"East": [(1000, 50)] * 4 + [(1200, 60)] * 4, "West": [(500, 10)] * 4 + [(400, 10)] * 4})


def test_four_numbers_are_right():
    tiles = {t["key"]: t for t in _page(RIDES, FARES)["tiles"]}
    assert (tiles["total"]["value"], tiles["total"]["change"], tiles["total"]["tone"]) == ("£6,400", 6.7, "better")
    assert (tiles["count"]["value"], tiles["count"]["change"]) == ("280", 16.7)
    assert (tiles["each"]["value"], tiles["each"]["change"], tiles["each"]["tone"]) == ("£22.86", -8.6, "same")
    assert len(tiles) == 4 and tiles["each"]["label"] == "Average per trip"


def test_a_big_clinic_counts_more_and_a_rise_is_bad():
    page = _page(_rows({"North": [(10, 90)] * 4 + [(20, 90)] * 4, "South": [(30, 10)] * 8}), WAIT)
    assert page["totals"]["before"] == 12 and page["totals"]["now"] == 21
    assert page["tiles"][0]["tone"] == "worse" and "a rise is bad news" in page["headline"]


def test_a_small_number_is_not_called_a_boom():
    page = _page(_rows({"East": [(2, 0)] * 4 + [(8, 0)] * 4}), PRESETS["website"]["measures"][0])
    assert page["tiles"][0]["change"] is None and "%" not in page["headline"] and "by chance" in page["headline"]


def _numbers(x, path=()):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _numbers(v, (*path, k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _numbers(v, (*path, i))
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        yield path


def test_a_small_good_change_is_not_hidden_by_many_big_falls():
    page = _page(_rows({f"Town {i}": [(900 + i, 10)] * 4 + [(500, 10)] * 4 for i in range(20)} | {"Good": [(100, 5)] * 4 + [(130, 5)] * 4}), FARES)
    assert len(page["moves"]) == 8 and "Ride, Good" in [x["name"] for x in page["moves"]] and "8 of 21" in page["moves_note"]


def test_changing_any_one_figure_stops_the_release():
    page, rows = _page(RIDES, FARES), _raw(RIDES)
    assert check_report(page, rows, FARES)["passed"]
    tried = 0
    for path in _numbers({k: page[k] for k in ("totals", "tiles", "moves")}):
        if path[-1] in ("weeks", "gaps", "each_before", "each_now"):  # not shown as figures of their own
            continue
        wrong = copy.deepcopy(page)
        at = wrong
        for step in path[:-1]:
            at = at[step]
        at[path[-1]] += 1
        assert not check_report(wrong, rows, FARES)["passed"], path
        tried += 1
    assert tried > 15
    for key in ("headline", "detail", "weekly_note", "moves_note"):
        assert not check_report({**page, key: page[key] + " It cost £777."}, rows, FARES)["passed"]


def test_missing_weeks_are_said_and_lower_the_confidence():
    page = _page(RIDES.drop(RIDES.index[6]), FARES)
    assert "1 weekly figure is missing" in page["weekly_note"] and page["sure"]["level"] == "low"


@pytest.mark.parametrize("which", ["real_shop", "shop", "taxi", "hospital", "website"])
def test_every_sector_and_measure_gets_a_page(which):
    loaded = practice.post("/data/sample", json={"which": which}).json()
    for m in loaded["measures"]:
        practice.post("/data/settings", json={"watch": m["key"]})
        r = practice.post("/analyst/report", json={})
        assert r.status_code == 200, r.text
        assert len(r.json()["tiles"]) == 4 and r.json()["figures_checked"] > 10


def _team():
    p = practice.get("/manager/review").json()["pick"]
    full = practice.get("/analysis/full", params={"region": p["region"], "product": p["product"]}).json()
    return {"region": p["region"], "product": p["product"], "investigation": full["investigation"], "decision": full["decision"]}


def test_an_invented_figure_from_the_ai_never_reaches_the_page():
    body = _team()
    assert "could not be traced" not in practice.post("/analyst/report", json=body).json()["why"]
    for part, key in (("investigation", "explanation"), ("decision", "recommendation")):
        bad = copy.deepcopy(body)
        bad[part][key] = "A rival took £98,765 of sales."
        page = practice.post("/analyst/report", json=bad).json()
        assert "98,765" not in json.dumps(page) and "could not be traced" in page["why"]


def test_rows_with_no_place_count_in_the_total_but_not_as_a_fall():
    csv = "week,service,area,trips\n" + "".join(
        f"2026-{d},Ride,{a},{n}\n" for i, d in enumerate(["10-05", "10-12", "10-19", "10-26", "11-02", "11-09", "11-16", "11-23"])
        for a, n in (("North", 50), ("Area not recorded", 20 if i < 3 else 0)) if n)
    practice.post("/data/upload", json={"name": "t.csv", "csv": csv})
    page = practice.post("/analyst/report", json={}).json()
    assert page["totals"]["before"] == 260 and [x["region"] for x in page["moves"]] == ["North"]
    assert page["unrecorded"].startswith("13% of trips") and "in the totals but not in this chart" in page["unrecorded"]


def test_her_work_is_logged():
    practice.post("/analyst/report", json={})
    assert practice.get("/team/log").json()["runs"][0]["name"] == "Pushpanjali"
    assert "analyst" not in {a["id"] for a in TestClient(app, headers={"X-Room": "quality"}).get("/team").json()["agents"]}
