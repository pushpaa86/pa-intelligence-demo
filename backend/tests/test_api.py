"""API tests. No real AI calls: the no-key path runs for real, and the AI path is
tested with a stand-in for the OpenAI client."""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"


def test_summary_returns_rows():
    res = client.get("/analysis/items")
    assert res.status_code == 200
    assert len(res.json()["items"]) > 0


def test_metric_known_combo():
    res = client.get("/analysis/figures", params={"region": "North", "product": "Widget A"})
    assert res.status_code == 200
    body = res.json()
    assert body["pct_change"] < 0


def test_metric_unknown_combo_returns_404():
    res = client.get("/analysis/figures", params={"region": "Nowhere", "product": "Nothing"})
    assert res.status_code == 404


def test_forecast_known_combo():
    res = client.get("/analysis/forecast", params={"region": "North", "product": "Widget A"})
    assert res.status_code == 200
    assert "confidence" in res.json()


COMBO = {"region": "North", "product": "Widget A"}


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)


def test_decide_missing_fields_returns_422():
    assert client.post("/analysis/decide", json={"region": "North"}).status_code == 422


def test_full_pipeline_works_without_key():
    body = client.get("/analysis/full", params=COMBO).json()
    assert "2026-09-15" in body["investigation"]["explanation"]
    assert "no AI used" in body["investigation"]["mode"]
    assert body["decision"]["confidence"] == "low"


def test_every_combo_works():
    rows = client.get("/analysis/items").json()["items"]
    for region, product in {(r["region"], r["product"]) for r in rows}:
        res = client.get("/analysis/full", params={"region": region, "product": product})
        assert res.status_code == 200, res.text


def _fake_openai(monkeypatch, content):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **k: reply)))
    monkeypatch.setattr("app.agents.llm.OpenAI", lambda **k: fake)


def test_ai_path(monkeypatch):
    _fake_openai(monkeypatch, json.dumps(
        {"explanation": "x", "recommendation": "y", "confidence": "Medium"}))
    body = client.get("/analysis/full", params=COMBO).json()
    assert body["investigation"]["confidence"] == "medium"
    assert "AI model" in body["decision"]["mode"]


def test_bad_ai_answer_falls_back_to_the_rules(monkeypatch):
    _fake_openai(monkeypatch, "not json")
    body = client.get("/analysis/full", params=COMBO).json()
    assert "AI not available" in body["investigation"]["mode"]
    assert "AI not available" in body["decision"]["mode"]
    assert body["check"]["passed"]


def _local_ai(monkeypatch, status, reply):
    """A tiny local web server in place of Groq, so the real client code is used."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, self.headers["Authorization"], body))
            data = json.dumps(reply).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr("app.agents.llm.GROQ_URL", f"http://127.0.0.1:{server.server_port}/v1")
    return server, seen


def test_groq_is_called_and_named(monkeypatch):
    content = json.dumps({"explanation": "Fell 41.0%.", "recommendation": "Check stock.", "confidence": "low"})
    server, seen = _local_ai(monkeypatch, 200, {
        "id": "1", "object": "chat.completion", "created": 1, "model": "m",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}]})
    body = client.get("/analysis/full", params=COMBO).json()
    server.shutdown()
    assert body["check"]["passed"] and "Groq" in body["investigation"]["mode"]
    path, auth, sent = seen[0]
    assert path == "/v1/chat/completions" and auth == "Bearer test-key"
    assert sent["model"] == "openai/gpt-oss-120b"


def test_used_up_free_limit_falls_back_to_the_rules(monkeypatch):
    server, _ = _local_ai(monkeypatch, 429, {"error": {"message": "limit"}})
    body = client.get("/analysis/full", params=COMBO).json()
    server.shutdown()
    assert "free limit" in body["investigation"]["mode"] and body["check"]["passed"]
    assert "test-key" not in json.dumps(body)


def test_fresh_database_seeds_itself_once():
    from app.db import LoadedData, SessionLocal, WeeklyRecord
    from app.seed import seed_if_empty

    s = SessionLocal()
    s.query(WeeklyRecord).delete()
    s.query(LoadedData).delete()
    s.commit()
    with TestClient(app) as fresh:  # runs startup
        assert len(fresh.get("/analysis/items").json()["items"]) == 4
    seed_if_empty()
    assert s.query(WeeklyRecord).filter(WeeklyRecord.room == "practice").count() == 20
    s.close()


def test_checker_catches_an_invented_figure(monkeypatch):
    _fake_openai(monkeypatch, json.dumps({
        "explanation": "Sales fell 41.0% to £1,000 after a rival cut prices by £777 or 31%.",
        "recommendation": "y", "confidence": "high"}))
    body = client.get("/analysis/full", params=COMBO).json()
    assert body["check"]["problems"] == ["£777", "31%"]  # still wrong after being sent back
    assert body["decision"]["confidence"] == "low"


def test_built_in_rules_always_pass_the_checker():
    for region in ("North", "South"):
        for product in ("Widget A", "Widget B"):
            c = client.get("/analysis/full", params={"region": region, "product": product}).json()["check"]
            assert c["passed"] and c["figures_checked"] >= 5


def test_daily_log_records_success_and_failure(monkeypatch):
    before = {a["id"]: a for a in client.get("/team/log").json()["agents"]}
    client.get("/analysis/full", params=COMBO)
    from app.agents.llm import AgentError
    monkeypatch.setattr("app.routers.analysis.investigate", lambda *a: (_ for _ in ()).throw(AgentError("x")))
    with pytest.raises(AgentError):
        client.get("/analysis/investigate", params=COMBO)
    log = client.get("/team/log").json()
    after = {a["id"]: a for a in log["agents"]}
    assert len(after) == 11
    assert all(after[i]["done"] == before[i]["done"] + 1 for i in after if i not in ("manager", "marketer", "operations", "analyst", "planner", "answerer"))
    assert after["investigator"]["failed"] == before["investigator"]["failed"] + 1
    assert log["runs"][0]["status"] == "failed"
    assert client.get("/team/log", params={"day": "2020-01-01"}).json()["runs"] == []


def test_checker_reads_prices_dates_and_unsigned_numbers():
    from app.agents.checker import check
    m = {"product": "Set of 36 pencils", "region": "UK", "comparisons": [], "pct_change": -50.0,
         "average_before": 200.0, "average_now": 100.0, "price_before": 1.8636, "price_now": 2.08,
         "weeks_compared": 4, "weeks_missing": 0,
         "weekly_series": [{"date": "2011-10-17", "value": 200.0, "count": 107},
                           {"date": "2011-10-24", "value": 100.0, "count": 48}]}

    def problems(text):
        return check(m, {"explanation": text})["problems"]

    assert problems("Set of 36 pencils fell from 200 to 100 a week over 4 weeks. Price rose 11.6%, "
                    "from 1.86 to 2.08. On 24 October 2011 (2011-10-24) 48 units sold.") == []
    assert problems("It sold 777 units, or 64.25 a week.") == ["777", "64.25"]
    assert problems("It fell after early October, for three weeks, from 3 November.") == [
        "3 November", "early October", "three weeks"]


def test_ai_cannot_be_surer_than_its_colleagues(monkeypatch):
    _fake_openai(monkeypatch, json.dumps({"explanation": "Fell 41.0%.", "recommendation": "y", "confidence": "high"}))
    body = client.get("/analysis/full", params=COMBO).json()
    assert body["forecast"]["confidence"] == "low" and body["decision"]["confidence"] == "low"


def test_quiet_start_is_not_called_missing():
    csv = "date,product,units,revenue\n" + "".join(
        f"2026-01-{d},Tea,1,10\n" for d in ("05", "12", "19", "26")) + "2026-01-12,Jam,1,10\n2026-01-19,Jam,1,10\n2026-01-26,Jam,1,10\n"
    client.post("/data/upload", json={"name": "x", "csv": csv})
    m = client.get("/analysis/figures", params={"region": "All", "product": "Jam"}).json()
    client.post("/data/sample")
    assert m["weeks_missing"] == 0
