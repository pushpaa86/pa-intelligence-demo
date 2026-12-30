"""Forecaster agent: next week's figure. No AI model.

No single method suits every business, so this one tests five simple methods on the
business's own past weeks: it forecasts each past week using only the weeks before it,
and compares the answer with what happened. The best method is used only if it beats
the usual one by 10%; otherwise a small lucky win would decide. How this was tested on
public data from many sectors is in docs/FORECAST_TEST.md.
"""

import numpy as np

MIN_WEEKS = 3
WINDOW = 12     # each forecast looks at the 12 weeks before it
FIRST_TEST = 4  # a past week is tested once it has this many weeks before it
MIN_TESTS = 4
MAX_TESTS = 26


def _line(v):
    slope, start = np.polyfit(np.arange(len(v)), v, 1)
    return slope * len(v) + start


def _smooth(v):
    level = v[0]
    for x in v[1:]:
        level = 0.5 * x + 0.5 * level
    return level


def _gentle_trend(v):
    level, trend = v[0], 0.0
    for x in v[1:]:
        new = 0.5 * x + 0.5 * (level + 0.8 * trend)
        trend = 0.2 * (new - level) + 0.8 * 0.8 * trend
        level = new
    return level + 0.8 * trend


USUAL = "gentle trend"
METHODS = {
    USUAL: _gentle_trend,
    "same as last week": lambda v: v[-1],
    "average of the last 4 weeks": lambda v: v[-4:].mean(),
    "smoothed average": _smooth,
    "straight line": _line,
}


def _next(name: str, past) -> float:
    return max(0.0, float(METHODS[name](past[-WINDOW:])))


def _test(y) -> tuple[dict, float, int]:
    """Average miss of each method on past weeks, the average real figure, and how many weeks."""
    weeks = range(max(FIRST_TEST, len(y) - MAX_TESTS), len(y))
    if not len(weeks):
        return {}, 0.0, 0
    misses = {n: float(np.mean([abs(_next(n, y[:t]) - y[t]) for t in weeks])) for n in METHODS}
    return misses, float(np.mean([y[t] for t in weeks])), len(weeks)


def forecast_next_period(weekly_series: list[dict], small_numbers: bool = False) -> dict:
    n = len(weekly_series)
    if n < MIN_WEEKS:
        return {"forecast": None, "confidence": "low",
                "reason": f"Only {n} weeks recorded; at least {MIN_WEEKS} are needed."}

    y = np.array([w["value"] for w in weekly_series], dtype=float)
    misses, typical, tests = _test(y)
    method = USUAL
    if tests >= MIN_TESTS:
        best = min(misses, key=misses.get)
        if misses[best] < 0.9 * misses[USUAL]:
            method = best
    miss_pct = round(misses[method] / typical * 100, 1) if tests >= MIN_TESTS and typical > 0 else None

    recent = y[-WINDOW:]
    steps = np.abs(np.diff(recent))
    sudden = bool(len(recent) >= 4 and steps.sum() > 0
                  and steps.max() > 0.6 * steps.sum() and steps.max() > 0.2 * recent.mean())

    if small_numbers or sudden or miss_pct is None or miss_pct > 25:
        confidence = "low"
    elif miss_pct <= 10 and tests >= 8:
        confidence = "high"
    else:
        confidence = "medium"

    warning = None
    if small_numbers:
        warning = "The numbers are very small, so normal ups and downs can look like a trend."
    elif sudden:
        warning = "Most of the change happened in one week, so next week is hard to predict."
    elif miss_pct is None:
        warning = f"Only {n} weeks of history, so the forecast could not be tested properly."
    elif miss_pct > 25:
        warning = "These figures jump around a lot, so treat this as a rough guide."

    return {
        "forecast": round(_next(method, y), 2),
        "method": method,
        "tested_on_weeks": tests if miss_pct is not None else 0,
        "average_miss": round(misses[method], 2) if miss_pct is not None else None,
        "average_miss_pct": miss_pct,
        "confidence": confidence,
        "warning": warning,
    }
