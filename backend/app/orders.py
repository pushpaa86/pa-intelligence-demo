"""Reads a file of orders for the customer study. The file itself is not kept: names, emails and phone
numbers are turned into codes in memory, and only group totals and the last order number of each customer are saved."""

import hashlib
import json
import re
import secrets
from datetime import datetime

import pandas as pd

from app.agents import customers
from app.db import CustomerStudy, SessionLocal
from app.importer import MAX_ROWS, ImportProblem, _dates, _numbers
from app.rooms import room
from app.sectors import tidy
from app.team import LONDON

ORDER = ["order id", "order number", "order no", "order ref", "order reference", "order", "invoiceno", "invoice no", "invoice number", "invoice", "booking id", "booking number", "receipt", "receipt number", "transaction id"]
WHO = ["customer id", "customerid", "customer number", "email", "customer email", "email address", "phone", "customer phone", "customer", "customer name", "client", "client id", "member", "member id", "patient id", "passenger", "billing name"]
WHEN = ["created at", "order date", "invoicedate", "invoice date", "date", "booking date", "paid at", "day", "transaction date"]
WHAT = ["lineitem name", "product", "product name", "item", "item name", "description", "service", "treatment", "dish"]
MANY = ["lineitem quantity", "quantity", "qty", "units"]
PRICE = ["lineitem price", "unit price", "unitprice", "price"]
TOTAL = ["line total", "amount", "total", "order total", "total amount", "revenue", "sales", "fare"]


def read(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    if len(raw) > MAX_ROWS:
        raise ImportProblem(f"The file has more than {MAX_ROWS:,} rows. Please choose a shorter period.")
    named = {}
    for c in raw.columns:
        named.setdefault(tidy(c), c)
    find = lambda names: next((named[n] for n in names if n in named), None)
    shopify = "lineitem name" in named and "name" in named  # in this export, "Name" is the order number
    order, who, when, what, many, price, total = named["name"] if shopify else find(ORDER), find(WHO), find(WHEN), find(WHAT), find(MANY), find(PRICE), find(TOTAL)
    missing = [n for n, c in (("the date of each order", when), ("an order number", order or who), ("a customer or a product", who or what)) if c is None]
    if missing:
        raise ImportProblem(f"Missing column: {', '.join(missing)}. Found: {', '.join(map(str, raw.columns[:12]))}.")
    text = lambda c: raw[c].astype("string").str.strip().replace("", pd.NA) if c is not None else pd.Series(pd.NA, index=raw.index, dtype="string")
    df = pd.DataFrame({"date": _dates(raw[when])[0], "who": text(who).str.lower().str.replace(r"\.0$", "", regex=True), "product": text(what).str.slice(0, 120), "order": text(order)})
    if order is None:  # one customer on one day is one order
        df["order"] = df["who"] + " " + df["date"].dt.strftime("%Y-%m-%d")
    each = _numbers(raw[many]) if many is not None else pd.Series(1.0, index=raw.index)
    df["amount"] = _numbers(raw[price]) * each if price is not None else _numbers(raw[total]) if total is not None else float("nan")
    no_money = df["amount"].isna().all()
    df["amount"] = df["amount"].fillna(0.0)
    gone = (each < 0) | (df["amount"] < 0) | df["order"].str.fullmatch(r"[Cc]\d+").fillna(False).astype(bool)
    if "cancelled at" in named:
        gone |= text(named["cancelled at"]).notna()
    for c in ("status", "financial status", "order status"):
        if c in named:
            gone |= text(named[c]).str.contains(r"cancel|refunded|void|failed", case=False).fillna(False).astype(bool) & ~text(named[c]).str.contains("partially", case=False).fillna(False).astype(bool)
    cancelled = set(df.loc[gone, "order"].dropna()) if "cancelled at" in named else set()
    df = df[~gone & ~df["order"].isin(cancelled) & df["order"].notna()].copy()
    for c in ("date", "who"):  # an export often fills these in on the first line of each order only
        df[c] = df[c].fillna(df.groupby("order")[c].transform("first"))
    notes, bad = [], int(df["date"].isna().sum())
    df = df[df["date"].notna()]
    if df.empty:
        raise ImportProblem("No row had a readable order and date.")
    if gone.sum():
        notes.append(f"{int(gone.sum()):,} cancelled or refunded rows were left out.")
    if bad:
        notes.append(f"{bad:,} rows had no readable date and were left out.")
    if no_money:
        notes.append("The file has no prices, so money is not shown.")
    salt = secrets.token_hex(16)  # thrown away after this, so the codes cannot be turned back into people
    codes = {w: hashlib.sha256((salt + w).encode()).hexdigest()[:16] for w in df["who"].dropna().unique()}
    df["customer"] = df["who"].map(codes)
    return df[["order", "date", "customer", "product", "amount"]].reset_index(drop=True), notes


def save(raw: pd.DataFrame, name: str, sample: bool = False) -> None:
    lines, notes = read(raw)
    report = customers.study(lines) | {"notes": notes, "money": not any("no prices" in n for n in notes)}
    session = SessionLocal()
    try:
        session.merge(CustomerStudy(room=room(), name=re.sub(r"[\x00-\x1f]", " ", name)[:120], sample=sample, made=datetime.now(LONDON).replace(tzinfo=None, microsecond=0), report=json.dumps(report)))
        session.commit()
    finally:
        session.close()


def load() -> dict | None:
    session = SessionLocal()
    try:
        r = session.get(CustomerStudy, room())
        return {**json.loads(r.report), "name": r.name, "sample": r.sample, "made": r.made.isoformat(timespec="minutes")} if r else None
    finally:
        session.close()


def forget() -> None:
    session = SessionLocal()
    try:
        session.query(CustomerStudy).filter(CustomerStudy.room == room()).delete()
        session.commit()
    finally:
        session.close()
