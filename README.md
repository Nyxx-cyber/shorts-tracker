# Shorts Tracker

**See which of your YouTube Shorts are taking off, and when to post the next one.** Run it once a day and it saves a snapshot of every Short's views, likes and comments in SQLite. It then builds a dashboard showing growth over time, the fastest-growing Shorts, engagement, and the days and times your posts do best.

Pure Python standard library: no packages to install, so it runs anywhere with Python 3.10+.

![Dashboard: KPIs, a "what's working" summary and total views over time](docs/dashboard.png)

## What it tells you

- **Growth:** total Shorts views at every snapshot, plus views gained in the last 24 hours and 7 days per Short.
- **Momentum:** Shorts ranked by **views per day** since they were posted. That's fairer than total views, which always favour older uploads.
- **Engagement:** (likes + comments) ÷ views.
- **Best day and time to post:** average views per day for Shorts published on each weekday and in each time slot (morning, afternoon, evening, night), in South African time.
- **Subscribers** over time.

![Best day and time to post, and the top Shorts table](docs/insights.png)

## Try it without an API key

```bash
git clone https://github.com/Nyxx-cyber/shorts-tracker.git
cd shorts-tracker
python -m shortstrack demo --open
```

This loads a simulated comedy channel (30 Shorts and a few long videos over six weeks, with 14 daily snapshots) and opens the dashboard.

## Track your own channel

1. **Get a free API key:** in the [Google Cloud Console](https://console.cloud.google.com/), create a project, enable **YouTube Data API v3**, and create an API key under *Credentials*.
2. **Set it:**
   ```bash
   set YOUTUBE_API_KEY=your-key        # Windows (PowerShell: $env:YOUTUBE_API_KEY="your-key")
   export YOUTUBE_API_KEY=your-key     # macOS/Linux
   ```
3. **Fetch and report:**
   ```bash
   python -m shortstrack fetch @yourhandle
   python -m shortstrack report --open
   ```
4. **Run `fetch` daily.** Growth figures need at least two snapshots. On Windows, use Task Scheduler to run `python -m shortstrack fetch @yourhandle` once a day. On macOS or Linux, add a cron entry:
   ```
   0 20 * * *  cd /path/to/shorts-tracker && python -m shortstrack fetch @yourhandle
   ```

Optionally, `pip install -e .` adds a `shorts-tracker` command that does the same thing.

**Quota:** the free tier gives 10,000 units a day. One fetch costs about 1 unit for the channel, plus 1 per 50 uploads listed and 1 per 50 videos looked up. That's roughly 9 units for a channel with 200 uploads.

## How it works

1. **`youtube.py`** looks the channel up by handle (`channels.list?forHandle=`), lists recent uploads from its uploads playlist (following pagination), and fetches details and statistics 50 videos at a time. The API doesn't say whether a video is a Short, so anything **3 minutes or shorter** (YouTube's Shorts limit since October 2024) counts as one.
2. **`store.py`** saves the channel, the videos and a timestamped snapshot of every video's stats in SQLite, in a single transaction. Titles are updated when they change; history is never overwritten.
3. **`analytics.py`** is pure functions that turn snapshots into growth, rates and best-time insights, finding the snapshot nearest to "24 hours ago" for each Short.
4. **`report.py`** renders a self-contained HTML dashboard with hand-drawn SVG charts, and HTML-escapes all titles.

## Tests

```bash
pip install pytest
pytest
```

21 tests, all offline:
- **API client:** a fake YouTube API checks pagination, batches of 50, the Shorts cut-off, hidden stats, unknown handles and missing keys.
- **Storage:** title updates keep the history, and an empty database gives a helpful message.
- **Analytics:** growth between snapshots, 7-day windows, views-per-day ranking, engagement, subscriber gains, and SAST time slots.
- **Demo:** long videos are excluded and the simulated evening boost is detected.
- **Report and CLI:** HTML escaping, plus the demo, fetch and error paths.

CI runs them on Windows and Ubuntu, with Python 3.10 and 3.13.

## Project structure

```
shortstrack/
├── youtube.py     YouTube Data API client (urllib)
├── store.py       SQLite schema and snapshots
├── analytics.py   Growth, rates, best times (pure functions)
├── report.py      HTML dashboard and terminal summary
├── demo.py        Simulated channel data
└── cli.py         fetch / report / demo commands
tests/
```

## Ideas for later

- Compare two date ranges, such as this week against last week.
- Flag Shorts whose growth suddenly speeds up.
- Pull YouTube Analytics data (watch time, retention) using OAuth.

## Licence

[MIT](LICENSE) © 2026 Roux Duvenhage
