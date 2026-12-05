"""Package 1 tests: DAT 05 grouping/reversal, ANL 06 period trends & series breaks, ANL 07 CSAT."""
import tempfile
import unittest
from pathlib import Path

from voc.counting import compute_period_trends, csat
from voc.store import VocStore


class GroupingTrendsCsatTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "pkg1.db"
        self.config_dir = Path(self.tmp.name) / "configs"
        self.config_dir.mkdir(parents=True, exist_ok=True)
        src_configs = Path(__file__).resolve().parents[1] / "configs"
        for fname in ("priority_keywords.csv", "taxonomy_v0.1.csv"):
            (self.config_dir / fname).write_text((src_configs / fname).read_text(encoding="utf-8"), encoding="utf-8")
        self.store = VocStore(db_path=self.db_path, config_dir=self.config_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_anl07_csat_formula_strict_scale_and_no_sentiment_derivation(self):
        # 1-5 scale: 4 and 5 are satisfied -> 3/5 = 60.0%
        res = csat(["5", "4", "4", "3", "1", ""], scale="1-5")
        self.assertEqual(res["score_pct"], 60.0)
        self.assertEqual(res["satisfied"], 3)
        self.assertEqual(res["eligible"], 5)
        self.assertEqual(res["missing"], 1)

        # Incompatible scales are excluded, never mixed
        mixed = csat(
            [
                {"rating": "5", "rating_scale": "1-5"},
                {"rating": "9", "rating_scale": "0-10"},
                {"rating": "2", "rating_scale": "1-5"},
            ],
            scale="1-5",
        )
        self.assertEqual(mixed["eligible"], 2)
        self.assertEqual(mixed["incompatible_excluded"], 1)
        self.assertEqual(mixed["score_pct"], 50.0)

        # No ratings -> None (never inferred from sentiment)
        self.assertIsNone(csat(["", None, "abc"], scale="1-5"))

        # End-to-end in VocStore: 1-5 survey computes CSAT while 0-10 survey computes NPS separately
        self.store.ingest_single_feedback(
            {"schema": "survey_response", "record_id": "CSAT-1", "customer_key": "C1", "rating": "5", "rating_scale": "1-5", "text": "Rất tốt"},
            actor="admin",
        )
        self.store.ingest_single_feedback(
            {"schema": "survey_response", "record_id": "CSAT-2", "customer_key": "C2", "rating": "3", "rating_scale": "1-5", "text": "Bình thường"},
            actor="admin",
        )
        self.store.ingest_single_feedback(
            {"schema": "survey_response", "record_id": "NPS-1", "customer_key": "C3", "rating": "10", "rating_scale": "0-10", "text": ""},
            actor="admin",
        )
        summary = self.store.get_summary(role="admin", view_mode="internal")
        self.assertEqual(summary["csat"]["score_pct"], 50.0)
        self.assertEqual(summary["nps"], 100.0)

    def test_anl06_period_trends_series_break_and_sec04_masking(self):
        # Month 1 (2026-10): 6 customers across email + service_desk (k >= 5)
        for i in range(6):
            self.store.ingest_single_feedback(
                {
                    "schema": "service_case_feedback",
                    "record_id": f"M1-{i}",
                    "customer_key": f"CM1-{i}",
                    "case_key": f"K1-{i}",
                    "channel": "email" if i < 3 else "service_desk",
                    "event_time": f"2026-10-0{i + 1}T09:00:00",
                    "text": "Báo giá rõ ràng.",
                },
                actor="admin",
            )
        # Month 2 (2026-11): 6 DIFFERENT customers (sym diff = 12 >= 5), ONLY email channel -> SERIES BREAK!
        for i in range(6):
            self.store.ingest_single_feedback(
                {
                    "schema": "service_case_feedback",
                    "record_id": f"M2-{i}",
                    "customer_key": f"CM2-{i}",
                    "case_key": f"K2-{i}",
                    "channel": "email",
                    "event_time": f"2026-11-0{i + 1}T09:00:00",
                    "text": "Giao hàng trễ.",
                },
                actor="admin",
            )
        # 1 item with unknown event_time -> MUST be excluded from trends with count=1
        self.store.ingest_single_feedback(
            {
                "schema": "service_case_feedback",
                "record_id": "UNK-1",
                "customer_key": "C-UNK",
                "event_time": "",
                "text": "Phản hồi chậm.",
            },
            actor="admin",
        )

        summary = self.store.get_summary(role="analyst", view_mode="shared")
        trends = summary["trends"]
        self.assertEqual(trends["period_count"], 2)
        self.assertEqual(trends["unknown_date_excluded"], 1)
        self.assertTrue(trends["has_series_break"])
        nov = trends["series"][1]
        self.assertTrue(nov["series_break"])
        self.assertFalse(nov["comparable_to_prev"])
        self.assertIsNone(nov["delta_pct"])
        self.assertIn("missing_channels:service_desk", nov["series_break_reasons"])

        # Add Month 3 (2026-12) with ONLY 2 customers -> SEC 04 server-side MUST strip Month 3 counts to None for analyst!
        for i in range(2):
            self.store.ingest_single_feedback(
                {
                    "schema": "service_case_feedback",
                    "record_id": f"M3-{i}",
                    "customer_key": f"CM3-{i}",
                    "channel": "email",
                    "event_time": f"2026-12-0{i + 1}T09:00:00",
                    "text": "Báo giá rõ ràng.",
                },
                actor="admin",
            )
        s_analyst = self.store.get_summary(role="analyst", view_mode="shared")
        dec = s_analyst["trends"]["series"][2]
        self.assertTrue(dec["suppressed"])
        self.assertIsNone(dec["items"])
        self.assertIsNone(dec["known_customers"])

    def test_dat05_suggest_create_reverse_group_and_invalidate_reports(self):
        r1 = self.store.ingest_single_feedback(
            {
                "schema": "curated_correspondence",
                "record_id": "FWD-1",
                "customer_key": "C1",
                "case_key": "CASE-1",
                "thread_id": "TH-99",
                "is_forwarded": "false",
                "text": "Khách phản ánh lịch giao hàng bị trễ 3 ngày không ai báo trước.",
            },
            actor="admin",
        )
        r2 = self.store.ingest_single_feedback(
            {
                "schema": "curated_correspondence",
                "record_id": "FWD-2",
                "customer_key": "C1",
                "case_key": "CASE-1",
                "thread_id": "TH-99",
                "is_forwarded": "true",
                "text": "Fwd: Khách phản ánh lịch giao hàng bị trễ 3 ngày không ai báo trước.",
            },
            actor="admin",
        )
        id1 = r1["created_items"][0]["id"]
        id2 = r2["created_items"][0]["id"]

        suggestions = self.store.suggest_duplicate_groups(role="admin")
        self.assertEqual(len(suggestions), 1)
        self.assertEqual(suggestions[0]["suggested_type"], "forwarded_duplicate")
        self.assertEqual(set(suggestions[0]["member_item_ids"]), {id1, id2})

        # Create approved report first
        rep = self.store.create_report("Pre-group Report", role="admin")
        self.store.update_report_status(rep["id"], "under_review", role="admin")
        self.store.update_report_status(rep["id"], "approved", role="admin")

        # Reviewer confirms grouping -> members preserved & approved report auto-superseded!
        grp = self.store.create_group(
            [id1, id2],
            group_type="forwarded_duplicate",
            reason="Cùng email chuyển tiếp trong thread TH-99",
            actor="reviewer",
            role="reviewer",
        )
        self.assertEqual(grp["status"], "active")
        self.assertEqual(set(grp["member_item_ids"]), {id1, id2})

        rep_after_grp = next(r for r in self.store.list_reports(role="admin") if r["id"] == rep["id"])
        self.assertEqual(rep_after_grp["status"], "superseded")
        self.assertIn("GROUPING_CHANGE", rep_after_grp["superseded_reason"])

        # Reverse grouping -> preserved in history, status='reversed'
        rev = self.store.reverse_group(grp["group_id"], reason="Xác minh lại là 2 lần tái diễn riêng", actor="reviewer", role="reviewer")
        self.assertEqual(rev["status"], "reversed")
        self.assertEqual(set(rev["member_item_ids"]), {id1, id2})
        self.assertEqual(len(self.store.list_groups(include_reversed=False)), 0)
        self.assertEqual(len(self.store.list_groups(include_reversed=True)), 1)


if __name__ == "__main__":
    unittest.main()
