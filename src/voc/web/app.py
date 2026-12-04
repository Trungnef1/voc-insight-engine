"""Zero-dependency HTTP server for the interactive VoC Insight Workspace.

Run:
    PYTHONPATH=src python -m voc.web.app --host 127.0.0.1 --port 8000
"""
import argparse
from http import HTTPStatus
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
from ..compliance import DEFAULT_RFP_HTML_PATH, get_compliance_report
from ..rules import (
    analyze_text,
    load_keyword_library,
    load_priority_rules,
    load_taxonomy,
    save_keyword_library,
    save_priority_rules,
)
from ..store import VALID_ROLES, VocStore


STATIC_DIR = Path(__file__).resolve().parent / "static"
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
            "author_role": body.get("author_role") or "customer",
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

        def _send_json(self, status, payload):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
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

        def _get_role(self, query=None):
            raw = self.headers.get("X-Voc-Role")
            if not raw and query:
                raw = (query.get("role") or [None])[0]
            role = (raw or "admin").strip().lower()
            if role not in VALID_ROLES:
                raise ValueError(f"Vai trò không hợp lệ: {role}")
            return role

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
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Không tìm thấy tệp RFP HTML trên máy chủ."})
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
                role = self._get_role(query)
                if path == "/api/summary":
                    self._send_json(HTTPStatus.OK, store.get_summary(role=role))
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
                    )
                    self._send_json(HTTPStatus.OK, {"items": items, "count": len(items), "role": role})
                    return

                if path == "/api/evaluation":
                    self._send_json(HTTPStatus.OK, store.get_theme_evaluation(role=role))
                    return

                if path == "/api/reports":
                    self._send_json(HTTPStatus.OK, {"reports": store.list_reports(role=role)})
                    return

                if path == "/api/actions":
                    self._send_json(HTTPStatus.OK, {"actions": store.list_actions()})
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
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

        def do_POST(self):
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)

            try:
                role = self._get_role(query)

                if path == "/api/intake/single":
                    body = self._read_json()
                    result = store.ingest_single_feedback(body, source_name="web_form")
                    self._send_json(HTTPStatus.CREATED, result)
                    return

                if path == "/api/intake/csv":
                    body = self._read_json()
                    schema_name = (body.get("schema") or "").strip()
                    csv_text = body.get("csv_text") or ""
                    filename = (body.get("filename") or "upload.csv").strip()
                    result = store.ingest_csv_text(csv_text, schema_name, source_name=filename)
                    self._send_json(HTTPStatus.CREATED, result)
                    return

                if path == "/api/webhook":
                    body = self._read_json()
                    mapped = _extract_webhook_payload(body)
                    result = store.ingest_single_feedback(mapped, source_name="webhook")
                    self._send_json(HTTPStatus.CREATED, result)
                    return

                if path == "/api/sample/load":
                    results = store.load_sample_data()
                    self._send_json(HTTPStatus.CREATED, {"loaded": len(results), "batches": results})
                    return

                if path == "/api/reset":
                    if role != "admin":
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ vai trò Admin được xóa dữ liệu phiên."})
                        return
                    store.reset()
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
                        )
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
                        )
                        self._send_json(HTTPStatus.OK, updated)
                        return

                if path == "/api/reports":
                    body = self._read_json()
                    report = store.create_report(
                        body.get("title") or "",
                        body.get("notes") or "",
                        role=role,
                    )
                    self._send_json(HTTPStatus.CREATED, report)
                    return

                if path.startswith("/api/reports/") and path.endswith("/status"):
                    parts = path.strip("/").split("/")
                    if len(parts) == 4 and parts[2].isdigit():
                        body = self._read_json()
                        next_status = (body.get("status") or "").strip()
                        if next_status in {"approved", "rejected"} and role not in {"reviewer", "admin"}:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ Reviewer hoặc Admin được phê duyệt hoặc từ chối báo cáo."})
                            return
                        updated = store.update_report_status(
                            int(parts[2]),
                            next_status,
                            body.get("notes"),
                        )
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
                    self._send_json(HTTPStatus.CREATED, created)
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
