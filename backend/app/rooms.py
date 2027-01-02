"""Each room is one floor of the office, in this order, with its own data, daily log and actions, so two businesses never mix.
The browser says which room it is in with the X-Room header."""

from contextvars import ContextVar

from app.demo import DEMO

CORE = ["manager", "data", "investigator", "forecaster", "checker", "decision", "planner", "analyst", "answerer"]

ROOMS = {
    "practice": {"name": "Practice room", "about": "Examples to try the team on", "team": CORE + ["marketer", "operations"]},
    "web": {"name": "Team Website", "about": "Goal: more visitors who buy", "team": CORE + ["marketer"]},
    "transport": {"name": "Team Transport", "about": "Goal: more trips, fewer cancelled and late ones",
                  "team": CORE + ["operations"]},
    "social": {"name": "Team Social", "about": "Instagram and YouTube: what to post next", "team": ["social"]},
    "research": {"name": "Research Team", "about": "Holidays, weather, official figures and reviews",
                 "team": ["season", "voice", "sector"]},
    "quality": {"name": "Quality Team", "about": "Tests the other teams every day", "team": ["tester"]},
}
if DEMO:  # one floor for each kind of business, each with its own example
    ROOMS = {
        "shop": {"name": "Online gift shop", "about": "Real public sales from 2011", "team": CORE},
        "taxi": {"name": "Taxi company", "about": "Made-up example", "team": CORE + ["operations"]},
        "hospital": {"name": "Hospital clinics", "about": "Made-up example", "team": CORE},
        "online": {"name": "Clothes website", "about": "Made-up visits, real public reviews", "team": CORE + ["marketer"]},
        "social": {"name": "Instagram and YouTube", "about": "Made-up cooking page", "team": ["social"]},
        "research": ROOMS["research"],
        "quality": ROOMS["quality"],
    }
FIRST = next(iter(ROOMS))

_current: ContextVar[str] = ContextVar("room", default=FIRST)


def room() -> str:
    return _current.get()


class RoomMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        asked = dict(scope["headers"]).get(b"x-room", b"").decode("latin-1")
        token = _current.set(asked if asked in ROOMS else FIRST)
        try:
            await self.app(scope, receive, send)
        finally:
            _current.reset(token)
