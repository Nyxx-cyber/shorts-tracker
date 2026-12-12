"""Renders the analysis as a self-contained HTML dashboard (no external files) and a terminal summary."""

from __future__ import annotations

from html import escape
from typing import Any


def fmt(n: float | int | None) -> str:
    if n is None:
        return "–"
    if abs(n) >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if abs(n) >= 10_000:
        return f"{n / 1_000:.0f}k"
    if abs(n) >= 1_000:
        return f"{n / 1_000:.1f}k"
    if isinstance(n, float):
        return f"{n:.0f}" if abs(n) >= 10 else f"{n:.1f}"
    return str(n)


def line_chart(points: list[dict[str, Any]], width: int = 720, height: int = 220) -> str:
    """SVG line chart of total Shorts views over time."""
    if len(points) < 2:
        return '<p class="muted">Run the tracker on a few different days to see growth over time.</p>'
    pad_l, pad_b, pad_t = 56, 28, 12
    ys = [p["views"] for p in points]
    lo, hi = min(ys), max(ys)
    span = (hi - lo) or 1
    x = lambda i: pad_l + i * (width - pad_l - 10) / (len(points) - 1)
    y = lambda v: pad_t + (1 - (v - lo) / span) * (height - pad_t - pad_b)
    path = " ".join(f"{'M' if i == 0 else 'L'}{x(i):.1f},{y(v):.1f}" for i, v in enumerate(ys))
    area = f"{path} L{x(len(ys) - 1):.1f},{height - pad_b} L{x(0):.1f},{height - pad_b} Z"
    labels = "".join(
        f'<text x="{x(i):.1f}" y="{height - 8}" text-anchor="{"end" if i == len(points) - 1 else "middle"}">{escape(p["taken_at"][5:10])}</text>'
        for i, p in enumerate(points) if i % max(1, len(points) // 7) == 0 or i == len(points) - 1)
    grid = "".join(
        f'<line x1="{pad_l}" x2="{width - 10}" y1="{y(v):.1f}" y2="{y(v):.1f}"/><text x="{pad_l - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{fmt(v)}</text>'
        for v in (lo, lo + span / 2, hi))
    return (f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Total Shorts views grew from {fmt(lo)} to {fmt(hi)}">'
            f'<g class="gridlines">{grid}</g><path class="area" d="{area}"/><path class="line" d="{path}"/>'
            f'<circle class="dot" cx="{x(len(ys) - 1):.1f}" cy="{y(ys[-1]):.1f}" r="4"/><g class="axis">{labels}</g></svg>')


def bars(rows: list[dict[str, Any]]) -> str:
    """Horizontal bars of average views per day; the best row is highlighted."""
    top = max((r["avg_views_per_day"] for r in rows), default=0) or 1
    best = max(rows, key=lambda r: r["avg_views_per_day"])["name"] if rows else None
    out = []
    for r in rows:
        pct = r["avg_views_per_day"] / top * 100
        cls = "bar best" if r["name"] == best and r["shorts"] else "bar"
        out.append(f'<div class="bar-row"><span>{escape(r["name"])}</span>'
                   f'<div class="track"><div class="{cls}" style="width:{pct:.1f}%"></div></div>'
                   f'<b>{fmt(r["avg_views_per_day"])}</b><small>{r["shorts"]} short{"s" if r["shorts"] != 1 else ""}</small></div>')
    return "".join(out)


def render_html(a: dict[str, Any]) -> str:
    s = a["summary"]
    ch = a["channel"]
    best_day = max(a["best_days"], key=lambda r: r["avg_views_per_day"])
    best_slot = max(a["best_slots"], key=lambda r: r["avg_views_per_day"])
    rows = "".join(
        f'<tr><td><a href="{escape(v["url"])}" target="_blank" rel="noopener">{escape(v["title"])}</a>'
        f'<small>{escape(v["published_local"])} · {v["duration_s"]}s</small></td>'
        f'<td>{fmt(v["views"])}</td><td>{fmt(v["views_per_day"])}</td>'
        f'<td>{"+" + fmt(v["gained_24h"]) if v["gained_24h"] is not None else "–"}</td>'
        f'<td>{v["engagement"]:.1f}%</td></tr>'
        for v in a["shorts"][:25])

    kpi = lambda value, label: f'<div class="kpi"><strong>{value}</strong><span>{label}</span></div>'
    subs = fmt(s["subscribers"]) + (f' <em>+{fmt(s["subscribers_gained"])}</em>' if s["subscribers_gained"] else "")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Shorts report · {escape(ch["title"])}</title>
<style>
:root{{--bg:#0f0f12;--card:#18181d;--line:#2a2a31;--text:#f1f1f3;--muted:#9a9aa6;--accent:#ff3355;--accent2:#ff8a3d}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}}
main{{max-width:1100px;margin:0 auto;padding:2rem 1.25rem 3rem}}h1{{margin:0;font-size:1.8rem}}h2{{font-size:1rem;margin:0 0 .9rem}}
.muted,small{{color:var(--muted)}}header{{display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:1rem;margin-bottom:1.5rem}}
.eyebrow{{color:var(--accent);font-weight:700;font-size:.78rem;letter-spacing:.1em;text-transform:uppercase;margin:0 0 .3rem}}
.kpis{{display:grid;grid-template-columns:repeat(5,1fr);gap:.75rem;margin-bottom:1.25rem}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:1rem}}.kpi strong{{display:block;font-size:1.6rem}}.kpi span{{color:var(--muted);font-size:.85rem}}.kpi em{{font-style:normal;color:#4ade80;font-size:.9rem}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:1.2rem;margin-bottom:1.25rem}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:1.25rem;margin-bottom:1.25rem}}.grid .card{{margin:0}}
.insight{{background:linear-gradient(135deg,rgba(255,51,85,.16),rgba(255,138,61,.1));border-color:#5a2633}}
.insight p{{margin:.2rem 0}}svg{{width:100%;height:auto;display:block}}
.gridlines line{{stroke:var(--line)}}svg text{{fill:var(--muted);font-size:11px}}.line{{fill:none;stroke:var(--accent);stroke-width:2.5}}.area{{fill:rgba(255,51,85,.12)}}.dot{{fill:var(--accent)}}
.bar-row{{display:grid;grid-template-columns:90px 1fr 56px 64px;gap:.6rem;align-items:center;margin:.45rem 0;font-size:.9rem}}
.track{{background:#24242b;border-radius:6px;height:12px}}.bar{{background:#4b4b57;height:12px;border-radius:6px}}.bar.best{{background:linear-gradient(90deg,var(--accent),var(--accent2))}}
table{{width:100%;border-collapse:collapse}}th,td{{text-align:left;padding:.6rem .5rem;border-bottom:1px solid var(--line)}}th{{color:var(--muted);font-size:.75rem;text-transform:uppercase;letter-spacing:.05em}}
td:not(:first-child),th:not(:first-child){{text-align:right;white-space:nowrap}}td a{{color:var(--text);text-decoration:none;font-weight:600;display:block}}td a:hover{{color:var(--accent)}}
.table-wrap{{overflow-x:auto}}footer{{color:var(--muted);font-size:.8rem;text-align:center}}
@media(max-width:800px){{.kpis{{grid-template-columns:repeat(2,1fr)}}.grid{{grid-template-columns:1fr}}}}
</style></head><body><main>
<header><div><p class="eyebrow">Shorts report</p><h1>{escape(ch["title"])}</h1><p class="muted">{escape(ch.get("handle", ""))} · updated {escape(a["generated_at"])} (SAST)</p></div></header>
<section class="kpis">
{kpi(s["count"], "Shorts tracked")}{kpi(fmt(s["total_views"]), "Total views")}{kpi(("+" + fmt(s["views_gained_24h"])) if s["views_gained_24h"] is not None else "–", "Views in the last 24h")}{kpi(f'{s["avg_engagement"]:.1f}%', "Avg engagement")}{kpi(subs, "Subscribers")}
</section>
<section class="card insight"><h2>What's working</h2>
<p>Shorts posted on <b>{escape(best_day["name"])}</b> average <b>{fmt(best_day["avg_views_per_day"])}</b> views a day, the best of the week.</p>
<p>The strongest time slot is the <b>{escape(best_slot["name"].lower())}</b> ({fmt(best_slot["avg_views_per_day"])} views a day on average).</p>
{f'<p>Top Short right now: <b>{escape(a["shorts"][0]["title"])}</b> at {fmt(a["shorts"][0]["views_per_day"])} views a day.</p>' if a["shorts"] else ""}
</section>
<section class="card"><h2>Total Shorts views over time</h2>{line_chart(a["growth"])}</section>
<div class="grid">
<section class="card"><h2>Best day to post <small>(avg views per day)</small></h2>{bars(a["best_days"])}</section>
<section class="card"><h2>Best time to post <small>(SAST)</small></h2>{bars(a["best_slots"])}</section>
</div>
<section class="card"><h2>Top Shorts by views per day</h2><div class="table-wrap"><table>
<thead><tr><th>Short</th><th>Views</th><th>Views/day</th><th>Last 24h</th><th>Engagement</th></tr></thead>
<tbody>{rows}</tbody></table></div></section>
<footer>Made with shorts-tracker · Engagement = (likes + comments) ÷ views · Shorts = videos up to 3 minutes</footer>
</main></body></html>"""


def render_text(a: dict[str, Any]) -> str:
    s = a["summary"]
    best_day = max(a["best_days"], key=lambda r: r["avg_views_per_day"])
    best_slot = max(a["best_slots"], key=lambda r: r["avg_views_per_day"])
    lines = [
        f"{a['channel']['title']}: {s['count']} Shorts, {fmt(s['total_views'])} views"
        + (f", +{fmt(s['views_gained_24h'])} in the last 24h" if s["views_gained_24h"] is not None else ""),
        f"Best day: {best_day['name']} ({fmt(best_day['avg_views_per_day'])} views/day) · Best slot: {best_slot['name']}",
        "",
        f"{'Top Shorts':<44}{'Views':>9}{'/day':>9}{'24h':>9}",
    ]
    for v in a["shorts"][:10]:
        title = v["title"] if len(v["title"]) <= 42 else v["title"][:41] + "…"
        lines.append(f"{title:<44}{fmt(v['views']):>9}{fmt(v['views_per_day']):>9}{('+' + fmt(v['gained_24h'])) if v['gained_24h'] is not None else '–':>9}")
    return "\n".join(lines)
