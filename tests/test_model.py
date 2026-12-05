"""Tests for the lead model: stages, dates, lead records."""

import unittest
from datetime import date

from funnel_analyzer.model import (
    DEFAULT_STAGES,
    new_lead,
    normalize_stage,
    parse_date,
    stage_index,
    validate_lead_id,
)


class TestNormalizeStage(unittest.TestCase):
    def test_exact_match(self):
        self.assertEqual(normalize_stage("Interest", DEFAULT_STAGES), "Interest")

    def test_case_insensitive(self):
        self.assertEqual(normalize_stage("interest", DEFAULT_STAGES), "Interest")
        self.assertEqual(normalize_stage("PURCHASE", DEFAULT_STAGES), "Purchase")
        self.assertEqual(normalize_stage("aWaReNeSs", DEFAULT_STAGES), "Awareness")

    def test_whitespace_stripped(self):
        self.assertEqual(normalize_stage("  Intent  ", DEFAULT_STAGES), "Intent")

    def test_unknown_returns_none(self):
        self.assertIsNone(normalize_stage("Bought", DEFAULT_STAGES))
        self.assertIsNone(normalize_stage("Closed Won", DEFAULT_STAGES))

    def test_empty_returns_none(self):
        self.assertIsNone(normalize_stage("", DEFAULT_STAGES))
        self.assertIsNone(normalize_stage("   ", DEFAULT_STAGES))
        self.assertIsNone(normalize_stage(None, DEFAULT_STAGES))

    def test_custom_stage_list(self):
        stages = ["Seen", "Clicked", "Bought"]
        self.assertEqual(normalize_stage("clicked", stages), "Clicked")
        self.assertIsNone(normalize_stage("Purchase", stages))


class TestStageIndex(unittest.TestCase):
    def test_first_stage(self):
        self.assertEqual(stage_index("Awareness", DEFAULT_STAGES), 0)

    def test_last_stage(self):
        self.assertEqual(stage_index("Retention", DEFAULT_STAGES), 5)

    def test_unknown_is_minus_one(self):
        self.assertEqual(stage_index("Nope", DEFAULT_STAGES), -1)


class TestParseDate(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_date("2026-11-20"), date(2026, 11, 20))

    def test_invalid_month(self):
        with self.assertRaises(ValueError):
            parse_date("2026-13-01")

    def test_wrong_format(self):
        with self.assertRaises(ValueError):
            parse_date("20/11/2026")

    def test_empty(self):
        with self.assertRaises(ValueError):
            parse_date("")

    def test_none(self):
        with self.assertRaises(ValueError):
            parse_date(None)


class TestValidateLeadId(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(validate_lead_id("L-1"), "L-1")

    def test_strips(self):
        self.assertEqual(validate_lead_id("  L-2  "), "L-2")

    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            validate_lead_id("")

    def test_none_rejected(self):
        with self.assertRaises(ValueError):
            validate_lead_id(None)


class TestNewLead(unittest.TestCase):
    def test_defaults(self):
        lead = new_lead("L-1", stages=DEFAULT_STAGES)
        self.assertEqual(lead["stage"], "Awareness")
        self.assertEqual(lead["channel"], "Unknown")
        self.assertEqual(lead["value_cents"], 0)
        self.assertEqual(len(lead["history"]), 1)
        self.assertEqual(lead["history"][0]["stage"], "Awareness")

    def test_full_record(self):
        lead = new_lead(
            "L-9", name="Ayesha", email="a@example.com",
            channel="Google Search", stage="Intent",
            entered_date="2026-11-10", value_cents=25000, cost_cents=1200,
            stages=DEFAULT_STAGES,
        )
        self.assertEqual(lead["name"], "Ayesha")
        self.assertEqual(lead["email"], "a@example.com")
        self.assertEqual(lead["channel"], "Google Search")
        self.assertEqual(lead["history"][0]["date"], "2026-11-10")
        self.assertEqual(lead["value_cents"], 25000)

    def test_blank_channel_becomes_unknown(self):
        lead = new_lead("L-3", channel="", stages=DEFAULT_STAGES)
        self.assertEqual(lead["channel"], "Unknown")

    def test_string_date_parsed(self):
        lead = new_lead("L-4", entered_date="2026-10-05", stages=DEFAULT_STAGES)
        self.assertEqual(lead["history"][0]["date"], "2026-10-05")

    def test_default_stages_constant(self):
        self.assertEqual(
            DEFAULT_STAGES,
            ["Awareness", "Interest", "Consideration",
             "Intent", "Purchase", "Retention"],
        )


if __name__ == "__main__":
    unittest.main()
