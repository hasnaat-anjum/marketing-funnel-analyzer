"""Tests for all five report renderers."""

import json
import unittest
from datetime import date

from funnel_analyzer.analysis import analyse
from funnel_analyzer.reports import (
    render_csv,
    render_dashboard,
    render_html,
    render_json,
    render_markdown,
)
from funnel_analyzer.store import default_config
from tests.test_analysis import fixture_seven_leads


class ReportTestCase(unittest.TestCase):
    def setUp(self):
        self.result = analyse(default_config(), fixture_seven_leads(),
                              date(2026, 9, 20))


class TestDashboard(ReportTestCase):
    def test_contains_headline_numbers(self):
        text = render_dashboard(self.result)
        self.assertIn("Total leads: 7", text)
        self.assertIn("42.9%", text)
        self.assertIn("$1,800.00", text)
        self.assertIn("Purchase -> Retention", text)

    def test_contains_all_stages(self):
        text = render_dashboard(self.result)
        for stage in ["Awareness", "Interest", "Consideration",
                      "Intent", "Purchase", "Retention"]:
            self.assertIn(stage, text)

    def test_contains_channels_and_cohorts(self):
        text = render_dashboard(self.result)
        self.assertIn("Google Search", text)
        self.assertIn("2026-09", text)
        self.assertIn("Stalled leads: 1", text)

    def test_empty_dashboard(self):
        result = analyse(default_config(), [], date(2026, 9, 20))
        text = render_dashboard(result)
        self.assertIn("Total leads: 0", text)
        self.assertIn("No alerts", text)


class TestMarkdown(ReportTestCase):
    def test_headings_and_tables(self):
        text = render_markdown(self.result)
        self.assertIn("# Marketing Funnel Report", text)
        self.assertIn("## Funnel", text)
        self.assertIn("## Channels", text)
        self.assertIn("## Cohorts", text)
        self.assertIn("## Alerts", text)
        self.assertIn("| Purchase | 3 | 2 | 75.0% |", text)

    def test_money_and_bottleneck(self):
        text = render_markdown(self.result)
        self.assertIn("$1,800.00", text)
        self.assertIn("Purchase → Retention", text)
        self.assertIn("Referral", text)


class TestJson(ReportTestCase):
    def test_parses_and_matches(self):
        text = render_json(self.result)
        data = json.loads(text)
        self.assertEqual(data["total_leads"], 7)
        self.assertEqual(data["overall_conversion_pct"], 42.9)
        self.assertEqual(data["won_value_cents"], 180000)
        self.assertEqual(len(data["funnel"]), 6)
        self.assertEqual(len(data["channels"]), 3)

    def test_non_empty(self):
        self.assertTrue(len(render_json(self.result)) > 100)


class TestCsv(ReportTestCase):
    def test_headers_and_rows(self):
        text = render_csv(self.result)
        self.assertIn("stage,reached,current", text)
        self.assertIn("Awareness,7,1", text)
        self.assertIn("Purchase,3,2,75.0,1,25.0", text)
        self.assertIn("channel,leads,purchases", text)
        self.assertIn("Referral,2,2,100.0,130000,0,0,", text)
        self.assertIn("total_leads,7", text)

    def test_non_empty(self):
        self.assertTrue(len(render_csv(self.result)) > 100)


class TestHtml(ReportTestCase):
    def test_self_contained(self):
        text = render_html(self.result)
        self.assertIn("<!DOCTYPE html>", text)
        self.assertIn("<svg", text)
        self.assertIn("Funnel chart", text)
        # No external resources: no scripts, no src/href loads.
        # (The SVG xmlns is "http://www.w3.org/2000/svg" — a namespace
        # identifier, not a fetched resource.)
        self.assertNotIn("<script", text)
        self.assertNotIn(" src=", text)
        self.assertNotIn(" href=", text)
        self.assertNotIn("https://", text)

    def test_contains_numbers(self):
        text = render_html(self.result)
        self.assertIn("42.9%", text)
        self.assertIn("$1,800.00", text)
        self.assertIn("Referral", text)
        self.assertIn("2026-09", text)

    def test_svg_bar_per_stage(self):
        text = render_html(self.result)
        self.assertEqual(text.count("<rect"), 6)

    def test_escapes_channel_names(self):
        leads = fixture_seven_leads()
        leads[0]["channel"] = "<b>evil</b>"
        result = analyse(default_config(), leads, date(2026, 9, 20))
        text = render_html(result)
        self.assertNotIn("<b>evil</b>", text)
        self.assertIn("&lt;b&gt;evil&lt;/b&gt;", text)


if __name__ == "__main__":
    unittest.main()
