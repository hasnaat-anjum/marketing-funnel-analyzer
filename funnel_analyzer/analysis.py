"""Analysis engine: funnel math, channels, cohorts, time-in-stage, alerts.

Everything here is pure functions over (config, leads, as_of date), so the
same numbers feed the terminal dashboard, Markdown, JSON, CSV and HTML
reports — one source of truth.

Key definitions
---------------
* **Reached a stage**: a lead's furthest stage (current stage or any stage
  in its history) is at or beyond that stage in the ordered stage list.
  A lead sitting in Intent has necessarily passed Awareness, Interest and
  Consideration, so it counts as having reached all of those.
* **Conversion** between two stages: reached[next] / reached[prev].
* **Overall conversion**: reached[Purchase] / reached[first stage].
* **Won value**: sum of the value of every lead that reached Purchase.
* **Pipeline value**: open leads (not yet reached Purchase) weighted by
  how far they have travelled — value * furthest_index / purchase_index,
  computed in integer cents.
* **CAC**: channel spend (from config) / customers (leads that reached
  Purchase) for that channel.
* **Stalled lead**: a lead sitting in one stage longer than the configured
  threshold (default 14 days) as of the reference date.
"""

from datetime import date

from .model import parse_date, stage_index
from .money import format_cents

__all__ = ["analyse", "furthest_stage_index", "pct"]


def pct(part, whole):
    """Percentage (0-100 float) or None when the denominator is zero."""
    if not whole:
        return None
    return round(part / whole * 100, 1)


def furthest_stage_index(lead, stages):
    """Highest stage index a lead has ever reached (current or history)."""
    best = stage_index(lead.get("stage", ""), stages)
    for entry in lead.get("history", []) or []:
        idx = stage_index(entry.get("stage", ""), stages)
        if idx > best:
            best = idx
    return best


def _current_stage_date(lead):
    """Date the lead entered its current stage (last history entry)."""
    history = lead.get("history") or []
    if history:
        return parse_date(history[-1]["date"])
    return None


def _entry_date(lead):
    """Date the lead first entered the funnel (first history entry)."""
    history = lead.get("history") or []
    if history:
        return parse_date(history[0]["date"])
    return None


def _reached_counts(leads, stages):
    """How many leads reached each stage (furthest stage >= that stage)."""
    counts = [0] * len(stages)
    for lead in leads:
        furthest = furthest_stage_index(lead, stages)
        for i in range(furthest + 1):
            counts[i] += 1
    return counts


def _funnel_table(leads, stages):
    reached = _reached_counts(leads, stages)
    current = [0] * len(stages)
    for lead in leads:
        idx = stage_index(lead.get("stage", ""), stages)
        if idx >= 0:
            current[idx] += 1
    rows = []
    for i, stage in enumerate(stages):
        if i == 0:
            conv = None
            drop = 0
            drop_pct = None
        else:
            conv = pct(reached[i], reached[i - 1])
            drop = reached[i - 1] - reached[i]
            drop_pct = pct(drop, reached[i - 1])
        rows.append(
            {
                "stage": stage,
                "reached": reached[i],
                "current": current[i],
                "conversion_from_prev_pct": conv,
                "dropoff": drop,
                "dropoff_pct": drop_pct,
            }
        )
    return rows


def _bottleneck(funnel_rows):
    """The transition with the largest relative drop-off, or None."""
    worst = None
    for i in range(1, len(funnel_rows)):
        row = funnel_rows[i]
        if row["dropoff_pct"] is None:
            continue
        if worst is None or row["dropoff_pct"] > worst["dropoff_pct"]:
            worst = {
                "from_stage": funnel_rows[i - 1]["stage"],
                "to_stage": row["stage"],
                "lost": row["dropoff"],
                "dropoff_pct": row["dropoff_pct"],
            }
    return worst


def _pipeline_weight_cents(value_cents, furthest, purchase_idx):
    """Stage-weighted pipeline value in integer cents."""
    if purchase_idx <= 0:
        return 0
    # value * furthest / purchase_idx, rounded to the nearest cent.
    return (value_cents * furthest * 2 + purchase_idx) // (2 * purchase_idx)


def _channel_stats(leads, stages, spend_config):
    purchase_idx = stage_index("Purchase", stages)
    channels = {}
    for lead in leads:
        channel = lead.get("channel") or "Unknown"
        entry = channels.setdefault(
            channel,
            {
                "channel": channel,
                "leads": 0,
                "purchases": 0,
                "won_value_cents": 0,
                "pipeline_value_cents": 0,
                "recorded_cost_cents": 0,
            },
        )
        entry["leads"] += 1
        entry["recorded_cost_cents"] += int(lead.get("cost_cents", 0))
        furthest = furthest_stage_index(lead, stages)
        if purchase_idx >= 0 and furthest >= purchase_idx:
            entry["purchases"] += 1
            entry["won_value_cents"] += int(lead.get("value_cents", 0))
        elif purchase_idx > 0:
            entry["pipeline_value_cents"] += _pipeline_weight_cents(
                int(lead.get("value_cents", 0)), furthest, purchase_idx
            )
    result = []
    for entry in channels.values():
        entry["conversion_pct"] = pct(entry["purchases"], entry["leads"])
        entry["spend_cents"] = int((spend_config or {}).get(entry["channel"], 0))
        if entry["spend_cents"] > 0 and entry["purchases"] > 0:
            entry["cac_cents"] = entry["spend_cents"] // entry["purchases"]
        else:
            entry["cac_cents"] = None
        entry["won_value"] = format_cents(entry["won_value_cents"])
        entry["pipeline_value"] = format_cents(entry["pipeline_value_cents"])
        entry["spend"] = format_cents(entry["spend_cents"])
        entry["cac"] = (
            format_cents(entry["cac_cents"])
            if entry["cac_cents"] is not None
            else None
        )
        result.append(entry)
    result.sort(key=lambda e: (-e["leads"], e["channel"]))
    return result


def _cohorts(leads, stages):
    purchase_idx = stage_index("Purchase", stages)
    by_month = {}
    for lead in leads:
        entry_date = _entry_date(lead)
        if entry_date is None:
            continue
        month = entry_date.strftime("%Y-%m")
        bucket = by_month.setdefault(month, {"month": month, "leads": 0, "purchases": 0})
        bucket["leads"] += 1
        if purchase_idx >= 0 and furthest_stage_index(lead, stages) >= purchase_idx:
            bucket["purchases"] += 1
    rows = []
    for month in sorted(by_month):
        bucket = by_month[month]
        bucket["conversion_pct"] = pct(bucket["purchases"], bucket["leads"])
        rows.append(bucket)
    return rows


def _time_in_stage(leads, stages, as_of, threshold_days):
    """Average days per stage + the list of stalled leads."""
    totals = {stage: [] for stage in stages}
    stalled = []
    for lead in leads:
        entered = _current_stage_date(lead)
        if entered is None:
            continue
        days = max(0, (as_of - entered).days)
        stage = lead.get("stage", "")
        if stage in totals:
            totals[stage].append(days)
        if days > threshold_days:
            stalled.append(
                {
                    "lead_id": lead["lead_id"],
                    "name": lead.get("name", ""),
                    "channel": lead.get("channel", ""),
                    "stage": stage,
                    "days_in_stage": days,
                    "entered_date": entered.isoformat(),
                }
            )
    averages = []
    for stage in stages:
        days_list = totals[stage]
        averages.append(
            {
                "stage": stage,
                "leads": len(days_list),
                "avg_days": (
                    round(sum(days_list) / len(days_list), 1) if days_list else None
                ),
            }
        )
    stalled.sort(key=lambda s: -s["days_in_stage"])
    return averages, stalled


def _alerts(funnel_rows, channels, cohorts, stalled, overall_conversion,
            threshold_days):
    """Alerts ranked by severity (high first)."""
    alerts = []
    bottleneck = _bottleneck(funnel_rows)
    if bottleneck is not None:
        alerts.append(
            {
                "severity": "high" if bottleneck["dropoff_pct"] >= 50 else "medium",
                "kind": "bottleneck",
                "message": (
                    f"Biggest drop-off: {bottleneck['from_stage']} -> "
                    f"{bottleneck['to_stage']} lost {bottleneck['lost']} leads "
                    f"({bottleneck['dropoff_pct']}%)."
                ),
            }
        )
    if stalled:
        worst = stalled[0]
        alerts.append(
            {
                "severity": (
                    "high"
                    if len(stalled) >= 5 or worst["days_in_stage"] > 2 * threshold_days
                    else "medium"
                ),
                "kind": "stalled_leads",
                "message": (
                    f"{len(stalled)} lead(s) stalled over {threshold_days} days "
                    f"in one stage — longest: {worst['lead_id']} "
                    f"({worst['name'] or 'unnamed'}) in {worst['stage']} for "
                    f"{worst['days_in_stage']} days."
                ),
            }
        )
    if overall_conversion is not None:
        for channel in channels:
            conv = channel["conversion_pct"]
            if (
                channel["leads"] >= 5
                and conv is not None
                and conv < 0.5 * overall_conversion
            ):
                alerts.append(
                    {
                        "severity": "medium",
                        "kind": "weak_channel",
                        "message": (
                            f"Channel '{channel['channel']}' converts at "
                            f"{conv}% vs {overall_conversion}% overall "
                            f"({channel['leads']} leads, "
                            f"{channel['purchases']} purchases)."
                        ),
                    }
                )
    if len(cohorts) >= 2:
        prev, latest = cohorts[-2], cohorts[-1]
        if (
            prev["conversion_pct"] is not None
            and latest["conversion_pct"] is not None
            and latest["conversion_pct"] < prev["conversion_pct"] - 10
        ):
            alerts.append(
                {
                    "severity": "medium",
                    "kind": "falling_cohort",
                    "message": (
                        f"Cohort conversion fell from {prev['conversion_pct']}% "
                        f"({prev['month']}) to {latest['conversion_pct']}% "
                        f"({latest['month']})."
                    ),
                }
            )
    order = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda a: order.get(a["severity"], 3))
    return alerts


def analyse(config, leads, as_of=None):
    """Run the full funnel analysis. Returns one dict for all reports."""
    if as_of is None:
        as_of = date.today()
    elif isinstance(as_of, str):
        as_of = parse_date(as_of)
    stages = list(config.get("stages") or [])
    threshold = int(config.get("stalled_threshold_days", 14))
    purchase_idx = stage_index("Purchase", stages)

    funnel_rows = _funnel_table(leads, stages)
    total_leads = len(leads)
    if purchase_idx >= 0 and funnel_rows:
        purchases = funnel_rows[purchase_idx]["reached"]
        overall_conversion = pct(purchases, funnel_rows[0]["reached"])
    else:
        purchases = 0
        overall_conversion = None

    won_value_cents = sum(
        int(l.get("value_cents", 0))
        for l in leads
        if purchase_idx >= 0 and furthest_stage_index(l, stages) >= purchase_idx
    )
    pipeline_value_cents = sum(
        _pipeline_weight_cents(
            int(l.get("value_cents", 0)), furthest_stage_index(l, stages), purchase_idx
        )
        for l in leads
        if purchase_idx > 0 and furthest_stage_index(l, stages) < purchase_idx
    )
    total_value_cents = sum(int(l.get("value_cents", 0)) for l in leads)
    total_cost_cents = sum(int(l.get("cost_cents", 0)) for l in leads)

    channels = _channel_stats(leads, stages, config.get("spend") or {})
    cohorts = _cohorts(leads, stages)
    time_in_stage, stalled = _time_in_stage(leads, stages, as_of, threshold)
    bottleneck = _bottleneck(funnel_rows)
    alerts = _alerts(
        funnel_rows, channels, cohorts, stalled, overall_conversion, threshold
    )

    best_channel = None
    worst_channel = None
    converting = [c for c in channels if c["leads"] >= 1 and c["conversion_pct"] is not None]
    if converting:
        best_channel = max(converting, key=lambda c: (c["conversion_pct"], c["leads"]))
        worst_channel = min(converting, key=lambda c: (c["conversion_pct"], -c["leads"]))

    return {
        "as_of": as_of.isoformat(),
        "total_leads": total_leads,
        "stages": stages,
        "funnel": funnel_rows,
        "purchases": purchases,
        "overall_conversion_pct": overall_conversion,
        "bottleneck": bottleneck,
        "won_value_cents": won_value_cents,
        "won_value": format_cents(won_value_cents),
        "pipeline_value_cents": pipeline_value_cents,
        "pipeline_value": format_cents(pipeline_value_cents),
        "total_value_cents": total_value_cents,
        "total_value": format_cents(total_value_cents),
        "total_cost_cents": total_cost_cents,
        "total_cost": format_cents(total_cost_cents),
        "channels": channels,
        "best_channel": best_channel["channel"] if best_channel else None,
        "best_channel_conversion_pct": (
            best_channel["conversion_pct"] if best_channel else None
        ),
        "worst_channel": worst_channel["channel"] if worst_channel else None,
        "worst_channel_conversion_pct": (
            worst_channel["conversion_pct"] if worst_channel else None
        ),
        "cohorts": cohorts,
        "time_in_stage": time_in_stage,
        "stalled_leads": stalled,
        "stalled_threshold_days": threshold,
        "alerts": alerts,
    }
