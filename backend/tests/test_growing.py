"""Adding weeks, undoing, and backing up. Real figures must never be lost or mixed up."""
import copy
import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.agents.tester import backup_check
from app.main import app
from tests.test_api import client, no_key  # noqa: F401

START = date(2026, 10, 5)


def trips(first, weeks, places, extra=""):
    head = "week starting,service,area,trips,total fares" + (",cancelled trips" if extra else "")
    rows = [f"{START + timedelta(weeks=first + i)},Ride,{p},{n},{n * 20}{extra}" for i in range(weeks) for p, n in places.items()]
    return "\n".join([head, *rows])


def send(csv, name="new", add=True, **more):
    return client.post("/data/upload", json={"name": name, "csv": csv, "add": add, **more})


@pytest.fixture(autouse=True)
def base():
    send(trips(0, 4, {"East": 50, "West": 40}), "first", add=False)
    yield
    client.post("/data/sample")


def values(place="East"):
    return [w["value"] for w in client.get("/analysis/figures", params={"region": place, "product": "Ride"}).json()["weekly_series"]]


def test_one_new_week_can_be_added():
    r = send(trips(4, 1, {"East": 60, "West": 40}))
    assert r.status_code == 200 and r.json()["weeks"] == 5 and r.json()["name"] == "first"
    assert r.json()["notes"][0] == "Added 1 new week: 2 November 2026." and values() == [1000] * 4 + [1200]


def test_older_months_can_be_added():
    r = send(trips(-3, 3, {"East": 30, "West": 40})).json()
    assert r["from"] == "2026-09-14" and r["weeks"] == 7 and values()[:4] == [600, 600, 600, 1000]


def test_a_corrected_week_replaces_and_does_not_double():
    r = send(trips(3, 2, {"East": 70, "West": 40})).json()
    assert values() == [1000, 1000, 1000, 1400, 1400]
    assert "Updated 1 week that was already here: 26 October 2026." in r["notes"] and r["weeks"] == 5
    assert send(trips(3, 2, {"East": 70, "West": 40})).json()["weeks"] == 5 and values()[-1] == 1400  # the same file twice


def test_a_place_that_stops_counts_as_zero_and_a_new_one_is_named():
    r = send(trips(4, 2, {"East": 50, "North": 10})).json()
    assert values("West") == [800] * 4 + [0, 0]
    assert any("New here: Ride, North" in n for n in r["notes"])


def test_a_gap_between_files_is_said_and_never_filled():
    r = send(trips(6, 2, {"East": 50, "West": 40})).json()
    assert any("no figures for 2 weeks in between (2 November 2026 to 9 November 2026)" in n for n in r["notes"])
    assert len(values()) == 6


def test_cancelled_trips_can_start_later():
    r = send(trips(4, 2, {"East": 50, "West": 40}, ",3")).json()
    assert [m["key"] for m in r["measures"]] == ["fares", "trips", "cancelled"] and r["measure"]["key"] == "fares"
    assert any("New figures to watch: Cancelled trips" in n for n in r["notes"])


@pytest.mark.parametrize("csv,words", [
    ("week starting,clinic,site,waiting time\n2026-11-02,Eyes,North,12\n", "looks like"),
    ("date,service,area,trips\n2026-11-02,Ride,East,5\n2026-11-03,Ride,East,5\n", "few days"),
    ("", "could not be read")])
def test_a_wrong_file_changes_nothing(csv, words):
    before, kept = client.get("/data").json(), client.get("/history").json()
    r = send(csv)
    assert r.status_code == 422 and words in r.json()["detail"]
    assert client.get("/data").json() == before and client.get("/history").json() == kept


def test_the_whole_team_works_after_adding():
    send(trips(4, 4, {"East": 50, "West": 15}))
    p = client.get("/manager/review").json()["pick"]
    assert p["region"] == "West" and p["status"] == "urgent"
    assert client.post("/analyst/report", json={}).status_code == 200


def test_undo_and_undoing_the_undo():
    send(trips(4, 1, {"East": 60, "West": 40}))
    v = client.get("/history").json()["versions"]
    assert v[0]["current"] and v[0]["weeks"] == 5 and "From new" in v[0]["note"]
    assert client.post("/history/back", json={"version": v[1]["id"]}).json()["weeks"] == 4
    assert values() == [1000] * 4
    assert client.post("/history/back", json={"version": v[0]["id"]}).json()["weeks"] == 5
    assert client.post("/history/back", json={"version": 999999}).status_code == 404


def test_undo_never_makes_figures_less_private():
    client.post("/data/settings", json={"private": False})
    send(trips(4, 1, {"East": 60}), private=False)
    old = client.get("/history").json()["versions"][0]["id"]
    client.post("/data/settings", json={"private": True})
    assert client.post("/history/back", json={"version": old}).json()["private"] is True


def test_only_twelve_versions_are_kept_and_floors_do_not_share_them():
    for i in range(14):
        send(trips(4, 1, {"East": 60 + i, "West": 40}))
    assert len(client.get("/history").json()["versions"]) == 12
    other = TestClient(app, headers={"X-Room": "transport"})
    assert client.get("/history").json()["versions"][0]["id"] not in [v["id"] for v in other.get("/history").json()["versions"]]


def test_a_backup_brings_everything_back():
    saved = client.post("/history/backup").json()
    assert client.get("/history").json()["last_backup"]
    before = (client.get("/data").json(), values(), len(client.get("/team/log").json()["runs"]))
    send(trips(0, 6, {"South": 5}), add=False)
    r = client.post("/history/restore", json=json.loads(json.dumps(saved)))
    assert r.status_code == 200 and r.json()["floors"] >= 1
    assert client.get("/data").json() == before[0] and values() == before[1]
    v = client.get("/history").json()["versions"]
    assert v[0]["note"].startswith("Restored") and client.post("/history/back", json={"version": v[1]["id"]}).json()["weeks"] == 6


def test_a_damaged_backup_changes_nothing():
    saved, before = client.post("/history/backup").json(), client.get("/data").json()
    row = saved["tables"]["weekly_records"][0]
    bad = [{}, {"format": "x"}, {**saved, "tables": {}}]
    for change in ({"extra": 1}, {"date": "never"}):
        b = copy.deepcopy(saved)
        b["tables"]["weekly_records"][0] = {**row, **change}
        bad.append(b)
    for b in bad:
        assert client.post("/history/restore", json=b).status_code == 422
    assert client.get("/data").json() == before


def test_an_old_backup_is_pointed_out():
    today = date(2026, 12, 31)
    assert [backup_check(x, today)["status"] for x in (None, "2026-12-10T10:00:00", "2026-12-30T10:00:00")] == ["warn", "warn", "pass"]
