import base64
import io
import zipfile
from pathlib import Path

import pytest

from app.importer import convert, read_csv
from app.seed import FOLDER
from tests.test_api import _fake_openai, client, no_key  # noqa: F401


@pytest.fixture(autouse=True)
def back_to_sample():
    yield
    client.post("/data/sample")


def _full(item):
    r = client.get("/analysis/full", params={"region": item["region"], "product": item["product"]})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("which", ["shop", "taxi", "hospital"])
def test_every_example_and_measure_works_end_to_end(which):
    assert client.post("/data/sample", json={"which": which}).status_code == 200
    for m in client.get("/data").json()["measures"]:
        assert client.post("/data/settings", json={"watch": m["key"]}).status_code == 200
        client.get("/manager/review").json()
        for item in client.get("/analysis/items").json()["items"]:
            r = client.get("/analysis/full", params=item)
            if r.status_code == 404:  # too little to compare, said plainly
                assert "Not enough figures" in r.json()["detail"]
                continue
            body = r.json()
            assert body["check"]["passed"], (m["key"], item, body["check"], body["investigation"]["explanation"])


def test_taxi_fall_in_fares_and_rise_in_cancellations_are_both_problems():
    client.post("/data/sample", json={"which": "taxi"})
    fares = client.get("/manager/review").json()
    assert fares["pick"]["region"] == "Heathrow" and "fall in fares" in fares["reason"] and "£" in fares["reason"]
    client.post("/data/settings", json={"watch": "cancelled"})
    cancelled = client.get("/manager/review").json()
    assert cancelled["pick"]["region"] == "Heathrow" and cancelled["pick"]["pct_change"] > 0
    assert "rise in cancelled trips" in cancelled["reason"]
    body = _full(cancelled["pick"])
    assert "higher figure is worse" in body["investigation"]["explanation"]
    assert "driver availability" in body["decision"]["recommendation"]
    assert "stock" not in str(body) and "£" not in body["investigation"]["explanation"]


def test_hospital_waiting_time_is_an_average_and_a_rise_is_bad():
    client.post("/data/sample", json={"which": "hospital"})
    r = client.get("/manager/review").json()
    assert r["pick"]["product"] == "Physiotherapy" and r["pick"]["status"] == "urgent" and r["counts"]["better"] == 1
    text = _full(r["pick"])["investigation"]["explanation"]
    assert "days in the latest 4 weeks" in text and "a week" not in text


def test_tiny_numbers_are_never_urgent():
    csv = "week,source,visits\n" + "".join(
        f"2026-{d},Search,{v}\n" for d, v in zip(["11-02", "11-09", "11-16", "11-23", "11-30", "12-07", "12-14", "12-21"], [4, 3, 4, 3, 1, 1, 0, 1]))
    assert client.post("/data/upload", json={"name": "v.csv", "csv": csv}).json()["sector"] == "website"
    r = client.get("/manager/review").json()
    assert r["pick"]["status"] == "watch" and r["pick"]["small_numbers"]
    body = _full(r["pick"])
    assert body["decision"]["confidence"] == "low" and "small" in body["investigation"]["explanation"]


def test_unknown_sector_uses_the_files_own_words_and_direction_can_be_flipped():
    csv = "Week,Team,Office,Complaints,Average score\n" + "".join(
        f"2026-{d},Billing,Leeds,{c},{s}\n" for d, c, s in [("11-02", 20, 4.1), ("11-09", 22, 4.0), ("11-16", 40, 3.9), ("11-23", 44, 3.8)])
    d = client.post("/data/upload", json={"name": "x.csv", "csv": csv}).json()
    assert (d["sector"], d["item"], [m["good"] for m in d["measures"]]) == ("general", "team", ["down", "up"])
    assert d["measures"][1]["how"] == "mean"
    assert client.get("/manager/review").json()["counts"]["urgent"] == 1
    client.post("/data/settings", json={"good": "up"})
    assert client.get("/manager/review").json()["counts"]["better"] == 1


def test_blank_cancellations_stay_unknown_not_zero():
    csv = "week,service,area,trips,fares,cancelled trips\n" + "".join(
        f"2026-{d},Ride,London,50,500,{c}\n" for d, c in [("11-02", 5), ("11-09", 5), ("11-16", ""), ("11-23", 6), ("11-30", 6)])
    client.post("/data/upload", json={"name": "x.csv", "csv": csv})
    client.post("/data/settings", json={"watch": "cancelled"})
    f = client.get("/analysis/figures", params={"region": "London", "product": "Ride"}).json()
    assert [w["value"] for w in f["weekly_series"]] == [5, 5, 6, 6] and f["weeks_missing"] == 1


def test_private_data_never_reaches_the_ai(monkeypatch):
    _fake_openai(monkeypatch, "{}")

    def leak(*a, **k):
        raise AssertionError("private data was sent")

    monkeypatch.setattr("app.agents.llm.OpenAI", leak)
    csv = (FOLDER / "sample_transport.csv").read_text()
    assert client.post("/data/upload", json={"name": "x.csv", "csv": csv}).json()["private"] is True  # the default
    body = _full(client.get("/manager/review").json()["pick"])
    assert "private data" in body["investigation"]["mode"] and "private data" in body["decision"]["mode"]


def test_excel_template_can_be_uploaded():
    data = (Path(__file__).parent / "filled_template.xlsx").read_bytes()  # the real template, with made-up figures
    d = client.post("/data/upload", json={"name": "t.xlsx", "xlsx": base64.b64encode(data).decode()}).json()
    assert (d["sector"], d["weeks"], d["from"]) == ("transport", 8, "2026-06-01")
    assert [m["key"] for m in d["measures"]] == ["fares", "trips", "cancelled"]


def test_bad_excel_files_are_explained():
    out = io.BytesIO()
    zipfile.ZipFile(out, "w").close()
    for data in (b"not a zip", out.getvalue()):
        r = client.post("/data/upload", json={"name": "t.xlsx", "xlsx": base64.b64encode(data).decode()})
        assert r.status_code == 422 and "Excel" in r.json()["detail"]
    assert client.post("/data/upload", json={"name": "t.xlsx", "xlsx": "%%%"}).status_code == 422


def test_template_columns_are_understood():
    data = convert(read_csv(Path(FOLDER / "sample_transport.csv").read_text()))
    assert data.profile["sector"] == "transport" and len(data.profile["measures"]) == 4


def test_monthly_figures_are_refused_clearly():
    csv = "month,team,calls\n2026-01-01,A,5\n2026-02-01,A,6\n2026-03-01,A,7\n"
    r = client.post("/data/upload", json={"name": "m.csv", "csv": csv})
    assert r.status_code == 422 and "weekly or daily" in r.json()["detail"]


def test_better_recording_is_not_a_fall():
    rows = [(d, a, n) for i, d in enumerate(["10-05", "10-12", "10-19", "10-26", "11-02", "11-09", "11-16", "11-23"])
            for a, n in (("North", 50), ("South", 40 if i < 4 else 60), ("Area not recorded", 20 if i < 3 else 0)) if n]
    csv = "week,service,area,trips\n" + "".join(f"2026-{d},Ride,{a},{n}\n" for d, a, n in rows)
    client.post("/data/upload", json={"name": "t.csv", "csv": csv})
    r = client.get("/manager/review").json()
    assert r["pick"]["region"] == "South" and r["counts"]["urgent"] == 0
    assert "7% of trips had no name or place recorded" in r["reason"] and "better recording" in r["reason"]
    assert "not recorded" not in str(client.get("/analysis/items").json())
