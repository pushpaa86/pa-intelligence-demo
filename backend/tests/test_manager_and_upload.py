import json

import pytest

from app.importer import ImportProblem, convert, read_csv
from tests.test_api import _fake_openai, client, no_key  # noqa: F401


@pytest.fixture(autouse=True)
def back_to_sample():
    yield
    client.post("/data/sample")


def _upload(csv, name="shop.csv"):
    return client.post("/data/upload", json={"name": name, "csv": csv, "private": False})


def _read(csv):
    data = convert(read_csv(csv))
    return data.weekly, data.notes


def test_manager_picks_biggest_fall_in_pounds():
    r = client.get("/manager/review").json()
    assert (r["pick"]["product"], r["pick"]["region"]) == ("Widget A", "North")
    assert r["checked"] == 4 and r["pick"]["status"] == "urgent"
    assert [f["change"] for f in r["problems"]] == sorted(f["change"] for f in r["problems"])


def test_manager_gives_no_task_when_nothing_changed():
    assert _upload("date,product,units,revenue\n2026-01-05,Tea,5,50\n2026-01-12,Tea,5,50\n").status_code == 200
    r = client.get("/manager/review").json()
    assert r["pick"] is None and r["counts"]["steady"] == 1


def test_work_is_sent_back_once_and_can_be_fixed(monkeypatch):
    _fake_openai(monkeypatch, "{}")
    import app.agents.investigator as inv
    calls = []

    def fake(system, user, required):
        calls.append(user)
        good = "£777" in user
        return {"explanation": "Fell 41.0%." if good else "Fell by £777.", "confidence": "medium", "mode": "AI"}

    monkeypatch.setattr(inv, "ask_json", fake)
    monkeypatch.setattr("app.agents.decision.ask_json",
                        lambda *a: {"recommendation": "y", "confidence": "medium"})
    body = client.get("/analysis/full", params={"region": "North", "product": "Widget A"}).json()
    assert len(calls) == 2 and body["check"]["passed"] and body["decision"]["confidence"] == "low"  # the forecast is low


def test_orders_become_whole_weeks_without_region():
    rows = ["Order Date,Item,Qty,Unit Price"]
    for day in range(1, 32):  # 1-31 January 2026: starts Thursday, ends Saturday
        rows.append(f'{day:02d}/01/2026,"Tea, green",2,"£1,000.50"')
    r = _upload("\n".join(rows))
    assert r.status_code == 200, r.text
    d = r.json()
    assert (d["weeks"], d["from"], d["to"]) == (3, "2026-01-05", "2026-01-19") and not d["sample"]
    assert client.get("/analysis/items").json()["items"] == [{"region": "All", "product": "Tea, green"}]
    a = client.get("/analysis/full", params={"region": "All", "product": "Tea, green"}).json()
    assert a["figures"]["pct_change"] == 0 and a["figures"]["average_now"] == pytest.approx(14007) and a["check"]["passed"] and " All" not in a["decision"]["recommendation"]


def test_us_dates_are_noticed():
    weekly, notes = _read("date,product,units,sales\n01/12/2026,A,1,5\n01/19/2026,A,1,5\n")
    assert [str(d.date()) for d in weekly["date"]] == ["2026-01-12", "2026-01-19"] and "US" in notes[0]


def test_only_latest_12_weeks_are_used():
    import pandas as pd
    days = pd.date_range("2025-01-06", periods=60, freq="7D")
    _upload("date,product,units,revenue\n" + "\n".join(f"{d.date()},A,1,{100 + i}" for i, d in enumerate(days)))
    m = client.get("/analysis/figures", params={"region": "All", "product": "A"}).json()
    assert len(m["weekly_series"]) == 12 and m["average_now"] == 157.5 and m["average_before"] == 153.5


def test_zero_sales_and_refunds_do_not_crash():
    csv = "date,product,units,revenue\n" + "\n".join(
        f"2026-01-{d:02d},{p},{u},{r}" for d, p, u, r in
        [(5, "A", 0, 0), (12, "A", 4, 40), (19, "A", 0, 0), (5, "B", 2, 20), (12, "B", -2, -20), (19, "B", 1, 10), (5, "C", 0, 0)])
    assert _upload(csv).status_code == 200
    assert client.get("/manager/review").json()["skipped"] == 2
    codes = [client.get("/analysis/full", params={"region": "All", "product": p}).status_code for p in "AB"]
    assert codes == [200, 404]  # B had refunds, not sales, in the earlier week


@pytest.mark.parametrize("csv,words", [
    ("", "could not be read"), ("a,b\n1,2\n", "Missing column"), ("date,product,units,revenue\nx,y,z,w\n", "No row"),
    ("date,product,units,revenue\n2026-01-05,A,1,1\n", "two weeks")])
def test_bad_file_is_explained_and_changes_nothing(csv, words):
    before = client.get("/data").json()
    r = _upload(csv)
    assert r.status_code == 422 and words in r.json()["detail"]
    assert client.get("/data").json() == before


def test_bad_rows_are_reported():
    with pytest.raises(ImportProblem):
        _read("date,product,units,revenue\n")
    _, notes = _read("date;product;units;revenue\n2026-01-05;A;1;1\n2026-01-12;A;1;1\n2026-01-12;A;;1\n")
    assert any("1 of 3 rows" in n for n in notes)


def test_product_that_stopped_selling_is_noticed():
    rows = ["date,product,units,revenue"]
    for d in ("05", "12", "19", "26"):
        rows.append(f"2026-01-{d},Tea,5,50")
        if d < "19":
            rows.append(f"2026-01-{d},Cups,5,90")
    rows.append("2026-01-26,Jam,,")
    rows += ["2026-01-05,Jam,1,10", "2026-01-12,Jam,1,10", "2026-01-19,Jam,1,10"]
    assert _upload("\n".join(rows)).status_code == 200
    pick = client.get("/manager/review").json()["pick"]
    assert pick["product"] == "Cups" and pick["pct_change"] == -100
    assert client.get("/analysis/full", params={"region": "All", "product": "Cups"}).status_code == 200
    jam = client.get("/analysis/figures", params={"region": "All", "product": "Jam"}).json()
    assert jam["weeks_missing"] == 1 and jam["average_now"] == 10


def _weeks(**products):
    rows = ["date,product,units,revenue"]
    for name, values in products.items():
        rows += [f"2026-0{1 + i // 4}-{5 + 7 * (i % 4) - 3 * (i // 4 == 1):02d},{name},1,{v}" for i, v in enumerate(values)]
    return "\n".join(rows)


def test_one_big_order_is_not_urgent_but_a_lasting_fall_is():
    csv = _weeks(Lumpy=[100, 100, 900, 100, 100, 110, 100, 105], Falling=[100, 105, 95, 100, 60, 55, 50, 52])
    assert _upload(csv).json()["weeks"] == 8
    r = client.get("/manager/review").json()
    assert r["pick"]["product"] == "Falling" and r["pick"]["status"] == "urgent"
    assert r["counts"] == {"urgent": 1, "watch": 1, "steady": 0, "better": 0}
