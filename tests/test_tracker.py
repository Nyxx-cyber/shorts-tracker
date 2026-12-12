import json
import urllib.parse
from datetime import datetime, timedelta, timezone

import pytest

from shortstrack import analytics, demo, report, store
from shortstrack.cli import cmd_fetch, main
from shortstrack.youtube import YouTubeClient, YouTubeError, parse_duration

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)


# ---- Fake YouTube API ------------------------------------------------------------

def make_video(i, seconds, views):
    return {
        "id": f"v{i}",
        "snippet": {"title": f"Video {i}", "publishedAt": (NOW - timedelta(days=i + 1)).isoformat().replace("+00:00", "Z")},
        "contentDetails": {"duration": f"PT{seconds // 60}M{seconds % 60}S"},
        "statistics": {"viewCount": str(views), "likeCount": str(views // 20), "commentCount": str(views // 200)},
    }


class FakeYouTube:
    """Answers the three endpoints the client uses, with 120 uploads spread over 3 pages."""

    def __init__(self, uploads=120):
        self.videos = {f"v{i}": make_video(i, 30 if i % 4 else 600, 1000 * (i + 1)) for i in range(uploads)}
        self.requests: list[tuple[str, dict]] = []

    def __call__(self, url):
        path, query = url.split("?", 1)
        params = dict(urllib.parse.parse_qsl(query))
        endpoint = path.rsplit("/", 1)[1]
        self.requests.append((endpoint, params))
        assert params["key"] == "test-key"
        if endpoint == "channels":
            if params["forHandle"] != "examplechannel":
                return {"items": []}
            return {"items": [{"id": "UC1", "snippet": {"title": "Example Channel"},
                               "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}},
                               "statistics": {"subscriberCount": "4200"}}]}
        if endpoint == "playlistItems":
            ids = list(self.videos)
            start = int(params.get("pageToken", 0))
            page = ids[start:start + int(params["maxResults"])]
            out = {"items": [{"contentDetails": {"videoId": v}} for v in page]}
            if start + 50 < len(ids):
                out["nextPageToken"] = str(start + 50)
            return out
        if endpoint == "videos":
            ids = params["id"].split(",")
            assert len(ids) <= 50, "the API allows at most 50 ids per call"
            return {"items": [self.videos[i] for i in ids]}
        raise AssertionError(endpoint)


# ---- Client ----------------------------------------------------------------------

@pytest.mark.parametrize("iso,seconds", [("PT59S", 59), ("PT1M5S", 65), ("PT3M", 180), ("PT1H2M3S", 3723), ("P1DT1S", 86401), ("P0D", 0)])
def test_parse_duration(iso, seconds):
    assert parse_duration(iso) == seconds


def test_parse_duration_rejects_garbage():
    with pytest.raises(ValueError):
        parse_duration("1 minute")


def test_client_follows_pages_batches_ids_and_flags_shorts():
    api = FakeYouTube()
    client = YouTubeClient("test-key", fetch=api)
    channel = client.channel("@examplechannel")
    assert channel == {"id": "UC1", "title": "Example Channel", "uploads_playlist": "UU1", "subscribers": 4200}

    ids = client.upload_ids(channel["uploads_playlist"], limit=120)
    assert len(ids) == 120
    assert [e for e, _ in api.requests].count("playlistItems") == 3  # 50 + 50 + 20

    videos = client.videos(ids)
    assert [e for e, _ in api.requests].count("videos") == 3          # batches of 50
    shorts = [v for v in videos if v["is_short"]]
    assert len(shorts) == 90 and all(v["duration_s"] == 30 for v in shorts)
    assert all(not v["is_short"] for v in videos if v["duration_s"] == 600)


def test_upload_limit_is_respected():
    client = YouTubeClient("test-key", fetch=FakeYouTube())
    assert len(client.upload_ids("UU1", limit=60)) == 60


def test_unknown_handle_and_missing_key():
    with pytest.raises(YouTubeError, match="No channel"):
        YouTubeClient("test-key", fetch=FakeYouTube()).channel("@nobody")
    with pytest.raises(YouTubeError, match="API key"):
        YouTubeClient("")


def test_hidden_stats_count_as_zero():
    v = make_video(1, 20, 100)
    v["statistics"] = {"viewCount": "100"}  # likes hidden
    client = YouTubeClient("test-key", fetch=lambda url: {"items": [v]})
    assert client.videos(["v1"])[0]["likes"] == 0


# ---- Storage + analytics ---------------------------------------------------------

def snapshot(db, taken, views_by_id, subscribers=1000):
    channel = {"id": "UC1", "title": "Example Channel", "subscribers": subscribers}
    videos = [{"id": vid, "title": vid.upper(), "published_at": pub, "duration_s": 30, "is_short": True,
               "views": views, "likes": views // 10, "comments": views // 100}
              for vid, (pub, views) in views_by_id.items()]
    store.save_run(db, "@examplechannel", channel, videos, taken.isoformat().replace("+00:00", "Z"))


def test_growth_and_rates_are_measured_between_snapshots():
    db = store.connect(":memory:")
    pub_a = (NOW - timedelta(days=10)).isoformat().replace("+00:00", "Z")
    pub_b = (NOW - timedelta(days=2)).isoformat().replace("+00:00", "Z")
    snapshot(db, NOW - timedelta(days=8), {"a": (pub_a, 1000)}, subscribers=900)
    snapshot(db, NOW - timedelta(days=1), {"a": (pub_a, 4000), "b": (pub_b, 500)})
    snapshot(db, NOW, {"a": (pub_a, 5000), "b": (pub_b, 2500)}, subscribers=1200)

    result = analytics.analyse(store.load(db), now=NOW)
    shorts = {s["id"]: s for s in result["shorts"]}
    assert shorts["a"]["gained_24h"] == 1000
    assert shorts["a"]["gained_7d"] == 4000
    assert shorts["b"]["gained_7d"] is None            # didn't exist a week ago
    assert shorts["a"]["views_per_day"] == 500.0         # 5000 views over 10 days
    assert shorts["b"]["views_per_day"] == 1250.0
    assert result["shorts"][0]["id"] == "b"              # ranked by views per day
    assert shorts["a"]["engagement"] == 11.0             # (500 + 50) / 5000
    assert [g["views"] for g in result["growth"]] == [1000, 4500, 7500]
    assert result["summary"]["views_gained_24h"] == 3000
    assert result["summary"]["subscribers_gained"] == 300


def test_titles_update_but_history_is_kept():
    db = store.connect(":memory:")
    pub = (NOW - timedelta(days=3)).isoformat().replace("+00:00", "Z")
    snapshot(db, NOW - timedelta(days=1), {"a": (pub, 10)})
    store.save_run(db, "@examplechannel", {"id": "UC1", "title": "Example Channel"},
                   [{"id": "a", "title": "New title", "published_at": pub, "duration_s": 30, "is_short": True, "views": 20, "likes": 1, "comments": 0}],
                   NOW.isoformat().replace("+00:00", "Z"))
    data = store.load(db)
    assert data["videos"][0]["title"] == "New title"
    assert [s["views"] for s in data["snapshots"]] == [10, 20]


def test_time_slots_use_south_african_time():
    assert analytics.slot_of(7) == "Morning"
    assert analytics.slot_of(17) == "Evening"
    assert analytics.slot_of(23) == "Night" and analytics.slot_of(3) == "Night"
    # 16:30 UTC is 18:30 in South Africa: an evening post
    pub = datetime(2026, 12, 7, 16, 30, tzinfo=timezone.utc).isoformat()
    db = store.connect(":memory:")
    snapshot(db, NOW, {"x": (pub, 100)})
    s = analytics.analyse(store.load(db), now=NOW)["shorts"][0]
    assert (s["weekday"], s["slot"]) == ("Monday", "Evening")


def test_empty_database_explains_what_to_do():
    with pytest.raises(LookupError, match="fetch"):
        store.load(store.connect(":memory:"))


# ---- Demo, report and CLI --------------------------------------------------------

def test_demo_data_ignores_long_videos_and_finds_the_evening_boost():
    db = store.connect(":memory:")
    demo.generate(db, now=NOW)
    a = analytics.analyse(store.load(db), now=NOW)
    assert a["summary"]["count"] == 30                   # 3 long videos excluded
    assert len(a["growth"]) == 14
    best_slot = max(a["best_slots"], key=lambda r: r["avg_views_per_day"])
    assert best_slot["name"] == "Evening"


def test_report_escapes_titles():
    db = store.connect(":memory:")
    pub = (NOW - timedelta(days=1)).isoformat()
    store.save_run(db, "@x", {"id": "UC1", "title": "<b>Chan</b>"},
                   [{"id": "a", "title": "<script>alert(1)</script>", "published_at": pub, "duration_s": 20, "is_short": True, "views": 5, "likes": 1, "comments": 0}],
                   NOW.isoformat())
    html = report.render_html(analytics.analyse(store.load(db), now=NOW))
    assert "<script>alert" not in html and "&lt;script&gt;" in html
    assert "&lt;b&gt;Chan&lt;/b&gt;" in html


def test_cli_demo_writes_a_dashboard(tmp_path, capsys):
    out = tmp_path / "report.html"
    assert main(["demo", "--out", str(out)]) == 0
    assert "Demo Comedy Shorts" in out.read_text(encoding="utf-8")
    assert "Best day:" in capsys.readouterr().out


def test_cli_fetch_saves_a_snapshot(tmp_path):
    db = store.connect(str(tmp_path / "s.db"))
    args = type("Args", (), {"handle": "@examplechannel", "limit": 60})()
    assert cmd_fetch(args, db, client=YouTubeClient("test-key", fetch=FakeYouTube())) == 0
    data = store.load(db)
    assert data["channel"]["title"] == "Example Channel"
    assert len(data["videos"]) == 45   # 60 recent uploads, 3 in 4 are Shorts


def test_cli_fetch_without_key_is_a_clean_error(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    assert main(["--db", str(tmp_path / "s.db"), "fetch", "@examplechannel"]) == 1
    assert "API key" in capsys.readouterr().err


def test_report_before_any_fetch(tmp_path, capsys):
    assert main(["--db", str(tmp_path / "empty.db"), "report"]) == 1
    assert "No data yet" in capsys.readouterr().err
