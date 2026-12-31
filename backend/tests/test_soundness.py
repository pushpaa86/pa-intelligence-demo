from datetime import date, timedelta

import pytest

from app.importer import context
from app.soundness import look
from tests.test_api import client


@pytest.fixture(autouse=True)
def clean():
    yield
    client.post("/data/sample")


def check(rows, today=date(2026, 12, 31)):
    csv = "week,service,area,trips\n" + "\n".join(f"{date(2026, 10, 5) + timedelta(weeks=w)},Ride,{a},{n}" for w, a, n in rows)
    assert client.post("/data/upload", json={"name": "t", "csv": csv}).status_code == 200
    r = look(context()["measure"], False, today)
    return r, {c["name"]: c for c in r["checks"] if c["status"] == "warn"}


def test_good_data_is_said_to_be_good():
    r, faults = check([(w, a, 50 + w) for w in range(12) for a in ("Gatwick", "Heathrow")])
    assert faults == {} and r["level"] == "high" and "All 7 checks passed" in r["summary"]


def test_each_fault_is_found():
    rows = [(w, "Gatwick", 900 if w == 3 else 50) for w in range(6)] + [(w, "gatwick ", 5) for w in range(6)] + [(5, "Area not recorded", 9)]
    r, faults = check(rows, date(2027, 3, 1))
    assert set(faults) == {"Enough history", "Everything has a name and place", "No doubled names", "No strange jumps", "Up to date"}
    assert "18 times" in faults["No strange jumps"]["detail"] and "Gatwick and gatwick" in faults["No doubled names"]["detail"] and r["level"] == "low"


def test_numbered_products_are_not_called_doubles():
    r, faults = check([(w, f"Terminal {i}", 50) for w in range(12) for i in range(1, 12)])
    assert "No doubled names" not in faults


@pytest.mark.parametrize("which", ["real_shop", "shop", "taxi", "hospital", "website"])
def test_every_example_can_be_checked(which):
    client.post("/data/sample", json={"which": which})
    assert client.get("/data/quality").json()["checks"]


def test_a_typing_mistake_is_not_a_colour():
    from app.soundness import _same_name
    assert _same_name("Airport transfer", "Airport transfr") and _same_name("Heathrow", "heath row") and _same_name("Hearing clinic", "Hering clinic")
    for a, b in (("Clock green", "Clock red"), ("Widget A", "Widget B"), ("Tea set 2", "Tea set 3"), ("North", "South"), ("Eye clinic", "Ear clinic")):
        assert not _same_name(a, b), (a, b)
