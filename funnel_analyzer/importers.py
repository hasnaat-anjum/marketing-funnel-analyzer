"""CSV importers: leads and channel spend.

Leads CSV
---------
Header names are matched case-insensitively and flexibly, so files
exported from different tools just work:

    lead_id:  lead_id | id | lead id | lead
    name:     name | full name | contact
    email:    email | email address
    channel:  channel | source | medium | utm_source
    stage:    stage | status | funnel stage
    entered:  entered_date | date | entered | created | created_date
    value:    value | revenue | amount | deal value | deal_value
    cost:     cost | spend | ad spend | ad_spend

Rows with problems (missing lead_id, bad date, unknown stage, bad money)
are skipped and reported — the rest of the file still imports. A row
whose lead_id already exists is skipped as a duplicate.

Spend CSV
---------
Columns: channel, amount (aliases: spend, cost, total_spend). Used to
record what was spent per channel so CAC can be computed.
"""

import csv
import os

from .model import new_lead, normalize_stage, parse_date
from .money import parse_money_to_cents

__all__ = ["import_leads_csv", "import_spend_csv"]

LEAD_ALIASES = {
    "lead_id": {"lead_id", "id", "lead id", "lead", "leadid"},
    "name": {"name", "full name", "contact", "contact name"},
    "email": {"email", "email address", "e-mail"},
    "channel": {"channel", "source", "medium", "utm_source", "utm source"},
    "stage": {"stage", "status", "funnel stage", "funnel_stage"},
    "entered_date": {
        "entered_date", "date", "entered", "created", "created_date",
        "entry date", "entry_date",
    },
    "value": {"value", "revenue", "amount", "deal value", "deal_value"},
    "cost": {"cost", "spend", "ad spend", "ad_spend", "ad cost"},
}

SPEND_ALIASES = {
    "channel": {"channel", "source", "medium"},
    "amount": {"amount", "spend", "cost", "total_spend", "total spend"},
}


def _normalise_headers(fieldnames):
    """Map raw CSV headers to canonical field names (or None)."""
    mapping = {}
    for raw in fieldnames or []:
        key = (raw or "").strip().lower()
        for canonical, aliases in LEAD_ALIASES.items():
            if key in aliases:
                mapping[raw] = canonical
                break
        else:
            mapping[raw] = None
    return mapping


def _row_to_fields(row, header_map):
    fields = {}
    for raw_header, value in row.items():
        canonical = header_map.get(raw_header)
        if canonical is not None and value is not None:
            fields[canonical] = str(value).strip()
    return fields


def import_leads_csv(store, csv_path):
    """Import leads from *csv_path* into *store*.

    Returns a summary dict: imported, skipped_duplicates, errors
    (each ``{"row": n, "reason": ...}``), total_rows.
    """
    summary = {
        "file": os.path.basename(csv_path),
        "imported": 0,
        "skipped_duplicates": 0,
        "errors": [],
        "total_rows": 0,
    }
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            summary["errors"].append(
                {"row": 0, "reason": "Empty file — no header row found."}
            )
            return summary
        header_map = _normalise_headers(reader.fieldnames)
        for row_number, raw_row in enumerate(reader, start=2):
            summary["total_rows"] += 1
            if raw_row is None:
                continue
            fields = _row_to_fields(raw_row, header_map)
            if not any(fields.values()):
                continue  # blank line
            try:
                lead_id = (fields.get("lead_id") or "").strip()
                if not lead_id:
                    raise ValueError("missing lead_id")
                if store.get_lead(lead_id) is not None:
                    summary["skipped_duplicates"] += 1
                    continue
                stage_raw = fields.get("stage") or store.stages[0]
                stage = normalize_stage(stage_raw, store.stages)
                if stage is None:
                    raise ValueError(
                        f"unknown stage {stage_raw!r} "
                        f"(valid: {', '.join(store.stages)})"
                    )
                entered = fields.get("entered_date") or ""
                entered_date = parse_date(entered) if entered else None
                value_cents = parse_money_to_cents(fields.get("value") or 0)
                cost_cents = parse_money_to_cents(fields.get("cost") or 0)
                lead = new_lead(
                    lead_id,
                    name=fields.get("name", ""),
                    email=fields.get("email", ""),
                    channel=fields.get("channel") or "Unknown",
                    stage=stage,
                    entered_date=entered_date,
                    value_cents=value_cents,
                    cost_cents=cost_cents,
                    stages=store.stages,
                )
                store.add_lead(lead)
                summary["imported"] += 1
            except ValueError as exc:
                summary["errors"].append(
                    {"row": row_number, "reason": str(exc)}
                )
    store.record_import(
        summary["file"],
        summary["imported"],
        summary["skipped_duplicates"],
        summary["errors"],
    )
    return summary


def import_spend_csv(store, csv_path):
    """Import per-channel spend from *csv_path* into the store config.

    Returns a summary dict: updated (channel -> cents), errors.
    """
    summary = {"file": os.path.basename(csv_path), "updated": {}, "errors": []}
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            summary["errors"].append("Empty file — no header row found.")
            return summary
        header_map = {}
        for raw in reader.fieldnames:
            key = (raw or "").strip().lower()
            for canonical, aliases in SPEND_ALIASES.items():
                if key in aliases:
                    header_map[raw] = canonical
                    break
            else:
                header_map[raw] = None
        for row_number, raw_row in enumerate(reader, start=2):
            fields = _row_to_fields(raw_row, header_map)
            if not any(fields.values()):
                continue
            channel = (fields.get("channel") or "").strip()
            amount_raw = fields.get("amount") or ""
            if not channel:
                summary["errors"].append(
                    f"Row {row_number}: missing channel."
                )
                continue
            try:
                cents = parse_money_to_cents(amount_raw)
            except ValueError:
                summary["errors"].append(
                    f"Row {row_number}: invalid amount {amount_raw!r}."
                )
                continue
            spend = store.config.setdefault("spend", {})
            spend[channel] = spend.get(channel, 0) + cents
            summary["updated"][channel] = spend[channel]
    return summary
