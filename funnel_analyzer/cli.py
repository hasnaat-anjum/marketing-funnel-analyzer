"""Command-line interface for the Marketing Funnel Analyzer.

Usage examples::

    funnel init
    funnel import leads.csv
    funnel import-spend spend.csv
    funnel add --id L-101 --name "Ayesha Khan" --channel "Google Search" \\
        --stage Awareness --date 2026-11-20 --value 250
    funnel move L-101 Interest --date 2026-11-25
    funnel list --channel "Facebook Ads"
    funnel dashboard
    funnel report --format html --output report.html
    funnel alerts
    funnel channels
    funnel cohorts
    funnel config show
    funnel config set spend "Google Search" 1200
    funnel config set threshold 21
    funnel export --output leads.csv

Run as ``python -m funnel_analyzer`` from the project root, or install
the package and use the ``funnel`` console script.
"""

import argparse
import csv
import os
import sys

from . import __version__
from .analysis import analyse
from .importers import import_leads_csv, import_spend_csv
from .model import DEFAULT_STAGES, normalize_stage, parse_date
from .money import format_cents, parse_money_to_cents
from .reports import (
    render_csv,
    render_dashboard,
    render_html,
    render_json,
    render_markdown,
)
from .store import FunnelStore, StoreError

DEFAULT_STORE = "funnel-data.json"


def _load_store(args):
    store = FunnelStore(args.store)
    store.load()
    return store


def _parse_as_of(value):
    if value is None:
        return None
    return parse_date(value)


def _cmd_init(args):
    store = FunnelStore(args.store)
    try:
        store.create()
    except StoreError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Initialised empty funnel store at {store.path}")
    print(f"Stages: {', '.join(store.stages)}")
    print("Next: import leads with `funnel import leads.csv`")
    return 0


def _cmd_import(args):
    if not os.path.exists(args.csv):
        print(f"Error: file not found: {args.csv}", file=sys.stderr)
        return 1
    store = _load_store(args)
    summary = import_leads_csv(store, args.csv)
    store.save()
    print(f"Imported {summary['imported']} lead(s) from {summary['file']}.")
    if summary["skipped_duplicates"]:
        print(f"Skipped {summary['skipped_duplicates']} duplicate lead_id(s).")
    if summary["errors"]:
        print(f"{len(summary['errors'])} row(s) had errors and were skipped:")
        for err in summary["errors"]:
            print(f"  row {err['row']}: {err['reason']}")
    print(f"Store now holds {len(store.leads)} lead(s).")
    return 0


def _cmd_import_spend(args):
    if not os.path.exists(args.csv):
        print(f"Error: file not found: {args.csv}", file=sys.stderr)
        return 1
    store = _load_store(args)
    summary = import_spend_csv(store, args.csv)
    store.save()
    for channel, cents in summary["updated"].items():
        print(f"  {channel}: total spend now {format_cents(cents)}")
    if summary["errors"]:
        print(f"{len(summary['errors'])} row(s) had errors:")
        for err in summary["errors"]:
            print(f"  {err}")
    if not summary["updated"] and not summary["errors"]:
        print("No spend rows found.")
    return 0


def _cmd_add(args):
    store = _load_store(args)
    stage = normalize_stage(args.stage, store.stages)
    if stage is None:
        print(
            f"Error: unknown stage {args.stage!r}. "
            f"Valid stages: {', '.join(store.stages)}",
            file=sys.stderr,
        )
        return 1
    try:
        entered = parse_date(args.date) if args.date else None
        value_cents = parse_money_to_cents(args.value or 0)
        cost_cents = parse_money_to_cents(args.cost or 0)
        lead = store.add_lead_record(
            args.id,
            name=args.name or "",
            email=args.email or "",
            channel=args.channel or "Unknown",
            stage=stage,
            entered_date=entered,
            value_cents=value_cents,
            cost_cents=cost_cents,
        )
    except (ValueError, StoreError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    store.save()
    print(f"Added lead {lead['lead_id']} ({lead['name'] or 'unnamed'}) "
          f"in {lead['stage']} via {lead['channel']}.")
    return 0


def _cmd_move(args):
    store = _load_store(args)
    try:
        on_date = parse_date(args.date) if args.date else None
        lead = store.move_lead(args.lead_id, args.stage, on_date)
    except (ValueError, StoreError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    store.save()
    print(f"Lead {lead['lead_id']} is now in {lead['stage']}.")
    return 0


def _cmd_list(args):
    store = _load_store(args)
    leads = store.leads
    if args.stage:
        stage = normalize_stage(args.stage, store.stages)
        if stage is None:
            print(f"Error: unknown stage {args.stage!r}.", file=sys.stderr)
            return 1
        leads = [l for l in leads if l["stage"] == stage]
    if args.channel:
        leads = [
            l for l in leads
            if l.get("channel", "").lower() == args.channel.lower()
        ]
    if not leads:
        print("No leads match.")
        return 0
    print(f"{'ID':<12} {'Name':<22} {'Channel':<16} {'Stage':<14} {'Value':>10}")
    print("-" * 78)
    for lead in leads[: args.limit]:
        print(
            f"{lead['lead_id']:<12} {lead.get('name', '')[:22]:<22} "
            f"{lead.get('channel', '')[:16]:<16} {lead['stage']:<14} "
            f"{format_cents(lead.get('value_cents', 0)):>10}"
        )
    if len(leads) > args.limit:
        print(f"... and {len(leads) - args.limit} more (use --limit to see more).")
    return 0


def _cmd_dashboard(args):
    store = _load_store(args)
    result = analyse(store.config, store.leads, _parse_as_of(args.as_of))
    print(render_dashboard(result), end="")
    return 0


def _cmd_report(args):
    store = _load_store(args)
    result = analyse(store.config, store.leads, _parse_as_of(args.as_of))
    fmt = args.format
    if fmt == "md":
        text = render_markdown(result)
    elif fmt == "json":
        text = render_json(result)
    elif fmt == "csv":
        text = render_csv(result)
    elif fmt == "html":
        text = render_html(result)
    else:  # pragma: no cover - argparse restricts choices
        print(f"Error: unknown format {fmt!r}", file=sys.stderr)
        return 1
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"Wrote {fmt} report to {args.output}")
    else:
        print(text, end="" if text.endswith("\n") else "\n")
    return 0


def _cmd_alerts(args):
    store = _load_store(args)
    result = analyse(store.config, store.leads, _parse_as_of(args.as_of))
    if not result["alerts"]:
        print("No alerts — funnel looks healthy.")
        return 0
    for alert in result["alerts"]:
        print(f"[{alert['severity'].upper()}] {alert['message']}")
    return 0


def _cmd_channels(args):
    store = _load_store(args)
    result = analyse(store.config, store.leads, _parse_as_of(args.as_of))
    print(f"{'Channel':<16} {'Leads':>5} {'Purch.':>6} {'Conv.':>7} "
          f"{'Won':>11} {'CAC':>10}")
    print("-" * 62)
    for ch in result["channels"]:
        conv = f"{ch['conversion_pct']}%" if ch["conversion_pct"] is not None else "—"
        print(
            f"{ch['channel']:<16} {ch['leads']:>5} {ch['purchases']:>6} "
            f"{conv:>7} {ch['won_value']:>11} {ch['cac'] or '—':>10}"
        )
    return 0


def _cmd_cohorts(args):
    store = _load_store(args)
    result = analyse(store.config, store.leads, _parse_as_of(args.as_of))
    print(f"{'Month':<8} {'Leads':>5} {'Purch.':>6} {'Conv.':>7}")
    print("-" * 32)
    for cohort in result["cohorts"]:
        conv = (
            f"{cohort['conversion_pct']}%" if cohort["conversion_pct"] is not None else "—"
        )
        print(
            f"{cohort['month']:<8} {cohort['leads']:>5} "
            f"{cohort['purchases']:>6} {conv:>7}"
        )
    return 0


def _cmd_config(args):
    store = _load_store(args)
    if args.action == "show":
        print("Stages: " + ", ".join(store.stages))
        print(f"Stalled threshold: {store.config['stalled_threshold_days']} days")
        spend = store.config.get("spend") or {}
        if spend:
            print("Spend per channel:")
            for channel, cents in sorted(spend.items()):
                print(f"  {channel}: {format_cents(cents)}")
        else:
            print("Spend per channel: (none set)")
        return 0
    # config set ...
    if args.key == "threshold":
        try:
            days = int(args.value)
            if days < 1:
                raise ValueError
        except ValueError:
            print("Error: threshold must be a positive number of days.",
                  file=sys.stderr)
            return 1
        store.config["stalled_threshold_days"] = days
        print(f"Stalled threshold set to {days} days.")
    elif args.key == "spend":
        if args.channel is None:
            print("Error: `config set spend` needs a channel name.",
                  file=sys.stderr)
            return 1
        try:
            cents = parse_money_to_cents(args.value)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        store.config.setdefault("spend", {})[args.channel] = cents
        print(f"Spend for {args.channel} set to {format_cents(cents)}.")
    elif args.key == "stages":
        stages = [s.strip() for s in args.value.split(",") if s.strip()]
        if len(stages) < 2:
            print("Error: give at least two stages, comma-separated.",
                  file=sys.stderr)
            return 1
        if len(set(stages)) != len(stages):
            print("Error: stage names must be unique.", file=sys.stderr)
            return 1
        store.config["stages"] = stages
        print(f"Stages set to: {', '.join(stages)}")
    else:
        print(f"Error: unknown config key {args.key!r}. "
              f"Use threshold, spend or stages.", file=sys.stderr)
        return 1
    store.save()
    return 0


def _cmd_export(args):
    store = _load_store(args)
    output = args.output or "funnel-export.csv"
    if args.format == "json":
        with open(output, "w", encoding="utf-8") as fh:
            import json

            json.dump(store.leads, fh, indent=2)
    else:
        with open(output, "w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                ["lead_id", "name", "email", "channel", "stage",
                 "entered_date", "value", "cost"]
            )
            for lead in store.leads:
                entered = lead["history"][-1]["date"] if lead.get("history") else ""
                writer.writerow(
                    [
                        lead["lead_id"],
                        lead.get("name", ""),
                        lead.get("email", ""),
                        lead.get("channel", ""),
                        lead["stage"],
                        entered,
                        format_cents(lead.get("value_cents", 0)),
                        format_cents(lead.get("cost_cents", 0)),
                    ]
                )
    print(f"Exported {len(store.leads)} lead(s) to {output}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="funnel",
        description="Marketing Funnel Analyzer — turn a leads CSV into a "
                    "full funnel diagnosis.",
    )
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--store", default=DEFAULT_STORE,
        help=f"path to the funnel store file (default: {DEFAULT_STORE})",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="Create a new empty funnel store.")
    p.set_defaults(func=_cmd_init)

    p = sub.add_parser("import", help="Import leads from a CSV file.")
    p.add_argument("csv", help="path to the leads CSV file")
    p.set_defaults(func=_cmd_import)

    p = sub.add_parser("import-spend", help="Import per-channel spend from a CSV file.")
    p.add_argument("csv", help="path to the spend CSV file")
    p.set_defaults(func=_cmd_import_spend)

    p = sub.add_parser("add", help="Add a single lead.")
    p.add_argument("--id", required=True, help="unique lead id")
    p.add_argument("--name", default="")
    p.add_argument("--email", default="")
    p.add_argument("--channel", default="Unknown")
    p.add_argument("--stage", default=DEFAULT_STAGES[0])
    p.add_argument("--date", help="date entered this stage (YYYY-MM-DD)")
    p.add_argument("--value", default="0", help="deal value, e.g. 250 or $1,250.50")
    p.add_argument("--cost", default="0", help="cost to acquire, e.g. 12.50")
    p.set_defaults(func=_cmd_add)

    p = sub.add_parser("move", help="Move a lead to another stage.")
    p.add_argument("lead_id")
    p.add_argument("stage")
    p.add_argument("--date", help="move date (YYYY-MM-DD, default: today)")
    p.set_defaults(func=_cmd_move)

    p = sub.add_parser("list", help="List leads, optionally filtered.")
    p.add_argument("--stage")
    p.add_argument("--channel")
    p.add_argument("--limit", type=int, default=50)
    p.set_defaults(func=_cmd_list)

    p = sub.add_parser("dashboard", help="Show the funnel dashboard.")
    p.add_argument("--as-of", help="reference date YYYY-MM-DD (default: today)")
    p.set_defaults(func=_cmd_dashboard)

    p = sub.add_parser("report", help="Generate a report in md, json, csv or html.")
    p.add_argument("--format", choices=["md", "json", "csv", "html"],
                   default="md")
    p.add_argument("--as-of", help="reference date YYYY-MM-DD (default: today)")
    p.add_argument("--output", help="write to this file instead of stdout")
    p.set_defaults(func=_cmd_report)

    p = sub.add_parser("alerts", help="Show ranked funnel alerts.")
    p.add_argument("--as-of", help="reference date YYYY-MM-DD (default: today)")
    p.set_defaults(func=_cmd_alerts)

    p = sub.add_parser("channels", help="Show per-channel funnel stats.")
    p.add_argument("--as-of", help="reference date YYYY-MM-DD (default: today)")
    p.set_defaults(func=_cmd_channels)

    p = sub.add_parser("cohorts", help="Show cohort conversion by entry month.")
    p.add_argument("--as-of", help="reference date YYYY-MM-DD (default: today)")
    p.set_defaults(func=_cmd_cohorts)

    p = sub.add_parser("config", help="Show or change configuration.")
    cfg = p.add_subparsers(dest="action", required=True)
    q = cfg.add_parser("show", help="Show current configuration.")
    q.set_defaults(func=_cmd_config)
    q = cfg.add_parser("set", help="Set a config value.")
    q.add_argument("key", choices=["threshold", "spend", "stages"],
                   help="threshold (days) | spend <channel> <amount> | "
                        "stages <comma-separated list>")
    q.add_argument("channel", nargs="?", help="channel name (spend only)")
    q.add_argument("value", help="new value")
    q.set_defaults(func=_cmd_config)

    p = sub.add_parser("export", help="Export all leads to CSV or JSON.")
    p.add_argument("--format", choices=["csv", "json"], default="csv")
    p.add_argument("--output", help="output file (default: funnel-export.csv)")
    p.set_defaults(func=_cmd_export)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except StoreError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
