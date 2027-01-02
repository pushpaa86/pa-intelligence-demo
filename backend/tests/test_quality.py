import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.agents import tester
from app.main import app

client = TestClient(app, headers={"X-Room": "quality"})


def test_every_known_answer_is_right():
    r = tester.run([], 0)
    assert [c for c in r["checks"] if c["status"] == "fail"] == []


def test_a_broken_agent_is_reported_and_not_hidden(monkeypatch):
    monkeypatch.setattr(tester, "review", lambda *a: {"pick": None})
    monkeypatch.setattr(tester, "forecast_next_period", lambda *a: 1 / 0)
    r = tester.run([], 2)
    failed = {c["name"] for c in r["checks"] if c["status"] == "fail"}
    assert {"Finds a fall in shop sales", "Finds cancelled trips", "Forecasts known patterns"} <= failed
    assert "failed" in r["summary"] and next(c for c in r["checks"] if c["name"] == "No failed tasks today")["status"] == "warn"


def test_old_figures_are_flagged():
    rooms = [{"name": "A", "latest": date(2026, 12, 21)}, {"name": "B", "latest": date(2026, 11, 23)}]
    assert [r["status"] for r in tester.freshness(rooms, date(2026, 12, 30))] == ["pass", "warn"]


def test_report_is_made_once_a_day_and_logged():
    first = client.get("/quality/report").json()
    assert client.get("/quality/report").json()["when"] == first["when"] and first["count"]["fail"] == 0
    assert client.post("/quality/run").json()["when"] == first["when"]  # asked again within a minute
    assert client.get("/team/log").json()["runs"][0]["name"] == "Pariksha"


DEMO = """
import json
from fastapi.testclient import TestClient
from app.main import app
out = {}
with TestClient(app) as c:
    team = c.get("/team").json()
    out["demo"], out["rooms"] = team["demo"], [r["key"] for r in team["rooms"]]
    out["data"] = {r: c.get("/data", headers={"X-Room": r}).json()["name"] for r in ["shop", "taxi", "hospital", "online"]}
    out["picks"] = {r: c.get("/manager/review", headers={"X-Room": r}).json()["pick"] for r in out["data"]}
    out["private_room"] = c.get("/data", headers={"X-Room": "transport"}).json()["name"]
    out["examples"] = c.get("/data/options").json()["examples"]
    out["reviews"] = c.get("/research/topic", headers={"X-Room": "online"}).json()["reviews"]
    changes = [("/data/upload", {"name": "x", "csv": "a"}), ("/data/sample", {}), ("/data/settings", {}), ("/research/reviews", {}),
               ("/research/reviews/sample", {}), ("/specialist/marketer/start", {}), ("/specialist/marketer/finish", {"outcome": "worked"}),
               ("/history/backup", {}), ("/history/restore", {}), ("/history/back", {"version": 1}),
               ("/faults/browser", {"kind": "A", "place": "b"}), ("/faults/seen", {"ids": []})]
    out["refused"] = [c.post(p, json=b).status_code for p, b in changes]
    p = out["picks"]["taxi"]
    full = c.get("/analysis/full", params={"region": p["region"], "product": p["product"]}, headers={"X-Room": "taxi"})
    out["full"], out["quality"] = full.status_code, c.post("/quality/run").json()["count"]["fail"]
print(json.dumps(out))
"""


def test_public_demo_is_read_only_and_holds_no_private_data(tmp_path):
    env = {**os.environ, "PUBLIC_DEMO": "1", "DATABASE_URL": f"sqlite:///{tmp_path}/demo.db"}
    done = subprocess.run([sys.executable, "-c", DEMO], env=env, cwd=Path(__file__).parents[1], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-800:]
    out = json.loads(done.stdout.splitlines()[-1])
    assert out["demo"] and out["rooms"] == ["shop", "taxi", "hospital", "online", "social", "research", "quality"]
    assert out["refused"] == [403] * 12
    assert out["private_room"] == out["data"]["shop"]  # private floors do not exist here
    assert out["examples"] == [] and "public data" in out["reviews"]
    assert all(out["picks"].values()) and out["full"] == 200 and out["quality"] == 0
