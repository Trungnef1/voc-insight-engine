"""Package 2 tests: INS 01-03 structured grounded reports, overflow hold, de-identified paraphrases, and AT 05 (40 scenarios / >=200 claims)."""
import tempfile
import unittest
from pathlib import Path

from voc.reporting import verify_report_grounding
from voc.store import VocStore


SCENARIO_TEMPLATES = [
    ("customer", "Báo giá rõ ràng nhưng giao hàng trễ 3 ngày không ai báo trước."),
    ("customer", "Phản hồi hỗ trợ rất chậm, gửi yêu cầu 3 ngày chưa ai trả lời."),
    ("customer", "Báo giá rất rõ ràng, đầy đủ hạng mục vận chuyển, nhân viên chuyên nghiệp."),
    ("customer", "Giao hàng đúng lịch giao, bộ phận kho báo trước chu đáo."),
    ("customer", "Cần gửi bổ sung catalogue và tài liệu hướng dẫn chứng nhận CO/CQ."),
    ("customer", "Kỹ thuật viên bảo trì đến đúng hẹn lịch, xử lý nhanh và nhiệt tình."),
    ("customer", "Motor MTR-200 bị nóng bất thường và có mùi khét khi chạy full tải."),
    ("staff", "Ghi chú kỹ thuật viên: kiểm tra thực tế thấy thiếu tài liệu lắp đặt tại xưởng."),
    ("customer", "Biến tần báo quá nhiệt làm dây chuyền dừng sản xuất 2 giờ."),
    ("customer", "Phản hồi nhanh, hỗ trợ tốt, báo giá rõ ràng nhưng thiếu chứng nhận sản phẩm."),
]


class ReportingAndAt05Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config_dir = Path(self.tmp.name) / "configs"
        self.config_dir.mkdir(parents=True, exist_ok=True)
        src_configs = Path(__file__).resolve().parents[1] / "configs"
        for fname in ("priority_keywords.csv", "taxonomy_v0.1.csv"):
            (self.config_dir / fname).write_text((src_configs / fname).read_text(encoding="utf-8"), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_ins01_02_03_structured_sections_counter_examples_and_overflow_hold(self):
        store = VocStore(db_path=Path(self.tmp.name) / "overflow.db", config_dir=self.config_dir)
        # Ingest 32 items across 12 distinct customers, placing a priority safety item at index 30 (beyond cap=25!)
        for i in range(32):
            if i == 30:
                txt = "Khẩn cấp: tủ điện bốc khói và chập điện gây dừng sản xuất."
            elif i % 3 == 0:
                txt = f"Báo giá rõ ràng và đầy đủ hạng mục cho đơn PO-{i}."
            elif i % 3 == 1:
                txt = f"Báo giá thiếu phần vận chuyển, liên hệ 09123456{i:02d}."
            else:
                txt = f"Giao hàng trễ 2 ngày không báo trước cho đơn PO-{i}."
            store.ingest_single_feedback(
                {
                    "record_id": f"OVF-{i:02d}",
                    "customer_key": f"CUST-{i % 12:02d}",
                    "case_key": f"CASE-{i:02d}",
                    "event_time": "2026-11-15T10:00:00",
                    "author_role": "staff" if i == 2 else "customer",
                    "text": txt,
                },
                actor="admin",
            )

        # Create report with max_context_items=10 to trigger INS 03 context overflow
        rep_admin = store.create_report("Báo cáo Overflow Test", notes="Cần xem lại quy trình xuất kho.", role="admin", max_context_items=10)
        st = rep_admin["structured"]

        # 3 separated RFP sections exist
        self.assertGreaterEqual(len(st["observed_facts"]), 4)
        self.assertGreaterEqual(len(st["customer_allegations"]), 2)
        self.assertEqual(st["analyst_hypotheses"][0]["status"], "hypothesis_unverified")

        # Overflow detected and held, AND the priority item OVF-30 (beyond cap=10) MUST NOT be dropped!
        self.assertTrue(st["overflow_control"]["overflow_detected"])
        self.assertTrue(st["overflow_control"]["narrative_held"])
        priority_ids = {p["record_id"] for p in st["priority_issue_list"]}
        self.assertIn("OVF-30", priority_ids)

        # Contradictory / counter-examples included for quotation_clarity (which has both negative & positive)
        qc_claim = next(c for c in st["customer_allegations"] if c["theme_name"] == "quotation_clarity")
        self.assertTrue(qc_claim["has_contradictory_evidence"])
        self.assertGreaterEqual(len(qc_claim["counter_examples"]), 1)

        # Analyst reading the same report gets de-identified paraphrases and redacted exact quotes
        analyst_reports = store.list_reports(role="analyst")
        a_st = analyst_reports[0]["structured"]
        self.assertFalse(a_st["disclosure_summary"]["quote_preview_allowed"])
        for claim in a_st["customer_allegations"]:
            for sp in claim["evidence_spans"]:
                self.assertTrue(sp["quote_redacted"])
                self.assertIn("SEC 04", sp["quote"])
                self.assertTrue(bool(sp["paraphrase"]))

    def test_at05_40_report_scenarios_and_200_plus_claims_grounding(self):
        """AT 05: Evaluate 40 distinct report scenarios with >= 200 material claims; require >=98% grounding and 0 fabricated quotes."""
        total_claims_all = 0
        total_supported_all = 0
        total_fabricated = 0
        total_attr_errors = 0
        total_prohibited = 0
        total_overflow_drops = 0

        for sc_idx in range(40):
            db_path = Path(self.tmp.name) / f"at05_sc_{sc_idx}.db"
            store = VocStore(db_path=db_path, config_dir=self.config_dir)
            role = "analyst" if sc_idx % 4 == 0 else "admin"
            n_items = 8 + (sc_idx % 6)  # 8 to 13 items per scenario
            n_cust = 6 if sc_idx % 5 != 0 else 3  # mix k>=5 and k<5 suppression scenarios

            for j in range(n_items):
                author_role, base_text = SCENARIO_TEMPLATES[(sc_idx + j) % len(SCENARIO_TEMPLATES)]
                store.ingest_single_feedback(
                    {
                        "record_id": f"S{sc_idx:02d}-R{j:02d}",
                        "customer_key": f"C{sc_idx:02d}-{j % n_cust}",
                        "case_key": f"K{sc_idx:02d}-{j}",
                        "event_time": f"2026-1{0 if j % 2 == 0 else 1}-{(j % 20) + 1:02d}T09:00:00",
                        "author_role": author_role,
                        "access_label": "restricted" if (j == 0 and sc_idx % 3 == 0) else "internal",
                        "text": base_text,
                    },
                    actor="admin",
                )

            cap = 6 if sc_idx % 7 == 0 else 25  # exercise overflow in ~6 scenarios
            rep = store.create_report(f"AT05 Scenario #{sc_idx + 1}", notes="Giả thuyết kiểm tra định kỳ.", role=role, max_context_items=cap)
            permitted = store.list_items(status="accepted", role=role)
            summary_ref = store.get_summary(role=role, view_mode="shared")
            audit = verify_report_grounding(rep, permitted, summary_ref)

            self.assertTrue(audit["passed"], msg=f"AT 05 failed at scenario {sc_idx}: {audit}")
            total_claims_all += audit["total_claims"]
            total_supported_all += audit["supported_claims"]
            total_fabricated += audit["fabricated_quotes"]
            total_attr_errors += audit["attribution_errors"]
            total_prohibited += audit["prohibited_claims"]
            total_overflow_drops += audit["overflow_priority_drops"]

        self.assertGreaterEqual(total_claims_all, 200, msg=f"Expected >= 200 claims across 40 scenarios, got {total_claims_all}")
        overall_rate = total_supported_all / total_claims_all
        self.assertGreaterEqual(overall_rate, 0.98)
        self.assertEqual(total_fabricated, 0)
        self.assertEqual(total_attr_errors, 0)
        self.assertEqual(total_prohibited, 0)
        self.assertEqual(total_overflow_drops, 0)


if __name__ == "__main__":
    unittest.main()
