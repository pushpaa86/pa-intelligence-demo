"""Makes data/sample_orders.csv: a made-up gift shop. Run again to get the same file."""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

r = random.Random(7)
PRICE = {"Mug": 8, "Loose tea": 6, "Candle": 12, "Notebook": 5, "Gift box": 15, "Photo frame": 14, "Greeting card": 3, "Cushion": 22}
START, END = date(2026, 1, 5), date(2026, 12, 20)
rows = []
for c in range(1, 421):
    day = START + timedelta(days=r.randrange((END - START).days))
    often, stays = r.choice([(18, .9), (30, .75), (45, .55), (60, .3), (60, .15)])
    while day <= END:
        basket = set(r.sample(list(PRICE), r.choice([1, 1, 2, 2, 3])))
        if "Mug" in basket and r.random() < .5:
            basket.add("Loose tea")
        rows.append((day, f"C{c:04d}", sorted(basket)))
        if r.random() > stays:
            break
        day += timedelta(days=max(3, round(r.gauss(often, often / 3))))
rows.sort()
out = Path(__file__).resolve().parent.parent / "data" / "sample_orders.csv"
with out.open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Order number", "Order date", "Customer ID", "Product", "Quantity", "Unit price"])
    for n, (day, who, basket) in enumerate(rows, 1001):
        for p in basket:
            w.writerow([n, day, who, p, r.choice([1, 1, 1, 2]), PRICE[p]])
print(out, len(rows), "orders")
