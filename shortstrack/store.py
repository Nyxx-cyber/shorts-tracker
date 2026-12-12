"""SQLite storage. Every fetch adds a snapshot, so growth can be measured between runs."""

from __future__ import annotations

import sqlite3
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
  id          TEXT PRIMARY KEY,
  handle      TEXT NOT NULL,
  title       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS videos (
  id           TEXT PRIMARY KEY,
  channel_id   TEXT NOT NULL REFERENCES channels(id),
  title        TEXT NOT NULL,
  published_at TEXT NOT NULL,          -- ISO 8601 UTC
  duration_s   INTEGER NOT NULL,
  is_short     INTEGER NOT NULL CHECK (is_short IN (0, 1))
);
CREATE TABLE IF NOT EXISTS snapshots (
  video_id  TEXT NOT NULL REFERENCES videos(id),
  taken_at  TEXT NOT NULL,             -- ISO 8601 UTC, same value for every video in one run
  views     INTEGER NOT NULL,
  likes     INTEGER NOT NULL,
  comments  INTEGER NOT NULL,
  PRIMARY KEY (video_id, taken_at)
);
CREATE TABLE IF NOT EXISTS channel_snapshots (
  channel_id  TEXT NOT NULL REFERENCES channels(id),
  taken_at    TEXT NOT NULL,
  subscribers INTEGER,
  PRIMARY KEY (channel_id, taken_at)
);
CREATE INDEX IF NOT EXISTS ix_snapshots_time ON snapshots (taken_at);
"""


def connect(path: str = "shorts.db") -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db


def save_run(db: sqlite3.Connection, handle: str, channel: dict[str, Any], videos: list[dict[str, Any]], taken_at: str) -> None:
    """Stores one fetch: the channel, its videos (titles can change, so they're updated) and a snapshot of stats."""
    with db:  # one transaction
        db.execute(
            "INSERT INTO channels (id, handle, title) VALUES (?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET handle = excluded.handle, title = excluded.title",
            (channel["id"], handle, channel["title"]))
        db.execute("INSERT OR REPLACE INTO channel_snapshots VALUES (?, ?, ?)", (channel["id"], taken_at, channel.get("subscribers")))
        for v in videos:
            db.execute(
                "INSERT INTO videos (id, channel_id, title, published_at, duration_s, is_short) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET title = excluded.title",
                (v["id"], channel["id"], v["title"], v["published_at"], v["duration_s"], int(v["is_short"])))
            db.execute("INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?, ?)",
                       (v["id"], taken_at, v["views"], v["likes"], v["comments"]))


def load(db: sqlite3.Connection, channel_id: str | None = None) -> dict[str, Any]:
    """Everything the analytics need for one channel (the most recently fetched one by default)."""
    if channel_id is None:
        row = db.execute("SELECT channel_id FROM channel_snapshots ORDER BY taken_at DESC LIMIT 1").fetchone()
        if row is None:
            raise LookupError("No data yet. Run `shorts-tracker fetch` (or `shorts-tracker demo`) first.")
        channel_id = row["channel_id"]
    channel = dict(db.execute("SELECT * FROM channels WHERE id = ?", (channel_id,)).fetchone())
    videos = [dict(r) for r in db.execute("SELECT * FROM videos WHERE channel_id = ? AND is_short = 1", (channel_id,))]
    snaps = [dict(r) for r in db.execute(
        "SELECT s.* FROM snapshots s JOIN videos v ON v.id = s.video_id WHERE v.channel_id = ? AND v.is_short = 1 ORDER BY s.taken_at",
        (channel_id,))]
    subs = [dict(r) for r in db.execute(
        "SELECT taken_at, subscribers FROM channel_snapshots WHERE channel_id = ? ORDER BY taken_at", (channel_id,))]
    return {"channel": channel, "videos": videos, "snapshots": snaps, "subscribers": subs}
