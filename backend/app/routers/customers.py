"""The Customers page. Pushpanjali studies an orders file; the file itself is never kept."""

import base64
import binascii

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from app import orders
from app.importer import ImportProblem, read_csv, read_excel
from app.rooms import room
from app.seed import sample_orders
from app.team import record

router = APIRouter(prefix="/customers", tags=["customers"])


def _business():
    if room() in ("social", "research", "quality"):
        raise HTTPException(status_code=404, detail="Please choose a business.")


@router.get("")
def study():
    _business()
    r = orders.load()
    if r:
        r.pop("lists", None)
    return {"study": r, "example": room() in ("practice", "shop")}


class OrdersIn(BaseModel):
    name: str = "Orders"
    csv: str | None = None
    xlsx: str | None = None  # base64


@router.post("/upload")
def upload(body: OrdersIn):
    _business()

    def work():
        orders.save(read_excel(base64.b64decode(body.xlsx, validate=True)) if body.xlsx is not None else read_csv(body.csv or ""), body.name)
        return study()
    try:
        return record("analyst", "Studied who buys again", work)
    except (ImportProblem, binascii.Error) as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/sample")
def sample():
    """Only on the practice floor, so made-up customers are never mistaken for a team's own."""
    if room() != "practice":
        raise HTTPException(status_code=404, detail="The example is only for the practice floor.")
    sample_orders()
    return study()


@router.delete("")
def forget():
    _business()
    orders.forget()
    return study()


@router.get("/list/{group}")
def order_list(group: str):
    """The last order number of each customer in a group, biggest spenders first, already split in two halves for a fair test."""
    _business()
    r = orders.load()
    found = (r or {}).get("lists", {}).get(group)
    if not found:
        raise HTTPException(status_code=404, detail="Nobody is in that group.")
    safe = lambda x: '"' + ("'" + x if x[:1] in "=+-@\t" else x).replace('"', '""') + '"'  # a spreadsheet must never run an order number as a formula
    rows = [f"{safe(x)},{'Write' if (i // 2 + i) % 2 == 0 else 'Wait'}" for i, x in enumerate(found)]
    return Response("Last order,Test half\n" + "\n".join(rows) + "\n", media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{group}-customers.csv"'})
