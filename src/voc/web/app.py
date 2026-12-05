"""Zero-dependency HTTP server for the interactive VoC Insight Workspace.

Run:
    PYTHONPATH=src python -m voc.web.app --host 127.0.0.1 --port 8000
"""
import argparse
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
from urllib.parse import parse_qs, urlparse

from ..ai_client import (
    analyze_with_ai_fallback,
    check_colab_health,
    load_ai_config,
    public_ai_config,
    save_ai_config,
)
from ..auth import default_demo_credentials, demo_accounts_enabled
from ..compliance import DEFAULT_RFP_HTML_PATH, DEFAULT_RFP_MD_PATH, get_compliance_report
from ..operations import apply_retention, create_backup, export_portable_exit
from ..rules import (
    load_keyword_library,
    load_priority_rules,
    load_taxonomy,
    save_keyword_library,
    save_priority_rules,
)
from ..store import VocStore


STATIC_DIR = Path(__file__).resolve().parent / "static"
SESSION_COOKIE_NAME = "voc_session"
PAGE_ROUTES = {
    "/": "portal.html",
    "/portal": "portal.html",
    "/portal.html": "portal.html",
    "/employee": "index.html",
    "/employee/": "index.html",
    "/employee/intake": "index.html",
    "/employee/index.html": "index.html",
    "/employee/classification": "classification.html",
    "/employee/classification.html": "classification.html",
    "/employee/measurement": "measurement.html",
    "/employee/measurement.html": "measurement.html",
    "/employee/reports": "reports.html",
    "/employee/reports.html": "reports.html",
    "/employee/review": "review.html",
    "/employee/review.html": "review.html",
    "/employee/lexicon": "lexicon.html",
    "/employee/lexicon.html": "lexicon.html",
    "/employee/compliance": "compliance.html",
    "/employee/compliance.html": "compliance.html",
    "/customer": "customer.html",
    "/customer/": "customer.html",
    "/customer.html": "customer.html",
}
LEGACY_REDIRECTS = {
    "/index.html": "/employee",
    "/classification": "/employee/classification",
    "/classification.html": "/employee/classification",
    "/measurement": "/employee/measurement",
    "/measurement.html": "/employee/measurement",
    "/reports": "/employee/reports",
    "/reports.html": "/employee/reports",
    "/review": "/employee/review",
    "/review.html": "/employee/review",
}
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


def _extract_webhook_payload(body):
    """Accept either flat JSON or Formbricks-like nested {data: {data: {...}}} payloads."""
    if not isinstance(body, dict):
        raise ValueError("Payload phải là JSON object.")

    if "text" in body or "rating" in body:
        return {
            "schema": body.get("schema") or "survey_response",
            "record_id": body.get("record_id") or "",
            "customer_key": body.get("customer_key") or "",
            "case_key": body.get("case_key") or "",
            "author_role": "customer",
            "access_label": "internal",
            "channel": body.get("channel") or "webhook",
            "text": body.get("text") or "",
            "rating": body.get("rating"),
            "event_time": body.get("event_time") or "",
        }

    nested = body.get("data")
    if isinstance(nested, dict):
        answers = nested.get("data") if isinstance(nested.get("data"), dict) else nested
        text_parts = []
        rating = ""
        for val in answers.values():
            if isinstance(val, (int, float)) and 0 <= val <= 10 and rating == "":
                rating = str(int(val))
            elif isinstance(val, str) and val.strip():
                text_parts.append(val.strip())
        return {
            "schema": "survey_response",
            "record_id": str(nested.get("id") or ""),
            "customer_key": str(nested.get("personId") or ""),
            "case_key": "",
            "author_role": "customer",
            "access_label": "internal",
            "channel": "formbricks_webhook",
            "text": " ".join(text_parts),
            "rating": rating,
            "event_time": str(nested.get("createdAt") or ""),
        }

    raise ValueError("Không nhận diện được định dạng payload webhook.")


def make_handler(store):
    class VocRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def _send_json(self, status, payload, extra_headers=None):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers:
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def _send_file(self, path):
            if not path.exists() or not path.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Không tìm thấy tệp."})
                return
            raw = path.read_bytes()
            ctype = CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self):
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            if length > 10 * 1024 * 1024:
                raise ValueError("Payload quá lớn (>10MB).")
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def _extract_token(self):
            auth_header = (self.headers.get("Authorization") or "").strip()
            if auth_header.lower().startswith("bearer "):
                tok = auth_header[7:].strip()
                if tok:
                    return tok
            cookie_header = self.headers.get("Cookie") or ""
            if cookie_header:
                jar = SimpleCookie()
                try:
                    jar.load(cookie_header)
                    if SESSION_COOKIE_NAME in jar:
                        return jar[SESSION_COOKIE_NAME].value
                except Exception:
                    return None
            return None

        def _current_session(self):
            token = self._extract_token()
            if not token:
                return None
            return store.resolve_session(token)

        def _require_session(self):
            sess = self._current_session()
            if not sess:
                self._send_json(
                    HTTPStatus.UNAUTHORIZED,
                    {
                        "error": "Yêu cầu đăng nhập hợp lệ hoặc phiên đã bị thu hồi (SEC 01/02).",
                        "auth_required": True,
                    },
                )
                return None
            return sess

        def _send_redirect(self, location):
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)

            if path in LEGACY_REDIRECTS:
                self._send_redirect(LEGACY_REDIRECTS[path])
                return

            if path in PAGE_ROUTES:
                self._send_file(STATIC_DIR / PAGE_ROUTES[path])
                return

            if path == "/rfp":
                if DEFAULT_RFP_HTML_PATH.exists():
                    self._send_file(DEFAULT_RFP_HTML_PATH)
                elif DEFAULT_RFP_MD_PATH.exists():
                    self._send_file(DEFAULT_RFP_MD_PATH)
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Không tìm thấy tệp RFP trên máy chủ."})
                return

            if path.startswith("/static/"):
                rel = path[len("/static/"):]
                candidate = (STATIC_DIR / rel).resolve()
                if STATIC_DIR.resolve() not in candidate.parents:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Đường dẫn không hợp lệ."})
                    return
                self._send_file(candidate)
                return

            try:
                # Public auth metadata endpoints
                if path == "/api/auth/demo-accounts":
                    if demo_accounts_enabled():
                        accounts = [
                            {
                                "username": a["username"],
                                "display_name": a["display_name"],
                                "role": a["role"],
                                "demo_password": a["password"],
                            }
                            for a in default_demo_credentials()
                        ]
                        self._send_json(HTTPStatus.OK, {"enabled": True, "accounts": accounts})
                    else:
                        self._send_json(HTTPStatus.OK, {"enabled": False, "accounts": []})
                    return

                if path == "/api/auth/me":
                    sess = self._require_session()
                    if not sess:
                        return
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "username": sess["username"],
                            "display_name": sess["display_name"],
                            "role": sess["role"],
                            "expires_at": sess["expires_at"],
                        },
                    )
                    return

                # All employee workspace APIs require verified session (SEC 01 / SEC 02)
                sess = self._require_session()
                if not sess:
                    return
                role = sess["role"]

                if path == "/api/auth/users":
                    if role != "admin":
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Admin được xem danh sách tài khoản/phiên."})
                        return
                    self._send_json(HTTPStatus.OK, {"users": store.list_users()})
                    return

                if path == "/api/audit":
                    if role not in {"reviewer", "admin"}:
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được xem nhật ký kiểm toán."})
                        return
                    limit = int((query.get("limit") or ["100"])[0])
                    self._send_json(HTTPStatus.OK, {"logs": store.list_audit_logs(limit=limit)})
                    return

                if path == "/api/invalidations":
                    if role not in {"reviewer", "admin"}:
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được xem lịch sử vô hiệu hóa."})
                        return
                    limit = int((query.get("limit") or ["100"])[0])
                    self._send_json(HTTPStatus.OK, {"events": store.list_invalidations(limit=limit)})
                    return

                if path == "/api/summary":
                    view_mode = (query.get("mode") or ["shared"])[0]
                    self._send_json(HTTPStatus.OK, store.get_summary(role=role, view_mode=view_mode))
                    return

                if path == "/api/items":
                    status = (query.get("status") or [None])[0]
                    theme = (query.get("theme") or [None])[0]
                    review_status = (query.get("review_status") or [None])[0]
                    schema_name = (query.get("schema") or [None])[0]
                    search = (query.get("search") or [None])[0]
                    priority_only = (query.get("priority_only") or ["false"])[0].lower() == "true"
                    abstention_only = (query.get("abstention_only") or ["false"])[0].lower() == "true"
                    adjudication_status = (query.get("adjudication_status") or [None])[0]
                    limit_raw = (query.get("limit") or [None])[0]
                    offset_raw = (query.get("offset") or ["0"])[0]
                    limit = int(limit_raw) if limit_raw and limit_raw.isdigit() else None
                    offset = int(offset_raw) if offset_raw and offset_raw.isdigit() else 0
                    items = store.list_items(
                        status=status,
                        theme=theme,
                        priority_only=priority_only,
                        review_status=review_status,
                        search=search,
                        schema_name=schema_name,
                        role=role,
                        abstention_only=abstention_only,
                        adjudication_status=adjudication_status,
                        limit=limit,
                        offset=offset,
                    )
                    self._send_json(HTTPStatus.OK, {"items": items, "count": len(items), "role": role})
                    return

                if path == "/api/evaluation":
                    self._send_json(HTTPStatus.OK, store.get_theme_evaluation(role=role))
                    return

                if path == "/api/evaluation/at03":
                    from ..evaluation import run_default_at03_suite
                    self._send_json(HTTPStatus.OK, run_default_at03_suite(config_dir=store.config_dir))
                    return

                if path == "/api/reports":
                    self._send_json(HTTPStatus.OK, {"reports": store.list_reports(role=role)})
                    return

                if path == "/api/actions":
                    self._send_json(HTTPStatus.OK, {"actions": store.list_actions()})
                    return

                if path == "/api/groups":
                    include_rev = (query.get("include_reversed") or ["false"])[0].lower() == "true"
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "groups": store.list_groups(include_reversed=include_rev),
                            "suggestions": store.suggest_duplicate_groups(role=role),
                        },
                    )
                    return

                if path == "/api/lexicon":
                    library = load_keyword_library(store.config_dir)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "priority_rules": load_priority_rules(store.config_dir),
                            "theme_keywords": library["theme_keywords"],
                            "negative_hints": library["negative_hints"],
                            "positive_hints": library["positive_hints"],
                            "taxonomy": load_taxonomy(store.config_dir),
                        },
                    )
                    return

                if path == "/api/ai/config":
                    self._send_json(HTTPStatus.OK, public_ai_config(load_ai_config(store.config_dir)))
                    return

                if path == "/api/compliance":
                    self._send_json(HTTPStatus.OK, get_compliance_report())
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Không tìm thấy đường dẫn: {path}"})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

        def do_POST(self):
            parsed = urlparse(self.path)
            path = parsed.path

            try:
                # 1. Public Auth Endpoints
                if path == "/api/auth/login":
                    body = self._read_json()
                    sess = store.login(body.get("username") or "", body.get("password") or "")
                    if not sess:
                        self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Sai tên đăng nhập, mật khẩu hoặc tài khoản đã bị thu hồi."})
                        return
                    cookie = f"{SESSION_COOKIE_NAME}={sess['token']}; HttpOnly; SameSite=Lax; Path=/"
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "token": sess["token"],
                            "username": sess["username"],
                            "display_name": sess["display_name"],
                            "role": sess["role"],
                            "expires_at": sess["expires_at"],
                        },
                        extra_headers=[("Set-Cookie", cookie)],
                    )
                    return

                if path == "/api/auth/logout":
                    token = self._extract_token()
                    if token:
                        store.logout(token)
                    clear_cookie = f"{SESSION_COOKIE_NAME}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"
                    self._send_json(HTTPStatus.OK, {"status": "logged_out"}, extra_headers=[("Set-Cookie", clear_cookie)])
                    return

                # 2. Public Customer Portal submission & Webhook intake
                if path == "/api/intake/single":
                    body = self._read_json()
                    sess = self._current_session()
                    if sess:
                        result = store.ingest_single_feedback(body, source_name="web_form", actor=sess["username"])
                        store.audit(sess["username"], sess["role"], "intake.single", "batch", result["batch_id"], 201)
                    else:
                        # Public customer portal: enforce safe customer-only defaults server-side
                        safe_body = {
                            **body,
                            "author_role": "customer",
                            "access_label": "internal",
                        }
                        result = store.ingest_single_feedback(safe_body, source_name="customer_portal", actor="customer_portal")
                        store.audit("customer_portal", "customer", "intake.customer_portal", "batch", result["batch_id"], 201)
                    self._send_json(HTTPStatus.CREATED, result)
                    return

                if path == "/api/webhook":
                    expected_wh = os.environ.get("VOC_WEBHOOK_TOKEN", "").strip()
                    if expected_wh:
                        got_wh = (self.headers.get("X-Webhook-Token") or "").strip()
                        if got_wh != expected_wh:
                            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Webhook token không hợp lệ."})
                            return
                    body = self._read_json()
                    mapped = _extract_webhook_payload(body)
                    result = store.ingest_single_feedback(mapped, source_name="webhook", actor="webhook")
                    store.audit("webhook", "system", "intake.webhook", "batch", result["batch_id"], 201)
                    self._send_json(HTTPStatus.CREATED, result)
                    return

                # 3. Authenticated Employee Workspace Endpoints (SEC 01 / SEC 02)
                sess = self._require_session()
                if not sess:
                    return
                role = sess["role"]
                actor = sess["username"]

                if path == "/api/auth/revoke":
                    if role != "admin":
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Admin được thu hồi phiên/tài khoản (SEC 02)."})
                        return
                    body = self._read_json()
                    target_user = (body.get("username") or "").strip()
                    if not target_user:
                        raise ValueError("Thiếu username cần thu hồi.")
                    res = store.revoke_user(
                        target_user,
                        reason=body.get("reason") or "admin_revoked",
                        deactivate_user=bool(body.get("deactivate_user", False)),
                        actor_username=actor,
                        actor_role=role,
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return

                if path == "/api/auth/reactivate":
                    if role != "admin":
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Admin được kích hoạt lại tài khoản."})
                        return
                    body = self._read_json()
                    target_user = (body.get("username") or "").strip()
                    if not target_user:
                        raise ValueError("Thiếu username cần kích hoạt lại.")
                    res = store.reactivate_user(target_user, actor_username=actor, actor_role=role)
                    self._send_json(HTTPStatus.OK, res)
                    return

                if path == "/api/intake/csv":
                    body = self._read_json()
                    schema_name = (body.get("schema") or "").strip()
                    csv_text = body.get("csv_text") or ""
                    filename = (body.get("filename") or "upload.csv").strip()
                    tombstones = body.get("tombstones") if isinstance(body.get("tombstones"), list) else None
                    result = store.ingest_csv_text(csv_text, schema_name, source_name=filename, tombstones=tombstones, actor=actor)
                    store.audit(actor, role, "intake.csv", "batch", result["batch_id"], 201, {"filename": filename, "schema": schema_name})
                    self._send_json(HTTPStatus.CREATED, result)
                    return

                if path == "/api/tombstones":
                    if role not in {"reviewer", "admin"}:
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được gửi yêu cầu xóa tombstone (DAT 08)."})
                        return
                    body = self._read_json()
                    res = store.apply_tombstones(
                        body.get("record_ids") or [],
                        reason=body.get("reason") or "",
                        actor=actor,
                        batch_id=body.get("batch_id") or "",
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return

                if path == "/api/sample/load":
                    results = store.load_sample_data(actor=actor)
                    store.audit(actor, role, "intake.load_sample", "sample", "3_csvs", 201)
                    self._send_json(HTTPStatus.CREATED, {"loaded": len(results), "batches": results})
                    return

                if path == "/api/reset":
                    if role != "admin":
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ vai trò Admin được xóa dữ liệu phiên."})
                        return
                    store.reset(actor_username=actor, actor_role=role)
                    self._send_json(HTTPStatus.OK, {"status": "reset"})
                    return

                if path.startswith("/api/items/") and path.endswith("/review"):
                    parts = path.strip("/").split("/")
                    if len(parts) == 4 and parts[2].isdigit():
                        if role not in {"reviewer", "admin"}:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được duyệt bản ghi."})
                            return
                        item_id = int(parts[2])
                        body = self._read_json()
                        updated = store.update_review(
                            item_id,
                            (body.get("review_status") or "").strip(),
                            body.get("review_note") or "",
                            role=role,
                        )
                        store.audit(actor, role, "item.review", "item", item_id, 200, {"review_status": updated["review_status"]})
                        self._send_json(HTTPStatus.OK, updated)
                        return

                if path.startswith("/api/items/") and path.endswith("/themes"):
                    parts = path.strip("/").split("/")
                    if len(parts) == 4 and parts[2].isdigit():
                        item_id = int(parts[2])
                        body = self._read_json()
                        updated = store.update_themes(
                            item_id,
                            body.get("themes") if "themes" in body else [],
                            body.get("sentiment_hint"),
                            reason=body.get("reason") or "",
                            role=role,
                            aspect_sentiments=body.get("aspect_sentiments"),
                            adjudication_status=body.get("adjudication_status"),
                            actor_username=actor,
                        )
                        store.audit(actor, role, "item.override_themes", "item", item_id, 200, {"themes": updated["themes"]})
                        self._send_json(HTTPStatus.OK, updated)
                        return

                if path == "/api/reports":
                    body = self._read_json()
                    report = store.create_report(
                        body.get("title") or "",
                        body.get("notes") or "",
                        role=role,
                    )
                    store.audit(actor, role, "report.create", "report", report["id"], 201)
                    self._send_json(HTTPStatus.CREATED, report)
                    return

                if path.startswith("/api/reports/") and path.endswith("/status"):
                    parts = path.strip("/").split("/")
                    if len(parts) == 4 and parts[2].isdigit():
                        body = self._read_json()
                        next_status = (body.get("status") or "").strip()
                        if next_status in {"approved", "rejected", "superseded"} and role not in {"reviewer", "admin"}:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được phê duyệt, từ chối hoặc vô hiệu hóa báo cáo."})
                            return
                        updated = store.update_report_status(
                            int(parts[2]),
                            next_status,
                            body.get("notes"),
                            role=role,
                        )
                        store.audit(actor, role, "report.status", "report", parts[2], 200, {"status": next_status})
                        self._send_json(HTTPStatus.OK, updated)
                        return

                if path == "/api/actions":
                    body = self._read_json()
                    created = store.create_action(
                        body.get("title") or "",
                        body.get("theme_name") or "",
                        body.get("owner") or "",
                        body.get("due_date") or "",
                        body.get("evidence_ref") or "",
                    )
                    store.audit(actor, role, "action.create", "action", created["id"], 201)
                    self._send_json(HTTPStatus.CREATED, created)
                    return

                if path == "/api/groups":
                    if role not in {"reviewer", "admin"}:
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được xác nhận gom nhóm bản ghi (DAT 05)."})
                        return
                    body = self._read_json()
                    created = store.create_group(
                        body.get("item_ids") or [],
                        group_type=body.get("group_type") or "forwarded_duplicate",
                        reason=body.get("reason") or "",
                        actor=actor,
                        role=role,
                    )
                    self._send_json(HTTPStatus.CREATED, created)
                    return

                if path.startswith("/api/groups/") and path.endswith("/reverse"):
                    parts = path.strip("/").split("/")
                    if len(parts) == 4:
                        if role not in {"reviewer", "admin"}:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được hoàn tác gom nhóm (DAT 05)."})
                            return
                        body = self._read_json()
                        updated = store.reverse_group(
                            parts[2],
                            reason=body.get("reason") or "",
                            actor=actor,
                            role=role,
                        )
                        self._send_json(HTTPStatus.OK, updated)
                        return

                if path == "/api/ops/retention":
                    if role != "admin":
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Admin được chạy chính sách retention (SEC 06)."})
                        return
                    body = self._read_json()
                    res = apply_retention(
                        store,
                        raw_days=int(body.get("raw_days", 90)),
                        corpus_days=int(body.get("corpus_days", 365)),
                        dry_run=bool(body.get("dry_run", True)),
                        actor=actor,
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return

                if path == "/api/ops/backup":
                    if role != "admin":
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Admin được tạo bản sao lưu (NFR 07)."})
                        return
                    body = self._read_json()
                    backup_dir = body.get("backup_dir") or str(store.db_path.parent / "backups")
                    res = create_backup(store, backup_dir=backup_dir, actor=actor)
                    self._send_json(HTTPStatus.CREATED, res)
                    return

                if path == "/api/ops/export-exit":
                    if role != "admin":
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Admin được xuất gói thoát hệ thống (DEL 06)."})
                        return
                    body = self._read_json()
                    out_dir = body.get("output_dir") or str(store.db_path.parent / "exit_export")
                    res = export_portable_exit(store, output_dir=out_dir, actor=actor, create_zip=bool(body.get("create_zip", True)))
                    self._send_json(HTTPStatus.CREATED, res)
                    return

                if path.startswith("/api/actions/") and path.endswith("/status"):
                    parts = path.strip("/").split("/")
                    if len(parts) == 4 and parts[2].isdigit():
                        if role not in {"reviewer", "admin"}:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được cập nhật quyết định hành động."})
                            return
                        body = self._read_json()
                        updated = store.update_action_status(
                            int(parts[2]),
                            (body.get("status") or "").strip(),
                            outcome_note=body.get("outcome_note"),
                        )
                        store.audit(actor, role, "action.status", "action", parts[2], 200, {"status": updated["status"]})
                        self._send_json(HTTPStatus.OK, updated)
                        return

                if path == "/api/lexicon":
                    if role not in {"reviewer", "admin"}:
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được cập nhật thư viện từ ngữ."})
                        return
                    body = self._read_json()
                    saved_rules = (
                        save_priority_rules(body["priority_rules"], store.config_dir)
                        if "priority_rules" in body
                        else load_priority_rules(store.config_dir)
                    )
                    saved_lib = save_keyword_library(body, store.config_dir)
                    store.audit(actor, role, "lexicon.save", "config", "keyword_library", 200)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "priority_rules": saved_rules,
                            "theme_keywords": saved_lib["theme_keywords"],
                            "negative_hints": saved_lib["negative_hints"],
                            "positive_hints": saved_lib["positive_hints"],
                        },
                    )
                    return

                if path == "/api/lexicon/test":
                    body = self._read_json()
                    use_ai = bool(body.get("use_ai", True))
                    result = analyze_with_ai_fallback(
                        body.get("text") or "",
                        config_dir=store.config_dir,
                        use_ai=use_ai,
                    )
                    self._send_json(HTTPStatus.OK, result)
                    return

                if path == "/api/ai/config":
                    if role not in {"reviewer", "admin"}:
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được cấu hình kết nối AI."})
                        return
                    body = self._read_json()
                    saved_cfg = save_ai_config(body, store.config_dir)
                    store.audit(actor, role, "ai.config_save", "config", "ai_config", 200, {"enabled": saved_cfg["enabled"]})
                    self._send_json(HTTPStatus.OK, public_ai_config(saved_cfg))
                    return

                if path == "/api/ai/health":
                    try:
                        health = check_colab_health(store.config_dir)
                        self._send_json(HTTPStatus.OK, {"ok": True, "remote": health})
                    except Exception as exc:
                        self._send_json(HTTPStatus.BAD_GATEWAY, {"ok": False, "error": f"Không kết nối được Colab Pro: {exc}"})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Không tìm thấy đường dẫn: {path}"})
            except PermissionError as exc:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
            except KeyError as exc:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Lỗi máy chủ: {exc}"})

    return VocRequestHandler


class _ExclusiveThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def create_server(host="127.0.0.1", port=8000, store=None):
    active_store = store or VocStore()
    handler = make_handler(active_store)
    return _ExclusiveThreadingHTTPServer((host, port), handler)


def main(argv=None):
    default_host = "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"
    default_port = int(os.environ.get("PORT", "8000"))
    parser = argparse.ArgumentParser(description="VoC Insight Workspace Web Server")
    parser.add_argument("--host", default=default_host)
    parser.add_argument("--port", type=int, default=default_port)
    args = parser.parse_args(argv)

    server = create_server(host=args.host, port=args.port)
    base_url = f"http://{args.host}:{args.port}"
    print(f"VoC Insight Workspace running at {base_url}")
    print(f"  Portal:   {base_url}/")
    print(f"  Employee: {base_url}/employee")
    print(f"  Customer: {base_url}/customer")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
