"""Reads the first sheet with data in an Excel (.xlsx) file, using only Python's
standard library. Formulas give their saved result. Macros are never run."""

import io
import re
import zipfile
from xml.etree.ElementTree import fromstring

import pandas as pd

_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MAX_UNZIPPED = 80_000_000


def _text(el) -> str:
    return "".join(t.text or "" for t in el.iter(_M + "t"))


def _column(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def _rows(xml: bytes, words: list[str]) -> list[dict]:
    rows = []
    for row in fromstring(xml).iter(_M + "row"):
        cells = {}
        for i, c in enumerate(row.iter(_M + "c")):
            v, kind = c.find(_M + "v"), c.get("t")
            if kind == "inlineStr":
                value = _text(c)
            elif v is None or v.text is None or kind == "e":
                continue
            else:
                value = words[int(v.text)] if kind == "s" else v.text
            if value.strip():
                cells[_column(c.get("r")) if c.get("r") else i] = value.strip()
        if cells:
            rows.append(cells)
    return rows


def read_xlsx(data: bytes) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
            raise ValueError("too large")
        words = [_text(si) for si in fromstring(z.read("xl/sharedStrings.xml")).iter(_M + "si")] \
            if "xl/sharedStrings.xml" in z.namelist() else []
        targets = {r.get("Id"): r.get("Target") for r in fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        for sheet in fromstring(z.read("xl/workbook.xml")).iter(_M + "sheet"):
            target = targets[sheet.get(_R + "id")]
            rows = _rows(z.read(target.lstrip("/") if target.startswith("/") else f"xl/{target}"), words)
            if len(rows) > 1:
                head, *body = rows
                return pd.DataFrame([[r.get(k) for k in head] for r in body], columns=list(head.values()), dtype=object)
    return pd.DataFrame()
