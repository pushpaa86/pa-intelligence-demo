"""Decision agent: weighs the other agents' findings into one next step.
Uses a language model when an AI key is set, otherwise plain rules."""

import json

from app.agents.llm import ask_json, with_backup
from app.sectors import RETAIL_SALES

_SYSTEM = """You support a busy manager in any kind of organisation. `words` says what they
call things and whether a higher figure is good or bad. Combine the figures, the
investigator's findings and the forecast into ONE recommended next step, using only what you
are given. `words.check` lists sensible things to check first in this kind of organisation.
Say if the two agents disagree. Do not present an unproven cause as fact. Write the
recommendation as 1 or 2 short sentences in plain English, starting with what to check first.
Do not suggest changing price, staff or spending before the cause is known.
Respond as JSON with keys: recommendation (string), confidence (low/medium/high),
key_risk (string)."""

_RANK = {"low": 0, "medium": 1, "high": 2}


def _rules(d: dict, forecast: dict, m: dict) -> dict:
    where = d["product"] if d["region"] == "All" else f"{d['product']} ({d['region']})"
    again = "falls" if m["good"] == "up" else "rises"
    text = {
        "urgent": f"Investigate {where} this week: check {m['check']} before making bigger changes.",
        "watch": f"Keep a weekly watch on {where} and look closer if it {again} again.",
        "steady": f"No action needed on {where}; it is broadly steady.",
        "better": f"{where} is improving: find out what changed and check it is real, so you can keep it going.",
    }[d["status"]]
    return {"recommendation": text, "confidence": "high",  # capped below by the other agents
            "key_risk": forecast.get("warning") or "Based on a short history only.",
            "mode": "Built-in rules (no AI used)"}


def _guard(result: dict, checked: dict, *findings: dict) -> dict:
    """Confidence is never higher than the least certain colleague's, and always low
    if the Checker could not trace a figure."""
    levels = [result.get("confidence", "low")] + [f.get("confidence", "low") for f in findings]
    result["confidence"] = min((c if c in _RANK else "low" for c in levels), key=_RANK.get)
    if not checked["passed"]:
        result["confidence"] = "low"
        result["key_risk"] = f"These figures could not be traced to the data: {', '.join(checked['problems'])}."
    return result


def decide(data: dict, investigation: dict, forecast: dict, checked: dict,
           m: dict = RETAIL_SALES, private: bool = False) -> dict:
    payload = {"figures": data, "investigation": investigation, "forecast": forecast, "figure_check": checked}
    return _guard(with_backup(
        lambda: ask_json(_SYSTEM, json.dumps(payload), ["recommendation", "confidence"]),
        lambda: _rules(data, forecast, m), private), checked, investigation, forecast)
