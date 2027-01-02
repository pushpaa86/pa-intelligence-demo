"""Customer groups: who buys again, who is slipping away, and what sells together.

Plain rules. The shop's own rhythm decides what "late" means: the time within which most repeat orders
come. Each group's chance of buying again is not assumed: it is counted from what the same group did last time."""

import math
from datetime import timedelta

import pandas as pd

MIN_CUSTOMERS = 30
MIN_GAPS = 20
FEW = 20  # a share of fewer customers than this is not shown
LEAST_TOGETHER = 10
MOST_PRODUCTS = 200
BULK = 40  # different products in one order: a trade buyer's stock-up says little about what goes together
GROUPS = [
    ("loyal", "Regulars", "3 orders or more, and not late"),
    ("back", "Came back once", "2 orders, and not late"),
    ("new", "New", "First order not long ago"),
    ("slipping", "Slipping away", "Bought before, and now later than usual"),
    ("stopped", "Probably stopped", "Bought before, and very late"),
    ("once", "Bought once", "One order, a while ago"),
]


def rhythm(orders: pd.DataFrame) -> tuple[int, int]:
    """Days within which 3 in 4 repeat orders come, and how many repeats that rests on. Two weeks to half a year."""
    gaps = orders.sort_values("date").groupby("customer")["date"].diff().dt.days
    gaps = gaps[gaps > 0]
    days = int(gaps.quantile(0.75)) if len(gaps) >= MIN_GAPS else 60
    return max(14, min(180, days)), len(gaps)


def group(orders: pd.DataFrame, end: pd.Timestamp, late: int) -> pd.DataFrame:
    """One row for each customer, as things stood on the day `end`."""
    c = orders[orders["date"] <= end].groupby("customer").agg(n=("order", "nunique"), last=("date", "max"), spent=("amount", "sum"))
    since = (end - c["last"]).dt.days
    fresh, gone = since <= late, since > 2 * late
    c["group"] = "once"
    c.loc[(c["n"] == 1) & fresh, "group"] = "new"
    c.loc[(c["n"] == 2) & fresh, "group"] = "back"
    c.loc[(c["n"] >= 3) & fresh, "group"] = "loyal"
    c.loc[(c["n"] >= 2) & ~fresh, "group"] = "slipping"
    c.loc[(c["n"] >= 2) & gone, "group"] = "stopped"
    return c


def _came_back(orders: pd.DataFrame, end: pd.Timestamp, late: int) -> dict:
    """Groups as they stood one rhythm ago, and how many of each bought since. The rhythm then is used, so the test cannot see ahead."""
    then = end - timedelta(days=late)
    early = orders[orders["date"] <= then]
    if early.empty or (then - early["date"].min()).days < 2 * late:
        return {}
    was = group(early, then, rhythm(early)[0])
    since = set(orders.loc[orders["date"] > then, "customer"])
    bought = was.index.isin(since)
    return {k: {"of": int(len(x)), "share": round(float(x.mean() * 100))} for k, x in pd.Series(bought, index=was["group"]).groupby(level=0) if len(x) >= FEW}


def _luck(seen: int, expected: float) -> float:
    """The chance of seeing a pair at least this often when `expected` is what luck gives (Poisson)."""
    term = total = math.exp(seen * math.log(expected) - expected - math.lgamma(seen + 1))
    k = seen
    while term > total * 1e-12:
        k += 1
        term *= expected / k
        total += term
    return min(1.0, total)


def together(lines: pd.DataFrame, top: int = 8) -> dict:
    """Pairs bought in the same order far more often than luck. Holm's rule allows for how many pairs were tried."""
    sets = lines.drop_duplicates(["order", "product"]).groupby("order")["product"].agg(set)
    sets = sets[sets.map(len) <= BULK]
    n = len(sets)
    count = pd.Series([p for s in sets for p in s]).value_counts()
    keep = set(count[count >= LEAST_TOGETHER].index[:MOST_PRODUCTS])
    pairs: dict = {}
    for s in sets:
        here = sorted(s & keep)
        for i, a in enumerate(here):
            for b in here[i + 1:]:
                pairs[a, b] = pairs.get((a, b), 0) + 1
    # Big orders hold many products, so any two meet there often. What luck gives is worked out from the real order sizes.
    size = sets.map(len)
    lines_in = int(size.sum())
    meet = float((size * (size - 1)).sum()) / (lines_in * (lines_in - 1)) if lines_in > 1 else 0.0
    tried = len(keep) * (len(keep) - 1) // 2
    hope = {(a, b): count[a] * count[b] * meet for a, b in pairs}
    found = sorted((_luck(k, hope[a, b]), a, b, k) for (a, b), k in pairs.items() if k >= LEAST_TOGETHER and k > 1.5 * hope[a, b])
    out = []
    for i, (p, a, b, k) in enumerate(found):
        if p * (tried - i) > 0.05:
            break
        if count[a] > count[b]:
            a, b = b, a  # said from the rarer product, where the share is higher
        out.append({"a": a, "b": b, "orders": k, "share": round(k / count[a] * 100), "usual": round(count[b] / n * 100, 1), "times": round(k / (hope.get((a, b)) or hope[b, a]), 1)})
    out.sort(key=lambda x: -x["orders"])
    return {"orders": n, "bulk": int(lines["order"].nunique() - n), "tried": tried, "found": len(out), "pairs": out[:top]}


def study(lines: pd.DataFrame, place: str = "") -> dict:
    """`lines`: order, date, customer (a made-up code, or empty), product, amount. One row for each product in an order."""
    pairs = together(lines) if lines["product"].notna().any() else None
    known = lines[lines["customer"].notna()]
    orders = known.groupby("order").agg(customer=("customer", "first"), date=("date", "min"), amount=("amount", "sum")).reset_index()
    people = orders["customer"].nunique()
    out = {"orders": int(lines["order"].nunique()), "customers": int(people), "from": lines["date"].min().date().isoformat(), "to": lines["date"].max().date().isoformat(),
           "unknown": int(lines["order"].nunique() - len(orders)), "pairs": pairs, "groups": [], "ready": people >= MIN_CUSTOMERS}
    if not out["ready"]:
        return {**out, "headline": "There are too few known customers to group yet.", "action": f"Come back when {MIN_CUSTOMERS} customers or more have ordered."}
    end = orders["date"].max()
    late, gaps = rhythm(orders)
    c = group(orders, end, late)
    back = _came_back(orders, end, late)
    total = float(c["spent"].clip(lower=0).sum())
    for key, name, what in GROUPS:
        g = c[c["group"] == key]
        if len(g):
            out["groups"].append({"key": key, "name": name, "what": what, "customers": len(g), "share": round(len(g) / people * 100), "money": round(float(g["spent"].sum())),
                                  "money_share": round(float(g["spent"].clip(lower=0).sum()) / total * 100) if total > 0 else None, "again": back.get(key)})
    old = orders.groupby("customer")["date"].min() <= end - timedelta(days=late)  # new customers have not had their chance yet
    settled = c[c.index.isin(old[old].index)]
    repeat = round(float((settled["n"] >= 2).mean() * 100)) if len(settled) >= FEW else None
    last = orders.sort_values("date").groupby("customer").tail(1).set_index("customer")
    out |= {"late": late, "gaps": gaps, "repeat": repeat, "settled": len(settled),
            "lists": {k: last.loc[g.sort_values("spent", ascending=False).index, "order"].astype(str).tolist() for k, g in c.groupby("group")}}
    return {**out, **_advice(out)}


def _advice(r: dict) -> dict:
    by = {g["key"]: g for g in r["groups"]}
    repeat = f"{r['repeat']} in 100 customers come back." if r["repeat"] is not None else "It is too early to say how many customers come back."
    slip, once = by.get("slipping"), by.get("once")
    if slip and slip["customers"] >= 10:
        act = f"Write to the {slip['customers']} customers who are slipping away."
        if slip["customers"] >= 100:
            act = f"Write to half of the {slip['customers']} customers who are slipping away, and leave the other half. Then compare who buys, so you know whether writing worked."
        if slip["again"] and by.get("stopped", {}).get("again") and slip["again"]["share"] > by["stopped"]["again"]["share"]:
            act += f" Last time, {slip['again']['share']}% of this group bought again on their own, and only {by['stopped']['again']['share']}% of those who had stopped."
    elif once and once["customers"] >= 10:
        act = f"Give the {once['customers']} people who bought once a reason for a second order, such as a product that goes with the first."
    else:
        act = "Keep looking after your regulars. No group needs help right now."
    return {"headline": repeat, "action": act}
