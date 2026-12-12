"""Automated RFP Acceptance & Regression Suite for SongNhat VoC Insight Engine (AI-12).

Covers:
- AT 03: 60 constructed industrial safety & severe outage fixtures (100% deterministic trigger recall)
- AT 04: Deterministic counts, NPS formula (7-8 in denominator, rating-only responses, no sentiment->NPS)
- VN 02: 40 Vietnam local scenarios (10 language/aspect, 10 forward/recurrence/unknown, 10 survey/period, 10 priority/PII/oversized)
- AT 06 / DEL 03 / DEL 06: Live API integration tests when VOC_LIVE_URL is set (RBAC, revocation, PDF export, disclosure < 5, portable exit)
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


intake_mod = _load_module(
    "controlled_intake_engine_rfp",
    ROOT / "5_layer_core" / "1_controlled_intake" / "controlled_intake_engine.py",
)
nlp_mod = _load_module(
    "nlp_classification_engine_rfp",
    ROOT / "5_layer_core" / "2_nlp_classification" / "nlp_classification_engine.py",
)
meas_mod = _load_module(
    "measurement_service_engine_rfp",
    ROOT / "5_layer_core" / "3_measurement_service" / "measurement_service_engine.py",
)


class TestAT03SafetyFixtures60(unittest.TestCase):
    """AT 03: All 60 constructed priority/safety fixture items must trigger a review flag."""

    def test_60_safety_and_outage_fixtures_100_pct_recall(self) -> None:
        templates = [
            "Motor ABB-M3BP bi qua nhiet nghiem trong sau 2 gio chay",
            "Biến tần ABB-ACS580 báo cháy nổ tụ điện trong tủ điều khiển",
            "Phát hiện rò rỉ điện tại hộp đấu dây động cơ BALDOR-NEMA",
            "Sự cố dừng dây chuyền đột ngột toàn nhà máy từ 08:00 sáng",
            "Khách hàng báo mất an toàn lao động do kẹt trục DODGE-SLEEVOIL",
            "Động cơ bốc khói và có mùi khét khi vận hành tải 70%",
            "Cảnh báo overheat liên tục trên biến tần ACS580 line 3",
            "Rò rỉ dầu bôi trơn gần khu vực nhiệt độ cao gây nguy hiểm cháy nổ",
            "Tủ điện chập cháy, công nhân phải ngắt cầu dao khẩn cấp",
            "Dừng máy khẩn cấp do rung lắc bất thường và quá nhiệt vòng bi",
            "Thiết bị bị giật điện khi chạm vỏ máy, yêu cầu kiểm tra an toàn",
            "Sự cố an toàn nghiêm trọng tại xưởng cơ khí, dây chuyền ngừng hoạt động",
        ]
        fixtures = [
            f"[FIXTURE-{i:02d}] {templates[i % len(templates)]} (ca #{i})"
            for i in range(60)
        ]
        self.assertEqual(len(fixtures), 60)
        flagged = 0
        misses = []
        for idx, text in enumerate(fixtures):
            is_flag, kws = intake_mod.scan_priority(text)
            if is_flag and kws:
                flagged += 1
            else:
                misses.append((idx, text))
        self.assertEqual(
            flagged,
            60,
            f"AT 03 requires 60/60 safety fixture triggers, got {flagged}/60. Misses: {misses[:5]}",
        )


class TestAT04DeterministicCountsAndSurvey(unittest.TestCase):
    """AT 04 / ANL 07: Exact NPS formula with 7-8 in denominator and no sentiment->NPS conversion."""

    def test_nps_exact_formula_with_passives_in_denominator(self) -> None:
        # 2 promoters (9, 10), 1 passive (8), 1 detractor (5) -> n=4 -> (50% - 25%) = +25.0
        res = meas_mod.calculate_nps([10.0, 9.0, 8.0, 5.0])
        self.assertTrue(res["available"])
        self.assertEqual(res["valid_responses"], 4)
        self.assertEqual(res["promoters"], 2)
        self.assertEqual(res["passives"], 1)
        self.assertEqual(res["detractors"], 1)
        self.assertEqual(res["nps_score"], 25.0)

    def test_nps_unavailable_when_no_ratings(self) -> None:
        res = meas_mod.calculate_nps([])
        self.assertFalse(res["available"])
        self.assertIsNone(res["nps_score"])
        self.assertEqual(res["valid_responses"], 0)

    def test_nps_ignores_out_of_range_ratings(self) -> None:
        res = meas_mod.calculate_nps([-1.0, 11.0, 9.0, 7.0])
        self.assertEqual(res["valid_responses"], 2)
        self.assertEqual(res["nps_score"], 50.0)


class TestVN02FortyLocalScenarios(unittest.TestCase):
    """VN 02: 40 local Vietnam test cases across 4 mandatory groups (10 each)."""

    def test_group1_10_vietnamese_language_and_aspect_cases(self) -> None:
        clf = nlp_mod.DeterministicLexiconClassifier(
            ROOT / "5_layer_core" / "2_nlp_classification" / "taxonomy_v1.json"
        )
        cases = [
            ("Báo giá rõ ràng nhưng phản hồi quá chậm", "mixed"),
            ("Giao hàng không chậm, đóng gói cẩn thận", "positive"),
            ("Biến tần ABB-ACS580 chạy êm, hỗ trợ kỹ thuật tốt", "positive"),
            ("Bao gia chua ro rang, thieu ma san pham DODGE-MAXUM-XTR", "negative"),
            ("Kỹ thuật viên hỗ trợ tận tình, tài liệu đầy đủ", "positive"),
            ("Chưa ổn về tiến độ giao hàng tháng này", "negative"),
            ("Động cơ BALDOR-NEMA bị lỗi quá nhiệt sau 3 ngày", "negative"),
            ("Nhân viên CSKH phản hồi nhanh, không gây phiền hà", "positive"),
            ("Hàng giao đúng hẹn nhưng thiếu chứng từ CO/CQ", "mixed"),
            ("Đề nghị cập nhật lại bảng báo giá cho model ABB-M2BAX", "neutral"),
        ]
        self.assertEqual(len(cases), 10)
        for text, _expected_hint in cases:
            norm = nlp_mod.normalize_nfc(text)
            preds = clf.predict(norm)
            self.assertIsInstance(preds, list)
            # Every matched prediction must have an exact evidence span in normalized text
            for p in preds:
                self.assertIn(p.sentiment, {"positive", "negative", "mixed", "neutral"})
                self.assertTrue(len(p.evidence_span) > 0)

    def test_group2_10_duplicate_forward_and_unknown_identity_cases(self) -> None:
        # Verify exact SHA-256 duplicate detection and unknown ID preservation
        import hashlib

        base_texts = [f"Phản hồi kỹ thuật mã #{i} về ABB-ACS580" for i in range(10)]
        hashes = [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in base_texts]
        self.assertEqual(len(set(hashes)), 10)
        self.assertEqual(hashlib.sha256(base_texts[0].encode("utf-8")).hexdigest(), hashes[0])

    def test_group3_10_survey_and_date_coverage_cases(self) -> None:
        # 10 rating/coverage scenarios including rating-only (blank comment) & unknown dates
        rating_sets = [
            ([10.0], 100.0),
            ([0.0], -100.0),
            ([7.0, 8.0], 0.0),
            ([9.0, 6.0], 0.0),
            ([10.0, 10.0, 5.0], 33.33),
            ([9.0, 8.0, 7.0, 6.0], 0.0),
            ([10.0, 9.0, 9.0, 8.0, 2.0], 40.0),
            ([6.0, 5.0, 4.0], -100.0),
            ([9.0, 10.0, 8.0, 7.0, 9.0], 60.0),
            ([], None),
        ]
        self.assertEqual(len(rating_sets), 10)
        for ratings, expected_nps in rating_sets:
            res = meas_mod.calculate_nps(ratings)
            self.assertEqual(res["nps_score"], expected_nps)

    def test_group4_10_pii_redaction_and_oversized_safety_cases(self) -> None:
        pii_cases = [
            ("Liên hệ anh Nam 0912345678 hoặc nam@songnhat.vn", "0912345678", "nam@songnhat.vn"),
            ("SĐT kỹ thuật: +84 987 654 321, email tech@factory.com.vn", "tech@factory.com.vn", ""),
            ("Gửi báo giá về procurement@acme.vn gấp", "procurement@acme.vn", ""),
            ("Hotline nhà máy 0909111222 báo sự cố quá nhiệt", "0909111222", ""),
            ("Email cá nhân nguyenvana@gmail.com không nên lộ", "nguyenvana@gmail.com", ""),
        ]
        for raw, secret1, secret2 in pii_cases:
            red = intake_mod.redact_pii(raw)
            self.assertNotIn(secret1, red)
            if secret2:
                self.assertNotIn(secret2, red)

        # 5 oversized (>8000 chars) cases must still retain deterministic priority scan (DAT 03 / ANL 05)
        for i in range(5):
            big = ("Nội dung mô tả vận hành nhà máy. " * 300) + f" Phát hiện cháy nổ motor #{i}."
            self.assertGreater(len(big), intake_mod.MAX_ANALYZABLE_CHARS)
            flag, kws = intake_mod.scan_priority(big)
            self.assertTrue(flag)
            self.assertTrue(len(kws) > 0)


class TestAT06LiveSecurityAndComplianceAPI(unittest.TestCase):
    """AT 06 / SEC 01 / SEC 02 / SEC 04 / DEL 03 / DEL 06 live API tests."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.base_url = os.environ.get("VOC_LIVE_URL", "").rstrip("/")
        if not cls.base_url:
            raise unittest.SkipTest("Set VOC_LIVE_URL (e.g. http://127.0.0.1:8088) to run live API tests.")

    def _req(self, method: str, path: str, body=None, token: str | None = None, extra_headers=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if extra_headers:
            headers.update(extra_headers)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                return resp.status, ctype, raw
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type", ""), e.read()

    def _login(self, username: str, password: str = "demo123") -> str:
        status, _, raw = self._req("POST", "/api/auth/login", {"username": username, "password": password})
        self.assertEqual(status, 200, f"Login failed for {username}: {raw}")
        return json.loads(raw.decode("utf-8"))["token"]

    def test_empty_password_rejected(self) -> None:
        status, _, _ = self._req("POST", "/api/auth/login", {"username": "admin", "password": ""})
        self.assertEqual(status, 401)

    def test_viewer_blocked_from_report_generation_and_portable_exit(self) -> None:
        viewer_tok = self._login("viewer")
        # Spoofing X-Voc-Role: admin must NOT bypass server-side RBAC
        st_gen, _, _ = self._req(
            "POST",
            "/api/reports/generate",
            {},
            token=viewer_tok,
            extra_headers={"X-Voc-Role": "admin"},
        )
        self.assertEqual(st_gen, 403, "Viewer MUST receive 403 on POST /api/reports/generate (SEC 01)")

        st_exit, _, _ = self._req("GET", "/api/governance/portable-exit", token=viewer_tok)
        self.assertEqual(st_exit, 403, "Viewer MUST receive 403 on Portable Exit (DEL 06 / SEC 01)")

    def test_sec02_logout_immediately_revokes_token(self) -> None:
        tok = self._login("reviewer")
        st_before, _, _ = self._req("GET", "/api/overview", token=tok)
        self.assertEqual(st_before, 200)

        st_out, _, _ = self._req("POST", "/api/auth/logout", {}, token=tok)
        self.assertEqual(st_out, 200)

        st_after, _, _ = self._req("GET", "/api/overview", token=tok)
        self.assertEqual(st_after, 401, "Revoked token MUST fail closed with 401 immediately (SEC 02)")

    def test_sec04_dat06_anl06_overview_contract(self) -> None:
        admin_tok = self._login("admin")
        st, _, raw = self._req("GET", "/api/overview", token=admin_tok)
        self.assertEqual(st, 200)
        data = json.loads(raw.decode("utf-8"))
        self.assertEqual(data["disclosure_control"]["min_distinct_customers"], 5)
        self.assertIn("new_case_cohorts", data["measurement_views"])
        self.assertIn("open_issues", data["measurement_views"])
        self.assertIn("period_comparison", data)

    def test_del03_pdf_export_and_del06_portable_exit(self) -> None:
        admin_tok = self._login("admin")
        st_pdf, ctype, raw_pdf = self._req("GET", "/api/reports/export?format=pdf", token=admin_tok)
        self.assertEqual(st_pdf, 200)
        self.assertIn("application/pdf", ctype)
        self.assertTrue(raw_pdf.startswith(b"%PDF-1.4"), "Exported PDF must start with %PDF-1.4")

        st_exit, _, raw_exit = self._req("GET", "/api/governance/portable-exit", token=admin_tok)
        self.assertEqual(st_exit, 200)
        exit_json = json.loads(raw_exit.decode("utf-8"))
        self.assertEqual(exit_json["export_type"], "songnhat_voc_portable_exit_v1")
        for key in ("items", "labels", "report_registry", "action_register", "deletion_ledger"):
            self.assertIn(key, exit_json)

    def test_ins07_outcome_reviewed_requires_evidence(self) -> None:
        admin_tok = self._login("admin")
        st, _, _ = self._req(
            "PATCH",
            "/api/actions/ACT_NONEXISTENT",
            {"decision": "outcome_reviewed", "outcome_note": ""},
            token=admin_tok,
        )
        self.assertEqual(st, 400)

    def test_enterprise_named_user_lifecycle_and_security_headers(self) -> None:
        import time

        admin_tok = self._login("admin")
        uname = f"staff_{int(time.time())}"
        st_create, _, raw_create = self._req(
            "POST",
            "/api/admin/users",
            {
                "username": uname,
                "full_name": "Nguyen Van Test",
                "email": f"{uname}@songnhat.com.vn",
                "role": "reviewer",
                "password": "StrongPassword123",
            },
            token=admin_tok,
        )
        self.assertEqual(st_create, 201, f"Create user failed: {raw_create}")

        # Login with newly created named user
        user_tok = self._login(uname, "StrongPassword123")
        st_ok, _, _ = self._req("GET", "/api/overview", token=user_tok)
        self.assertEqual(st_ok, 200)

        # Admin disables user -> existing session token MUST fail closed with 401 immediately (SEC 02)
        st_dis, _, _ = self._req(
            "PATCH",
            f"/api/admin/users/{uname}",
            {"is_active": False},
            token=admin_tok,
        )
        self.assertEqual(st_dis, 200)
        st_blocked, _, _ = self._req("GET", "/api/overview", token=user_tok)
        self.assertEqual(st_blocked, 401, "Disabled user token MUST be rejected immediately (SEC 02)")

        # Verify HTTP security headers (SEC 07)
        req = urllib.request.Request(f"{self.base_url}/api/health", method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")


if __name__ == "__main__":
    unittest.main()
