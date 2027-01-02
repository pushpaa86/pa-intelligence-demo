import json
import random
from datetime import date, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import orders
from app.agents.customers import study, together
from app.db import CustomerStudy, SessionLocal
from app.importer import ImportProblem, read_csv
from app.main import app
from app.seed import FOLDER

client = TestClient(app, headers={"X-Room": "transport"})


@pytest.fixture(autouse=True)
def clean():
    yield
    s = SessionLocal()
    s.query(CustomerStudy).delete()
    s.commit()
    s.close()


def lines(rows):
    return pd.DataFrame(rows, columns=["order", "date", "customer", "product", "amount"]).assign(date=lambda d: pd.to_datetime(d["date"]))


def test_each_customer_lands_in_the_right_group():
    end, rows = date(2026, 12, 1), []
    plan = {"loyal": [60, 40, 20, 0], "back": [25, 5], "new": [3], "slipping": [70, 50, 30], "stopped": [140, 120, 100], "once": [90]}
    for key, ago in plan.items():
        for c in range(10):
            rows += [(f"{key}{c}-{a}", str(end - timedelta(days=a)), f"{key}{c}", "x", 10.0) for a in ago]
    r = study(lines(rows))
    assert r["late"] == 20 and {g["key"]: g["customers"] for g in r["groups"]} == {k: 10 for k in plan}
    assert sum(g["money_share"] for g in r["groups"]) in range(98, 103)
    assert r["lists"]["slipping"][0].endswith("-30")  # the last order of each, not the first


def test_few_customers_are_not_grouped():
    r = study(lines([(i, "2026-12-01", f"c{i}", "x", 1.0) for i in range(5)]))
    assert not r["ready"] and r["groups"] == []


def test_real_pairs_are_found_and_luck_is_not():
    rng, rows = random.Random(1), []
    for o in range(900):  # very different order sizes, which once fooled the test
        basket = set(rng.sample(range(60), rng.choice([1, 2, 3, 25])))
        rows += [(o, "2026-01-01", None, f"p{p}", 1.0) for p in basket]
    assert together(lines(rows))["found"] == 0
    rows += [(5000 + o, "2026-01-01", None, p, 1.0) for o in range(40) for p in ("tea", "mug")]
    out = together(lines(rows))
    assert out["found"] == 1 and {out["pairs"][0]["a"], out["pairs"][0]["b"]} == {"tea", "mug"} and out["pairs"][0]["share"] == 100


SHOPIFY = """Name,Email,Financial Status,Created at,Lineitem quantity,Lineitem name,Lineitem price,Cancelled at
#1,Asha@Mail.com,paid,2026-11-01 10:00:00 +0000,2,Tea,5,
#1,,,,1,Mug,8,
#2,asha@mail.com,paid,2026-11-09 10:00:00 +0000,1,Tea,5,
#3,ben@mail.com,refunded,2026-11-09 10:00:00 +0000,1,Tea,5,
#4,cy@mail.com,paid,2026-11-10 10:00:00 +0000,1,Tea,5,2026-11-11 10:00:00 +0000
"""


def test_a_shopify_export_is_read_and_nobody_can_be_recognised():
    df, notes = orders.read(read_csv(SHOPIFY))
    assert df["order"].tolist() == ["#1", "#1", "#2"] and df["customer"].nunique() == 1 and df["amount"].tolist() == [10, 8, 5]
    assert "2 cancelled" in notes[0] and "asha" not in df.to_csv().lower()
    again, _ = orders.read(read_csv(SHOPIFY))
    assert again["customer"][0] != df["customer"][0]  # a new secret each time, thrown away after


def test_missing_columns_are_explained():
    with pytest.raises(ImportProblem, match="date of each order"):
        orders.read(read_csv("Order number,Customer\n1,a\n2,b"))


def test_the_page_from_upload_to_delete():
    csv = (FOLDER / "sample_orders.csv").read_text(encoding="utf-8").replace("C0", "person@mail.com-")
    r = client.post("/customers/upload", json={"name": "Orders", "csv": csv})
    assert r.status_code == 200 and "lists" not in r.json()["study"]
    s = r.json()["study"]
    assert s["customers"] == 420 and [p["b"] for p in s["pairs"]["pairs"]] == ["Loose tea"] and s["repeat"] == 55
    db = SessionLocal()
    assert "person@mail.com" not in db.get(CustomerStudy, "transport").report
    db.close()
    got = client.get("/customers/list/slipping")
    size = next(g["customers"] for g in s["groups"] if g["key"] == "slipping")
    rows = got.text.strip().split("\n")[1:]
    assert len(rows) == size and abs(sum(x.endswith("Write") for x in rows) - size / 2) <= 1
    assert client.get("/customers/list/nobody").status_code == 404
    assert client.delete("/customers").json()["study"] is None


def test_an_order_number_never_runs_as_a_formula():
    db = SessionLocal()
    from datetime import datetime
    db.merge(CustomerStudy(room="transport", name="x", sample=False, made=datetime(2026, 1, 1), report=json.dumps({"lists": {"once": ["=1+1", 'a"b']}})))
    db.commit()
    db.close()
    assert client.get("/customers/list/once").text.split("\n")[1:3] == ["\"'=1+1\",Write", '"a""b",Wait']


def test_examples_stay_on_the_practice_floor():
    assert client.post("/customers/sample").status_code == 404
    assert TestClient(app, headers={"X-Room": "practice"}).post("/customers/sample").json()["study"]["sample"]
    assert TestClient(app, headers={"X-Room": "social"}).get("/customers").status_code == 404
