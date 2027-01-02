"""The public demo: example data only, and nothing can be uploaded or changed.
Switched on with PUBLIC_DEMO=1. Everyone shares it, so it must be read-only."""

import os

from fastapi import HTTPException, Request

DEMO = os.environ.get("PUBLIC_DEMO") == "1"
# These only work something out. Everything else that is not a GET is refused, including routes added later.
ALLOWED = {"/analysis/check", "/analysis/decide", "/manager/report", "/analyst/report", "/quality/run", "/ask", "/data/business"}


def read_only(request: Request):
    if DEMO and request.method != "GET" and request.scope["route"].path not in ALLOWED:
        raise HTTPException(status_code=403, detail="Uploads and changes are switched off in the public demo.")
