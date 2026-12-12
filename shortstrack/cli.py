"""
shorts-tracker fetch @yourhandle     # pull the latest stats (needs YOUTUBE_API_KEY); run daily
shorts-tracker report --open         # build report.html and open it
shorts-tracker demo --open           # try it with fake data, no key needed
"""

from __future__ import annotations

import argparse
import os
import sys
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

from . import analytics, demo, report, store
from .youtube import YouTubeClient, YouTubeError


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="shorts-tracker", description="Track how your YouTube Shorts perform over time.")
    p.add_argument("--db", default="shorts.db", help="SQLite file (default: shorts.db)")
    sub = p.add_subparsers(dest="command", required=True)

    f = sub.add_parser("fetch", help="Fetch the latest stats for a channel and save a snapshot")
    f.add_argument("handle", help="Channel handle, e.g. @yourchannel")
    f.add_argument("--limit", type=int, default=200, help="How many recent uploads to check (default 200)")

    for name, text in (("report", "Build the HTML dashboard from saved data"), ("demo", "Load fake demo data and build the dashboard")):
        r = sub.add_parser(name, help=text)
        r.add_argument("--out", default="report.html", help="Where to write the dashboard (default: report.html)")
        r.add_argument("--open", action="store_true", help="Open the dashboard in your browser")
    return p


def cmd_fetch(args, db, client: YouTubeClient | None = None) -> int:
    client = client or YouTubeClient(os.environ.get("YOUTUBE_API_KEY", ""))
    channel = client.channel(args.handle)
    videos = client.videos(client.upload_ids(channel["uploads_playlist"], args.limit))
    taken_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    store.save_run(db, args.handle, channel, videos, taken_at)
    shorts = sum(v["is_short"] for v in videos)
    print(f"Saved a snapshot of {channel['title']}: {shorts} Shorts out of {len(videos)} recent uploads.")
    return 0


def cmd_report(args, db) -> int:
    a = analytics.analyse(store.load(db))
    Path(args.out).write_text(report.render_html(a), encoding="utf-8")
    print(report.render_text(a))
    print(f"\nDashboard written to {args.out}")
    if args.open:
        webbrowser.open(Path(args.out).resolve().as_uri())
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    db = store.connect(":memory:" if args.command == "demo" else args.db)
    try:
        if args.command == "fetch":
            return cmd_fetch(args, db)
        if args.command == "demo":
            demo.generate(db)
        return cmd_report(args, db)
    except (YouTubeError, LookupError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
