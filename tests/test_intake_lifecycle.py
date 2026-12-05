"""DAT 01-08 & INS 05 controlled intake, idempotency, tombstones, and automatic report invalidation tests."""
import tempfile
import unittest
from pathlib import Path

from voc.store import VocStore


class IntakeLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "lifecycle.db"
        self.config_dir = Path(self.tmp.name) / "configs"
        self.config_dir.mkdir(parents=True, exist_ok=True)
        src_configs = Path(__file__).resolve().parents[1] / "configs"
        for fname in ("priority_keywords.csv", "taxonomy_v0.1.csv"):
            (self.config_dir / fname).write_text((src_configs / fname).read_text(encoding="utf-8"), encoding="utf-8")
        self.store = VocStore(db_path=self.db_path, config_dir=self.config_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_cross_batch_idempotency_and_late_file_version_protection(self):
        # First load of sample CSVs
        res1 = self.store.load_sample_data(actor="admin")
        first_accepted = sum(b["manifest"]["accepted"] for b in res1)
        self.assertGreater(first_accepted, 0)

        # Second identical load MUST be 100% idempotent (0 new accepted rows, all counted as duplicate_retries)
        res2 = self.store.load_sample_data(actor="admin")
        second_accepted = sum(b["manifest"]["accepted"] for b in res2)
        second_dups = sum(b["manifest"]["cross_batch_duplicates"] for b in res2)
        self.assertEqual(second_accepted, 0)
        self.assertEqual(second_dups, first_accepted)

        # Ingest v2 of a record, then try late-arriving v1 -> v1 MUST be quarantined, never overwrite v2
        self.store.ingest_single_feedback(
            {"record_id": "REC-VER", "record_version": "2", "customer_key": "C1", "text": "Bản v2 mới nhất: báo giá rõ ràng."},
            actor="admin",
        )
        late = self.store.ingest_single_feedback(
            {"record_id": "REC-VER", "record_version": "1", "customer_key": "C1", "text": "Bản v1 trễ: báo giá thiếu."},
            actor="admin",
        )
        self.assertEqual(late["manifest"]["accepted"], 0)
        self.assertEqual(late["manifest"]["quarantined"], 1)
        self.assertEqual(late["manifest"]["reasons"].get("stale_version_late_file"), 1)

        items = [i for i in self.store.list_items(status="accepted", role="admin") if i["record_id"] == "REC-VER"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["record_version"], "2")

    def test_extended_columns_quoted_history_stale_and_oversized_priority_scan(self):
        # Quoted history stripping + extended metadata persistence + stale detection (>2 business days)
        res = self.store.ingest_single_feedback(
            {
                "schema": "curated_correspondence",
                "record_id": "REC-EMAIL-1",
                "record_version": "1",
                "customer_key": "C-EMAIL",
                "extraction_time": "2026-11-02T08:00:00",
                "thread_id": "TH-100",
                "audience": "sales",
                "is_forwarded": "true",
                "text": "Báo giá rõ ràng.\n--- Original Message ---\nNội dung trích dẫn cũ từ tuần trước.",
            },
            actor="admin",
        )
        item = res["created_items"][0]
        self.assertEqual(item["thread_id"], "TH-100")
        self.assertEqual(item["is_forwarded"], "true")
        self.assertTrue(item["is_stale"])
        self.assertNotIn("Original Message", item["text"])

        # Original raw text MUST remain intact in append-only raw_records
        with self.store._connect() as conn:
            raw = conn.execute("SELECT raw_text, excluded_text FROM raw_records WHERE record_id = 'REC-EMAIL-1'").fetchone()
        self.assertIn("Original Message", raw["raw_text"])
        self.assertIn("Original Message", raw["excluded_text"])

        # Oversized text (>8000 chars) quarantined without truncation AND still scanned for priority flags (DAT 03)
        big_text = ("Báo cáo kỹ thuật định kỳ. " * 350) + "Motor bốc khói và quá nhiệt nghiêm trọng."
        self.assertGreater(len(big_text), 8000)
        q_res = self.store.ingest_single_feedback(
            {"record_id": "REC-BIG-SAFE", "customer_key": "C-BIG", "text": big_text},
            actor="admin",
        )
        q_item = q_res["created_items"][0]
        self.assertEqual(q_item["status"], "quarantined")
        self.assertEqual(q_item["quarantine_reason"], "oversized_text")
        self.assertEqual(len(q_item["text"]), len(big_text))  # never truncated
        self.assertGreaterEqual(len(q_item["priority_flags"]), 2)  # P05 + P08 retained!

    def test_tombstones_source_correction_and_automatic_report_invalidation(self):
        self.store.ingest_single_feedback(
            {"record_id": "REC-T1", "record_version": "1", "customer_key": "C1", "text": "Báo giá rõ ràng."},
            actor="admin",
        )
        rep = self.store.create_report("Báo cáo Q4", notes="Draft", role="admin")
        # Illegal state jump draft -> approved MUST fail (INS 05)
        with self.assertRaises(ValueError):
            self.store.update_report_status(rep["id"], "approved", role="admin")

        # Valid transitions draft -> under_review -> approved
        self.store.update_report_status(rep["id"], "under_review", role="admin")
        approved = self.store.update_report_status(rep["id"], "approved", role="admin")
        self.assertEqual(approved["status"], "approved")

        # Applying tombstone automatically supersedes approved report and hides deleted record (DAT 08 / INS 05)
        tomb = self.store.apply_tombstones(["REC-T1"], reason="Khách yêu cầu xóa dữ liệu", actor="admin")
        self.assertEqual(tomb["deleted_items"], 1)
        self.assertIn(rep["id"], tomb["superseded_reports"])

        reports = self.store.list_reports(role="admin")
        self.assertEqual(reports[0]["status"], "superseded")
        self.assertIn("DELETION_TOMBSTONE", reports[0]["superseded_reason"])

        # Re-ingesting tombstoned record_id MUST be blocked into quarantine
        re_res = self.store.ingest_single_feedback(
            {"record_id": "REC-T1", "record_version": "2", "customer_key": "C1", "text": "Thử nạp lại."},
            actor="admin",
        )
        self.assertEqual(re_res["manifest"]["accepted"], 0)
        self.assertEqual(re_res["manifest"]["reasons"].get("tombstoned_record"), 1)

        # Illegal transition superseded -> approved MUST fail
        with self.assertRaises(ValueError):
            self.store.update_report_status(rep["id"], "approved", role="admin")

    def test_label_override_and_newer_version_supersede_active_reports(self):
        ing = self.store.ingest_single_feedback(
            {"record_id": "REC-U1", "record_version": "1", "customer_key": "C1", "text": "Phản hồi chậm."},
            actor="admin",
        )
        item_id = ing["created_items"][0]["id"]
        rep1 = self.store.create_report("Report 1", role="admin")
        self.store.update_report_status(rep1["id"], "under_review", role="admin")
        self.store.update_report_status(rep1["id"], "approved", role="admin")

        # Reviewer overrides theme -> rep1 MUST become superseded
        self.store.update_themes(item_id, ["response_time", "delivery_communication"], reason="Bổ sung chủ đề", role="reviewer", actor_username="reviewer")
        r1 = next(r for r in self.store.list_reports(role="admin") if r["id"] == rep1["id"])
        self.assertEqual(r1["status"], "superseded")
        self.assertIn("LABEL_OVERRIDE", r1["superseded_reason"])

        # Create rep2, then ingest newer record_version=2 -> rep2 MUST become superseded via SOURCE_CORRECTION
        rep2 = self.store.create_report("Report 2", role="admin")
        self.store.ingest_single_feedback(
            {"record_id": "REC-U1", "record_version": "2", "customer_key": "C1", "text": "Phản hồi đã cải thiện nhanh hơn."},
            actor="admin",
        )
        r2 = next(r for r in self.store.list_reports(role="admin") if r["id"] == rep2["id"])
        self.assertEqual(r2["status"], "superseded")
        self.assertIn("SOURCE_CORRECTION", r2["superseded_reason"])


if __name__ == "__main__":
    unittest.main()
