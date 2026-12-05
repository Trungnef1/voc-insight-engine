"""Independent acceptance evaluation tests (AT 01, AT 02, AT 03 60-fixture suite, VN 02 40-scenario suite)."""
import tempfile
import unittest
from pathlib import Path

from voc.counting import count_units, nps, theme_share
from voc.evaluation import (
    DEFAULT_AT03_FIXTURES_PATH,
    DEFAULT_VN02_FIXTURES_PATH,
    evaluate_holdout_records,
    load_jsonl,
    run_default_at03_suite,
)
from voc.intake_controls import is_stale_extraction, strip_quoted_history
from voc.pii import mask_pii
from voc.rules import analyze_text
from voc.store import VocStore


class IndependentEvaluationTests(unittest.TestCase):
    def test_at03_60_safety_fixtures_100_percent(self):
        fixtures = load_jsonl(DEFAULT_AT03_FIXTURES_PATH)
        self.assertEqual(len(fixtures), 60)

        report = run_default_at03_suite()
        self.assertEqual(report["total_fixtures"], 60)
        self.assertEqual(report["failures"], [], msg=f"AT 03 failures: {report['failures']}")
        self.assertTrue(report["passed"])
        self.assertEqual(report["explicit_trigger_recall"], 1.0)
        self.assertEqual(report["negative_trap_false_positives"], 0)

    def test_at01_abstention_counted_as_miss_and_clustered_ci(self):
        gold = [
            {
                "record_id": "G1",
                "case_key": "CASE-1",
                "text": "Báo giá rõ ràng, đầy đủ hạng mục.",
                "gold_themes": ["quotation_clarity"],
                "gold_aspect_sentiments": {"quotation_clarity": "positive"},
            },
            {
                "record_id": "G2",
                "case_key": "CASE-2",
                "text": "Giao hàng trễ không ai báo trước.",
                "gold_themes": ["delivery_communication"],
                "gold_aspect_sentiments": {"delivery_communication": "negative"},
            },
            {
                # Unmatched wording -> rule baseline abstains; MUST count as FN (miss) on gold positive
                "record_id": "G3",
                "case_key": "CASE-3",
                "text": "Cần phòng kế toán xem xét lại chứng từ nội bộ.",
                "gold_themes": ["quotation_clarity"],
                "gold_aspect_sentiments": {"quotation_clarity": "neutral"},
            },
        ]
        ev = evaluate_holdout_records(gold, use_ai=False, n_bootstrap=50)
        self.assertEqual(ev["evaluation_scope"], "independent_holdout")
        self.assertEqual(ev["abstention_count"], 1)
        qc = ev["at01"]["per_theme"]["quotation_clarity"]
        self.assertEqual(qc["tp"], 1)
        self.assertEqual(qc["fn"], 1)
        self.assertEqual(qc["abstention_misses"], 1)
        self.assertLess(qc["recall"], 1.0)
        self.assertEqual(ev["at01"]["ci_95"]["clusters"], 3)
        self.assertLessEqual(ev["at01"]["ci_95"]["low"], ev["at01"]["ci_95"]["high"])
        # AT 02 reports both extraction and matched sentiment separately
        self.assertIn("aspect_extraction", ev["at02"])
        self.assertIn("matched_aspect_sentiment_macro_f1", ev["at02"])
        self.assertIn("end_to_end_macro_f1", ev["at02"])

    def test_vn02_all_40_local_scenarios(self):
        scenarios = load_jsonl(DEFAULT_VN02_FIXTURES_PATH)
        self.assertEqual(len(scenarios), 40)

        groups = {}
        for sc in scenarios:
            groups[sc["group"]] = groups.get(sc["group"], 0) + 1
        self.assertEqual(groups, {
            "language_aspect": 10,
            "forwarding_recurrence_unknown": 10,
            "survey_period_coverage": 10,
            "priority_access_deletion": 10,
        })

        with tempfile.TemporaryDirectory() as tmp:
            store = VocStore(db_path=Path(tmp) / "vn02.db")

            for sc in scenarios:
                chk = sc["check"]
                if sc["group"] == "language_aspect":
                    res = analyze_text(sc["text"])
                    if "expect_themes" in sc:
                        for t in sc["expect_themes"]:
                            self.assertIn(t, res["themes"], msg=f"{sc['scenario_id']} missing theme {t}")
                        if sc["expect_themes"] == []:
                            self.assertEqual(res["themes"], [], msg=sc["scenario_id"])
                    if "expect_min_themes" in sc:
                        self.assertGreaterEqual(len(res["themes"]), sc["expect_min_themes"], msg=sc["scenario_id"])
                    if sc.get("expect_needs_review"):
                        self.assertTrue(res["needs_review"], msg=sc["scenario_id"])
                    for asp, exp_sent in (sc.get("expect_aspects") or {}).items():
                        self.assertEqual(res["aspect_sentiments"].get(asp), exp_sent, msg=f"{sc['scenario_id']} aspect {asp}")

                elif chk == "idempotent_retry":
                    r1 = store.ingest_single_feedback(sc, actor="admin")
                    r2 = store.ingest_single_feedback(sc, actor="admin")
                    self.assertEqual(r1["manifest"]["accepted"], 1)
                    self.assertEqual(r2["manifest"]["accepted"], 0)
                    self.assertEqual(r2["manifest"]["duplicate_retries"], 1)

                elif chk == "conflicting_key":
                    store.ingest_single_feedback(sc, actor="admin")
                    conflict = store.ingest_single_feedback({**sc, "text": "Nội dung khác hoàn toàn."}, actor="admin")
                    self.assertEqual(conflict["manifest"]["reasons"].get("conflicting_duplicate_key"), 1)

                elif chk == "late_file_older_version":
                    store.ingest_single_feedback(sc, actor="admin")
                    late = store.ingest_single_feedback({**sc, "record_version": sc["older_version"]}, actor="admin")
                    self.assertEqual(late["manifest"]["reasons"].get("stale_version_late_file"), 1)

                elif chk == "newer_version_correction":
                    store.ingest_single_feedback(sc, actor="admin")
                    newer = store.ingest_single_feedback({**sc, "record_version": sc["newer_version"], "text": "Đã cập nhật."}, actor="admin")
                    self.assertEqual(newer["manifest"]["source_corrections"], 1)

                elif chk == "forwarded_metadata_preserved":
                    res = store.ingest_single_feedback({**sc, "schema": "curated_correspondence"}, actor="admin")
                    self.assertEqual(res["created_items"][0]["is_forwarded"], "true")
                    self.assertEqual(res["created_items"][0]["thread_id"], sc["thread_id"])

                elif chk == "quoted_history_stripped":
                    clean, excluded, ver = strip_quoted_history(sc["text"])
                    self.assertNotIn("Original Message", clean)
                    self.assertIn("Original Message", excluded)
                    self.assertTrue(bool(ver))

                elif chk == "multi_case_one_customer":
                    u = count_units([{"customer_key": sc["customer_key"], "case_key": c} for c in sc["cases"]])
                    self.assertEqual(u["cases"], 3)
                    self.assertEqual(u["known_customers"], 1)

                elif chk == "unknown_customer_not_merged":
                    u = count_units([{"customer_key": "", "case_key": ""} for _ in range(sc["count_rows"])])
                    self.assertEqual(u["known_customers"], 0)
                    self.assertEqual(u["unknown_customer_items"], 3)

                elif chk in {"unknown_author_role_kept", "staff_vs_customer_role"}:
                    res = store.ingest_single_feedback(sc, actor="admin")
                    self.assertEqual(res["created_items"][0]["author_role"], sc["author_role"])

                elif chk == "rating_only_survey_accepted":
                    res = store.ingest_single_feedback(sc, actor="admin")
                    self.assertEqual(res["manifest"]["accepted"], 1)

                elif chk == "nps_no_rating_is_none":
                    self.assertIsNone(nps(sc["ratings"]))

                elif chk == "nps_passives_in_denominator":
                    self.assertEqual(nps(sc["ratings"]), sc["expect_nps"])

                elif chk == "half_up_rounding":
                    labels = [{"t"}] * sc["hits"] + [set()] * (sc["denominator"] - sc["hits"])
                    self.assertEqual(theme_share(labels, "t", sc["denominator"]), sc["expect_share"])

                elif chk in {"unknown_event_time_preserved", "invalid_event_time_counted_unknown"}:
                    res = store.ingest_single_feedback(sc, actor="admin")
                    self.assertEqual(res["manifest"]["unknown_date"], 1)

                elif chk in {"stale_extraction_over_2_bdays", "fresh_extraction_weekend_excluded"}:
                    self.assertEqual(is_stale_extraction(sc["extraction_time"], sc["import_time"]), sc["expect_stale"])

                elif chk == "oversized_text_quarantined_no_truncation":
                    res = store.ingest_single_feedback({"text": "A" * sc["text_len"]}, actor="admin")
                    self.assertEqual(res["manifest"]["reasons"].get(sc["expect_reason"]), 1)
                    self.assertEqual(len(res["created_items"][0]["text"]), sc["text_len"])

                elif chk == "empty_text_and_no_rating_quarantined":
                    res = store.ingest_single_feedback({"text": "", "rating": ""}, actor="admin")
                    self.assertEqual(res["manifest"]["reasons"].get(sc["expect_reason"]), 1)

                elif chk == "oversized_still_priority_scanned":
                    res = store.ingest_single_feedback({"text": ("X" * sc["prefix_len"]) + sc["suffix"]}, actor="admin")
                    self.assertEqual(res["created_items"][0]["status"], "quarantined")
                    self.assertTrue(len(res["created_items"][0]["priority_flags"]) >= 1)

                elif chk == "restricted_hidden_from_analyst":
                    store.ingest_single_feedback(sc, actor="admin")
                    analyst_items = store.list_items(role="analyst")
                    self.assertTrue(all(i["access_label"].lower() != "restricted" for i in analyst_items))

                elif chk == "analyst_cannot_bypass_sec04":
                    s = store.get_summary(role="analyst", view_mode="internal")
                    self.assertEqual(s["view_mode"], "shared")

                elif chk == "sec04_server_strips_below_k5":
                    tmp_store = VocStore(db_path=Path(tmp) / "k5.db")
                    for idx in range(sc["distinct_customers"]):
                        tmp_store.ingest_single_feedback({"customer_key": f"CK{idx}", "text": "Báo giá rõ ràng."}, actor="admin")
                    s = tmp_store.get_summary(role="analyst", view_mode="shared")
                    qc = next(t for t in s["themes"] if t["theme_name"] == "quotation_clarity")
                    self.assertIsNone(qc["count"])

                elif chk == "unauthenticated_blocked_401":
                    self.assertIsNone(store.resolve_session(""))

                elif chk == "revoked_session_immediately_401":
                    sess = store.login("reviewer", "reviewer123")
                    self.assertIsNotNone(store.resolve_session(sess["token"]))
                    store.revoke_user("reviewer", reason="vn02_test")
                    self.assertIsNone(store.resolve_session(sess["token"]))

                elif chk == "tombstone_removes_from_summary_and_supersedes_report":
                    store.ingest_single_feedback(sc, actor="admin")
                    rep = store.create_report("VN37 Rep", role="admin")
                    tomb = store.apply_tombstones([sc["record_id"]], reason="vn02", actor="admin")
                    self.assertIn(rep["id"], tomb["superseded_reports"])

                elif chk == "tombstoned_id_blocked_on_reingest":
                    store.apply_tombstones([sc["record_id"]], reason="vn02", actor="admin")
                    res = store.ingest_single_feedback(sc, actor="admin")
                    self.assertEqual(res["manifest"]["reasons"].get("tombstoned_record"), 1)

                elif chk == "label_override_supersedes_approved_report":
                    ing = store.ingest_single_feedback(sc, actor="admin")
                    rep = store.create_report("VN39 Rep", role="admin")
                    store.update_report_status(rep["id"], "under_review", role="admin")
                    store.update_report_status(rep["id"], "approved", role="admin")
                    store.update_themes(ing["created_items"][0]["id"], ["response_time"], reason="vn02", role="reviewer")
                    updated_rep = next(r for r in store.list_reports(role="admin") if r["id"] == rep["id"])
                    self.assertEqual(updated_rep["status"], "superseded")

                elif chk == "pii_masked_for_analyst_and_ai":
                    masked = mask_pii(sc["text"])
                    self.assertIn("[PHONE]", masked)
                    self.assertIn("[EMAIL]", masked)
                    self.assertIn("[ID_NUM]", masked)


if __name__ == "__main__":
    unittest.main()
