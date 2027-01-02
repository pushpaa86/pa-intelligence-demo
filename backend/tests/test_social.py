"""Chitra, and the files that Instagram and YouTube give."""
import math
import random
from datetime import datetime, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import posts
from app.agents import social
from app.db import Note, Post, PostFile, SessionLocal
from app.importer import ImportProblem, convert, read_csv
from app.main import app
from app.sectors import PRESETS, WORDS, nearest, template

NOW = datetime(2026, 12, 20, 12)
client = TestClient(app, headers={"X-Room": "social"})


@pytest.fixture(autouse=True)
def clean():
    yield
    s = SessionLocal()
    for t in (Post, PostFile, Note):
        s.query(t).delete()
    s.commit()
    s.close()


def page(n=60, seed=1, lift=None, start=None):
    luck, out = random.Random(seed), []
    for i in range(n):
        topic = luck.choice(["Cats", "Dogs", "Birds"])
        if start:
            topic = "Cats" if i >= start else luck.choice(["Dogs", "Birds"])
        out.append({"posted": NOW - timedelta(days=(n - i) * 1.5, hours=luck.randrange(24)), "title": topic + luck.choice(["", "?"]), "topic": topic, "seconds": luck.choice([10, 20, 40, 60]),
                    "views": float(int(1000 * math.exp(luck.gauss(0, 1)) * (lift or {}).get(topic, 1))), "likes": 10.0, "comments": None, "saves": None, "shares": None, "follows": 2.0, "watched": None})
    return out


def test_luck_is_not_called_a_pattern():
    alarms = sum(any(c["verdict"] == "clear" for c in social.study(page(seed=s), NOW)["compared"]) for s in range(40))
    assert alarms <= 4  # 5% of 40 is 2


def test_a_real_difference_is_found_and_suggested():
    found = [social.study(page(80, s, {"Cats": 4}), NOW) for s in range(10)]
    assert sum(f["suggestion"]["topic"] == "Cats" and f["confidence"] == "high" for f in found) >= 9


def test_a_topic_that_is_only_newer_is_never_clear():
    out = social.study(page(60, 3, {"Cats": 6}, start=45), NOW)
    c = next(c for c in out["compared"] if c["name"] == "Cats")
    assert c["verdict"] == "maybe" and "newer" in c["note"] and out["confidence"] == "medium"


def test_one_viral_post_does_not_make_a_topic():
    rows = page(60, 5)
    next(r for r in rows if r["topic"] == "Cats")["views"] = 900_000.0
    assert next(c for c in social.study(rows, NOW)["compared"] if c["name"] == "Cats")["verdict"] != "clear"


def test_few_or_fresh_posts_give_no_pattern():
    assert social.study(page(12), NOW)["suggestion"]["kind"] == "more"
    fresh = [{**p, "posted": NOW - timedelta(hours=5)} for p in page(3)]
    assert social.study(fresh, NOW)["settled"] == 0


def test_only_the_last_12_months_are_compared():
    old = [{**p, "posted": p["posted"] - timedelta(days=900), "views": 1_000_000.0} for p in page(30, 2)]
    out = social.study(old + page(40, 2), NOW)
    assert out["settled"] <= 40 and out["older"] == 30 and out["middle"] < 10_000


def test_satya_catches_a_changed_figure():
    rows = page()
    out = social.study(rows, NOW)
    assert social.check(out, rows, NOW) == []
    out["topics"][0]["middle"] += 1
    assert social.check(out, rows, NOW)


def test_a_test_is_judged_only_after_five_settled_posts():
    rows, t = page(40, 1), {"topic": "", "started": NOW - timedelta(days=8)}
    def after(n, times):
        base = [p for p in rows if p["posted"] < t["started"]]
        return base + [{**rows[0], "posted": t["started"] + timedelta(hours=i + 1), "views": 1000.0 * times} for i in range(n)]
    assert social.judge(t, after(4, 50), NOW)["result"] == "doing"
    assert social.judge(t, after(5, 50), NOW)["result"] == "worked"
    assert social.judge(t, after(5, 1), NOW)["result"] == "same"
    assert social.judge(t, after(5, 0.01), NOW)["result"] == "worse"


META = "Post ID,Account username,Description,Duration (sec),Publish time,Permalink,Post type,Views,Reach,Likes,Shares,Follows,Comments,Saves\n" + "".join(
    f"{i},me,Cat number {i} #cats #viral,{20 + i},12/{i + 1:02d}/2026 {i % 24:02d}:10,https://x/{i},IG reel,{100 * i + 50},9,{i},1,2,3,4\n" for i in range(25))
TUBE = "Content,Video title,Video publish time,Duration,Views,Average percentage viewed (%),Likes\nTotal,,,,99999,50,1\nabc,A walk in town,\"Dec 1, 2026\",75,\"1,234\",61.5,20\nabd,Rain?,\"Dec 3, 2026\",12,80,90,1\n"


def test_the_files_the_platforms_give_are_read():
    platform, df, timed = posts.read(read_csv(META))
    assert (platform, len(df), timed) == ("Instagram", 25, True) and df["posted"].max() == datetime(2026, 12, 25, 0, 10) and set(df["topic"]) == {"cats"}
    platform, df, timed = posts.read(read_csv(TUBE))
    assert (platform, len(df), timed) == ("YouTube", 2, False) and df["views"].tolist() == [1234, 80] and df["watched"].tolist() == [61.5, 90]
    assert posts._seconds(pd.Series(["38", "0:38", "1:02:03", "x"])).tolist()[:3] == [38, 38, 3723]


@pytest.mark.parametrize("text,words", [("date,likes\n2026-01-01,4\n2026-01-02,5\n", "choose one"), ("permalink,views\nx,4\ny,5\n", "date each post"), ("permalink,date,views\nx,soon,4\ny,later,5\n", "No row")])
def test_bad_files_change_nothing(text, words):
    client.post("/social/upload", json={"csv": META})
    r = client.post("/social/upload", json={"csv": text})
    assert r.status_code == 422 and words in r.json()["detail"]
    assert client.get("/social").json()["report"]["posts"] == 25


def test_the_whole_floor():
    assert client.get("/social").json() == {"platforms": [], "report": None}
    assert client.post("/social/sample").status_code == 200
    r = client.get("/social").json()["report"]
    assert r["suggestion"]["topic"] == "Snacks" and r["confidence"] == "high" and sum(c["verdict"] == "clear" for c in r["compared"]) == 1
    assert client.post("/social/test", json={"platform": "Instagram", "start": True}).status_code == 200
    assert client.post("/social/test", json={"platform": "Instagram", "start": True}).status_code == 409
    assert client.get("/social").json()["report"]["test"]["result"] == "doing"
    assert client.post("/social/test", json={"platform": "Instagram", "start": False}).status_code == 200
    client.post("/social/upload", json={"csv": TUBE})  # real posts push the example out
    assert client.get("/social").json()["platforms"] == ["YouTube"]
    assert client.post("/social/sample").status_code == 409
    client.post("/social/upload", json={"csv": META})
    assert client.get("/social?platform=Instagram").json()["platforms"] == ["Instagram", "YouTube"]
    assert TestClient(app, headers={"X-Room": "practice"}).get("/social").status_code == 404


def test_posts_are_in_the_backup_and_an_older_backup_still_works():
    client.post("/social/upload", json={"csv": META})
    kept = client.post("/history/backup").json()
    assert len(kept["tables"]["posts"]) == 25
    older = {**kept, "tables": {k: v for k, v in kept["tables"].items() if k not in ("posts", "post_files")}}
    assert client.post("/history/restore", json=older).status_code == 200
    assert client.get("/social").json()["report"]["posts"] == 25


# ---- more kinds of business

@pytest.mark.parametrize("sector", list(PRESETS))
def test_every_sector_has_a_file_that_its_own_reader_accepts(sector):
    data = convert(read_csv(template(sector)), sector)
    want = [m["name"] for m in PRESETS[sector]["measures"]]
    assert [m["name"] for m in data.profile["measures"]][:len(want)] == want
    for m in data.profile["measures"]:
        spec = next((x for x in PRESETS[sector]["measures"] if x["key"] == m["key"]), m)
        assert m["good"] == spec["good"]


@pytest.mark.parametrize("text,sector", [("Nail salon", "beauty"), ("bakery", "food"), ("Farm shop", "retail"), ("MOT garage", "trades"), ("driving school", "education"), ("my Instagram page", "social"), ("museum", "general"), ("dog grooming", "general"), ("???", "general")])
def test_people_can_use_their_own_words(text, sector):
    assert nearest(text) == sector
    assert client.post("/data/business", json={"business": text}).json()["sector"] == sector


def test_the_typed_business_is_kept_with_the_figures():
    c = TestClient(app, headers={"X-Room": "practice"})
    csv = "week,exhibit,visitors,complaints\n" + "".join(f"2026-{m}-0{d},{x},{40 + d},2\n" for m, d in (("11", 2), ("11", 9)) for x in ("Dinosaurs", "Space"))
    r = c.post("/data/upload", json={"name": "m", "csv": csv, "sector": "general", "business": "Small museum <b>"})
    assert r.status_code == 200 and r.json()["label"] == "Small museum b" and [m["name"] for m in r.json()["measures"]] == ["Visitors", "Complaints"]
    c.post("/data/sample")


def test_words_belong_to_one_sector():
    every = [w for k in WORDS for w in set(WORDS[k].split())]
    twice = {w for w in every if every.count(w) > 1}
    assert not twice, twice
    assert set(WORDS) - {"social"} <= set(PRESETS)
    assert client.get("/data/template/nothing").status_code == 404 and "attachment" in client.get("/data/template/food").headers["content-disposition"]


def test_only_a_date_and_numbers_is_enough():
    data = convert(read_csv("date,visitors\n2026-11-02,40\n2026-11-09,42\n2026-11-16,45\n"), "general")
    assert set(data.weekly["product"]) == {"Everything"} and data.weekly["value"].tolist() == [40, 42, 45]
    both = convert(read_csv("week,exhibit,site,visitors\n2026-11-02,Space,York,40\n2026-11-09,Space,York,42\n"), "general")
    assert set(both.weekly["product"]) == {"Space"} and set(both.weekly["region"]) == {"York"}
