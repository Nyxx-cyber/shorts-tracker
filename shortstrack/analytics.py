"""
Turns stored snapshots into insights. Pure functions: data in, numbers out, easy to test.

Times are shown in South African time (UTC+2, no daylight saving) by default; pass another
offset for other places.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any

SAST = timezone(timedelta(hours=2), "SAST")
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SLOTS = [("Morning", 6, 12), ("Afternoon", 12, 17), ("Evening", 17, 22), ("Night", 22, 30)]  # 22:00 to 06:00


def parse_time(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def slot_of(hour: int) -> str:
    h = hour if hour >= 6 else hour + 24
    return next(name for name, start, end in SLOTS if start <= h < end)


def views_at(history: list[dict[str, Any]], moment: datetime) -> int | None:
    """Views in the latest snapshot taken at or before `moment` (None if there isn't one)."""
    best = None
    for s in history:
        if parse_time(s["taken_at"]) <= moment:
            best = s["views"]
        else:
            break
    return best


def analyse(data: dict[str, Any], now: datetime | None = None, tz: timezone = SAST) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    by_video: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in data["snapshots"]:  # already in time order
        by_video[s["video_id"]].append(s)

    shorts = []
    for v in data["videos"]:
        history = by_video.get(v["id"])
        if not history:
            continue
        last = history[-1]
        published = parse_time(v["published_at"])
        age_days = max((now - published).total_seconds() / 86400, 1 / 24)  # at least an hour, to avoid silly rates
        views = last["views"]

        def gained(delta: timedelta) -> int | None:
            before = views_at(history, now - delta)
            return None if before is None else views - before

        local = published.astimezone(tz)
        shorts.append({
            "id": v["id"],
            "title": v["title"],
            "url": f"https://www.youtube.com/shorts/{v['id']}",
            "published_at": v["published_at"],
            "published_local": local.strftime("%a %d %b %Y, %H:%M"),
            "weekday": WEEKDAYS[local.weekday()],
            "slot": slot_of(local.hour),
            "duration_s": v["duration_s"],
            "views": views,
            "likes": last["likes"],
            "comments": last["comments"],
            "engagement": round((last["likes"] + last["comments"]) / views * 100, 2) if views else 0.0,
            "views_per_day": round(views / age_days, 1),
            "age_days": round(age_days, 1),
            "gained_24h": gained(timedelta(hours=24)),
            "gained_7d": gained(timedelta(days=7)),
        })

    shorts.sort(key=lambda s: s["views_per_day"], reverse=True)

    # Total Shorts views at each snapshot: the channel's growth curve.
    totals: dict[str, int] = defaultdict(int)
    for s in data["snapshots"]:
        totals[s["taken_at"]] += s["views"]
    growth = [{"taken_at": t, "views": n} for t, n in sorted(totals.items())]

    return {
        "channel": data["channel"],
        "generated_at": now.astimezone(tz).strftime("%d %b %Y, %H:%M"),
        "summary": summarise(shorts, data.get("subscribers", [])),
        "shorts": shorts,
        "growth": growth,
        "best_days": best_by(shorts, "weekday", order=WEEKDAYS),
        "best_slots": best_by(shorts, "slot", order=[name for name, *_ in SLOTS]),
    }


def summarise(shorts: list[dict[str, Any]], subscribers: list[dict[str, Any]]) -> dict[str, Any]:
    gained24 = [s["gained_24h"] for s in shorts if s["gained_24h"] is not None]
    subs_now = subscribers[-1]["subscribers"] if subscribers else None
    subs_first = subscribers[0]["subscribers"] if subscribers else None
    return {
        "count": len(shorts),
        "total_views": sum(s["views"] for s in shorts),
        "median_views": int(median([s["views"] for s in shorts])) if shorts else 0,
        "views_gained_24h": sum(gained24) if gained24 else None,
        "avg_engagement": round(sum(s["engagement"] for s in shorts) / len(shorts), 2) if shorts else 0.0,
        "subscribers": subs_now,
        "subscribers_gained": (subs_now - subs_first) if subs_now is not None and subs_first is not None else None,
    }


def best_by(shorts: list[dict[str, Any]], key: str, order: list[str]) -> list[dict[str, Any]]:
    """Average views per day for Shorts published on each weekday or in each time slot."""
    groups: dict[str, list[float]] = defaultdict(list)
    for s in shorts:
        groups[s[key]].append(s["views_per_day"])
    return [
        {"name": name, "shorts": len(groups[name]), "avg_views_per_day": round(sum(groups[name]) / len(groups[name]), 1) if groups[name] else 0.0}
        for name in order
    ]
