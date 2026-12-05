"""Tests for CSV import: header aliases, bad-row tolerance, dedup, spend."""

import os
import tempfile
import unittest

from funnel_analyzer.importers import import_leads_csv, import_spend_csv
from funnel_analyzer.store import FunnelStore


def _write_csv(directory, name, text):
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return path


class ImporterTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = FunnelStore(os.path.join(self.tmp.name, "store.json"))
        self.store.create()

    def tearDown(self):
        self.tmp.cleanup()

    def _csv(self, name, text):
        return _write_csv(self.tmp.name, name, text)


class TestLeadImportAliases(ImporterTestCase):
    def test_standard_headers(self):
        path = self._csv("leads.csv",
            "lead_id,name,email,channel,stage,entered_date,value,cost\n"
            "L-1,Ayesha,a@x.com,Google Search,Interest,2026-11-10,250,12.50\n")
        summary = import_leads_csv(self.store, path)
        self.assertEqual(summary["imported"], 1)
        lead = self.store.get_lead("L-1")
        self.assertEqual(lead["channel"], "Google Search")
        self.assertEqual(lead["stage"], "Interest")
        self.assertEqual(lead["value_cents"], 25000)
        self.assertEqual(lead["cost_cents"], 1250)

    def test_alias_headers(self):
        # id / source / status / date / revenue / spend are all aliases.
        path = self._csv("leads.csv",
            "id,full name,source,status,date,revenue,spend\n"
            "L-2,Bilal,Facebook Ads,Consideration,2026-11-11,100,5\n")
        summary = import_leads_csv(self.store, path)
        self.assertEqual(summary["imported"], 1)
        lead = self.store.get_lead("L-2")
        self.assertEqual(lead["name"], "Bilal")
        self.assertEqual(lead["channel"], "Facebook Ads")
        self.assertEqual(lead["stage"], "Consideration")
        self.assertEqual(lead["value_cents"], 10000)
        self.assertEqual(lead["cost_cents"], 500)

    def test_stage_case_insensitive(self):
        path = self._csv("leads.csv",
            "lead_id,stage,entered_date\nL-3,purchase,2026-11-12\n")
        import_leads_csv(self.store, path)
        self.assertEqual(self.store.get_lead("L-3")["stage"], "Purchase")

    def test_missing_channel_becomes_unknown(self):
        path = self._csv("leads.csv",
            "lead_id,stage,entered_date\nL-4,Interest,2026-11-12\n")
        import_leads_csv(self.store, path)
        self.assertEqual(self.store.get_lead("L-4")["channel"], "Unknown")

    def test_missing_stage_defaults_to_first(self):
        path = self._csv("leads.csv", "lead_id,entered_date\nL-5,2026-11-12\n")
        import_leads_csv(self.store, path)
        self.assertEqual(self.store.get_lead("L-5")["stage"], "Awareness")

    def test_missing_date_defaults_to_today(self):
        path = self._csv("leads.csv", "lead_id,stage\nL-6,Interest\n")
        import_leads_csv(self.store, path)
        lead = self.store.get_lead("L-6")
        self.assertEqual(len(lead["history"]), 1)
        self.assertTrue(lead["history"][0]["date"].startswith("2026-"))

    def test_dollar_money_values(self):
        path = self._csv("leads.csv",
            "lead_id,value,cost\nL-7,\"$1,250.50\",\"$10.00\"\n")
        import_leads_csv(self.store, path)
        lead = self.store.get_lead("L-7")
        self.assertEqual(lead["value_cents"], 125050)
        self.assertEqual(lead["cost_cents"], 1000)


class TestBadRowTolerance(ImporterTestCase):
    def test_bad_rows_reported_good_rows_imported(self):
        path = self._csv("leads.csv",
            "lead_id,name,stage,entered_date,value\n"
            "L-1,Ayesha,Interest,2026-11-10,100\n"
            "L-2,Bad Date,Interest,not-a-date,100\n"
            "L-3,Bad Stage,Nope,2026-11-10,100\n"
            ",No Id,Interest,2026-11-10,100\n"
            "L-5,Bad Money,Interest,2026-11-10,abc\n"
            "L-6,Good Again,Purchase,2026-11-11,500\n")
        summary = import_leads_csv(self.store, path)
        self.assertEqual(summary["imported"], 2)
        self.assertEqual(len(summary["errors"]), 4)
        self.assertIsNotNone(self.store.get_lead("L-1"))
        self.assertIsNotNone(self.store.get_lead("L-6"))
        self.assertIsNone(self.store.get_lead("L-2"))
        self.assertEqual(summary["total_rows"], 6)

    def test_error_rows_numbered(self):
        path = self._csv("leads.csv",
            "lead_id,stage,entered_date\nL-1,Interest,bad-date\n")
        summary = import_leads_csv(self.store, path)
        self.assertEqual(summary["errors"][0]["row"], 2)
        self.assertIn("date", summary["errors"][0]["reason"])

    def test_empty_file_reports_error(self):
        path = self._csv("empty.csv", "")
        summary = import_leads_csv(self.store, path)
        self.assertEqual(summary["imported"], 0)
        self.assertEqual(len(summary["errors"]), 1)

    def test_blank_lines_skipped(self):
        path = self._csv("leads.csv",
            "lead_id,stage,entered_date\nL-1,Interest,2026-11-10\n\n\n")
        summary = import_leads_csv(self.store, path)
        self.assertEqual(summary["imported"], 1)
        self.assertEqual(summary["errors"], [])


class TestDedup(ImporterTestCase):
    def test_duplicate_lead_id_skipped(self):
        path = self._csv("leads.csv",
            "lead_id,stage\nL-1,Interest\nL-1,Purchase\nL-2,Awareness\n")
        summary = import_leads_csv(self.store, path)
        self.assertEqual(summary["imported"], 2)
        self.assertEqual(summary["skipped_duplicates"], 1)
        # First occurrence wins.
        self.assertEqual(self.store.get_lead("L-1")["stage"], "Interest")

    def test_reimport_same_file_skips_all(self):
        path = self._csv("leads.csv", "lead_id,stage\nL-1,Interest\nL-2,Awareness\n")
        import_leads_csv(self.store, path)
        summary = import_leads_csv(self.store, path)
        self.assertEqual(summary["imported"], 0)
        self.assertEqual(summary["skipped_duplicates"], 2)

    def test_import_history_logged(self):
        path = self._csv("leads.csv", "lead_id,stage\nL-1,Interest\n")
        import_leads_csv(self.store, path)
        self.assertEqual(len(self.store.data["imports"]), 1)
        self.assertEqual(self.store.data["imports"][0]["imported"], 1)


class TestSpendImport(ImporterTestCase):
    def test_spend_csv(self):
        path = self._csv("spend.csv",
            "channel,amount\nGoogle Search,1200\nFacebook Ads,800.50\n")
        summary = import_spend_csv(self.store, path)
        self.assertEqual(summary["updated"]["Google Search"], 120000)
        self.assertEqual(summary["updated"]["Facebook Ads"], 80050)
        self.assertEqual(self.store.config["spend"]["Google Search"], 120000)

    def test_spend_aliases(self):
        path = self._csv("spend.csv", "source,spend\nInstagram,300\n")
        summary = import_spend_csv(self.store, path)
        self.assertEqual(summary["updated"]["Instagram"], 30000)

    def test_spend_accumulates(self):
        path = self._csv("spend.csv", "channel,amount\nGoogle Search,100\n")
        import_spend_csv(self.store, path)
        import_spend_csv(self.store, path)
        self.assertEqual(self.store.config["spend"]["Google Search"], 20000)

    def test_spend_bad_amount_reported(self):
        path = self._csv("spend.csv",
            "channel,amount\nGoogle Search,xyz\nInstagram,50\n")
        summary = import_spend_csv(self.store, path)
        self.assertEqual(len(summary["errors"]), 1)
        self.assertEqual(summary["updated"]["Instagram"], 5000)

    def test_spend_missing_channel_reported(self):
        path = self._csv("spend.csv", "channel,amount\n,100\n")
        summary = import_spend_csv(self.store, path)
        self.assertEqual(len(summary["errors"]), 1)
        self.assertEqual(summary["updated"], {})


if __name__ == "__main__":
    unittest.main()
