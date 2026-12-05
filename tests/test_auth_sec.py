"""SEC 01, SEC 02, SEC 04, SEC 07 server-side security & disclosure tests."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from voc.store import VocStore
from voc.web.app import create_server


class AuthAndSec04Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "sec_test.db"
        self.config_dir = Path(self.tmp.name) / "configs"
        self.config_dir.mkdir(parents=True, exist_ok=True)
        src_configs = Path(__file__).resolve().parents[1] / "configs"
        for fname in ("priority_keywords.csv", "taxonomy_v0.1.csv"):
            (self.config_dir / fname).write_text((src_configs / fname).read_text(encoding="utf-8"), encoding="utf-8")
        self.store = VocStore(db_path=self.db_path, config_dir=self.config_dir)
        self.server = create_server(host="127.0.0.1", port=0, store=self.store)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.opener = build_opener(ProxyHandler({}))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def _raw_req(self, method, path, payload=None, headers=None):
        hdrs = dict(headers or {})
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        req = Request(f"{self.base_url}{path}", data=data, headers=hdrs, method=method)
        with self.opener.open(req) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def _login(self, username, password):
        _, body = self._raw_req("POST", "/api/auth/login", {"username": username, "password": password})
        return body["token"]

    def test_sec01_rejects_unauthenticated_and_spoofed_role_header(self):
        # No token -> 401
        with self.assertRaises(HTTPError) as ctx:
            self._raw_req("GET", "/api/summary")
        self.assertEqual(ctx.exception.code, 401)

        # Spoofed X-Voc-Role: admin header without real session -> MUST STILL BE 401
        with self.assertRaises(HTTPError) as ctx:
            self._raw_req("POST", "/api/reset", {}, headers={"X-Voc-Role": "admin"})
        self.assertEqual(ctx.exception.code, 401)

        # Public customer portal intake still works without employee session, forcing safe defaults
        status, res = self._raw_req(
            "POST",
            "/api/intake/single",
            {
                "schema": "service_case_feedback",
                "customer_key": "CUST-PUB-1",
                "author_role": "staff",
                "access_label": "restricted",
                "text": "Báo giá rõ ràng, giao hàng đúng hẹn.",
            },
        )
        self.assertEqual(status, 201)
        created = res["created_items"][0]
        self.assertEqual(created["author_role"], "customer")
        self.assertEqual(created["access_label"], "internal")

    def test_sec02_immediate_revocation_and_audit_log(self):
        admin_tok = self._login("admin", "admin123")
        rev_tok = self._login("reviewer", "reviewer123")

        # Reviewer works before revocation
        status, me = self._raw_req("GET", "/api/auth/me", headers={"Authorization": f"Bearer {rev_tok}"})
        self.assertEqual(status, 200)
        self.assertEqual(me["role"], "reviewer")

        # Admin immediately revokes reviewer session (SEC 02)
        status, rev_res = self._raw_req(
            "POST",
            "/api/auth/revoke",
            {"username": "reviewer", "reason": "offboarded", "deactivate_user": True},
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        self.assertEqual(status, 200)
        self.assertGreaterEqual(rev_res["revoked_sessions"], 1)

        # Next request by reviewer fails immediately with 401 (0ms cache lag)
        with self.assertRaises(HTTPError) as ctx:
            self._raw_req("GET", "/api/summary", headers={"Authorization": f"Bearer {rev_tok}"})
        self.assertEqual(ctx.exception.code, 401)

        # Deactivated reviewer cannot log in again until reactivated
        with self.assertRaises(HTTPError) as ctx:
            self._raw_req("POST", "/api/auth/login", {"username": "reviewer", "password": "reviewer123"})
        self.assertEqual(ctx.exception.code, 401)

        # Audit log recorded the revocation
        _, audit = self._raw_req("GET", "/api/audit", headers={"Authorization": f"Bearer {admin_tok}"})
        actions = [a["action"] for a in audit["logs"]]
        self.assertIn("auth.revoke_user", actions)

    def test_sec04_server_side_strips_suppressed_numbers_and_redacts_analyst_items(self):
        admin_tok = self._login("admin", "admin123")
        analyst_tok = self._login("analyst", "analyst123")

        # Ingest 3 distinct customers (<5 overall threshold) with PII inside text
        for i in range(1, 4):
            self._raw_req(
                "POST",
                "/api/intake/single",
                {
                    "schema": "service_case_feedback",
                    "record_id": f"SEC04-{i}",
                    "customer_key": f"CUST-{i}",
                    "case_key": f"CASE-{i}",
                    "event_time": "2026-11-10T09:00:00",
                    "text": f"Báo giá rõ ràng, liên hệ 091234567{i} hoặc k{i}@songnhat.vn.",
                },
                headers={"Authorization": f"Bearer {admin_tok}"},
            )

        # Analyst requesting mode=internal is STILL forced into shared mode server-side
        _, a_sum = self._raw_req(
            "GET",
            "/api/summary?mode=internal",
            headers={"Authorization": f"Bearer {analyst_tok}"},
        )
        self.assertEqual(a_sum["view_mode"], "shared")
        self.assertTrue(a_sum["disclosure"]["shared_mode_enforced"])
        self.assertTrue(a_sum["disclosure"]["disclosure_blocked"])

        qc_seg = next(t for t in a_sum["themes"] if t["theme_name"] == "quotation_clarity")
        self.assertTrue(qc_seg["suppressed"])
        # Raw counts AND sentiment_breakdown MUST be None (never leaked in JSON!)
        self.assertIsNone(qc_seg["count"])
        self.assertIsNone(qc_seg["share_pct"])
        self.assertIsNone(qc_seg["distinct_customers"])
        self.assertIsNone(qc_seg["sentiment_breakdown"])

        # Channel mix < 5 MUST also be stripped to None server-side
        self.assertTrue(len(a_sum["channel_mix"]) >= 1)
        self.assertTrue(all(ch["count"] is None and ch["suppressed"] for ch in a_sum["channel_mix"]))

        # Period counts < 5 MUST also be stripped to None server-side
        self.assertTrue(all(p["distinct_customers"] is None for p in a_sum["disclosure"]["periods"]))

        # Analyst reading /api/items sees masked PII and redacted customer/case keys
        _, a_items = self._raw_req("GET", "/api/items?status=accepted", headers={"Authorization": f"Bearer {analyst_tok}"})
        self.assertEqual(a_items["count"], 3)
        first = a_items["items"][0]
        self.assertTrue(first["case_preview_redacted"])
        self.assertEqual(first["customer_key"], "[REDACTED]")
        self.assertEqual(first["case_key"], "[REDACTED]")
        self.assertIn("[PHONE]", first["text"])
        self.assertIn("[EMAIL]", first["text"])
        self.assertNotIn("091234567", first["text"])

        # Admin requesting mode=internal CAN inspect internal counts, sentiment_breakdown, and channel_mix
        _, adm_sum = self._raw_req(
            "GET",
            "/api/summary?mode=internal",
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        self.assertEqual(adm_sum["view_mode"], "internal")
        adm_qc = next(t for t in adm_sum["themes"] if t["theme_name"] == "quotation_clarity")
        self.assertEqual(adm_qc["count"], 3)
        self.assertEqual(adm_qc["sentiment_breakdown"]["positive"], 3)
        self.assertEqual(adm_sum["channel_mix"][0]["count"], 3)


if __name__ == "__main__":
    unittest.main()
