"""Tests for the atomic JSON store, .bak backup and recovery."""

import json
import os
import tempfile
import unittest

from funnel_analyzer.model import DEFAULT_STAGES
from funnel_analyzer.store import FunnelStore, StoreError, default_config


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "funnel-data.json")
        self.store = FunnelStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()


class TestCreateLoad(StoreTestCase):
    def test_create_writes_file(self):
        self.store.create()
        self.assertTrue(os.path.exists(self.path))
        self.assertEqual(self.store.stages, DEFAULT_STAGES)
        self.assertEqual(self.store.leads, [])

    def test_create_twice_fails(self):
        self.store.create()
        with self.assertRaises(StoreError):
            FunnelStore(self.path).create()

    def test_load_missing_file_fails(self):
        with self.assertRaises(StoreError):
            self.store.load()

    def test_default_config(self):
        cfg = default_config()
        self.assertEqual(cfg["stalled_threshold_days"], 14)
        self.assertEqual(cfg["spend"], {})
        self.assertEqual(cfg["stages"], DEFAULT_STAGES)


class TestRoundTrip(StoreTestCase):
    def test_add_save_reload(self):
        self.store.create()
        self.store.add_lead_record(
            "L-1", name="Ayesha", channel="Google Search",
            stage="Interest", entered_date="2026-11-10", value_cents=25000,
        )
        self.store.save()
        other = FunnelStore(self.path)
        other.load()
        self.assertEqual(len(other.leads), 1)
        lead = other.leads[0]
        self.assertEqual(lead["lead_id"], "L-1")
        self.assertEqual(lead["name"], "Ayesha")
        self.assertEqual(lead["value_cents"], 25000)
        self.assertEqual(lead["history"][0]["date"], "2026-11-10")

    def test_config_survives_round_trip(self):
        self.store.create()
        self.store.config["stalled_threshold_days"] = 21
        self.store.config["spend"]["Google Search"] = 120000
        self.store.save()
        other = FunnelStore(self.path)
        other.load()
        self.assertEqual(other.config["stalled_threshold_days"], 21)
        self.assertEqual(other.config["spend"]["Google Search"], 120000)

    def test_get_lead_missing_returns_none(self):
        self.store.create()
        self.assertIsNone(self.store.get_lead("nope"))


class TestDedupAndMoves(StoreTestCase):
    def test_duplicate_lead_id_rejected(self):
        self.store.create()
        self.store.add_lead_record("L-1")
        with self.assertRaises(StoreError):
            self.store.add_lead_record("L-1")

    def test_move_records_history(self):
        self.store.create()
        self.store.add_lead_record("L-1", stage="Awareness",
                                   entered_date="2026-11-01")
        self.store.move_lead("L-1", "Interest", "2026-11-05")
        lead = self.store.get_lead("L-1")
        self.assertEqual(lead["stage"], "Interest")
        self.assertEqual(len(lead["history"]), 2)
        self.assertEqual(lead["history"][1], {"stage": "Interest", "date": "2026-11-05"})

    def test_move_case_insensitive(self):
        self.store.create()
        self.store.add_lead_record("L-1", stage="Awareness",
                                   entered_date="2026-11-01")
        self.store.move_lead("L-1", "purchase", "2026-11-06")
        self.assertEqual(self.store.get_lead("L-1")["stage"], "Purchase")

    def test_move_to_same_stage_is_noop(self):
        self.store.create()
        self.store.add_lead_record("L-1", stage="Awareness",
                                   entered_date="2026-11-01")
        self.store.move_lead("L-1", "Awareness", "2026-11-02")
        self.assertEqual(len(self.store.get_lead("L-1")["history"]), 1)

    def test_move_unknown_stage_rejected(self):
        self.store.create()
        self.store.add_lead_record("L-1")
        with self.assertRaises(StoreError):
            self.store.move_lead("L-1", "Bought")

    def test_move_unknown_lead_rejected(self):
        self.store.create()
        with self.assertRaises(StoreError):
            self.store.move_lead("L-404", "Interest")

    def test_move_bad_date_rejected(self):
        self.store.create()
        self.store.add_lead_record("L-1")
        with self.assertRaises(ValueError):
            self.store.move_lead("L-1", "Interest", "not-a-date")


class TestBackupRecovery(StoreTestCase):
    def test_bak_created_on_second_save(self):
        self.store.create()
        self.store.add_lead_record("L-1")
        self.store.save()
        self.assertTrue(os.path.exists(self.path + ".bak"))
        with open(self.path + ".bak", encoding="utf-8") as fh:
            backup = json.load(fh)
        self.assertEqual(backup["leads"], [])  # backup holds the previous state

    def test_corrupt_main_file_recovers_from_bak(self):
        self.store.create()
        self.store.add_lead_record("L-1", name="Ayesha")
        self.store.save()  # .bak now holds the empty store
        self.store.add_lead_record("L-2", name="Bilal")
        self.store.save()  # .bak now holds the L-1 store
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("{ this is not json !!!")
        other = FunnelStore(self.path)
        other.load()  # should recover from .bak
        ids = [l["lead_id"] for l in other.leads]
        self.assertEqual(ids, ["L-1"])

    def test_recover_from_backup_explicit(self):
        self.store.create()
        self.store.add_lead_record("L-1")
        self.store.save()
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("garbage")
        self.assertTrue(self.store.recover_from_backup())
        self.assertEqual(self.store.leads, [])

    def test_recover_without_backup_returns_false(self):
        self.store.create()
        self.assertFalse(self.store.recover_from_backup())

    def test_corrupt_with_no_backup_raises(self):
        self.store.create()
        os.remove(self.path + ".bak") if os.path.exists(self.path + ".bak") else None
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("garbage")
        with self.assertRaises(StoreError):
            FunnelStore(self.path).load()

    def test_import_history_recorded(self):
        self.store.create()
        self.store.record_import("leads.csv", 5, 1, [])
        self.store.save()
        other = FunnelStore(self.path)
        other.load()
        self.assertEqual(len(other.data["imports"]), 1)
        self.assertEqual(other.data["imports"][0]["imported"], 5)
        self.assertEqual(other.data["imports"][0]["skipped_duplicates"], 1)


if __name__ == "__main__":
    unittest.main()
