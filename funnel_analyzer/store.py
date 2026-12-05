"""Atomic JSON lead store with .bak backup and import history.

The store is a single JSON file::

    {
      "version": 1,
      "config": {"stages": [...], "stalled_threshold_days": 14,
                 "spend": {"Google Search": 125000}},
      "leads": [ {...lead records...} ],
      "imports": [ {"file": ..., "date": ..., "imported": n,
                   "skipped_duplicates": n, "errors": [...] } ]
    }

Every save writes to a temporary file in the same directory and then
atomically replaces the store (``os.replace``), so a crash mid-write can
never leave a half-written file. Before replacing, the previous good copy
is kept as ``<store>.bak``; if the main file ever fails to parse, the
store can be recovered from that backup.
"""

import copy
import json
import os
import tempfile

from .model import (
    DEFAULT_STAGES,
    DEFAULT_STALLED_THRESHOLD_DAYS,
    new_lead,
    normalize_stage,
    parse_date,
)

__all__ = ["FunnelStore", "StoreError", "default_config"]


class StoreError(Exception):
    """Raised for store problems (missing file, corrupt data, bad move)."""


def default_config():
    return {
        "stages": list(DEFAULT_STAGES),
        "stalled_threshold_days": DEFAULT_STALLED_THRESHOLD_DAYS,
        "spend": {},
    }


class FunnelStore:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.data = None

    # -- lifecycle -----------------------------------------------------
    def exists(self):
        return os.path.exists(self.path)

    @property
    def backup_path(self):
        return self.path + ".bak"

    def create(self):
        """Create a brand-new empty store (fails if one already exists)."""
        if self.exists():
            raise StoreError(f"Store already exists: {self.path}")
        self.data = {
            "version": 1,
            "config": default_config(),
            "leads": [],
            "imports": [],
        }
        self.save()
        return self.data

    def load(self):
        """Load the store, recovering from the .bak backup if needed."""
        if not self.exists():
            raise StoreError(
                f"No store found at {self.path}. Run `funnel init` first."
            )
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                self.data = json.load(fh)
        except (json.JSONDecodeError, OSError) as exc:
            recovered = self._load_backup()
            if recovered is None:
                raise StoreError(
                    f"Store file is corrupt and no usable backup exists: {exc}"
                )
            self.data = recovered
            self.save()  # rewrite a clean copy from the backup
        self._ensure_shape()
        return self.data

    def _load_backup(self):
        if not os.path.exists(self.backup_path):
            return None
        try:
            with open(self.backup_path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (json.JSONDecodeError, OSError):
            return None

    def recover_from_backup(self):
        """Explicitly restore the store from its .bak backup. Returns True/False."""
        recovered = self._load_backup()
        if recovered is None:
            return False
        self.data = recovered
        self._ensure_shape()
        self.save()
        return True

    def _ensure_shape(self):
        self.data.setdefault("version", 1)
        self.data.setdefault("config", default_config())
        self.data["config"].setdefault("stages", list(DEFAULT_STAGES))
        self.data["config"].setdefault(
            "stalled_threshold_days", DEFAULT_STALLED_THRESHOLD_DAYS
        )
        self.data["config"].setdefault("spend", {})
        self.data.setdefault("leads", [])
        self.data.setdefault("imports", [])

    def save(self):
        """Atomic save: write temp file, back up the old store, replace."""
        if self.data is None:
            raise StoreError("Nothing to save — store was never loaded.")
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            prefix=".funnel-", suffix=".tmp", dir=directory
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, indent=2, sort_keys=True)
                fh.write("\n")
            if os.path.exists(self.path):
                # Keep the last good copy as the backup.
                with open(self.path, "rb") as src, open(
                    self.backup_path, "wb"
                ) as dst:
                    dst.write(src.read())
            os.replace(tmp_path, self.path)
        except BaseException:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise

    # -- accessors -----------------------------------------------------
    @property
    def config(self):
        return self.data["config"]

    @property
    def stages(self):
        return self.config["stages"]

    @property
    def leads(self):
        return self.data["leads"]

    def get_lead(self, lead_id):
        for lead in self.data["leads"]:
            if lead["lead_id"] == lead_id:
                return lead
        return None

    # -- mutations -----------------------------------------------------
    def add_lead(self, lead):
        """Add a lead. Raises StoreError on a duplicate lead_id."""
        if self.get_lead(lead["lead_id"]) is not None:
            raise StoreError(f"Duplicate lead_id: {lead['lead_id']}")
        self.data["leads"].append(copy.deepcopy(lead))
        return lead

    def add_lead_record(self, lead_id, **kwargs):
        """Build (via new_lead) and add a lead in one step."""
        lead = new_lead(lead_id, stages=self.stages, **kwargs)
        return self.add_lead(lead)

    def move_lead(self, lead_id, new_stage, on_date=None):
        """Move a lead to a new stage, recording the move in its history.

        The new stage must be one of the configured stages. Moving to the
        same stage is a no-op that still validates the lead exists.
        """
        lead = self.get_lead(lead_id)
        if lead is None:
            raise StoreError(f"No lead with id: {lead_id}")
        canonical = normalize_stage(new_stage, self.stages)
        if canonical is None:
            raise StoreError(
                f"Unknown stage: {new_stage!r}. "
                f"Valid stages: {', '.join(self.stages)}"
            )
        if on_date is None:
            from datetime import date as _date

            on_date = _date.today()
        elif isinstance(on_date, str):
            on_date = parse_date(on_date)
        if canonical == lead["stage"]:
            return lead  # already there; nothing to record
        lead["stage"] = canonical
        lead["history"].append(
            {"stage": canonical, "date": on_date.isoformat()}
        )
        return lead

    def record_import(self, filename, imported, skipped_duplicates, errors):
        from datetime import datetime

        self.data["imports"].append(
            {
                "file": filename,
                "date": datetime.now().isoformat(timespec="seconds"),
                "imported": imported,
                "skipped_duplicates": skipped_duplicates,
                "errors": errors,
            }
        )
