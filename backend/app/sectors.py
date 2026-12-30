"""What each kind of organisation calls things, and which way is good.

The agents' method is the same everywhere: compare recent weeks with the weeks
before, explain, check, forecast, recommend. Only the words, the figure being
watched and whether higher is better or worse change. To add a sector, add a preset.
"""

import re

DATE = ["date", "week starting", "week commencing", "week beginning", "week", "order date", "orderdate",
        "invoicedate", "invoice date", "day", "created at", "month"]
PLACE = ["region", "country", "store", "location", "city", "branch", "area or airport", "area", "airport",
         "site", "hospital", "place"]
ITEM = ["product", "product name", "item", "description", "lineitem name", "sku", "category",
        "service", "clinic", "department", "ward", "speciality", "source", "traffic source", "channel",
        "route", "team", "type", "name"]
COUNT = ["units sold", "units", "quantity", "qty", "lineitem quantity"]
PRICE = ["price", "unit price", "unitprice", "price per unit", "lineitem price"]
SALES = ["revenue", "sales", "total sales", "total amount", "total", "amount", "net sales"]
TRIPS = ["trips", "completed trips", "number of trips", "journeys", "rides"]
SEEN = ["appointments", "patients seen", "appointments seen", "attendances"]

PRESETS = {
    "retail": {
        "label": "Shop or online store", "item": "product", "place": "region",
        "measures": [
            {"key": "sales", "name": "Sales", "unit": "£", "good": "up", "how": "sum", "columns": SALES,
             "count": COUNT, "check": "stock availability, listings and any local change"}]},
    "transport": {
        "label": "Taxi or transport", "item": "service", "place": "area",
        "measures": [
            {"key": "fares", "name": "Fares", "unit": "£", "good": "up", "how": "sum",
             "columns": ["total fares", "fares", "fare", "revenue"], "count": TRIPS,
             "check": "driver availability, booking problems and any local change"},
            {"key": "trips", "name": "Trips", "unit": "trips", "good": "up", "how": "sum", "columns": TRIPS,
             "check": "driver availability, booking problems and any local change"},
            {"key": "cancelled", "name": "Cancelled trips", "unit": "cancelled trips", "good": "down", "how": "sum",
             "columns": ["cancelled trips", "cancellations", "cancelled"],
             "check": "driver availability, time of day and the reasons given for cancelling"},
            {"key": "late", "name": "Late pickups", "unit": "late pickups", "good": "down", "how": "sum",
             "columns": ["late pickups", "late trips", "late"],
             "check": "driver availability, time of day and traffic on those journeys"}]},
    "health": {
        "label": "Hospital or clinic", "item": "clinic", "place": "site",
        "measures": [
            {"key": "wait", "name": "Waiting time", "unit": "days", "good": "down", "how": "mean",
             "columns": ["waiting time", "average waiting time", "average wait", "wait"], "count": SEEN,
             "check": "staffing, demand and any change in how patients are booked"},
            {"key": "missed", "name": "Missed appointments", "unit": "missed appointments", "good": "down",
             "how": "sum", "columns": ["missed appointments", "did not attend", "no shows", "dna"],
             "check": "reminders, appointment times and any change in how patients are booked"},
            {"key": "seen", "name": "Appointments", "unit": "appointments", "good": "up", "how": "sum",
             "columns": SEEN, "check": "staffing, room availability and referrals"}]},
    "website": {
        "label": "Website", "item": "source", "place": "site",
        "measures": [
            {"key": "visits", "name": "Visits", "unit": "visits", "good": "up", "how": "sum",
             "columns": ["visits", "sessions", "visitors"],
             "check": "recent posts and adverts, search results and whether the site loads properly"},
            {"key": "baskets", "name": "Baskets", "unit": "baskets", "good": "up", "how": "sum",
             "columns": ["baskets", "carts", "added to basket", "added to cart"],
             "check": "product pages, photos, prices and delivery information"},
            {"key": "checkouts", "name": "Checkouts", "unit": "checkouts", "good": "up", "how": "sum",
             "columns": ["checkouts", "reached checkout"], "check": "the basket page and the delivery price"},
            {"key": "orders", "name": "Orders", "unit": "orders", "good": "up", "how": "sum",
             "columns": ["orders", "completed orders", "purchases"],
             "check": "payment methods, delivery price and whether the checkout works"}]},
    "general": {"label": "Something else", "item": "item", "place": "place", "measures": []},
}

RETAIL_SALES = {k: v for k, v in PRESETS["retail"]["measures"][0].items() if k not in ("columns", "count")} | {"counted": "units"}

_BAD = re.compile(r"cancel|late|complain|wait|delay|miss|no.?show|fault|error|cost|spend|refund|return|absen|"
                  r"defect|accident|incident|overdue|debt|churn|sick", re.I)
_AVERAGE = re.compile(r"average|avg|mean|rate|score|time|percent|%", re.I)
_MONEY = re.compile(r"£|gbp|revenue|sales|fare|cost|spend|income|price", re.I)


def tidy(name) -> str:
    """'Total fares (£)' and 'total_fares' are the same column."""
    return re.sub(r"\s+", " ", re.sub(r"\(.*?\)", " ", str(name)).replace("_", " ")).strip().lower()


def detect(columns: set[str]) -> str:
    if columns & {"trips", "journeys", "rides", "fares", "total fares", "cancelled trips"}:
        return "transport"
    if columns & {"clinic", "ward", "waiting time", "appointments", "missed appointments"}:
        return "health"
    if columns & {"visits", "sessions", "visitors"}:
        return "website"
    if columns & set(SALES + PRICE) and columns & {"product", "product name", "sku", "description", "lineitem name", "item"}:
        return "retail"
    return "general"


def from_heading(heading: str) -> dict:
    """A sensible guess for a column no preset knows. The person can flip the direction."""
    name = re.sub(r"\s*\(.*?\)\s*", " ", str(heading)).replace("_", " ").strip()
    bracket = re.search(r"\((.*?)\)", str(heading))
    average = bool(_AVERAGE.search(str(heading)))
    unit = "£" if _MONEY.search(str(heading)) else bracket.group(1).strip() if bracket else "" if average else name.lower()
    return {"key": tidy(heading), "name": name[:1].upper() + name[1:], "unit": unit,
            "good": "down" if _BAD.search(name) else "up", "how": "mean" if average else "sum",
            "check": "what changed around the biggest move"}


def plural(word: str) -> str:
    if word.endswith("y") and word[-2:-1] not in "aeiou":
        return word[:-1] + "ies"
    return word + ("es" if word.endswith(("s", "x", "ch", "sh")) else "s")


def show(value: float, m: dict, unit: bool = True) -> str:
    """A figure the way a person would write it: £1,234, 48 trips, 18.2 days."""
    value += 1e-6 if value > 0 else -1e-6 if value < 0 else 0  # so that 8.25 becomes 8.3, as on the screen
    if m["unit"] == "£":
        return f"£{value:,.0f}" if m["how"] == "sum" else f"£{value:,.2f}"
    whole = m["how"] == "sum" and (abs(value) >= 10 or float(value).is_integer())
    number = f"{value:,.0f}" if whole else f"{value:,.1f}"
    return f"{number} {m['unit']}" if unit and m["unit"] else number


def each_week(m: dict) -> str:
    """Totals are 'a week'; averages, such as waiting time, are not."""
    return " a week" if m["how"] == "sum" else ""


def worse(change: float, m: dict) -> bool:
    return change < 0 if m["good"] == "up" else change > 0
