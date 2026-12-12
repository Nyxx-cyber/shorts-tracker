"""
Minimal YouTube Data API v3 client (standard library only).

Quota cost per run (out of 10,000 free units a day): 1 for the channel, 1 per 50 uploads
listed, and 1 per 50 videos looked up. Tracking a channel with 200 uploads costs about 9 units.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

API = "https://www.googleapis.com/youtube/v3"

# YouTube has allowed Shorts up to 3 minutes since October 2024. The API doesn't say whether a
# video is a Short, so duration is the practical test.
SHORTS_MAX_SECONDS = 180

Fetch = Callable[[str], dict[str, Any]]


class YouTubeError(RuntimeError):
    pass


def http_get_json(url: str) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        try:
            message = json.load(exc)["error"]["message"]
        except Exception:
            message = exc.reason
        raise YouTubeError(f"YouTube API error {exc.code}: {message}") from exc
    except urllib.error.URLError as exc:
        raise YouTubeError(f"Couldn't reach YouTube: {exc.reason}") from exc


_DURATION = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


def parse_duration(iso: str) -> int:
    """ISO 8601 duration ('PT1M5S') to seconds."""
    m = _DURATION.match(iso or "")
    if not m:
        raise ValueError(f"Unrecognised duration: {iso!r}")
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


class YouTubeClient:
    def __init__(self, api_key: str, fetch: Fetch = http_get_json):
        if not api_key:
            raise YouTubeError("A YouTube Data API key is required (set YOUTUBE_API_KEY).")
        self.api_key = api_key
        self.fetch = fetch

    def _get(self, endpoint: str, **params: Any) -> dict[str, Any]:
        query = urllib.parse.urlencode({**params, "key": self.api_key})
        return self.fetch(f"{API}/{endpoint}?{query}")

    def channel(self, handle: str) -> dict[str, Any]:
        """Looks a channel up by its @handle."""
        data = self._get("channels", part="snippet,contentDetails,statistics", forHandle=handle.lstrip("@"))
        items = data.get("items") or []
        if not items:
            raise YouTubeError(f"No channel found for handle {handle!r}.")
        ch = items[0]
        stats = ch.get("statistics", {})
        return {
            "id": ch["id"],
            "title": ch["snippet"]["title"],
            "uploads_playlist": ch["contentDetails"]["relatedPlaylists"]["uploads"],
            "subscribers": int(stats["subscriberCount"]) if "subscriberCount" in stats else None,
        }

    def upload_ids(self, playlist_id: str, limit: int = 200) -> list[str]:
        """Most recent uploads first, following pagination up to `limit`."""
        ids: list[str] = []
        token: str | None = None
        while len(ids) < limit:
            params = {"part": "contentDetails", "playlistId": playlist_id, "maxResults": 50}
            if token:
                params["pageToken"] = token
            data = self._get("playlistItems", **params)
            ids += [item["contentDetails"]["videoId"] for item in data.get("items", [])]
            token = data.get("nextPageToken")
            if not token:
                break
        return ids[:limit]

    def videos(self, ids: list[str]) -> list[dict[str, Any]]:
        """Details and statistics, fetched 50 at a time (the API maximum per call)."""
        out: list[dict[str, Any]] = []
        for i in range(0, len(ids), 50):
            data = self._get("videos", part="snippet,contentDetails,statistics", id=",".join(ids[i:i + 50]))
            for v in data.get("items", []):
                stats = v.get("statistics", {})
                duration = parse_duration(v["contentDetails"]["duration"])
                out.append({
                    "id": v["id"],
                    "title": v["snippet"]["title"],
                    "published_at": v["snippet"]["publishedAt"],
                    "duration_s": duration,
                    "is_short": 0 < duration <= SHORTS_MAX_SECONDS,
                    # Counts can be hidden by the channel; treat missing as 0.
                    "views": int(stats.get("viewCount", 0)),
                    "likes": int(stats.get("likeCount", 0)),
                    "comments": int(stats.get("commentCount", 0)),
                })
        return out
