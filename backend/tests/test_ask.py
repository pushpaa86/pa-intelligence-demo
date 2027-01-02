"""Uttara's answers. The sums here are plain Python on the raw rows, with none of her code."""
import random

import pytest

from app.agents.checker import check_answer
from app.db import AgentRun, SessionLocal, WeeklyRecord
from app.rooms import room
from tests.test_api import client, no_key  # noqa: F401


@pytest.fixture(autouse=True)
def back_to_the_sample():
    yield
    client.post("/data/sample")


def load(which):
    assert client.post("/data/sample", json={"which": which}).status_code == 200


def ask(q, code=200):
    r = client.post("/ask", json={"question": q})
    assert r.status_code == code, (q, r.json())
    return r.json()


def raw(measure):
    s = SessionLocal()
    try:
        return [(r.date, r.region, r.product, r.value) for r in s.query(WeeklyRecord).filter_by(room=room(), measure=measure) if r.value is not None]
    finally:
        s.close()


@pytest.mark.parametrize("which,measure,word", [("taxi", "fares", "fares"), ("taxi", "trips", "trips"), ("taxi", "late", "late pickups"), ("website", "visits", "visits"), ("real_shop", "sales", "sales")])
def test_totals_match_plain_sums(which, measure, word):
    load(which)
    rows, luck = raw(measure), random.Random(4)
    weeks = sorted({r[0] for r in rows})
    for _ in range(25):
        n = luck.randint(1, 12)
        name = luck.choice(sorted({r[2] for r in rows}))
        out = ask(f"How many {word} for {name} in the last {n} weeks?")
        true = sum(r[3] for r in rows if r[2] == name and r[0] in weeks[-n:])
        assert f"{true + 1e-6:,.0f}" in out["answer"] and name in out["answer"] and out["checked"] > 0, (name, n, out["answer"])


def test_every_kind_of_question_is_understood():
    load("taxi")
    for q, kind, words in [
        ("why did fares fall?", "why", "cannot prove the reason"), ("Which area is worst?", "movers", "Heathrow"),
        ("what area has the most late pickups?", "ranking", "Heathrow"), ("compare Heathrow and Gatwick", "compare", "Gatwick had more"),
        ("compare October and November", "compare", "higher in October"), ("busiest week", "when", "9 November"), ("average fare", "price", "divided by"),
        ("what will trips be next week", "forecast", "Tested on"), ("what if we cut price by 10%", "what if", "not a forecast"),
        ("what should I do first?", "advice", "Look into it"), ("fares for 3 October", "amount", "28 September"), ("Heathow fares", "amount", "Heathrow"), ("hello", "help", "checked figures")]:
        out = ask(q)
        assert out["kind"] == kind and words in out["answer"], (q, out["kind"], out["answer"])


@pytest.mark.parametrize("q,words", [
    ("How many visits?", 'no figures for "visits"'), ("what is our profit", "no figures for profit"), ("who is the best driver", "single drivers"),
    ("fares in Narnia", 'could not find "Narnia"'), ("fares on Monday", "whole weeks"), ("fares last year", "no figures for 2025"), ("asdf qwer", "will not guess"),
    ("trips vs fares", "one figure at a time"), ("fares except Heathrow", "cannot leave things out"), ("areas with fares over £5000", "above or below"),
    ("fares on 5 October and 7 November", "one date at a time"), ("what if price goes up 500%", "up to 90%")])
def test_she_says_so_when_she_cannot_answer(q, words):
    load("taxi")
    out = ask(q)
    assert out["kind"] == "not sure" and words in out["answer"], out["answer"]


def test_two_names_that_fit_are_asked_about():
    load("shop")
    out = ask("widget sales")
    assert out["kind"] == "not sure" and out["choices"] == ["Widget A sales", "Widget B sales"]
    assert ask(out["choices"][1])["about"] == "Sales"
    assert any("missing" in n for n in ask("how much did we make in the latest 4 weeks")["notes"])


def test_a_rise_can_be_bad_and_a_wrong_idea_is_corrected():
    load("hospital")
    assert "Physiotherapy" in ask("which clinic got worse?")["answer"]
    load("taxi")
    assert ask("why did fares go up?")["answer"].startswith("Fares did not go up.")


def test_the_suggested_questions_all_work():
    for which in ("shop", "taxi", "hospital", "website", "real_shop"):
        load(which)
        ideas = client.get("/ask/ideas").json()["ideas"]
        assert len(ideas) == 4
        for q in ideas:
            assert ask(q)["kind"] != "not sure", q


def test_a_figure_that_cannot_be_traced_is_never_shown(monkeypatch):
    load("taxi")
    from app.agents import answerer
    real = answerer._combine
    monkeypatch.setattr(answerer, "_combine", lambda g, m: real(g, m) + 7)
    assert "Satya could not trace" in ask("fares last week", 409)["detail"]


def test_a_number_nobody_worked_out_is_caught():
    facts = [{"op": "given", "by": "Bhavi", "value": 500.0}]
    assert check_answer(["It is £500."], facts, {}, set(), [])["passed"]
    assert not check_answer(["It is £501."], facts, {}, set(), [])["passed"]
    assert not check_answer(["Down 40%."], [{"op": "pct", "a": 10, "b": 6, "value": -40.0}], {}, set(), [])["passed"]  # made from unchecked numbers


def test_the_question_itself_is_not_kept():
    load("taxi")
    ask("fares for my friend Zebedee")
    s = SessionLocal()
    try:
        assert not [r for r in s.query(AgentRun) if "Zebedee" in r.task]
    finally:
        s.close()


@pytest.mark.parametrize("q", ["", "x" * 301])
def test_empty_and_very_long_questions_are_refused(q):
    assert client.post("/ask", json={"question": q}).status_code == 422
    for odd in ("???", "£££ 100%", "' OR 1=1 --", "<script>alert(1)</script>", "last 0 weeks", "why", "31 February", "2026", "😀"):
        assert client.post("/ask", json={"question": odd}).status_code == 200, odd


def test_unrecorded_places_are_named_but_never_ranked_or_suggested():
    from tests.test_growing import send
    weeks = [f"2026-{d}" for d in ("09-07", "09-14", "09-21", "09-28", "10-05", "10-12", "10-19", "10-26")]
    rows = [f"{w},Ride,{a},{t},{t * 10}" for i, w in enumerate(weeks) for a, t in (("Leeds", [90, 80, 95, 100, 98, 40, 85, 80][i]), ("Luton", 60), ("Area not recorded", 200 if i < 4 else 120))]
    assert send("week starting,service,area,trips,total fares\n" + "\n".join(rows), "new", add=False).status_code == 200
    out = ask("which area has the highest fares?")
    assert out["rows"][0]["name"] == "Leeds" and "Area not recorded (£4,800)" in out["notes"][0]
    assert not any("not recorded" in q for q in client.get("/ask/ideas").json()["ideas"])
    assert "Leeds" in ask("what should I do first?")["answer"]
    assert "biggest single fall was in the week of 12 October: £980 to £400" in ask("why did Leeds fall?")["answer"]  # not the jump back up
