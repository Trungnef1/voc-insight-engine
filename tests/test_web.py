import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

from voc.store import VocStore
from voc.web.app import create_server


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_voc.db"
        self.store = VocStore(db_path=self.db_path)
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

    def _request(self, method, path, payload=None, role="admin"):
        data = None
        headers = {"X-Voc-Role": role}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        with self.opener.open(req) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body)

    def test_index_page_and_static_assets_served(self):
        for route in [
            "/",
            "/employee",
            "/employee/classification",
            "/employee/measurement",
            "/employee/reports",
            "/employee/review",
            "/customer",
        ]:
            with self.opener.open(f"{self.base_url}{route}") as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("styles.css", html)

        no_redirect = build_opener(ProxyHandler({}), _NoRedirect())
        for old_route, target in [
            ("/classification", "/employee/classification"),
            ("/measurement", "/employee/measurement"),
            ("/reports", "/employee/reports"),
            ("/review", "/employee/review"),
        ]:
            with self.assertRaises(HTTPError) as ctx:
                no_redirect.open(f"{self.base_url}{old_route}")
            self.assertEqual(ctx.exception.code, 302)
            self.assertEqual(ctx.exception.headers.get("Location"), target)

        for asset in ["common.js", "app.js", "classification.js", "measurement.js", "reports.js", "review.js", "customer.js"]:
            with self.opener.open(f"{self.base_url}/static/{asset}") as resp:
                self.assertEqual(resp.status, 200)

    def test_load_sample_filter_and_human_review_flow(self):
        status, loaded = self._request("POST", "/api/sample/load")
        self.assertEqual(status, 201)
        self.assertEqual(loaded["loaded"], 3)

        status, summary = self._request("GET", "/api/summary")
        self.assertEqual(status, 200)
        self.assertGreater(summary["units"]["items"], 0)
        self.assertGreater(summary["priority_count"], 0)
        self.assertGreater(summary["manifest"]["quarantined"], 0)

        status, priority_data = self._request("GET", "/api/items?status=accepted&priority_only=true")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(priority_data["count"], 1)

        item_id = priority_data["items"][0]["id"]
        status, updated = self._request(
            "POST",
            f"/api/items/{item_id}/review",
            {"review_status": "approved", "review_note": "Đã xác nhận chuyển kỹ thuật"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["review_status"], "approved")
        self.assertEqual(updated["review_note"], "Đã xác nhận chuyển kỹ thuật")

    def test_single_intake_and_formbricks_webhook(self):
        status, res = self._request(
            "POST",
            "/api/intake/single",
            {
                "schema": "service_case_feedback",
                "customer_key": "C999",
                "case_key": "CASE999",
                "text": "Máy dừng đột ngột và bốc khói.",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(res["manifest"]["accepted"], 1)
        self.assertEqual(len(res["created_items"]), 1)
        self.assertTrue(len(res["created_items"][0]["priority_flags"]) >= 1)

        status, q_res = self._request(
            "POST",
            "/api/intake/single",
            {
                "schema": "service_case_feedback",
                "customer_key": "C998",
                "text": "",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(q_res["manifest"]["quarantined"], 1)
        self.assertEqual(q_res["created_items"][0]["status"], "quarantined")
        self.assertEqual(q_res["created_items"][0]["quarantine_reason"], "empty_text_no_rating")

        status, wh = self._request(
            "POST",
            "/api/webhook",
            {
                "data": {
                    "id": "fb_101",
                    "personId": "C888",
                    "data": {"q_score": 9, "q_comment": "Báo giá rõ ràng, phản hồi nhanh."},
                }
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(wh["manifest"]["accepted"], 1)

        status, summary = self._request("GET", "/api/summary")
        self.assertEqual(summary["nps"], 100.0)

    def test_invalid_schema_returns_400(self):
        with self.assertRaises(HTTPError) as ctx:
            self._request("POST", "/api/intake/single", {"schema": "bad_schema", "text": "test"})
        self.assertEqual(ctx.exception.code, 400)

    def test_rbac_sec01_and_sec04_disclosure_controls(self):
        self._request("POST", "/api/sample/load")

        _, admin_summary = self._request("GET", "/api/summary", role="admin")
        _, analyst_summary = self._request("GET", "/api/summary", role="analyst")

        # S003 and other restricted items must be excluded from analyst counts (SEC 01)
        self.assertGreater(admin_summary["units"]["items"], analyst_summary["units"]["items"])
        self.assertFalse(analyst_summary["can_view_restricted"])
        self.assertTrue(admin_summary["can_view_restricted"])

        # SEC 04 disclosure structure present
        d = analyst_summary["disclosure"]
        self.assertEqual(d["min_customers_k"], 5)
        self.assertFalse(d["quote_preview_allowed"])

        # Report created by analyst redacts verbatim quotes (SEC 04.5)
        status, rep = self._request(
            "POST",
            "/api/reports",
            {"title": "Analyst Draft", "notes": "Test note"},
            role="analyst",
        )
        self.assertEqual(status, 201)
        self.assertTrue(rep["citations"][0]["quote_redacted"])
        self.assertIn("SEC 04", rep["citations"][0]["text"])

        # Analyst cannot approve report (403), Reviewer can (200)
        with self.assertRaises(HTTPError) as ctx:
            self._request("POST", f"/api/reports/{rep['id']}/status", {"status": "approved"}, role="analyst")
        self.assertEqual(ctx.exception.code, 403)

        status, approved_rep = self._request(
            "POST",
            f"/api/reports/{rep['id']}/status",
            {"status": "approved"},
            role="reviewer",
        )
        self.assertEqual(status, 200)
        self.assertEqual(approved_rep["status"], "approved")

        # Admin creates report with full quotes; analyst reading GET /api/reports sees redacted quotes (SEC 04.5)
        status, admin_rep = self._request(
            "POST",
            "/api/reports",
            {"title": "Admin Full Report", "notes": "Internal"},
            role="admin",
        )
        self.assertEqual(status, 201)
        self.assertFalse(admin_rep["citations"][0]["quote_redacted"])

        _, analyst_reports = self._request("GET", "/api/reports", role="analyst")
        fetched = next(r for r in analyst_reports["reports"] if r["id"] == admin_rep["id"])
        self.assertTrue(fetched["citations"][0]["quote_redacted"])
        self.assertEqual(fetched["citations"][0]["customer_key"], "[REDACTED]")
        self.assertIn("SEC 04", fetched["citations"][0]["text"])

        # SEC 01 + INS 08: Analyst cannot edit restricted item; Reviewer saves override reason
        _, admin_items = self._request("GET", "/api/items?status=accepted", role="admin")
        restricted_item = next(i for i in admin_items["items"] if i["access_label"].lower() == "restricted")
        with self.assertRaises(HTTPError) as ctx:
            self._request(
                "POST",
                f"/api/items/{restricted_item['id']}/themes",
                {"themes": ["response_time"], "sentiment_hint": "negative", "reason": "Unauthorized edit"},
                role="analyst",
            )
        self.assertEqual(ctx.exception.code, 403)

        status, edited = self._request(
            "POST",
            f"/api/items/{restricted_item['id']}/themes",
            {"themes": ["response_time"], "sentiment_hint": "negative", "reason": "Khách nhấn mạnh phản hồi chậm"},
            role="reviewer",
        )
        self.assertEqual(status, 200)
        self.assertEqual(edited["override_reason"], "Khách nhấn mạnh phản hồi chậm")
        self.assertEqual(edited["override_by_role"], "reviewer")
        self.assertTrue(edited["override_at"])

        # Action proposal creation, reviewer decision, and INS 07 completion outcome
        status, action = self._request(
            "POST",
            "/api/actions",
            {"title": "Fix delay notice", "theme_name": "delivery_communication", "owner": "Ops"},
            role="analyst",
        )
        self.assertEqual(status, 201)
        status, updated_action = self._request(
            "POST",
            f"/api/actions/{action['id']}/status",
            {"status": "completed", "outcome_note": "Đã cập nhật SOP thông báo lịch giao trước 24h"},
            role="reviewer",
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated_action["status"], "completed")
        self.assertEqual(updated_action["outcome_note"], "Đã cập nhật SOP thông báo lịch giao trước 24h")
        self.assertTrue(updated_action["completed_at"])


if __name__ == "__main__":
    unittest.main()
