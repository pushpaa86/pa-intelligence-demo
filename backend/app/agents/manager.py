"""Manager agent: checks everything, decides which needs the team first, and
reports back. Plain rules, so she costs nothing and her choice can be explained:
urgent changes come before ones to watch, and the biggest change for the worse goes first.
When nothing important got worse, the team studies the biggest improvement instead.
Very small numbers come last, because they jump about by chance."""

import pandas as pd

from app.data_pipeline import combo_change
from app.sectors import RETAIL_SALES, each_week, show, worse


def label(product: str, region: str) -> str:
    return product if region == "All" else f"{product}, {region}"


def review(table: pd.DataFrame, m: dict = RETAIL_SALES, leave_out: dict | None = None) -> dict:
    """`leave_out` names items that are not real customers, and why."""
    left = {k: why for k, why in (leave_out or {}).items() if k in set(table["product"])}
    table = table[~table["product"].isin(left)]
    items, skipped = [], 0
    for (region, product), g in table.groupby(["region", "product"]):
        change = combo_change(g, m)
        if change is None:
            skipped += 1
            continue
        n = g.sort_values("date")["value"].tail(8).sum()
        items.append({"region": region, "product": product, "tiny": bool(m["unit"] != "£" and m["how"] == "sum" and n < 10), **change})
    problems = [i for i in items if i["status"] in ("urgent", "watch") and worse(i["change"], m)]
    problems.sort(key=lambda i: (i["status"] != "urgent", -abs(i["change"])))
    solid = [i for i in problems if not i["small_numbers"]]
    wins = sorted((i for i in items if i["status"] == "better" and not i["small_numbers"]), key=lambda i: -abs(i["change"]))
    pick = next(iter(solid + wins + [i for i in problems if not i["tiny"]]), None)
    counts = {s: sum(i["status"] == s for i in items) for s in ("urgent", "watch", "steady", "better")}
    if pick and pick["status"] == "better":
        size = f" ({pick['pct_change']:+}%)" if pick["pct_change"] < 300 else ", from almost none"
        reason = (f"No important problem in {m['name'].lower()}, so the team will learn from the best result. "
                  f"{label(pick['product'], pick['region'])} improved most, by "
                  f"{show(abs(pick['change']), m)}{each_week(m)} on average{size}.")
    elif pick:
        move = "fall" if pick["change"] < 0 else "rise"
        kind = f"most urgent {move}" if pick["status"] == "urgent" else f"biggest {move} to watch"
        reason = (f"{label(pick['product'], pick['region'])} has the {kind} in {m['name'].lower()}: "
                  f"{show(abs(pick['change']), m)}{each_week(m)} on average ({pick['pct_change']:+}%).")
    elif problems:
        reason = f"The only changes in {m['name'].lower()} are in very small numbers, fewer than 10 in 8 weeks. That is too few to learn from."
    else:
        reason = f"{m['name']} did not get worse by 5% or more anywhere, and there is no clear improvement to study."
    if left:
        reason += " Left out: " + "; ".join(f"{k} ({why})" for k, why in left.items()) + "."
    return {"checked": len(items), "skipped": skipped, "counts": counts, "pick": pick,
            "reason": reason, "problems": problems[:5], "best": wins[0] if wins else None}


def report(region: str, product: str, decision: dict, checked: dict) -> dict:
    return {
        "headline": f"{label(product, region)}: the team has finished.",
        "needs_you": decision.get("recommendation", ""),
        "confidence": decision.get("confidence"),
        "figures": "All figures were checked." if checked.get("passed") else
                   "Some figures could not be traced, so treat this with care.",
    }
