"""Marketing agent: finds the step where a website loses people and suggests one
small, free action to try, then checks whether it worked.

Plain rules, in the order a careful shop owner would think: never bring more people to a
checkout that nobody finishes; then reach the right people; then mend a step that used to work
better; then improve the pages.
She never posts, messages or spends: a person does the action."""

from math import ceil

from app.actions import next_action

STEPS = [("visits", "Visited"), ("baskets", "Added to basket"), ("checkouts", "Reached checkout"), ("orders", "Bought")]
WEEKLY_VISITS = 20  # below this, a change on the page cannot be judged

# focus: (title, measure to watch, target, [(action), ...]) with {place} filled in
FOCUS = {
    "checkout": ("Make sure people can buy", "orders", 1, [
        "Ask one person you trust in {place} to buy your cheapest item. Write down the exact step and message if it stops.",
        "Open your shop on a phone and go to the checkout with an address in {place}. Check the delivery price and every way to pay."]),
    "audience": ("Reach the right people", "visits", WEEKLY_VISITS, [
        "Send your shop link to 20 people you know in {place}, each with one line about a product they would like.",
        "Post one short video of a product being made, in your buyers' language, with your shop link."]),
    "product": ("Make the product page do more", "baskets", 3, [
        "Improve the page of your most visited product: a clear photo, the size, the price and the delivery time at the top.",
        "Add one honest customer comment or your own story to your most visited product."]),
    "basket": ("Help people past the basket", "checkouts", 3, [
        "Show the delivery price on the product page, so it is not a surprise in the basket.",
        "Offer one small bundle that makes the delivery price worth it."]),
    "payment": ("Help people finish", "orders", 3, [
        "Check that the most common ways to pay in {place} are switched on.",
        "Compare your delivery price with two similar shops in {place}."]),
    "grow": ("Bring back what works", "orders", 3, [
        "Repeat the action that brought the most orders so far, with one new product.",
        "Thank your buyers in person and ask each one for an honest comment."]),
}


def _total(rows, measure, places) -> float:
    return sum(r["value"] for r in rows if r["measure"] == measure and r["product"] in places)


def _looks_automated(rows, place) -> bool:
    baskets = _total(rows, "baskets", {place})
    return baskets >= 20 and _total(rows, "checkouts", {place}) >= 0.9 * baskets


def _got_worse(rows, place, dates) -> dict | None:
    """A step that far fewer people now finish than before, if the numbers are big enough to trust."""
    now = [r for r in rows if r["date"] in set(dates[-4:])]
    before = [r for r in rows if r["date"] not in set(dates[-4:])]
    worst = None
    for (a, _), (b, _), focus in zip(STEPS, STEPS[1:], ("product", "basket", "payment")):
        n0, n1 = _total(before, a, {place}), _total(now, a, {place})
        if n0 < 30 or n1 < 30 or not _total(before, b, {place}):
            continue
        r0, r1 = _total(before, b, {place}) / n0, _total(now, b, {place}) / n1
        if r1 <= 0.75 * r0 and (worst is None or r1 / r0 < worst["ratio"]):
            worst = {"focus": focus, "ratio": r1 / r0, "from": a, "to": b, "before": r0, "now": r1,
                     "usual": _total(before, b, {place}) / (len(dates) - 4)}
    return worst


def _choose(here: dict, everywhere: dict, weekly: float, done: set) -> str:
    if everywhere["checkouts"] >= 10 and everywhere["orders"] == 0 and "checkout" not in done:
        return "checkout"
    if weekly < WEEKLY_VISITS:
        return "audience"
    if here["baskets"] < 0.05 * here["visits"]:
        return "product"
    if here["baskets"] >= 10 and here["checkouts"] < 0.4 * here["baskets"]:
        return "basket"
    if here["checkouts"] >= 10 and here["orders"] < 0.4 * here["checkouts"]:
        return "payment"
    return "grow"


def plan(rows: list[dict], place: str, history: list[dict]) -> dict:
    """`rows` are weekly figures with measure, product (the place), date and value."""
    places = {r["product"] for r in rows}
    dates = sorted({r["date"] for r in rows})
    recent = set(dates[-4:])
    automated = sorted(p for p in places if _looks_automated(rows, p))
    real = places - set(automated)
    here = {k: _total(rows, k, {place}) for k, _ in STEPS}
    everywhere = {k: _total(rows, k, real) for k, _ in STEPS}
    weekly = _total([r for r in rows if r["date"] in recent], "visits", {place}) / max(1, len(recent))

    done = {e["focus"] for e in history if e["status"] == "worked"}
    focus = _choose(here, everywhere, weekly, done)
    leak = _got_worse(rows, place, dates) if focus not in ("checkout", "audience") else None
    focus = leak["focus"] if leak else focus
    title, measure, target, actions = FOCUS[focus]
    usual = leak["usual"] if leak else 1.1 * _total([r for r in rows if r["date"] in recent], measure, {place}) / max(1, len(recent))
    target = max(target, ceil(usual))  # a shop that already sells needs a higher aim
    if leak:
        actions = ["Go through this step yourself on a phone and a computer. List everything that changed there in the last 5 weeks."] + actions
    action = next_action([a.format(place=place) for a in actions], focus, history)
    names = dict(STEPS)
    why = {
        "checkout": f"{everywhere['checkouts']:.0f} visits reached the checkout and nobody bought. "
                    "More visitors would not help until one person can buy.",
        "audience": f"{place} brings about {weekly:.0f} visits a week. That is too few to learn from.",
        "product": f"Of {here['visits']:.0f} visits from {place}, {here['baskets']:.0f} added something to the basket.",
        "basket": f"Of {here['baskets']:.0f} baskets from {place}, {here['checkouts']:.0f} reached the checkout.",
        "payment": f"Of {here['checkouts']:.0f} checkouts from {place}, {here['orders']:.0f} became orders.",
        "grow": f"People from {place} are getting all the way through. Build on it.",
    }[focus]
    if leak:
        why = (f"From {place}, {leak['now']:.0%} of {leak['from']} led to {leak['to']} in the latest 4 weeks, "
               f"against {leak['before']:.0%} before. Something changed at this step.")
    return {
        "place": place,
        "places": sorted(places, key=lambda p: (-_total(rows, "visits", {p}), p)),
        "table": {"head": [f"Step, last {len(dates)} weeks", place, "Everywhere"],
                  "rows": [[names[k], f"{here[k]:,.0f}", f"{_total(rows, k, places):,.0f}"] for k, _ in STEPS]},
        "warnings": [f"{p}: {_total(rows, 'checkouts', {p}):.0f} of {_total(rows, 'baskets', {p}):.0f} baskets went to the "
                     "checkout and none became an order. That looks automated, so I left it out of my advice."
                     for p in automated if _total(rows, "orders", {p}) == 0],
        "suggestion": {"focus": focus, "title": title, "why": why, "action": action, "measure": measure,
                       "product": place, "region": "", "better": "up",
                       "target": target, "aim": f"At least {target} {measure if target != 1 else measure[:-1]} "
                                                f"from {place} in one week"},
        "mode": "Built-in rules (no AI)",
    }
