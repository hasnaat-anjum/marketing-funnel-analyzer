"""End-to-end CLI tests: init -> import -> move -> dashboard/report/export."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from funnel_analyzer.cli import main


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.leads_csv = os.path.join(self.tmp.name, "leads.csv")
        with open(self.leads_csv, "w", encoding="utf-8") as fh:
            fh.write(
                "lead_id,name,channel,stage,entered_date,value\n"
                "L-1,Ayesha,Google Search,Interest,2026-11-10,250\n"
                "L-2,Bilal,Facebook Ads,Awareness,2026-11-11,100\n"
                "L-3,Chen,Google Search,Purchase,2026-11-12,500\n"
            )

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.tmp.cleanup()

    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(argv)
        return code, buf.getvalue()

    def test_init_then_import_then_dashboard(self):
        code, out = self.run_cli(["init"])
        self.assertEqual(code, 0)
        self.assertIn("Initialised", out)
        code, out = self.run_cli(["import", self.leads_csv])
        self.assertEqual(code, 0)
        self.assertIn("Imported 3 lead(s)", out)
        code, out = self.run_cli(["dashboard", "--as-of", "2026-11-20"])
        self.assertEqual(code, 0)
        self.assertIn("Total leads: 3", out)
        self.assertIn("Google Search", out)

    def test_init_twice_fails(self):
        self.run_cli(["init"])
        code, _ = self.run_cli(["init"])
        self.assertEqual(code, 1)

    def test_import_missing_file(self):
        self.run_cli(["init"])
        code, _ = self.run_cli(["import", "nope.csv"])
        self.assertEqual(code, 1)

    def test_commands_without_store_fail(self):
        code, _ = self.run_cli(["dashboard"])
        self.assertEqual(code, 1)

    def test_add_and_move(self):
        self.run_cli(["init"])
        code, out = self.run_cli([
            "add", "--id", "L-9", "--name", "Dana",
            "--channel", "LinkedIn", "--stage", "Awareness",
            "--date", "2026-11-15", "--value", "300",
        ])
        self.assertEqual(code, 0)
        self.assertIn("Added lead L-9", out)
        code, out = self.run_cli(["move", "L-9", "Interest", "--date", "2026-11-18"])
        self.assertEqual(code, 0)
        self.assertIn("now in Interest", out)
        code, out = self.run_cli(["list", "--stage", "Interest"])
        self.assertEqual(code, 0)
        self.assertIn("L-9", out)

    def test_add_duplicate_fails(self):
        self.run_cli(["init"])
        self.run_cli(["add", "--id", "L-1"])
        code, _ = self.run_cli(["add", "--id", "L-1"])
        self.assertEqual(code, 1)

    def test_add_bad_stage_fails(self):
        self.run_cli(["init"])
        code, _ = self.run_cli(["add", "--id", "L-1", "--stage", "Bought"])
        self.assertEqual(code, 1)

    def test_move_unknown_stage_fails(self):
        self.run_cli(["init"])
        self.run_cli(["add", "--id", "L-1"])
        code, _ = self.run_cli(["move", "L-1", "Bought"])
        self.assertEqual(code, 1)

    def test_move_unknown_lead_fails(self):
        self.run_cli(["init"])
        code, _ = self.run_cli(["move", "L-404", "Interest"])
        self.assertEqual(code, 1)

    def test_list_filters(self):
        self.run_cli(["init"])
        self.run_cli(["import", self.leads_csv])
        _, out = self.run_cli(["list", "--channel", "Google Search"])
        self.assertIn("L-1", out)
        self.assertIn("L-3", out)
        self.assertNotIn("L-2", out)
        _, out = self.run_cli(["list", "--stage", "Purchase"])
        self.assertIn("L-3", out)
        self.assertNotIn("L-1", out)

    def test_report_all_formats(self):
        self.run_cli(["init"])
        self.run_cli(["import", self.leads_csv])
        for fmt in ["md", "json", "csv", "html"]:
            code, out = self.run_cli(
                ["report", "--format", fmt, "--as-of", "2026-11-20"]
            )
            self.assertEqual(code, 0, fmt)
            self.assertTrue(len(out) > 50, fmt)
        _, md = self.run_cli(["report", "--format", "md", "--as-of", "2026-11-20"])
        self.assertIn("# Marketing Funnel Report", md)
        _, js = self.run_cli(["report", "--format", "json", "--as-of", "2026-11-20"])
        self.assertEqual(json.loads(js)["total_leads"], 3)
        _, html = self.run_cli(["report", "--format", "html", "--as-of", "2026-11-20"])
        self.assertIn("<svg", html)

    def test_report_to_file(self):
        self.run_cli(["init"])
        self.run_cli(["import", self.leads_csv])
        code, out = self.run_cli(
            ["report", "--format", "md", "--output", "report.md",
             "--as-of", "2026-11-20"]
        )
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists("report.md"))
        with open("report.md", encoding="utf-8") as fh:
            self.assertIn("Marketing Funnel Report", fh.read())

    def test_alerts(self):
        self.run_cli(["init"])
        self.run_cli(["import", self.leads_csv])
        code, out = self.run_cli(["alerts", "--as-of", "2026-11-20"])
        self.assertEqual(code, 0)
        self.assertIn("drop-off", out)

    def test_channels_and_cohorts(self):
        self.run_cli(["init"])
        self.run_cli(["import", self.leads_csv])
        code, out = self.run_cli(["channels"])
        self.assertEqual(code, 0)
        self.assertIn("Google Search", out)
        code, out = self.run_cli(["cohorts"])
        self.assertEqual(code, 0)
        self.assertIn("2026-11", out)

    def test_config_show_and_set(self):
        self.run_cli(["init"])
        code, out = self.run_cli(["config", "show"])
        self.assertEqual(code, 0)
        self.assertIn("Awareness", out)
        self.assertIn("14 days", out)
        code, out = self.run_cli(["config", "set", "threshold", "21"])
        self.assertEqual(code, 0)
        _, out = self.run_cli(["config", "show"])
        self.assertIn("21 days", out)

    def test_config_set_spend(self):
        self.run_cli(["init"])
        code, out = self.run_cli(
            ["config", "set", "spend", "Google Search", "1200"]
        )
        self.assertEqual(code, 0)
        self.assertIn("$1,200.00", out)
        _, out = self.run_cli(["config", "show"])
        self.assertIn("Google Search: $1,200.00", out)

    def test_config_set_stages(self):
        self.run_cli(["init"])
        code, _ = self.run_cli(
            ["config", "set", "stages", "Seen,Clicked,Bought"]
        )
        self.assertEqual(code, 0)
        _, out = self.run_cli(["config", "show"])
        self.assertIn("Seen, Clicked, Bought", out)

    def test_config_bad_threshold(self):
        self.run_cli(["init"])
        code, _ = self.run_cli(["config", "set", "threshold", "abc"])
        self.assertEqual(code, 1)

    def test_config_bad_stages(self):
        self.run_cli(["init"])
        code, _ = self.run_cli(["config", "set", "stages", "OnlyOne"])
        self.assertEqual(code, 1)

    def test_import_spend_csv(self):
        self.run_cli(["init"])
        spend_csv = os.path.join(self.tmp.name, "spend.csv")
        with open(spend_csv, "w", encoding="utf-8") as fh:
            fh.write("channel,amount\nGoogle Search,1200\n")
        code, out = self.run_cli(["import-spend", spend_csv])
        self.assertEqual(code, 0)
        self.assertIn("$1,200.00", out)

    def test_export_csv_and_json(self):
        self.run_cli(["init"])
        self.run_cli(["import", self.leads_csv])
        code, out = self.run_cli(["export", "--output", "out.csv"])
        self.assertEqual(code, 0)
        self.assertIn("Exported 3 lead(s)", out)
        with open("out.csv", encoding="utf-8") as fh:
            content = fh.read()
        self.assertIn("L-1", content)
        self.assertIn("lead_id,name,email", content)
        code, _ = self.run_cli(
            ["export", "--format", "json", "--output", "out.json"]
        )
        self.assertEqual(code, 0)
        with open("out.json", encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(len(data), 3)

    def test_version_flag(self):
        with self.assertRaises(SystemExit) as ctx:
            main(["--version"])
        self.assertEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
