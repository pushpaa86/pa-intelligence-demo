"""Tests the Forecaster on public weekly figures from many sectors.

Put the files listed in docs/FORECAST_TEST.md in one folder, then:
    cd backend && python ../scripts/test_forecast.py <folder>
Each forecast sees only the weeks before the one it predicts.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))
from app.agents.forecaster import METHODS, _next, forecast_next_period  # noqa: E402

folder = Path(sys.argv[1])
read = lambda name, **kw: pd.read_csv(folder / name, low_memory=False, **kw)
data: dict[str, dict] = {}


def weekly(df, date, value, by=None):
    df = df.assign(**{date: pd.to_datetime(df[date])})
    out = {}
    for key, g in (df.groupby(by) if by else [("all", df)]):
        week = g.set_index(date)[value].resample("W-SUN")
        s = week.sum()[week.count() >= week.count().median()]  # leave out part weeks
        out[str(key)] = s.to_numpy(float)
    return out


data["Shops"] = weekly(read("rossmann.csv").query("Store <= 100"), "Date", "Sales", "Store")
w = read("walmart.csv")
w["Date"] = pd.to_datetime(w["Date"], dayfirst=True, format="mixed")
data["Supermarkets"] = {k: g.sort_values("Date")["Weekly_Sales"].to_numpy(float) for k, g in w.groupby("Store")}
a = read("avocado2.csv")
a["Date"] = pd.to_datetime(a["Date"])
data["Food"] = {str(k): g.sort_values("Date")["Total Volume"].to_numpy(float) for k, g in a.groupby(["region", "type"])}
h = read("hotels.csv")
h["day"] = pd.to_datetime(h["arrival_date_year"].astype(str) + "-" + h["arrival_date_month"] + "-" + h["arrival_date_day_of_month"].astype(str))
h["bookings"] = 1
data["Hotels"] = {**weekly(h, "day", "bookings", "hotel"), **{f"cancelled {k}": v for k, v in weekly(h, "day", "is_canceled", "hotel").items()}}
data["Taxis"] = weekly(read("nyc_taxi.csv"), "timestamp", "value")
c = read("covid-hospitalizations.csv")
c = c[c["indicator"] == "Weekly new hospital admissions"]
data["Hospitals"] = {k: g.sort_values("date")["value"].to_numpy(float)[::7] for k, g in c.groupby("entity")}
data["Hospitals"] = {k: v for k, v in data["Hospitals"].items() if np.median(v) >= 30}
p = read("example_wp_log_peyton_manning.csv")
p["views"] = np.exp(p["y"])
data["Website visits"] = weekly(p, "ds", "views")
o = read("opsd.csv")
data["Energy"] = {k: weekly(o.dropna(subset=[k]), "Date", k)["all"] for k in ["Consumption", "Wind", "Solar"]}
category = read("m4info.csv").set_index("M4id")["category"]
for key, row in read("m4w.csv").set_index("V1").iterrows():
    data.setdefault(f"{category[key]} (M4)", {})[key] = row.dropna().to_numpy(float)

rows, seen = [], []
rng = np.random.default_rng(1)
for sector, series in data.items():
    for key, y in series.items():
        if len(y) < 20 or not np.isfinite(y).all():
            continue
        y = y[-250:]
        old = new = total = 0.0
        for t in rng.choice(np.arange(16, len(y)), min(15, len(y) - 16), replace=False):
            f = forecast_next_period([{"date": "", "value": v} for v in y[:t]])
            miss = abs(f["forecast"] - y[t])
            old += abs(_next("straight line", y[:t]) - y[t]); new += miss; total += y[t]
            seen.append((sector, f["confidence"], miss / y[t] * 100 if y[t] else np.nan))
        if total:
            rows.append((sector, old / total * 100, new / total * 100))
r = pd.DataFrame(rows, columns=["sector", "straight line", "chosen method"])
table = r.groupby("sector").median().assign(series=r.groupby("sector").size())
table["change %"] = (table["chosen method"] / table["straight line"] - 1) * 100
print(table.round(1).to_string())
print("series:", len(r), "| forecasts:", len(seen), "| typical change:",
      round((np.exp(np.log(table["chosen method"] / table["straight line"]).mean()) - 1) * 100, 1), "%")
s = pd.DataFrame(seen, columns=["sector", "confidence", "miss"])
print("median miss by stated confidence:", s.groupby("confidence")["miss"].agg(["median", "size"]).round(1).to_dict("index"))
