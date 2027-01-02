"""Reads weekly totals from a company's own database: PostgreSQL or MySQL (MariaDB too).

The person picks a table and columns from a list. We write the question ourselves, so nobody can send
their own commands through this page. Each visit is read-only, and only totals are asked for, never single rows."""

import ipaddress
import os
import re
import socket
from datetime import date, timedelta

import pandas as pd
import psycopg2
import pymysql

from app import sectors

KINDS = {"postgres": ("PostgreSQL", 5432), "mysql": ("MySQL or MariaDB", 3306)}
WEEKS = 104
MOST_ROWS = 200_000
MOST_ITEMS = 50
SECONDS = 30
PERSONAL = re.compile(r"e.?mail|phone|mobile|passw|secret|token|card|iban|sort.?code|address|postcode|birth|dob|surname|first.?name|last.?name|full.?name|customer.?name", re.I)
DATES = {"date", "datetime", "timestamp", "timestamp without time zone", "timestamp with time zone"}
NUMBERS = {"smallint", "integer", "bigint", "int", "tinyint", "mediumint", "numeric", "decimal", "real", "double precision", "double", "float", "money"}
TEXTS = {"character varying", "varchar", "character", "char", "text", "tinytext", "mediumtext", "longtext", "enum", "uuid", "USER-DEFINED"}


class DatabaseProblem(RuntimeError):
    """A reason the person can understand. Never the driver's own words: they hold names and addresses."""


def _private_allowed() -> bool:
    return os.environ.get("CONNECT_PRIVATE_DATABASES") == "1"


def _address(host: str, port: int) -> str:
    """One checked address, used for the connection itself. Otherwise this page could be used to reach machines inside our own network."""
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,253}", host):
        raise DatabaseProblem("Please enter only the server's address, such as db.example.com.")
    try:
        found = {x[4][0] for x in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except OSError:
        raise DatabaseProblem("That server address was not found. Please check the spelling.") from None
    if not _private_allowed() and not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found):
        raise DatabaseProblem("That address is inside a private network, so it cannot be reached from here.")
    return sorted(found, key=lambda a: ":" in a)[0]


class _Link:
    """One short, read-only visit."""

    def __init__(self, login: dict):
        self.kind, host, port = login["kind"], login["host"], int(login["port"])
        at = _address(host, port)
        try:
            if self.kind == "postgres":
                self.db = psycopg2.connect(host=host, hostaddr=at, port=port, dbname=login["database"], user=login["user"], password=login["password"], connect_timeout=10,
                                           sslmode="prefer" if _private_allowed() else "require", options=f"-c statement_timeout={SECONDS * 1000} -c timezone=Europe/London", application_name="PA Intelligence")
                self.db.set_session(readonly=True)
            else:
                self.db = pymysql.connect(host=at, port=port, database=login["database"], user=login["user"], password=login["password"], connect_timeout=10, read_timeout=SECONDS, charset="utf8mb4",
                                          local_infile=False, **({} if _private_allowed() else {"ssl": {"check_hostname": False, "verify_mode": "none"}}))
                if not _private_allowed() and not (self.ask("SHOW SESSION STATUS LIKE 'Ssl_cipher'") or [("", "")])[0][1]:
                    self.db.close()
                    raise DatabaseProblem("This database does not use a secure (SSL) connection, so we stopped. Please ask for SSL to be switched on.")
                self.ask("SET SESSION TRANSACTION READ ONLY")
        except (psycopg2.Error, pymysql.Error, RuntimeError, ValueError, OSError) as e:
            if isinstance(e, DatabaseProblem):
                raise
            raise DatabaseProblem(_why(e)) from None

    def ask(self, question: str, values: tuple = ()) -> list[tuple]:
        try:
            with self.db.cursor() as c:
                c.execute(question, values or None)
                return list(c.fetchall())
        except (psycopg2.Error, pymysql.Error) as e:
            raise DatabaseProblem(_why(e)) from None

    def name(self, *parts: str) -> str:
        mark = '"' if self.kind == "postgres" else "`"
        return ".".join(mark + p.replace(mark, mark * 2) + mark for p in parts)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.db.close()


def _why(e: Exception) -> str:
    text, code = str(e).lower(), e.args[0] if e.args else None
    if "password authentication" in text or "role" in text and "does not exist" in text or code == 1045:
        return "The user name or password is not right."
    if "database" in text and "does not exist" in text or code in (1049, 1044):
        return "There is no database with that name, or this login may not open it."
    if "permission denied" in text or code in (1142, 1143):
        return "This login may not read that table. Please ask for read access."
    if "ssl" in text:
        return "This database does not use a secure (SSL) connection, so we stopped. Please ask for SSL to be switched on."
    if "statement timeout" in text or "timed out" in text and code == 2013:
        return "The table took too long to read. Please ask for a smaller summary table."
    if any(w in text for w in ("timeout", "timed out", "refused", "unreachable", "can't connect")):
        return "The database did not answer. Its firewall may need to let our app in."
    return "The database could not be read. Please check the details."


def tables(login: dict) -> list[dict]:
    """Tables with a date in them, and what each column could be used for. Columns that look personal are not offered."""
    with _Link(login) as db:
        rows = db.ask("SELECT table_schema, table_name, column_name, data_type FROM information_schema.columns WHERE "
                      + ("table_schema NOT IN ('pg_catalog', 'information_schema')" if db.kind == "postgres" else "table_schema = DATABASE()")
                      + " ORDER BY table_schema, table_name, ordinal_position LIMIT 20000")
    out: dict = {}
    for schema, table, column, kind in rows:
        t = out.setdefault((schema, table), {"id": f"{schema}.{table}", "schema": schema, "name": table, "dates": [], "numbers": [], "words": []})
        kind = kind.decode() if isinstance(kind, bytes) else kind
        if PERSONAL.search(column):
            continue
        if kind in DATES:
            t["dates"].append(column)
        elif kind in NUMBERS and not re.search(r"(^|_)id$", column, re.I):
            t["numbers"].append(column)
        elif kind in TEXTS:
            t["words"].append(column)
    return [t for t in out.values() if t["dates"]][:500]


def check(plan: dict, listed: list[dict]) -> dict:
    """Only names from the database's own list can be used."""
    t = next((t for t in listed if t["id"] == plan["table"]), None)
    figures = [f for f in plan["figures"] if t and f["column"] in t["numbers"]]
    if t is None or plan["date"] not in t["dates"] or any(plan[k] and plan[k] not in t["words"] for k in ("item", "place")) or len(figures) != len(plan["figures"]):
        raise DatabaseProblem("The table or a column is no longer there. Please choose again.")
    if not figures and not plan["rows"]:
        raise DatabaseProblem("Please choose at least one figure to follow.")
    if plan["item"] and plan["item"] == plan["place"]:
        raise DatabaseProblem("Please choose two different columns for the item and the place.")
    return {**plan, "schema": t["schema"], "name": t["name"]}


def can_write(login: dict, plan: dict) -> bool:
    with _Link(login) as db:
        if db.kind == "postgres":
            return bool(db.ask("SELECT has_table_privilege(%s, 'INSERT,UPDATE,DELETE')", (db.name(plan["schema"], plan["name"]),))[0][0])
        ours = ("*.*", f"`{plan['schema']}`.")  # other databases on the same server do not matter here
        lines = [str(r[0]).split(" ON ", 1) for r in db.ask("SHOW GRANTS")]
        return any(len(x) == 2 and x[1].replace("\\_", "_").startswith(ours) and re.search(r"\b(ALL PRIVILEGES|INSERT|UPDATE|DELETE|DROP)\b", x[0]) for x in lines)


def read(login: dict, plan: dict, today: date) -> pd.DataFrame:
    """Finished weeks only, Monday to Sunday, one row for each week, item and place."""
    this = today - timedelta(days=today.weekday())
    with _Link(login) as db:
        day, table = db.name(plan["date"]), db.name(plan["schema"], plan["name"])
        group = [db.name(plan[k]) for k in ("item", "place") if plan[k]]
        sums = [f"SUM({db.name(f['column'])}), COUNT({db.name(f['column'])})" for f in plan["figures"]]
        whole = f"CAST({day} AS DATE)"
        rows = db.ask(f"SELECT {', '.join([whole, *group, *sums, 'COUNT(*)'])} FROM {table} WHERE {day} >= %s AND {day} < %s "
                      f"GROUP BY {', '.join([whole, *group])} LIMIT {MOST_ROWS + 1}", (this - timedelta(weeks=WEEKS), this))
    if len(rows) > MOST_ROWS:
        raise DatabaseProblem("There are too many different items to read at once. Please choose a broader column, such as category.")
    if not rows:
        raise DatabaseProblem("That table has no finished week in the last two years.")
    n = len(group)
    out: dict = {}
    for r in rows:
        key = (r[0] - timedelta(days=r[0].weekday()), *(str(x).strip() if x not in (None, "") else "Not recorded" for x in r[1:1 + n]))
        to = out.setdefault(key, [0.0] * (2 * len(sums) + 1))
        for i, v in enumerate(r[1 + n:]):
            to[i] += float(v or 0)
    heads = [k for k in ("item", "place") if plan[k]]
    df = pd.DataFrame([{"Week starting": k[0].isoformat(), **dict(zip(heads, k[1:])), **{i: v for i, v in enumerate(vs)}} for k, vs in out.items()])
    if plan["item"]:  # thousands of products would hide the ones that matter
        size = df.groupby("item")[0 if sums else len(sums) * 2].sum().abs().sort_values(ascending=False)
        if len(size) > MOST_ITEMS:
            df["item"] = df["item"].where(df["item"].isin(size.index[:MOST_ITEMS - 1]), "Everything else")
            df = df.groupby(["Week starting", *heads], as_index=False).sum()
    done = df[["Week starting"]].copy()
    if plan["item"]:
        done[_heading(plan["item"], sectors.ITEM, "Item")] = df["item"]
    if plan["place"]:
        done[_heading(plan["place"], sectors.PLACE, "Place")] = df["place"]
    for i, f in enumerate(plan["figures"]):
        total, count = df[2 * i], df[2 * i + 1]
        done[heading(f)] = total if f["how"] == "sum" else (total / count.where(count > 0))
    if plan["rows"]:
        done[plan["rows"]] = df[2 * len(sums)]
    return done.sort_values("Week starting").reset_index(drop=True).astype(object).where(lambda d: d.notna(), "")


def _heading(column: str, known: list, other: str) -> str:
    return column.replace("_", " ").capitalize() if sectors.tidy(column) in known else other


def heading(f: dict) -> str:
    name = f["column"].replace("_", " ").strip().capitalize()
    return f"Average {name.lower()}" if f["how"] == "mean" and not name.lower().startswith("average") else name
