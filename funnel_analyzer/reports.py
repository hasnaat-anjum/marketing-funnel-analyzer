"""Report renderers — one analysis dict, five output formats.

* ``render_dashboard`` — plain-text terminal dashboard.
* ``render_markdown`` — Markdown report.
* ``render_json`` — machine-readable JSON.
* ``render_csv`` — funnel + channel tables as CSV.
* ``render_html`` — self-contained HTML with an inline SVG funnel chart
  (no JavaScript, no external files).
"""

import csv
import html
import io
import json

__all__ = [
    "render_dashboard",
    "render_markdown",
    "render_json",
    "render_csv",
    "render_html",
]

_STAGE_COLOURS = [
    "#2563eb", "#0ea5e9", "#22c55e", "#eab308", "#f97316", "#8b5cf6",
    "#ec4899", "#64748b",
]


def _fmt_pct(value):
    return f"{value}%" if value is not None else "—"


def _funnel_lines(result):
    lines = []
    for row in result["funnel"]:
        lines.append(
            f"  {row['stage']:<15} reached {row['reached']:>4}  "
            f"current {row['current']:>4}  "
            f"conv {_fmt_pct(row['conversion_from_prev_pct']):>6}  "
            f"lost {row['dropoff']:>4} ({_fmt_pct(row['dropoff_pct'])})"
        )
    return lines


def render_dashboard(result):
    """Plain-text dashboard for the terminal."""
    lines = []
    lines.append("=" * 62)
    lines.append("MARKETING FUNNEL DASHBOARD")
    lines.append(f"As of {result['as_of']}  |  Total leads: {result['total_leads']}")
    lines.append("=" * 62)
    lines.append("")
    lines.append("FUNNEL")
    lines.extend(_funnel_lines(result))
    lines.append("")
    lines.append(
        f"Overall conversion (first stage -> Purchase): "
        f"{_fmt_pct(result['overall_conversion_pct'])} "
        f"({result['purchases']} purchases)"
    )
    if result["bottleneck"]:
        b = result["bottleneck"]
        lines.append(
            f"Bottleneck: {b['from_stage']} -> {b['to_stage']} "
            f"lost {b['lost']} leads ({b['dropoff_pct']}%)"
        )
    lines.append("")
    lines.append("MONEY")
    lines.append(f"  Won value:      {result['won_value']}")
    lines.append(f"  Pipeline value: {result['pipeline_value']}")
    lines.append(f"  Total lead value: {result['total_value']}")
    lines.append(f"  Total lead cost:  {result['total_cost']}")
    lines.append("")
    lines.append("CHANNELS")
    for ch in result["channels"]:
        cac = ch["cac"] if ch["cac"] else "—"
        lines.append(
            f"  {ch['channel']:<16} leads {ch['leads']:>4}  "
            f"purchases {ch['purchases']:>3}  "
            f"conv {_fmt_pct(ch['conversion_pct']):>6}  "
            f"won {ch['won_value']:>10}  CAC {cac:>10}"
        )
    if result["best_channel"]:
        lines.append(
            f"  Best channel: {result['best_channel']} "
            f"({_fmt_pct(result['best_channel_conversion_pct'])})  |  "
            f"Worst: {result['worst_channel']} "
            f"({_fmt_pct(result['worst_channel_conversion_pct'])})"
        )
    lines.append("")
    lines.append("COHORTS (by entry month)")
    for cohort in result["cohorts"]:
        lines.append(
            f"  {cohort['month']}  leads {cohort['leads']:>4}  "
            f"purchases {cohort['purchases']:>3}  "
            f"conv {_fmt_pct(cohort['conversion_pct'])}"
        )
    lines.append("")
    lines.append(
        f"TIME IN STAGE (avg days; stalled = over "
        f"{result['stalled_threshold_days']} days)"
    )
    for row in result["time_in_stage"]:
        avg = f"{row['avg_days']} days" if row["avg_days"] is not None else "—"
        lines.append(f"  {row['stage']:<15} {row['leads']:>3} leads  avg {avg}")
    lines.append(f"  Stalled leads: {len(result['stalled_leads'])}")
    for lead in result["stalled_leads"][:10]:
        lines.append(
            f"    - {lead['lead_id']} ({lead['name'] or 'unnamed'}) — "
            f"{lead['stage']}, {lead['days_in_stage']} days"
        )
    lines.append("")
    lines.append("ALERTS")
    if not result["alerts"]:
        lines.append("  No alerts — funnel looks healthy.")
    for alert in result["alerts"]:
        lines.append(f"  [{alert['severity'].upper()}] {alert['message']}")
    lines.append("=" * 62)
    return "\n".join(lines) + "\n"


def render_markdown(result):
    """Markdown report."""
    lines = []
    lines.append("# Marketing Funnel Report")
    lines.append("")
    lines.append(f"**As of:** {result['as_of']}  |  **Total leads:** {result['total_leads']}")
    lines.append("")
    lines.append("## Funnel")
    lines.append("")
    lines.append("| Stage | Reached | Current | Conversion from previous | Drop-off |")
    lines.append("|-------|--------:|--------:|---------------------------:|---------:|")
    for row in result["funnel"]:
        lines.append(
            f"| {row['stage']} | {row['reached']} | {row['current']} | "
            f"{_fmt_pct(row['conversion_from_prev_pct'])} | "
            f"{row['dropoff']} ({_fmt_pct(row['dropoff_pct'])}) |"
        )
    lines.append("")
    lines.append(
        f"**Overall conversion (first stage → Purchase):** "
        f"{_fmt_pct(result['overall_conversion_pct'])} "
        f"({result['purchases']} purchases)"
    )
    if result["bottleneck"]:
        b = result["bottleneck"]
        lines.append("")
        lines.append(
            f"**Bottleneck:** {b['from_stage']} → {b['to_stage']} — "
            f"lost {b['lost']} leads ({b['dropoff_pct']}%)."
        )
    lines.append("")
    lines.append("## Money")
    lines.append("")
    lines.append(f"- **Won value:** {result['won_value']}")
    lines.append(f"- **Pipeline value:** {result['pipeline_value']}")
    lines.append(f"- **Total lead value:** {result['total_value']}")
    lines.append(f"- **Total lead cost:** {result['total_cost']}")
    lines.append("")
    lines.append("## Channels")
    lines.append("")
    lines.append(
        "| Channel | Leads | Purchases | Conversion | Won value | "
        "Pipeline value | Spend | CAC |"
    )
    lines.append("|---------|------:|----------:|-----------:|----------:|---------------:|------:|----:|")
    for ch in result["channels"]:
        lines.append(
            f"| {ch['channel']} | {ch['leads']} | {ch['purchases']} | "
            f"{_fmt_pct(ch['conversion_pct'])} | {ch['won_value']} | "
            f"{ch['pipeline_value']} | {ch['spend']} | {ch['cac'] or '—'} |"
        )
    if result["best_channel"]:
        lines.append("")
        lines.append(
            f"**Best channel:** {result['best_channel']} "
            f"({_fmt_pct(result['best_channel_conversion_pct'])}). "
            f"**Worst channel:** {result['worst_channel']} "
            f"({_fmt_pct(result['worst_channel_conversion_pct'])})."
        )
    lines.append("")
    lines.append("## Cohorts (by entry month)")
    lines.append("")
    lines.append("| Month | Leads | Purchases | Conversion |")
    lines.append("|-------|------:|----------:|-----------:|")
    for cohort in result["cohorts"]:
        lines.append(
            f"| {cohort['month']} | {cohort['leads']} | {cohort['purchases']} | "
            f"{_fmt_pct(cohort['conversion_pct'])} |"
        )
    lines.append("")
    lines.append("## Time in stage")
    lines.append("")
    lines.append(
        f"Stalled = in one stage longer than "
        f"{result['stalled_threshold_days']} days."
    )
    lines.append("")
    lines.append("| Stage | Leads | Avg days in stage |")
    lines.append("|-------|------:|------------------:|")
    for row in result["time_in_stage"]:
        avg = f"{row['avg_days']}" if row["avg_days"] is not None else "—"
        lines.append(f"| {row['stage']} | {row['leads']} | {avg} |")
    lines.append("")
    lines.append(f"**Stalled leads:** {len(result['stalled_leads'])}")
    for lead in result["stalled_leads"]:
        lines.append(
            f"- {lead['lead_id']} ({lead['name'] or 'unnamed'}) — "
            f"{lead['stage']}, {lead['days_in_stage']} days "
            f"(since {lead['entered_date']})"
        )
    lines.append("")
    lines.append("## Alerts")
    lines.append("")
    if not result["alerts"]:
        lines.append("No alerts — funnel looks healthy.")
    for alert in result["alerts"]:
        lines.append(f"- **[{alert['severity'].upper()}]** {alert['message']}")
    lines.append("")
    return "\n".join(lines)


def render_json(result):
    """Machine-readable JSON report (the full analysis dict)."""
    return json.dumps(result, indent=2) + "\n"


def render_csv(result):
    """CSV report: funnel table followed by the channel table."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        ["stage", "reached", "current", "conversion_from_prev_pct",
         "dropoff", "dropoff_pct"]
    )
    for row in result["funnel"]:
        writer.writerow(
            [
                row["stage"],
                row["reached"],
                row["current"],
                row["conversion_from_prev_pct"] if row["conversion_from_prev_pct"] is not None else "",
                row["dropoff"],
                row["dropoff_pct"] if row["dropoff_pct"] is not None else "",
            ]
        )
    writer.writerow([])
    writer.writerow(
        ["channel", "leads", "purchases", "conversion_pct", "won_value_cents",
         "pipeline_value_cents", "spend_cents", "cac_cents"]
    )
    for ch in result["channels"]:
        writer.writerow(
            [
                ch["channel"],
                ch["leads"],
                ch["purchases"],
                ch["conversion_pct"] if ch["conversion_pct"] is not None else "",
                ch["won_value_cents"],
                ch["pipeline_value_cents"],
                ch["spend_cents"],
                ch["cac_cents"] if ch["cac_cents"] is not None else "",
            ]
        )
    writer.writerow([])
    writer.writerow(["metric", "value"])
    writer.writerow(["total_leads", result["total_leads"]])
    writer.writerow(["purchases", result["purchases"]])
    writer.writerow(["overall_conversion_pct", result["overall_conversion_pct"]])
    writer.writerow(["won_value_cents", result["won_value_cents"]])
    writer.writerow(["pipeline_value_cents", result["pipeline_value_cents"]])
    return out.getvalue()


def _svg_funnel(result):
    """Inline SVG funnel chart — bars sized by how many leads reached each stage."""
    max_reached = max((row["reached"] for row in result["funnel"]), default=0)
    width, bar_h, gap = 640, 34, 10
    height = len(result["funnel"]) * (bar_h + gap) + 10
    parts = [
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" '
        f'aria-label="Funnel chart">'
    ]
    for i, row in enumerate(result["funnel"]):
        y = 5 + i * (bar_h + gap)
        bar_w = int(600 * row["reached"] / max_reached) if max_reached else 0
        bar_w = max(bar_w, 4) if row["reached"] else 0
        colour = _STAGE_COLOURS[i % len(_STAGE_COLOURS)]
        x = (width - bar_w) // 2
        label = (
            f"{html.escape(row['stage'])} — {row['reached']} reached "
            f"({_fmt_pct(row['conversion_from_prev_pct'])} from previous)"
            if i > 0
            else f"{html.escape(row['stage'])} — {row['reached']} reached"
        )
        parts.append(
            f'<rect x="{x}" y="{y}" width="{bar_w}" height="{bar_h}" '
            f'rx="6" fill="{colour}"/>'
        )
        parts.append(
            f'<text x="{width // 2}" y="{y + bar_h // 2 + 5}" '
            f'text-anchor="middle" font-size="13" fill="#ffffff" '
            f'font-family="sans-serif">{html.escape(label)}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def render_html(result):
    """Self-contained HTML report (inline CSS + inline SVG, no JS)."""
    esc = html.escape
    rows = "".join(
        f"<tr><td>{esc(r['stage'])}</td><td>{r['reached']}</td>"
        f"<td>{r['current']}</td>"
        f"<td>{_fmt_pct(r['conversion_from_prev_pct'])}</td>"
        f"<td>{r['dropoff']} ({_fmt_pct(r['dropoff_pct'])})</td></tr>"
        for r in result["funnel"]
    )
    channel_rows = "".join(
        f"<tr><td>{esc(c['channel'])}</td><td>{c['leads']}</td>"
        f"<td>{c['purchases']}</td><td>{_fmt_pct(c['conversion_pct'])}</td>"
        f"<td>{esc(c['won_value'])}</td><td>{esc(c['pipeline_value'])}</td>"
        f"<td>{esc(c['spend'])}</td><td>{esc(c['cac'] or '—')}</td></tr>"
        for c in result["channels"]
    )
    cohort_rows = "".join(
        f"<tr><td>{esc(c['month'])}</td><td>{c['leads']}</td>"
        f"<td>{c['purchases']}</td><td>{_fmt_pct(c['conversion_pct'])}</td></tr>"
        for c in result["cohorts"]
    )
    time_rows = "".join(
        f"<tr><td>{esc(r['stage'])}</td><td>{r['leads']}</td>"
        f"<td>{r['avg_days'] if r['avg_days'] is not None else '—'}</td></tr>"
        for r in result["time_in_stage"]
    )
    alert_items = "".join(
        f"<li><strong>[{esc(a['severity'].upper())}]</strong> "
        f"{esc(a['message'])}</li>"
        for a in result["alerts"]
    ) or "<li>No alerts — funnel looks healthy.</li>"
    stalled_items = "".join(
        f"<li>{esc(s['lead_id'])} ({esc(s['name'] or 'unnamed')}) — "
        f"{esc(s['stage'])}, {s['days_in_stage']} days "
        f"(since {esc(s['entered_date'])})</li>"
        for s in result["stalled_leads"]
    ) or "<li>None.</li>"
    bottleneck = result["bottleneck"]
    bottleneck_text = (
        f"{esc(bottleneck['from_stage'])} → {esc(bottleneck['to_stage'])} — "
        f"lost {bottleneck['lost']} leads ({bottleneck['dropoff_pct']}%)."
        if bottleneck
        else "None detected."
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Marketing Funnel Report — {esc(result['as_of'])}</title>
<style>
  body {{ font-family: sans-serif; max-width: 900px; margin: 2em auto;
         padding: 0 1em; color: #1f2937; }}
  h1, h2 {{ color: #111827; }}
  table {{ border-collapse: collapse; width: 100%; margin: 1em 0; }}
  th, td {{ border: 1px solid #d1d5db; padding: 0.5em 0.7em; text-align: left; }}
  th {{ background: #f3f4f6; }}
  td:nth-child(n+2) {{ text-align: right; }}
  .kpi {{ display: flex; gap: 1em; flex-wrap: wrap; }}
  .kpi div {{ background: #f3f4f6; border-radius: 8px; padding: 1em;
              min-width: 160px; }}
  .kpi strong {{ font-size: 1.4em; display: block; }}
</style>
</head>
<body>
<h1>Marketing Funnel Report</h1>
<p>As of <strong>{esc(result['as_of'])}</strong> &nbsp;|&nbsp;
Total leads: <strong>{result['total_leads']}</strong></p>
<div class="kpi">
  <div><span>Overall conversion</span><strong>{_fmt_pct(result['overall_conversion_pct'])}</strong></div>
  <div><span>Purchases</span><strong>{result['purchases']}</strong></div>
  <div><span>Won value</span><strong>{esc(result['won_value'])}</strong></div>
  <div><span>Pipeline value</span><strong>{esc(result['pipeline_value'])}</strong></div>
</div>
<h2>Funnel</h2>
{_svg_funnel(result)}
<table>
<tr><th>Stage</th><th>Reached</th><th>Current</th><th>Conversion</th><th>Drop-off</th></tr>
{rows}
</table>
<p><strong>Bottleneck:</strong> {bottleneck_text}</p>
<h2>Channels</h2>
<table>
<tr><th>Channel</th><th>Leads</th><th>Purchases</th><th>Conversion</th>
<th>Won value</th><th>Pipeline</th><th>Spend</th><th>CAC</th></tr>
{channel_rows}
</table>
<p><strong>Best channel:</strong> {esc(result['best_channel'] or '—')}
({_fmt_pct(result['best_channel_conversion_pct'])}) &nbsp;|&nbsp;
<strong>Worst channel:</strong> {esc(result['worst_channel'] or '—')}
({_fmt_pct(result['worst_channel_conversion_pct'])}).</p>
<h2>Cohorts (by entry month)</h2>
<table>
<tr><th>Month</th><th>Leads</th><th>Purchases</th><th>Conversion</th></tr>
{cohort_rows}
</table>
<h2>Time in stage</h2>
<p>Stalled = in one stage longer than {result['stalled_threshold_days']} days.</p>
<table>
<tr><th>Stage</th><th>Leads</th><th>Avg days</th></tr>
{time_rows}
</table>
<p><strong>Stalled leads ({len(result['stalled_leads'])}):</strong></p>
<ul>{stalled_items}</ul>
<h2>Alerts</h2>
<ul>{alert_items}</ul>
</body>
</html>
"""
