"""Makes a small, privacy-safe sales file from the Online Retail II dataset.

    python3 scripts/prepare_online_retail.py            downloads from UCI
    python3 scripts/prepare_online_retail.py file.zip   uses a file you have

Source: Chen, D. (2012). Online Retail II. UCI Machine Learning Repository.
https://doi.org/10.24432/C5CG6D  Licence: CC BY 4.0.
Changes made: last 26 full weeks, 40 best-selling products, returns subtracted,
countries grouped into UK and Other, daily totals, customer and invoice numbers removed.

Uses only Python's standard library, so there is nothing to install.
"""

import csv
import io
import re
import sys
import tempfile
import urllib.request
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree.ElementTree import iterparse

URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
OUT = Path(__file__).resolve().parent.parent / "data" / "online_retail_weekly_shop.csv"
WEEKS, PRODUCTS = 26, 40
REAL_PRODUCT = re.compile(r"\d{5}[A-Za-z]{0,2}")  # leaves out postage, fees and manual entries
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def rows(book: zipfile.ZipFile):
    """Yields each sheet row as a dict keyed by its heading."""
    words = []
    if "xl/sharedStrings.xml" in book.namelist():
        with book.open("xl/sharedStrings.xml") as f:
            for _, el in iterparse(f):
                if el.tag == NS + "si":
                    words.append("".join(t.text or "" for t in el.iter(NS + "t")))
                    el.clear()
    for sheet in sorted(n for n in book.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)):
        head = None
        with book.open(sheet) as f:
            for _, el in iterparse(f):
                if el.tag != NS + "row":
                    continue
                cells = {}
                for c in el.iter(NS + "c"):
                    v, col = c.find(NS + "v"), re.match(r"[A-Z]+", c.get("r")).group()
                    if c.get("t") == "inlineStr":
                        cells[col] = "".join(t.text or "" for t in c.iter(NS + "t"))
                    elif v is not None and v.text is not None:
                        cells[col] = words[int(v.text)] if c.get("t") == "s" else v.text
                el.clear()
                if head is None:
                    head = cells
                else:
                    yield {head[k]: v for k, v in cells.items() if k in head}


def when(text: str) -> datetime:
    try:
        return datetime(1899, 12, 30) + timedelta(days=float(text))
    except ValueError:
        return datetime.fromisoformat(text)


def main():
    if len(sys.argv) > 1:
        source = open(sys.argv[1], "rb")
    else:
        print("Downloading about 44 MB from UCI...")
        source = tempfile.TemporaryFile()
        with urllib.request.urlopen(URL, timeout=120) as r:
            while chunk := r.read(1 << 20):
                source.write(chunk)
        source.seek(0)
    outer = zipfile.ZipFile(source)
    inner = next((n for n in outer.namelist() if n.lower().endswith(".xlsx")), None)
    book = zipfile.ZipFile(io.BytesIO(outer.read(inner))) if inner else outer

    names, read, used = defaultdict(Counter), 0, 0
    totals = defaultdict(lambda: [0, 0.0])  # (day, code, place) -> units, revenue
    seen = {}
    for sheet_row in rows(book):
        read += 1
        code = str(sheet_row.get("StockCode", "")).strip()
        try:
            units, price = int(float(sheet_row["Quantity"])), float(sheet_row["Price"])
            moment = when(sheet_row["InvoiceDate"])
            name = sheet_row["Description"].strip()
        except (KeyError, ValueError):
            continue
        if price <= 0 or not name or not REAL_PRODUCT.fullmatch(code):
            continue
        invoice_day = moment.date()
        used += 1
        names[code.upper()][name] += 1
        place = "UK" if sheet_row.get("Country") == "United Kingdom" else "Other countries"
        t = totals[invoice_day, code.upper(), place]
        t[0] += units
        t[1] += units * price
        seen[invoice_day] = True
    if not totals:
        sys.exit("No usable rows found. Is this the Online Retail II file?")

    last = max(seen)
    end = last - timedelta(days=(last.weekday() + 1) % 7)  # last full week ends on a Sunday
    start = end - timedelta(days=7 * WEEKS - 1)
    recent = {k: v for k, v in totals.items() if start <= k[0] <= end}
    sales = Counter()
    for (_, code, _), (_, revenue) in recent.items():
        sales[code] += revenue
    top = {code for code, _ in sales.most_common(PRODUCTS)}

    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "product", "region", "units", "revenue"])
        n = 0
        for (day, code, place), (units, revenue) in sorted(recent.items()):
            if code in top:
                w.writerow([day, names[code].most_common(1)[0][0].capitalize(), place, units, round(revenue, 2)])
                n += 1
    print(f"Read {read:,} rows, used {used:,}. Wrote {n:,} daily totals for {len(top)} products, "
          f"{start} to {end}, to {OUT.name}.")


if __name__ == "__main__":
    main()
