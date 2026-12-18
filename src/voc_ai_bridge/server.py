"""Python AI Engine & 5-Layer Core Microservice for Rust Axum Backend.

Exposes internal HTTP/JSON endpoints on port 8001 (default):
- GET  /health
- GET  /ai/providers
- POST /ai/analyze
- POST /intake/validate
- POST /intake/ingest
- POST /reports/generate
"""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, Response, jsonify, request

from voc_app.service import VocService


def create_ai_bridge_app(project_root: Path | None = None) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False
    svc = VocService(project_root=project_root)

    @app.get("/health")
    def health() -> Response:
        return jsonify({"status": "ok", "service": "songnhat-python-ai-engine"})

    @app.get("/ai/providers")
    def providers() -> Response:
        return jsonify({"providers": svc.get_ai_providers()})

    @app.get("/ai/evaluation")
    def evaluation() -> Response:
        summary = svc._read_json_safe(svc.classification_summary_path, {})
        hybrid_path = svc.nlp_dir / "hybrid_benchmark_report.json"
        if hybrid_path.exists():
            summary["hybrid_benchmark"] = svc._read_json_safe(hybrid_path, {})
        return jsonify(summary)

    @app.get("/governance/taxonomy")
    def governance_taxonomy() -> Response:
        return jsonify({"taxonomy": svc.get_governance_info().get("taxonomy", [])})

    @app.post("/copilot/ask")
    def copilot_ask() -> Response:
        from voc_app.copilot import answer_copilot_query

        body = request.get_json(silent=True) or {}
        role = request.headers.get("X-Voc-Role", "admin")
        try:
            return jsonify(
                answer_copilot_query(
                    str(body.get("question", "")),
                    svc,
                    role=role,
                    history=body.get("history") if isinstance(body.get("history"), list) else None,
                )
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.delete("/item/<record_id>")
    def delete_item(record_id: str) -> Response:
        role = request.headers.get("X-Voc-Role", "admin")
        try:
            return jsonify(svc.delete_record(record_id, role=role))
        except PermissionError as exc:
            return jsonify({"error": str(exc)}), 403
        except KeyError as exc:
            return jsonify({"error": str(exc)}), 404

    @app.post("/review/sync")
    def review_sync() -> Response:
        from voc_app.copilot import sync_embeddings_to_pg

        body = request.get_json(silent=True) or {}
        record_id = str(body.get("record_id", "")).strip()
        if record_id:
            records = svc._load_classifications()
            target = next((r for r in records if r["record_id"] == record_id), None)
            if target is not None:
                theme_id = body.get("new_theme_id")
                sentiment = body.get("new_sentiment")
                decision = str(body.get("decision", ""))
                if decision == "reject":
                    target["aspects"] = []
                    target["label_stage"] = "rejected"
                    target["needs_review"] = False
                elif decision in {"approve", "edit"}:
                    if decision == "edit" and (theme_id or sentiment):
                        old_aspects = target.get("aspects", [])
                        final_theme = theme_id or (old_aspects[0]["theme_id"] if old_aspects else "uncategorized")
                        final_sentiment = sentiment or (old_aspects[0]["sentiment"] if old_aspects else "neutral")
                        span_text = old_aspects[0].get("evidence_span", "") if old_aspects else "reviewed"
                        target["aspects"] = [{
                            "theme_id": final_theme,
                            "theme_label": svc._theme_label_map().get(final_theme, final_theme),
                            "sentiment": final_sentiment,
                            "evidence_span": span_text,
                            "span_start": old_aspects[0].get("span_start", 0) if old_aspects else 0,
                            "span_end": old_aspects[0].get("span_end", len(span_text)) if old_aspects else len(span_text),
                            "confidence": 1.0,
                        }]
                    target["label_stage"] = "reviewed"
                    target["needs_review"] = False
                svc._save_classifications(records)
                sync_embeddings_to_pg([target], svc._load_normalized_index())
        return jsonify({"status": "synced", "record_id": record_id})

    @app.get("/intelligence/summary")
    def intelligence_summary() -> Response:
        from voc_app.copilot import get_intelligence_summary

        role = request.headers.get("X-Voc-Role", "admin")
        return jsonify(get_intelligence_summary(svc, role=role))

    @app.post("/ai/analyze")
    def analyze() -> Response:
        body = request.get_json(silent=True) or {}
        try:
            res = svc.analyze_text_live(
                text=str(body.get("text", "")),
                provider_id=str(body.get("provider_id", "lexicon_baseline")),
            )
            return jsonify(res)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 503

    @app.post("/intake/validate")
    def intake_validate() -> Response:
        body = request.get_json(silent=True) or {}
        csv_text = str(body.get("csv_text", ""))
        schema = str(body.get("schema", "service_case_feedback"))
        if not csv_text.strip():
            return jsonify({"error": "CSV content is empty"}), 400
        try:
            return jsonify(svc.validate_uploaded_csv(csv_text, schema))
        except Exception as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/intake/ingest")
    def intake_ingest() -> Response:
        body = request.get_json(silent=True) or {}
        csv_text = str(body.get("csv_text", ""))
        schema = str(body.get("schema", "service_case_feedback"))
        provider_id = str(body.get("provider_id", "lexicon_baseline"))
        role = request.headers.get("X-Voc-Role", "admin")
        if not csv_text.strip():
            return jsonify({"error": "CSV content is empty"}), 400
        try:
            return jsonify(svc.ingest_csv_batch(csv_text, schema, provider_id=provider_id, role=role))
        except PermissionError as exc:
            return jsonify({"error": str(exc)}), 403
        except Exception as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/reports/generate")
    def reports_generate() -> Response:
        role = request.headers.get("X-Voc-Role", "admin")
        try:
            return jsonify(svc.generate_new_report(role=role))
        except PermissionError as exc:
            return jsonify({"error": str(exc)}), 403

    return app


def seed_demo_data_if_empty(project_root: Path | None = None) -> None:
    """Nạp dữ liệu pilot 5_layer_core vào PostgreSQL nếu bảng `items` còn trống.

    Giúp `docker compose up` trên máy mới có ngay 891 bản ghi demo thay vì dashboard rỗng.
    Tắt bằng VOC_SEED_DEMO=0 (ví dụ khi đã nạp dữ liệu thật).
    """
    db_url = os.environ.get("DATABASE_URL", "").strip()
    if not db_url or os.environ.get("VOC_SEED_DEMO", "1").strip() == "0":
        return
    import importlib.util
    import time

    import psycopg2  # type: ignore

    root = project_root or Path(__file__).resolve().parents[2]
    # Chờ PostgreSQL + migration sẵn sàng (bảng items có thể chưa tồn tại ngay lúc khởi động)
    for _ in range(30):
        try:
            with psycopg2.connect(db_url) as conn, conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM items")
                count = cur.fetchone()[0]
            break
        except Exception:
            time.sleep(2)
    else:
        print("[seed] PostgreSQL/bảng items chưa sẵn sàng — bỏ qua nạp demo.", flush=True)
        return
    if count:
        return
    spec = importlib.util.spec_from_file_location("sync_5layer_to_pg", root / "scripts" / "sync_5layer_to_pg.py")
    if spec is None or spec.loader is None:
        return
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        mod.sync_to_postgres(db_url)
    except Exception as exc:  # không chặn service nếu nạp demo lỗi
        print(f"[seed] Nạp dữ liệu demo thất bại: {exc}", flush=True)


if __name__ == "__main__":
    seed_demo_data_if_empty()
    port = int(os.environ.get("AI_ENGINE_PORT", "8001"))
    create_ai_bridge_app().run(host="0.0.0.0", port=port, debug=False)
