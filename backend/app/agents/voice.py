"""Customer voice agent: what do customers like, and what do they complain about?

Every review is read inside the app, never sent to an outside AI. The words' weights were
learned from public reviews in many sectors; how well that works is in docs/REVIEW_TEST.md."""

import json
import re
from collections import Counter
from pathlib import Path

_MODEL = json.loads((Path(__file__).parent / "review_words.json").read_text(encoding="utf-8"))
_WORDS, _START = _MODEL["weights"], _MODEL["start"]
SURE = 0.62  # a score nearer to zero than this is called neutral (about 65% sure)

THEMES = {  # what a sentence is about, and the first thing to check
    "price": (r"pric\w*|expensive|cheap\w*|cost\w*|value|money|overcharg\w*|fees?", "Compare your price with three similar businesses, and make any extra fees clear."),
    "waiting and delivery": (r"wait\w*|late|delay\w*|slow\w*|deliver\w*|shipping|queue\w*|on time|arrived", "Look at the last ten late cases and write down where the time was lost."),
    "staff and service": (r"staff|service|rude|friendly|helpful|driver\w*|crew|waiter|waitress|manager|receptionist|nurse\w*|doctor\w*|support", "Read these reviews with the team and agree one change to how customers are treated."),
    "quality": (r"quality|broke\w*|broken|fault\w*|defect\w*|cheaply|material|fabric|durable|stopped working|well made|worn|crash\w*", "Check the items or service behind these reviews before more are sold."),
    "size and fit": (r"fit|fits|fitted|size\w*|tight|loose|small|large|petite|short|long", "Add clear measurements and say if it comes up large or small."),
    "cleanliness": (r"clean\w*|dirty|smell\w*|filthy|hygien\w*|stain\w*", "Do a spot check today and set a cleaning list that someone signs."),
    "food and drink": (r"food|meal\w*|taste\w*|tasty|delicious|coffee|drink\w*|menu|breakfast|bland|flavou?r\w*", "Taste the dish or drink named most often, and check how it is made."),
    "booking and payment": (r"book(ed|ing)|refund\w*|payment|paid|cancel\w*|checkout|website|app|charged|reservation", "Make one test booking and one test refund yourself, and note every problem."),
    "comfort and look": (r"comfort\w*|uncomfortable|soft|seats?|seating|noisy|quiet|colou?rs?|beautiful|flattering|design", "Ask five customers what they would change first."),
}
_THEMES = {k: re.compile(rf"\b({v[0]})\b", re.I) for k, v in THEMES.items()}
_PRIVATE = [(re.compile(r"\S+@\S+\.\S+"), "[email]"), (re.compile(r"https?://\S+|www\.\S+"), "[link]"),
            (re.compile(r"\+?\d[\d\s()-]{8,}\d"), "[number]"), (re.compile(r"(?<!\w)@\w+"), "[name]")]


def hide_private(text: str) -> str:
    for pattern, word in _PRIVATE:
        text = pattern.sub(word, text)
    return " ".join(text.split())


def score(text: str) -> float:
    """Above zero is positive, below is negative."""
    words = [w.replace("'", "") for w in re.findall(r"[a-z][a-z']+", text.lower().replace("’", "'"))]
    known = [w for w in {*words, *(f"{a} {b}" for a, b in zip(words, words[1:]))} if w in _WORDS]
    return _START + sum(_WORDS[w] for w in known) / len(known) ** 0.5 if known else 0.0


def feeling(text: str) -> str:
    s = score(text)
    if len(text.split()) < 6 and not any(abs(_WORDS.get(w, 0)) >= 1.5 for w in re.findall(r"[a-z]+", text.lower())):
        return "neutral"  # a few plain words say nothing either way
    return "positive" if s > SURE else "negative" if s < -SURE else "neutral"


def _parts(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+|\bbut\b|\bhowever\b", text) if len(p.strip()) > 8]


def research(reviews: list[dict]) -> dict:
    """`reviews` holds text, and a rating out of 5 or None."""
    feelings = [feeling(r["text"]) for r in reviews]
    counts, n = Counter(feelings), len(reviews)
    likes, dislikes, quotes = Counter(), Counter(), {}
    for r in reviews:
        seen = set()
        for part in _parts(r["text"]):
            s = score(part)
            if abs(s) <= SURE:
                continue
            for theme, pattern in _THEMES.items():
                if pattern.search(part) and (theme, s > 0) not in seen:
                    seen.add((theme, s > 0))
                    (likes if s > 0 else dislikes)[theme] += 1
                    if s < 0 and 25 <= len(part) <= 140 and s < quotes.get(theme, (0, ""))[0]:
                        quotes[theme] = (s, part)
    complaints = [{"theme": t, "reviews": c, "quote": quotes.get(t, (0, ""))[1]} for t, c in dislikes.most_common(3) if c >= 3]
    praise = [{"theme": t, "reviews": c} for t, c in likes.most_common(3) if c >= 3]
    clear = [(f, r["rating"]) for f, r in zip(feelings, reviews) if r["rating"] is not None and r["rating"] != 3 and f != "neutral"]
    right = sum((f == "positive") == (stars > 3) for f, stars in clear)
    top = complaints[0] if complaints else None
    share = {k: round(counts[k] / n * 100) for k in ("positive", "neutral", "negative")}
    summary = f"I read {n:,} reviews: {share['positive']}% positive, {share['neutral']}% neutral and {share['negative']}% negative."
    summary += f" People complain most about {top['theme']}, in {top['reviews']} reviews." if top else " No complaint came up three times or more."
    return {"reviews": n, "share": share, "complaints": complaints, "praise": praise, "summary": summary,
            "fix": THEMES[top["theme"]][1] if top else None,
            "checked": {"reviews": len(clear), "right_pct": round(right / len(clear) * 100)} if len(clear) >= 20 else None,
            "confidence": "low" if n < 30 else "medium", "mode": "Read inside the app (no outside AI)",
            "notes": ["Fewer than 30 reviews, so a few people can change the picture."] if n < 30 else []}
