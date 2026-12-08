from http.server import BaseHTTPRequestHandler, HTTPServer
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


from voc.pii import mask_pii
from voc.store import VocStore
from voc.web.app import create_server


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_voc.db"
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
        self._tokens = {
            "admin": self._login("admin", "admin123"),
            "reviewer": self._login("reviewer", "reviewer123"),
            "analyst": self._login("analyst", "analyst123"),
        }

    def _login(self, username, password):
        data = json.dumps({"username": username, "password": password}).encode("utf-8")
        req = Request(
            f"{self.base_url}/api/auth/login",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.opener.open(req) as resp:
            return json.loads(resp.read().decode("utf-8"))["token"]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def _request(self, method, path, payload=None, role="admin"):
        data = None
        headers = {}
        if role:
            headers["Authorization"] = f"Bearer {self._tokens[role]}"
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
            "/employee/lexicon",
            "/employee/compliance",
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

        for asset in ["common.js", "app.js", "classification.js", "measurement.js", "reports.js", "review.js", "lexicon.js", "compliance.js", "customer.js", "portal-motion.js", "songnhat-logo.png", "header-bg.jpg"]:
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

        # Analyst moves draft -> under_review, cannot approve (403); Reviewer can approve (200)
        status, ur_rep = self._request(
            "POST", f"/api/reports/{rep['id']}/status", {"status": "under_review"}, role="analyst"
        )
        self.assertEqual(status, 200)
        self.assertEqual(ur_rep["status"], "under_review")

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

    def test_lexicon_get_save_and_live_test(self):
        status, lex = self._request("GET", "/api/lexicon", role="analyst")
        self.assertEqual(status, 200)
        self.assertIn("response_time", lex["theme_keywords"])
        self.assertGreater(len(lex["priority_rules"]), 0)

        with self.assertRaises(HTTPError) as ctx:
            self._request("POST", "/api/lexicon", lex, role="analyst")
        self.assertEqual(ctx.exception.code, 403)

        lex["theme_keywords"]["quotation_clarity"].append("hóa đơn vat")
        status, saved = self._request("POST", "/api/lexicon", lex, role="admin")
        self.assertEqual(status, 200)
        self.assertIn("hóa đơn vat", saved["theme_keywords"]["quotation_clarity"])

        status, analyzed = self._request(
            "POST",
            "/api/lexicon/test",
            {"text": "Chưa nhận được hóa đơn VAT từ bộ phận kế toán."},
            role="analyst",
        )
        self.assertEqual(status, 200)
        self.assertIn("quotation_clarity", analyzed["themes"])

    def test_pii_masking_and_colab_ai_integration_with_fallback(self):
        masked = mask_pii("Liên hệ anh Nam qua 0912 345 678 hoặc nam@songnhat.vn, CCCD 079123456789.")
        self.assertNotIn("0912", masked)
        self.assertNotIn("nam@songnhat.vn", masked)
        self.assertNotIn("079123456789", masked)
        self.assertIn("[PHONE]", masked)
        self.assertIn("[EMAIL]", masked)
        self.assertIn("[ID_NUM]", masked)

        received_payloads = []

        class MockColabHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_GET(self):
                if self.path == "/health":
                    raw = json.dumps({"status": "ok", "model": "mock-colab-qwen"}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(raw)

            def do_POST(self):
                if self.path == "/analyze":
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    received_payloads.append(body["text"])
                    raw = json.dumps({
                        "themes": ["quotation_clarity"],
                        "sentiment_hint": "negative",
                        "evidence_quotes": [
                            {"theme": "quotation_clarity", "quote": "giấy tờ thanh toán chưa khớp"},
                        ],
                    }).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(raw)

        mock_ai = HTTPServer(("127.0.0.1", 0), MockColabHandler)
        mock_port = mock_ai.server_address[1]
        threading.Thread(target=mock_ai.serve_forever, daemon=True).start()
        try:
            with self.assertRaises(HTTPError) as ctx:
                self._request("POST", "/api/ai/config", {"enabled": True, "colab_url": f"http://127.0.0.1:{mock_port}"}, role="analyst")
            self.assertEqual(ctx.exception.code, 403)

            status, cfg = self._request(
                "POST",
                "/api/ai/config",
                {"enabled": True, "colab_url": f"http://127.0.0.1:{mock_port}", "api_token": "secret1234"},
                role="admin",
            )
            self.assertEqual(status, 200)
            self.assertTrue(cfg["enabled"])
            self.assertTrue(cfg["has_token"])

            status, health = self._request("POST", "/api/ai/health", {}, role="admin")
            self.assertEqual(status, 200)
            self.assertTrue(health["ok"])

            status, res = self._request(
                "POST",
                "/api/lexicon/test",
                {"text": "Phần giấy tờ thanh toán chưa khớp, gọi 0912345678 giúp tôi."},
                role="analyst",
            )
            self.assertEqual(status, 200)
            self.assertTrue(res["ai_used"])
            self.assertIn("quotation_clarity", res["themes"])
            self.assertNotIn("0912345678", received_payloads[0])
            self.assertIn("[PHONE]", received_payloads[0])
        finally:
            mock_ai.shutdown()
            mock_ai.server_close()

    def test_gemini_api_provider_with_pii_masking_and_framing(self):
        received_prompts = []

        class MockGeminiHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_GET(self):
                if "/models/gemini-2.5-flash" in self.path and "key=AIzaTestKey1234" in self.path:
                    raw = json.dumps({"name": "models/gemini-2.5-flash", "displayName": "Gemini 2.5 Flash"}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(raw)

            def do_POST(self):
                if ":generateContent" in self.path and "key=AIzaTestKey1234" in self.path:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    user_text = body["contents"][0]["parts"][0]["text"]
                    received_prompts.append(user_text)
                    model_json = json.dumps({
                        "themes": ["reported_product_concern"],
                        "sentiment_hint": "negative",
                        "aspect_sentiments": {"reported_product_concern": "negative"},
                        "evidence_quotes": [
                            {"theme": "reported_product_concern", "quote": "chạy ì ạch rồi lịm dần"},
                        ],
                    }, ensure_ascii=False)
                    raw = json.dumps({
                        "candidates": [{"content": {"parts": [{"text": model_json}]}}],
                    }).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(raw)

        mock_gem = HTTPServer(("127.0.0.1", 0), MockGeminiHandler)
        gem_port = mock_gem.server_address[1]
        threading.Thread(target=mock_gem.serve_forever, daemon=True).start()
        try:
            status, cfg = self._request(
                "POST",
                "/api/ai/config",
                {
                    "provider": "gemini",
                    "enabled": True,
                    "gemini_api_key": "AIzaTestKey1234",
                    "gemini_model": "gemini-2.5-flash",
                    "gemini_base_url": f"http://127.0.0.1:{gem_port}/v1beta",
                },
                role="admin",
            )
            self.assertEqual(status, 200)
            self.assertEqual(cfg["provider"], "gemini")
            self.assertTrue(cfg["has_gemini_key"])
            self.assertNotIn("AIzaTestKey1234", cfg["masked_gemini_key"])

            status, health = self._request("POST", "/api/ai/health", {}, role="admin")
            self.assertEqual(status, 200)
            self.assertTrue(health["ok"])
            self.assertEqual(health["remote"]["provider"], "gemini")

            status, res = self._request(
                "POST",
                "/api/lexicon/test",
                {"text": "Động cơ chạy ì ạch rồi lịm dần, gọi 0912345678 nhé."},
                role="analyst",
            )
            self.assertEqual(status, 200)
            self.assertTrue(res["ai_used"])
            self.assertEqual(res["ai_provider"], "gemini")
            self.assertIn("reported_product_concern", res["themes"])
            self.assertEqual(res["aspect_sentiments"]["reported_product_concern"], "negative")
            self.assertNotIn("0912345678", received_prompts[0])
            self.assertIn("[PHONE]", received_prompts[0])
            self.assertIn("<FEEDBACK_DATA>", received_prompts[0])
        finally:
            mock_gem.shutdown()
            mock_gem.server_close()

    def test_aspect_sentiments_abstention_adjudication_and_evaluation(self):
        # 1. Ingest one item with no matching theme (abstention) and one mixed item
        _, abs_res = self._request(
            "POST",
            "/api/intake/single",
            {"schema": "service_case_feedback", "customer_key": "C301", "text": "Cần trao đổi thêm với quản lý."},
        )
        _, mix_res = self._request(
            "POST",
            "/api/intake/single",
            {"schema": "service_case_feedback", "customer_key": "C302", "text": "Báo giá rõ ràng nhưng giao hàng trễ."},
        )
        abs_id = abs_res["created_items"][0]["id"]
        mix_item = mix_res["created_items"][0]
        self.assertEqual(mix_item["aspect_sentiments"]["quotation_clarity"], "positive")
        self.assertEqual(mix_item["aspect_sentiments"]["delivery_communication"], "negative")

        # 2. abstention_only filter returns the untagged item
        _, abstentions = self._request("GET", "/api/items?status=accepted&abstention_only=true")
        self.assertEqual([i["id"] for i in abstentions["items"]], [abs_id])

        # 3. Reviewer updates aspect sentiments and marks item as unresolved (adjudication)
        status, updated = self._request(
            "POST",
            f"/api/items/{abs_id}/themes",
            {
                "themes": ["service_coordination"],
                "aspect_sentiments": {"service_coordination": "neutral"},
                "sentiment_hint": "neutral",
                "reason": "Cần xác nhận lại lịch hẹn",
                "adjudication_status": "unresolved",
            },
            role="reviewer",
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["adjudication_status"], "unresolved")
        self.assertEqual(updated["aspect_sentiments"]["service_coordination"], "neutral")
        self.assertEqual(updated["predicted_themes"], [])

        _, unresolved = self._request("GET", "/api/items?status=accepted&adjudication_status=unresolved")
        self.assertEqual([i["id"] for i in unresolved["items"]], [abs_id])

        # 4. Evaluation endpoint reports ONLY human-reviewed subset (no fake 1.0 on untouched items)
        status, ev = self._request("GET", "/api/evaluation")
        self.assertEqual(status, 200)
        self.assertEqual(ev["evaluation_scope"], "live_human_reviewed_subset_not_holdout")
        self.assertEqual(ev["total_accepted_items"], 2)
        self.assertEqual(ev["evaluated_items"], 1)
        self.assertEqual(ev["abstention_count"], 0)
        self.assertEqual(ev["unresolved_count"], 1)
        self.assertEqual(ev["overridden_count"], 1)

    def test_compliance_mapping_api(self):
        status, data = self._request("GET", "/api/compliance")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(data["summary"]["total"], 40)
        self.assertGreater(data["summary"]["done"], 0)
        req_ids = {item["req_id"] for item in data["items"]}
        self.assertIn("AT 01", req_ids)
        self.assertIn("SEC 04", req_ids)


if __name__ == "__main__":
    unittest.main()
