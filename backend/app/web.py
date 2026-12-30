"""Reads free public figures from the internet. Company figures are never sent: a
request holds only the name of a public series, or a town's position and dates."""

import time

import httpx

_KEEP = 12 * 3600
_saved: dict[str, tuple[float, dict]] = {}


class NoAnswer(RuntimeError):
    """The website did not answer."""


def get_json(url: str) -> dict:
    when, body = _saved.get(url, (0, None))
    if body is not None and time.time() - when < _KEEP:
        return body
    try:
        r = httpx.get(url, timeout=12, follow_redirects=True, headers={"User-Agent": "PA-Intelligence (student project)"})
        r.raise_for_status()
        body = r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise NoAnswer(str(e)) from e
    _saved[url] = (time.time(), body)
    return body
