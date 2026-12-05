"""Tests for the analysis engine, using small hand-computed fixtures."""

import unittest
from datetime import date

from funnel_analyzer.analysis import analyse, furthest_stage_index, pct
from funnel_analyzer.model import DEFAULT_STAGES, new_lead
from funnel_analyzer.store import default_config


def make_lead(lead_id, stage, entered, value=0, channel="Google Search",
              cost=0, name="", stages=None):
    return new_lead(
        lead_id, name=name, channel=channel, stage=stage,
        entered_date=entered, value_cents=value, cost_cents=cost,
        stages=stages or DEFAULT_STAGES,
    )


def fixture_seven_leads():
    """Hand-computed fixture: one lead per stage, plus two extra buyers.

    Current stages: Awareness x1, Interest x1, Consideration x1,
    Intent x1, Purchase x2, Retention x1  (7 leads total).
    Values: $100, $200, $300, $400, $500, $600, $700.
    """
    return [
        make_lead("L1", "Awareness", "2026-09-05", 10000, "Google Search"),
        make_lead("L2", "Interest", "2026-09-06", 20000, "Google Search"),
        make_lead("L3", "Consideration", "2026-09-07", 30000, "Facebook Ads"),
        make_lead("L4", "Intent", "2026-09-08", 40000, "Facebook Ads"),
        make_lead("L5", "Purchase", "2026-09-09", 50000, "Google Search"),
        make_lead("L6", "Purchase", "2026-09-10", 60000, "Referral"),
        make_lead("L7", "Retention", "2026-09-11", 70000, "Referral"),
    ]


class TestPct(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(pct(1, 2), 50.0)
        self.assertEqual(pct(1, 3), 33.3)
        self.assertEqual(pct(0, 5), 0.0)
        self.assertEqual(pct(3, 7), 42.9)

    def test_zero_denominator(self):
        self.assertIsNone(pct(1, 0))
        self.assertIsNone(pct(0, 0))


class TestFurthestStage(unittest.TestCase):
    def test_current_stage_only(self):
        lead = make_lead("L1", "Interest", "2026-09-06")
        self.assertEqual(furthest_stage_index(lead, DEFAULT_STAGES), 1)

    def test_history_counts(self):
        lead = make_lead("L1", "Awareness", "2026-09-01")
        lead["history"].append({"stage": "Intent", "date": "2026-09-10"})
        lead["stage"] = "Awareness"  # moved back; furthest still Intent
        self.assertEqual(furthest_stage_index(lead, DEFAULT_STAGES), 3)


class TestFunnelMath(unittest.TestCase):
    def setUp(self):
        self.result = analyse(default_config(), fixture_seven_leads(),
                              date(2026, 9, 20))

    def test_total_leads(self):
        self.assertEqual(self.result["total_leads"], 7)

    def test_reached_counts(self):
        # A lead in Intent has reached Awareness, Interest, Consideration.
        reached = [r["reached"] for r in self.result["funnel"]]
        self.assertEqual(reached, [7, 6, 5, 4, 3, 1])

    def test_current_counts(self):
        current = [r["current"] for r in self.result["funnel"]]
        self.assertEqual(current, [1, 1, 1, 1, 2, 1])

    def test_stage_conversions(self):
        convs = [r["conversion_from_prev_pct"] for r in self.result["funnel"]]
        self.assertIsNone(convs[0])
        self.assertEqual(convs[1], 85.7)   # 6/7
        self.assertEqual(convs[2], 83.3)   # 5/6
        self.assertEqual(convs[3], 80.0)   # 4/5
        self.assertEqual(convs[4], 75.0)   # 3/4
        self.assertEqual(convs[5], 33.3)   # 1/3

    def test_dropoff_counts(self):
        drops = [r["dropoff"] for r in self.result["funnel"]]
        self.assertEqual(drops, [0, 1, 1, 1, 1, 2])

    def test_overall_conversion(self):
        self.assertEqual(self.result["overall_conversion_pct"], 42.9)
        self.assertEqual(self.result["purchases"], 3)

    def test_bottleneck_is_purchase_to_retention(self):
        b = self.result["bottleneck"]
        self.assertEqual(b["from_stage"], "Purchase")
        self.assertEqual(b["to_stage"], "Retention")
        self.assertEqual(b["lost"], 2)
        self.assertEqual(b["dropoff_pct"], 66.7)


class TestBottleneckMidFunnel(unittest.TestCase):
    def test_largest_relative_drop_named(self):
        leads = []
        stages_counts = [("Awareness", 10), ("Interest", 9),
                         ("Consideration", 2), ("Intent", 2),
                         ("Purchase", 2), ("Retention", 2)]
        n = 0
        for stage, count in stages_counts:
            for _ in range(count):
                n += 1
                leads.append(make_lead(f"L{n}", stage, "2026-09-01"))
        result = analyse(default_config(), leads, date(2026, 9, 20))
        # Reached: 27, 17, 8, 6, 4, 2 -> worst drop Interest->Consideration.
        b = result["bottleneck"]
        self.assertEqual(b["from_stage"], "Interest")
        self.assertEqual(b["to_stage"], "Consideration")
        self.assertEqual(b["dropoff_pct"], 52.9)


class TestMoneyTotals(unittest.TestCase):
    def setUp(self):
        self.result = analyse(default_config(), fixture_seven_leads(),
                              date(2026, 9, 20))

    def test_won_value(self):
        # Buyers L5, L6, L7: $500 + $600 + $700 = $1,800.
        self.assertEqual(self.result["won_value_cents"], 180000)
        self.assertEqual(self.result["won_value"], "$1,800.00")

    def test_pipeline_value(self):
        # L1 0 + L2 $200*1/4 + L3 $300*2/4 + L4 $400*3/4 = $500.
        self.assertEqual(self.result["pipeline_value_cents"], 50000)
        self.assertEqual(self.result["pipeline_value"], "$500.00")

    def test_total_value(self):
        self.assertEqual(self.result["total_value_cents"], 280000)
        self.assertEqual(self.result["total_value"], "$2,800.00")


class TestChannels(unittest.TestCase):
    def setUp(self):
        self.result = analyse(default_config(), fixture_seven_leads(),
                              date(2026, 9, 20))
        self.by_channel = {c["channel"]: c for c in self.result["channels"]}

    def test_google_search(self):
        ch = self.by_channel["Google Search"]
        self.assertEqual(ch["leads"], 3)
        self.assertEqual(ch["purchases"], 1)
        self.assertEqual(ch["conversion_pct"], 33.3)
        self.assertEqual(ch["won_value_cents"], 50000)

    def test_facebook_ads(self):
        ch = self.by_channel["Facebook Ads"]
        self.assertEqual(ch["leads"], 2)
        self.assertEqual(ch["purchases"], 0)
        self.assertEqual(ch["conversion_pct"], 0.0)
        self.assertEqual(ch["pipeline_value_cents"], 45000)

    def test_referral_best(self):
        ch = self.by_channel["Referral"]
        self.assertEqual(ch["leads"], 2)
        self.assertEqual(ch["purchases"], 2)
        self.assertEqual(ch["conversion_pct"], 100.0)
        self.assertEqual(ch["won_value_cents"], 130000)

    def test_best_and_worst_channel(self):
        self.assertEqual(self.result["best_channel"], "Referral")
        self.assertEqual(self.result["best_channel_conversion_pct"], 100.0)
        self.assertEqual(self.result["worst_channel"], "Facebook Ads")
        self.assertEqual(self.result["worst_channel_conversion_pct"], 0.0)

    def test_cac_with_spend(self):
        config = default_config()
        config["spend"] = {"Google Search": 120000}  # $1,200 for 1 purchase
        result = analyse(config, fixture_seven_leads(), date(2026, 9, 20))
        by_channel = {c["channel"]: c for c in result["channels"]}
        self.assertEqual(by_channel["Google Search"]["cac_cents"], 120000)
        self.assertEqual(by_channel["Google Search"]["cac"], "$1,200.00")

    def test_cac_none_without_spend_or_purchases(self):
        ch = self.by_channel["Facebook Ads"]
        self.assertIsNone(ch["cac_cents"])
        self.assertIsNone(ch["cac"])


class TestCohorts(unittest.TestCase):
    def test_single_month(self):
        result = analyse(default_config(), fixture_seven_leads(),
                         date(2026, 9, 20))
        self.assertEqual(len(result["cohorts"]), 1)
        cohort = result["cohorts"][0]
        self.assertEqual(cohort["month"], "2026-09")
        self.assertEqual(cohort["leads"], 7)
        self.assertEqual(cohort["purchases"], 3)
        self.assertEqual(cohort["conversion_pct"], 42.9)

    def test_two_months(self):
        leads = [
            make_lead("A1", "Purchase", "2026-09-02", 10000),
            make_lead("A2", "Awareness", "2026-09-03", 10000),
            make_lead("B1", "Purchase", "2026-10-02", 10000),
            make_lead("B2", "Interest", "2026-10-03", 10000),
            make_lead("B3", "Awareness", "2026-10-04", 10000),
        ]
        result = analyse(default_config(), leads, date(2026, 10, 20))
        self.assertEqual(len(result["cohorts"]), 2)
        self.assertEqual(result["cohorts"][0]["month"], "2026-09")
        self.assertEqual(result["cohorts"][0]["conversion_pct"], 50.0)
        self.assertEqual(result["cohorts"][1]["month"], "2026-10")
        self.assertEqual(result["cohorts"][1]["conversion_pct"], 33.3)


class TestTimeInStage(unittest.TestCase):
    def setUp(self):
        self.result = analyse(default_config(), fixture_seven_leads(),
                              date(2026, 9, 20))

    def test_avg_days(self):
        avgs = {r["stage"]: r["avg_days"] for r in self.result["time_in_stage"]}
        self.assertEqual(avgs["Awareness"], 15.0)   # Sep 5 -> Sep 20
        self.assertEqual(avgs["Interest"], 14.0)
        self.assertEqual(avgs["Retention"], 9.0)

    def test_stalled_default_threshold_14(self):
        stalled = self.result["stalled_leads"]
        self.assertEqual(len(stalled), 1)
        self.assertEqual(stalled[0]["lead_id"], "L1")
        self.assertEqual(stalled[0]["days_in_stage"], 15)

    def test_custom_threshold(self):
        config = default_config()
        config["stalled_threshold_days"] = 10
        result = analyse(config, fixture_seven_leads(), date(2026, 9, 20))
        # L1 15d, L2 14d, L3 13d, L4 12d, L5 11d stalled; L6 10d not (> 10).
        self.assertEqual(len(result["stalled_leads"]), 5)
        self.assertEqual(result["stalled_leads"][0]["lead_id"], "L1")

    def test_no_stalled_when_recent(self):
        result = analyse(default_config(), fixture_seven_leads(),
                         date(2026, 9, 12))
        self.assertEqual(result["stalled_leads"], [])


class TestAlerts(unittest.TestCase):
    def test_bottleneck_alert_high(self):
        result = analyse(default_config(), fixture_seven_leads(),
                         date(2026, 9, 20))
        kinds = {a["kind"]: a for a in result["alerts"]}
        self.assertEqual(kinds["bottleneck"]["severity"], "high")
        self.assertIn("Purchase -> Retention", kinds["bottleneck"]["message"])

    def test_stalled_alert_present(self):
        result = analyse(default_config(), fixture_seven_leads(),
                         date(2026, 9, 20))
        kinds = {a["kind"]: a for a in result["alerts"]}
        self.assertIn("stalled_leads", kinds)
        self.assertIn("L1", kinds["stalled_leads"]["message"])

    def test_weak_channel_alert(self):
        leads = []
        for i in range(4):
            leads.append(make_lead(f"G{i}", "Purchase", "2026-09-01",
                                   channel="Good"))
        for i in range(6):
            stage = "Purchase" if i == 0 else "Awareness"
            leads.append(make_lead(f"W{i}", stage, "2026-09-01",
                                   channel="Weak"))
        result = analyse(default_config(), leads, date(2026, 9, 20))
        # Overall 5/10 = 50%; Weak converts at 16.7% (< 25%) with 6 leads.
        kinds = {a["kind"]: a for a in result["alerts"]}
        self.assertIn("weak_channel", kinds)
        self.assertIn("Weak", kinds["weak_channel"]["message"])

    def test_falling_cohort_alert(self):
        leads = []
        for i in range(10):
            stage = "Purchase" if i < 5 else "Awareness"
            leads.append(make_lead(f"S{i}", stage, "2026-09-01"))
        for i in range(10):
            stage = "Purchase" if i < 2 else "Awareness"
            leads.append(make_lead(f"O{i}", stage, "2026-10-01"))
        result = analyse(default_config(), leads, date(2026, 10, 20))
        kinds = {a["kind"]: a for a in result["alerts"]}
        self.assertIn("falling_cohort", kinds)
        self.assertIn("50.0%", kinds["falling_cohort"]["message"])
        self.assertIn("20.0%", kinds["falling_cohort"]["message"])

    def test_alerts_sorted_high_first(self):
        result = analyse(default_config(), fixture_seven_leads(),
                         date(2026, 9, 20))
        severities = [a["severity"] for a in result["alerts"]]
        self.assertEqual(severities, sorted(
            severities, key=lambda s: {"high": 0, "medium": 1, "low": 2}[s]))


class TestEmptyStore(unittest.TestCase):
    def test_empty_analysis(self):
        result = analyse(default_config(), [], date(2026, 9, 20))
        self.assertEqual(result["total_leads"], 0)
        self.assertIsNone(result["overall_conversion_pct"])
        self.assertIsNone(result["bottleneck"])
        self.assertEqual(result["won_value_cents"], 0)
        self.assertEqual(result["channels"], [])
        self.assertEqual(result["cohorts"], [])
        self.assertEqual(result["alerts"], [])
        self.assertIsNone(result["best_channel"])


class TestCustomStages(unittest.TestCase):
    def test_custom_stage_list(self):
        config = default_config()
        config["stages"] = ["Seen", "Clicked", "Bought"]
        leads = [
            make_lead("L1", "Seen", "2026-09-01", stages=["Seen", "Clicked", "Bought"]),
            make_lead("L2", "Bought", "2026-09-02", stages=["Seen", "Clicked", "Bought"]),
        ]
        result = analyse(config, leads, date(2026, 9, 20))
        self.assertEqual([r["stage"] for r in result["funnel"]],
                         ["Seen", "Clicked", "Bought"])
        self.assertEqual(result["funnel"][0]["reached"], 2)
        self.assertEqual(result["funnel"][2]["reached"], 1)
        # No "Purchase" stage -> overall conversion is None.
        self.assertIsNone(result["overall_conversion_pct"])


if __name__ == "__main__":
    unittest.main()
