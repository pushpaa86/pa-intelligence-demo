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
    "food": {
        "label": "Restaurant, café or takeaway", "item": "dish", "place": "place",
        "measures": [
            {"key": "takings", "name": "Takings", "unit": "£", "good": "up", "how": "sum", "columns": ["takings", "food sales", "revenue", "sales", "total sales"], "count": ["portions", "dishes sold", "covers", "quantity", "orders"],
             "check": "menu, opening hours, staffing and delivery apps"},
            {"key": "covers", "name": "Covers", "unit": "covers", "good": "up", "how": "sum", "columns": ["covers", "customers served", "diners"],
             "check": "bookings, weather and local events"},
            {"key": "wasted", "name": "Wasted food", "unit": "£", "good": "down", "how": "sum", "columns": ["wasted food", "food waste", "waste"],
             "check": "portion sizes, ordering and storage"}]},
    "trades": {
        "label": "Builder or trades", "item": "service", "place": "area",
        "measures": [
            {"key": "income", "name": "Income", "unit": "£", "good": "up", "how": "sum", "columns": ["income", "invoiced", "revenue", "sales"], "count": ["jobs", "jobs finished", "jobs completed"],
             "check": "new enquiries, quotes sent and jobs put back"},
            {"key": "jobs", "name": "Jobs", "unit": "jobs", "good": "up", "how": "sum", "columns": ["jobs", "jobs finished", "jobs completed"],
             "check": "new enquiries, quotes sent and the weather"},
            {"key": "quotes", "name": "Quotes", "unit": "quotes", "good": "up", "how": "sum", "columns": ["quotes", "quotes sent"],
             "check": "where enquiries come from"},
            {"key": "latejobs", "name": "Late jobs", "unit": "late jobs", "good": "down", "how": "sum", "columns": ["late jobs", "overdue jobs", "jobs late"],
             "check": "materials, staffing and how jobs are planned"}]},
    "office": {
        "label": "Office or professional services", "item": "service", "place": "office",
        "measures": [
            {"key": "fees", "name": "Fees", "unit": "£", "good": "up", "how": "sum", "columns": ["fees", "billed", "invoiced", "revenue", "income"], "count": ["billable hours", "hours billed", "hours"],
             "check": "client work finished, prices and unpaid invoices"},
            {"key": "enquiries", "name": "Enquiries", "unit": "enquiries", "good": "up", "how": "sum", "columns": ["enquiries", "leads", "new enquiries"],
             "check": "website, referrals and adverts"},
            {"key": "clients", "name": "New clients", "unit": "new clients", "good": "up", "how": "sum", "columns": ["new clients", "clients won", "clients"],
             "check": "how fast enquiries are answered"},
            {"key": "unpaid", "name": "Overdue invoices", "unit": "overdue invoices", "good": "down", "how": "sum", "columns": ["overdue invoices", "unpaid invoices"],
             "check": "reminders and payment terms"}]},
    "beauty": {
        "label": "Salon, spa or barber", "item": "treatment", "place": "salon",
        "measures": [
            {"key": "income", "name": "Income", "unit": "£", "good": "up", "how": "sum", "columns": ["income", "takings", "revenue", "sales"], "count": ["bookings", "appointments"],
             "check": "bookings, prices and staff hours"},
            {"key": "bookings", "name": "Bookings", "unit": "bookings", "good": "up", "how": "sum", "columns": ["bookings", "appointments"],
             "check": "staff hours, reminders and recent posts"},
            {"key": "noshows", "name": "No-shows", "unit": "no-shows", "good": "down", "how": "sum", "columns": ["no-shows", "no shows", "missed bookings", "missed appointments"],
             "check": "reminders and deposits"}]},
    "gym": {
        "label": "Gym or sports club", "item": "class", "place": "site",
        "measures": [
            {"key": "joined", "name": "New members", "unit": "new members", "good": "up", "how": "sum", "columns": ["new members", "joined", "sign ups"],
             "check": "offers, tours and recent posts"},
            {"key": "left", "name": "Members who left", "unit": "members who left", "good": "down", "how": "sum", "columns": ["members who left", "cancelled memberships", "left"],
             "check": "reasons given for leaving and how often they came"},
            {"key": "checkins", "name": "Check-ins", "unit": "check-ins", "good": "up", "how": "sum", "columns": ["check-ins", "check ins", "attendance", "class bookings"],
             "check": "class times and instructors"}]},
    "hotel": {
        "label": "Hotel or holiday lets", "item": "room type", "place": "place",
        "measures": [
            {"key": "income", "name": "Room income", "unit": "£", "good": "up", "how": "sum", "columns": ["room income", "room revenue", "revenue", "income"], "count": ["nights sold", "nights", "room nights"],
             "check": "prices, booking sites and local events"},
            {"key": "nights", "name": "Nights sold", "unit": "nights sold", "good": "up", "how": "sum", "columns": ["nights sold", "room nights", "nights"],
             "check": "prices, booking sites and local events"},
            {"key": "cancelled", "name": "Cancelled bookings", "unit": "cancelled bookings", "good": "down", "how": "sum", "columns": ["cancelled bookings", "cancellations"],
             "check": "the cancellation terms and booking site"}]},
    "education": {
        "label": "School, tutor or training", "item": "course", "place": "place",
        "measures": [
            {"key": "enrolled", "name": "Enrolments", "unit": "enrolments", "good": "up", "how": "sum", "columns": ["enrolments", "enrolled", "new students", "sign ups"],
             "check": "adverts, open days and prices"},
            {"key": "attended", "name": "Attendance", "unit": "%", "good": "up", "how": "mean", "columns": ["attendance", "average attendance", "attendance rate"],
             "check": "lesson times and who stopped coming"},
            {"key": "dropped", "name": "Students who left", "unit": "students who left", "good": "down", "how": "sum", "columns": ["students who left", "dropouts", "withdrawn"],
             "check": "reasons given for leaving"}]},
    "delivery": {
        "label": "Delivery or courier", "item": "route", "place": "depot",
        "measures": [
            {"key": "delivered", "name": "Deliveries", "unit": "deliveries", "good": "up", "how": "sum", "columns": ["deliveries", "parcels", "parcels delivered"],
             "check": "orders, drivers and vans"},
            {"key": "latedrops", "name": "Late deliveries", "unit": "late deliveries", "good": "down", "how": "sum", "columns": ["late deliveries", "late parcels"],
             "check": "routes, traffic and loading times"},
            {"key": "failed", "name": "Failed deliveries", "unit": "failed deliveries", "good": "down", "how": "sum", "columns": ["failed deliveries", "returned parcels"],
             "check": "addresses, delivery times and messages to customers"}]},
    "factory": {
        "label": "Factory or workshop", "item": "line", "place": "site",
        "measures": [
            {"key": "made", "name": "Units made", "unit": "units made", "good": "up", "how": "sum", "columns": ["units made", "output", "units produced", "produced"],
             "check": "stops, staffing and materials"},
            {"key": "faulty", "name": "Faulty units", "unit": "faulty units", "good": "down", "how": "sum", "columns": ["faulty units", "defects", "rejects", "scrap"],
             "check": "machine settings, materials and training"},
            {"key": "stopped", "name": "Hours stopped", "unit": "hours stopped", "good": "down", "how": "sum", "columns": ["hours stopped", "downtime", "downtime hours"],
             "check": "repairs and how machines are looked after"}]},
    "property": {
        "label": "Estate or letting agent", "item": "property type", "place": "area",
        "measures": [
            {"key": "viewings", "name": "Viewings", "unit": "viewings", "good": "up", "how": "sum", "columns": ["viewings", "viewings booked"],
             "check": "photos, prices and portals"},
            {"key": "agreed", "name": "Lets or sales agreed", "unit": "lets or sales agreed", "good": "up", "how": "sum", "columns": ["lets or sales agreed", "sales agreed", "lets agreed", "agreed"],
             "check": "prices and feedback after viewings"},
            {"key": "empty", "name": "Empty days", "unit": "empty days", "good": "down", "how": "sum", "columns": ["empty days", "days empty", "void days"],
             "check": "prices, photos and repairs"}]},
    "charity": {
        "label": "Charity or community group", "item": "activity", "place": "place",
        "measures": [
            {"key": "given", "name": "Donations", "unit": "£", "good": "up", "how": "sum", "columns": ["donations", "income", "raised"], "count": ["donors", "gifts"],
             "check": "appeals, events and thank-you messages"},
            {"key": "helped", "name": "People helped", "unit": "people helped", "good": "up", "how": "sum", "columns": ["people helped", "people supported", "beneficiaries"],
             "check": "referrals and volunteers"},
            {"key": "volunteers", "name": "Volunteers", "unit": "volunteers", "good": "up", "how": "sum", "columns": ["volunteers", "active volunteers"],
             "check": "how new volunteers are welcomed"}]},
    "farm": {
        "label": "Farm or garden centre", "item": "crop", "place": "field",
        "measures": [
            {"key": "harvest", "name": "Harvest", "unit": "kg", "good": "up", "how": "sum", "columns": ["harvest", "yield", "kg picked"],
             "check": "weather, soil and pests"},
            {"key": "income", "name": "Farm income", "unit": "£", "good": "up", "how": "sum", "columns": ["farm income", "income", "revenue"],
             "check": "prices and buyers"},
            {"key": "lost", "name": "Lost crop", "unit": "kg", "good": "down", "how": "sum", "columns": ["lost crop", "crop lost", "spoiled"],
             "check": "weather, pests and storage"}]},
    "general": {"label": "Other", "item": "item", "place": "place", "measures": []},
}

# Words people use for their business, and the nearest sector. Anything else still works as "Other".
WORDS = {
    "retail": "shop store retail boutique fashion clothes clothing grocery supermarket ecommerce jewellery jewelry furniture pharmacy chemist florist bookshop newsagent electronics hardware gift toy shoe market stall wholesale butcher",
    "transport": "taxi cab chauffeur minibus coach transfer airport ride bus driver",
    "health": "hospital clinic dentist dental doctor gp surgery physio physiotherapy optician vet veterinary care therapy nursing",
    "website": "website blog app software saas online platform",
    "food": "restaurant cafe café coffee takeaway bakery baker pub bar catering caterer pizza kitchen food dessert biryani sweets juice tea",
    "trades": "builder building construction plumber plumbing electrician electrical roofing roofer painter decorator carpenter joiner landscaping gardener gardening handyman cleaning cleaner garage mechanic mot locksmith",
    "office": "accountant accounting accountancy lawyer solicitor legal law consultant consulting consultancy agency marketing design designer architect recruitment recruiter insurance tax advisor adviser finance financial it support engineer engineering photographer photography translation",
    "beauty": "salon hairdresser hair barber beauty nail nails spa massage tattoo makeup lash",
    "gym": "gym fitness yoga pilates sports sport club dance martial swimming",
    "hotel": "hotel hostel guesthouse b&b airbnb holiday lets resort campsite travel tour tourism",
    "education": "school tutor tuition tutoring training college nursery childcare university course academy driving lessons teacher",
    "delivery": "delivery courier logistics parcel haulage freight warehouse removals removal",
    "factory": "factory manufacturing manufacturer workshop production printing printer brewery textile packaging",
    "property": "estate letting lettings landlord property realtor housing",
    "charity": "charity community church temple mosque foodbank volunteer nonprofit ngo",
    "farm": "farm farming farmer dairy crops agriculture nursery-plants greenhouse poultry",
    "social": "youtube youtuber instagram reels influencer creator tiktok vlogger vlog podcast streamer content",
}


def nearest(text: str) -> str:
    """The sector that the person's own words fit best, or general. The last matching word wins a tie: "farm shop" is a shop."""
    said = re.findall(r"[\w&-]+", text.lower())
    forms = [{w, w.rstrip("s"), w + "s"} for w in said]
    best, size = "general", 0
    for key, words in WORDS.items():
        hits = [i for i, f in enumerate(forms) if f & set(words.split())]
        score = len(hits) + (max(hits) / 100 if hits else 0)
        if score > size:
            best, size = key, score
    return best


def template(sector: str) -> str:
    """A small CSV with the right headings and made-up rows, to type over."""
    p = PRESETS[sector]
    title = lambda s: s[:1].upper() + s[1:]
    seen, heads, kinds = set(), [], []
    for m in p["measures"] or [{"name": "Sales", "columns": ["sales"], "unit": "£", "how": "sum", "good": "up"}, {"name": "Complaints", "columns": ["complaints"], "unit": "complaints", "how": "sum", "good": "down"}]:
        for name, kind in [(m["columns"][0], m), *([(m["count"][0], None)] if "count" in m else [])]:
            if name not in seen:
                seen.add(name)
                heads.append(title(name))
                kinds.append(kind)
    rows = [",".join(["Week starting", title(p["item"]), title(p["place"]), *heads])]
    for w, day in enumerate(("2026-11-30", "2026-12-07", "2026-12-14")):
        for i in range(2):
            figures = [str((840 if k and k["unit"] == "£" and k["good"] == "up" else 60 if k and k["unit"] == "£" else 88 if k and k["how"] == "mean" and k["unit"] == "%" else 3 if k and k["good"] == "down" else 42) + w * 2 + i) for k in kinds]
            rows.append(",".join([day, f"{title(p['item'])} {'AB'[i]}", f"{title(p['place'])} 1", *figures]))
    return "\n".join(rows) + "\n"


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
    whole = m["how"] == "sum" and (abs(value) >= 10 or float(round(value, 4)).is_integer())
    number = f"{value:,.0f}" if whole else f"{value:,.1f}"
    return f"{number} {m['unit']}" if unit and m["unit"] else number


def each_week(m: dict) -> str:
    """Totals are 'a week'; averages, such as waiting time, are not."""
    return " a week" if m["how"] == "sum" else ""


def worse(change: float, m: dict) -> bool:
    return change < 0 if m["good"] == "up" else change > 0
