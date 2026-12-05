"""Lead model: stages, normalisation and lead record construction."""

from datetime import date

__all__ = [
    "DEFAULT_STAGES",
    "normalize_stage",
    "stage_index",
    "parse_date",
    "new_lead",
    "validate_lead_id",
]

# Default funnel. Users can change this with `config set stages ...`.
DEFAULT_STAGES = [
    "Awareness",
    "Interest",
    "Consideration",
    "Intent",
    "Purchase",
    "Retention",
]

DEFAULT_STALLED_THRESHOLD_DAYS = 14


def normalize_stage(raw, stages):
    """Return the canonical stage name for *raw*, matching case-insensitively.

    Returns None when *raw* is empty or does not match any configured stage.
    """
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    lowered = text.lower()
    for stage in stages:
        if stage.lower() == lowered:
            return stage
    return None


def stage_index(stage, stages):
    """Index of *stage* in the ordered stage list, or -1 if unknown."""
    try:
        return list(stages).index(stage)
    except ValueError:
        return -1


def parse_date(raw):
    """Parse a ``YYYY-MM-DD`` date string into a datetime.date.

    Raises ValueError on anything else (including empty strings).
    """
    if raw is None:
        raise ValueError("missing date")
    text = str(raw).strip()
    if not text:
        raise ValueError("missing date")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"Invalid date (expected YYYY-MM-DD): {raw!r}")


def validate_lead_id(lead_id):
    """Lead ids must be non-empty strings. Returns the stripped id."""
    if lead_id is None:
        raise ValueError("lead_id is required")
    text = str(lead_id).strip()
    if not text:
        raise ValueError("lead_id is required")
    return text


def new_lead(lead_id, name="", email="", channel="Unknown", stage=None,
             entered_date=None, value_cents=0, cost_cents=0, stages=None):
    """Build a lead record dict.

    ``entered_date`` is the date the lead entered its current stage; it
    becomes the first entry of the stage history, which is how time-in-stage
    and cohort analysis are computed.
    """
    stages = stages or DEFAULT_STAGES
    stage = stage or stages[0]
    if entered_date is None:
        entered_date = date.today()
    if isinstance(entered_date, str):
        entered_date = parse_date(entered_date)
    return {
        "lead_id": validate_lead_id(lead_id),
        "name": str(name or "").strip(),
        "email": str(email or "").strip(),
        "channel": str(channel or "Unknown").strip() or "Unknown",
        "stage": stage,
        "value_cents": int(value_cents),
        "cost_cents": int(cost_cents),
        "history": [
            {"stage": stage, "date": entered_date.isoformat()},
        ],
    }
