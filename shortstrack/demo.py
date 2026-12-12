"""
Realistic fake data, so the dashboard can be explored without an API key.

Simulates a small comedy Shorts channel: 30 Shorts and a few long videos over six weeks, with
14 daily snapshots. Views follow a typical Shorts curve (fast early growth that levels off), and
evening posts are given a small boost so the "best time to post" insight has something to find.
"""

from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone

from .analytics import SAST
from .store import save_run

TITLES = [
    "When the group chat goes silent", "POV: you said 'one more episode'", "Dad explains Wi-Fi", "Monday morning energy",
    "Ordering coffee like a pro", "When the teacher says 'pick partners'", "Load shedding at 6pm", "My cat judging my life choices",
    "The braai master arrives", "Trying to parallel park with an audience", "When autocorrect betrays you", "Gym day one vs day thirty",
    "Explaining memes to my mom", "Taxi rank rush hour", "When the boss says 'quick call'", "Me pretending to understand crypto",
    "Group project in a nutshell", "That one friend who's always late", "Rugby final, last minute", "Weekend plans vs reality",
    "When the waiter brings the wrong order", "First day at a new job", "Phone at 1% and no charger", "Sunday lunch at Gran's",
    "When someone says 'we need to talk'", "Online shopping at 2am", "The dog hears the treat bag", "Job interview expectations",
    "When the Wi-Fi drops mid-game", "Trying to be quiet at 3am",
]


def generate(db, now: datetime | None = None, seed: int = 11) -> None:
    rng = random.Random(seed)
    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    channel = {"id": "UCdemo000000000000000000", "title": "Demo Comedy Shorts", "uploads_playlist": "UUdemo", "subscribers": 0}

    videos = []
    for i, title in enumerate(TITLES):
        days_ago = 42 * (1 - i / len(TITLES)) + rng.uniform(-0.6, 0.6)
        local = (now - timedelta(days=days_ago)).astimezone(SAST)
        hour = rng.choice([7, 8, 12, 13, 15, 18, 19, 20, 21, 23])
        published = local.replace(hour=hour, minute=rng.choice([0, 15, 30, 45]), second=0).astimezone(timezone.utc)
        boost = 1.8 if 17 <= hour < 22 else 1.0
        if published.astimezone(SAST).weekday() in (4, 5):  # Fridays and Saturdays do a bit better
            boost *= 1.3
        videos.append({
            "id": f"demo{i:07d}", "title": title, "published": published,
            "duration_s": rng.randint(12, 59), "is_short": True,
            "potential": rng.lognormvariate(8.4, 0.9) * boost,   # eventual views
            "like_rate": rng.uniform(0.03, 0.08), "comment_rate": rng.uniform(0.002, 0.008),
        })
    for j in range(3):  # long videos, which the tracker should ignore
        videos.append({"id": f"long{j:07d}", "title": f"Behind the scenes, part {j + 1}", "published": now - timedelta(days=10 + 9 * j),
                       "duration_s": 600 + 120 * j, "is_short": False, "potential": 3000.0, "like_rate": 0.05, "comment_rate": 0.01})

    for day in range(13, -1, -1):  # 14 daily snapshots, oldest first
        taken = now - timedelta(days=day)
        rows = []
        for v in videos:
            age = (taken - v["published"]).total_seconds() / 86400
            if age <= 0:
                continue
            views = int(v["potential"] * (1 - math.exp(-age / 3.5)))
            rows.append({"id": v["id"], "title": v["title"], "published_at": v["published"].isoformat().replace("+00:00", "Z"),
                         "duration_s": v["duration_s"], "is_short": v["is_short"], "views": views,
                         "likes": int(views * v["like_rate"]), "comments": int(views * v["comment_rate"])})
        channel["subscribers"] = 1800 + (13 - day) * rng.randint(25, 60)
        save_run(db, "@democomedy", channel, rows, taken.isoformat().replace("+00:00", "Z"))
