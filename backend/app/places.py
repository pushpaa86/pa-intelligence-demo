"""Where is this? Works out the country, and for a town or airport its position."""

TOWNS = {  # name: (latitude, longitude, country)
    "heathrow": (51.47, -0.45, "GB"), "gatwick": (51.15, -0.18, "GB"), "stansted": (51.89, 0.24, "GB"),
    "luton": (51.88, -0.42, "GB"), "london": (51.51, -0.13, "GB"), "birmingham": (52.48, -1.90, "GB"),
    "manchester": (53.48, -2.24, "GB"), "leeds": (53.80, -1.55, "GB"), "liverpool": (53.41, -2.98, "GB"),
    "sheffield": (53.38, -1.47, "GB"), "bristol": (51.45, -2.59, "GB"), "newcastle": (54.98, -1.61, "GB"),
    "nottingham": (52.95, -1.15, "GB"), "leicester": (52.64, -1.13, "GB"), "southampton": (50.90, -1.40, "GB"),
    "brighton": (50.82, -0.14, "GB"), "oxford": (51.75, -1.26, "GB"), "cambridge": (52.21, 0.12, "GB"),
    "reading": (51.45, -0.97, "GB"), "edinburgh": (55.95, -3.19, "GB"), "glasgow": (55.86, -4.25, "GB"),
    "cardiff": (51.48, -3.18, "GB"), "belfast": (54.60, -5.93, "GB"), "dublin": (53.35, -6.26, "IE"),
    "new york": (40.71, -74.01, "US"), "paris": (48.86, 2.35, "FR"), "berlin": (52.52, 13.40, "DE"),
    "hyderabad": (17.39, 78.49, "IN"), "mumbai": (19.08, 72.88, "IN"), "delhi": (28.61, 77.21, "IN"),
    "bengaluru": (12.97, 77.59, "IN"), "chennai": (13.08, 80.27, "IN"), "dubai": (25.20, 55.27, "AE"),
}
COUNTRIES = {
    "united kingdom": "GB", "uk": "GB", "great britain": "GB", "england": "GB", "scotland": "GB", "wales": "GB",
    "india": "IN", "united states": "US", "usa": "US", "canada": "CA", "ireland": "IE", "germany": "DE",
    "france": "FR", "italy": "IT", "spain": "ES", "netherlands": "NL", "australia": "AU", "new zealand": "NZ",
    "china": "CN", "japan": "JP", "finland": "FI", "russia": "RU", "turkey": "TR", "türkiye": "TR",
    "united arab emirates": "AE", "uae": "AE", "singapore": "SG", "south africa": "ZA", "brazil": "BR",
    "poland": "PL", "sweden": "SE", "portugal": "PT", "belgium": "BE",
}
NAMES = {"GB": "the UK", "US": "the United States", "NL": "the Netherlands", "AE": "the United Arab Emirates"}


ABROAD = ["other countries", "rest of world", "rest of the world", "overseas", "international", "abroad", "non uk", "export", "exports"]


def _has(text: str, name: str) -> bool:
    return f" {name} " in f" {''.join(c if c.isalnum() else ' ' for c in text)} "


def locate(region: str, product: str) -> dict:
    """The country (the UK if nothing says otherwise) and the town, if it is one we know."""
    if any(_has(region.lower(), name) for name in ABROAD):  # several countries at once: not the UK, and no single one
        return {"country": None, "town": None, "assumed": False}
    for text in (region.lower(), product.lower()):
        for town, (lat, lon, country) in TOWNS.items():
            if _has(text, town):
                return {"country": country, "town": town.title(), "lat": lat, "lon": lon, "assumed": False}
        for name, code in COUNTRIES.items():
            if _has(text, name):
                return {"country": code, "town": None, "assumed": False}
    return {"country": "GB", "town": None, "assumed": True}


def country_name(code: str | None) -> str:
    if code is None:
        return "a group of countries"
    return NAMES.get(code) or next(n.title() for n, c in COUNTRIES.items() if c == code)
