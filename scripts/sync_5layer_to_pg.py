"""Seed PostgreSQL from 5_layer_core pilot outputs (idempotent)."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def sync_to_postgres(database_url: str) -> None:
    import psycopg2  # type: ignore
    from psycopg2.extras import Json  # type: ignore

    from voc_app.service import VocService

    svc = VocService(project_root=PROJECT_ROOT)
    conn = psycopg2.connect(database_url)
    conn.autocommit = False
    try:
        cur = conn.cursor()
        # 1. Batch coverage
        cov = svc._read_json_safe(svc.coverage_path, {})
        if cov.get("batch_id"):
            cur.execute(
                """
                INSERT INTO batches (batch_id, source_version, load_mode, cutoff_time, extraction_time, import_time, is_stale, coverage_json)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (batch_id) DO UPDATE SET coverage_json = EXCLUDED.coverage_json
                """,
                (
                    cov["batch_id"],
                    cov.get("source_version", "v1"),
                    cov.get("load_mode", "snapshot"),
                    cov.get("cutoff_time"),
                    cov.get("extraction_time"),
                    cov.get("import_time", ""),
                    bool(cov.get("is_stale", False)),
                    Json(cov),
                ),
            )

        # 2. Items & Labels
        norm_index = svc._load_normalized_index_from_files()
        records = svc._load_classifications_from_files()
        for rec in records:
            rid = rec["record_id"]
            norm = norm_index.get(rid, {})
            raw_r = str(rec.get("rating", "")).strip()
            rating_val = float(raw_r) if raw_r else None
            cur.execute(
                """
                INSERT INTO items (
                    record_id, case_id, customer_id, channel, site, product_id,
                    event_time, author_role, attribution_type, rating, batch_id,
                    source_version, taxonomy_version, model_version, label_stage,
                    needs_review, uncertainty_reason, priority_flag, priority_keywords,
                    full_text, passage_anchor, status
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'ACTIVE')
                ON CONFLICT (record_id) DO NOTHING
                """,
                (
                    rid,
                    rec.get("case_id", "unknown"),
                    rec.get("customer_id", "unknown"),
                    rec.get("channel", "unknown"),
                    norm.get("site") or "unknown",
                    rec.get("product_id") or norm.get("product_id") or "unknown",
                    rec.get("event_time", "unknown"),
                    rec.get("author_role", "unknown"),
                    rec.get("attribution_type", "customer_report"),
                    rating_val,
                    rec.get("batch_id", "BATCH_DEFAULT"),
                    rec.get("source_version", ""),
                    rec.get("taxonomy_version", ""),
                    rec.get("model_version", ""),
                    rec.get("label_stage", "draft"),
                    bool(rec.get("needs_review")),
                    rec.get("uncertainty_reason", ""),
                    bool(rec.get("priority_flag")),
                    Json(rec.get("priority_keywords", [])),
                    norm.get("text", ""),
                    norm.get("passage_anchor", ""),
                ),
            )
            cur.execute("SELECT COUNT(*) FROM labels WHERE record_id = %s", (rid,))
            if cur.fetchone()[0] == 0:
                for asp in rec.get("aspects", []):
                    cur.execute(
                        """
                        INSERT INTO labels (
                            record_id, theme_id, theme_label, sentiment, evidence_span,
                            span_start, span_end, confidence, label_stage, taxonomy_version, model_version
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                        """,
                        (
                            rid,
                            asp["theme_id"],
                            asp.get("theme_label", asp["theme_id"]),
                            asp["sentiment"],
                            asp.get("evidence_span", ""),
                            int(asp.get("span_start", 0)),
                            int(asp.get("span_end", 0)),
                            float(asp.get("confidence", 0.7)),
                            rec.get("label_stage", "draft"),
                            rec.get("taxonomy_version", ""),
                            rec.get("model_version", ""),
                        ),
                    )

        # 3. Reports
        registry = svc._read_json_safe(svc.gov_dir / "report_registry.json", {"reports": {}})
        bundle = svc._read_json_safe(svc.bundle_path, {})
        for rpt_id, rpt in registry.get("reports", {}).items():
            cur.execute(
                """
                INSERT INTO report_registry (report_id, snapshot_id, policy_version, status, named_owner, decision_reason, bundle_json, updated_at, history_json)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (report_id) DO NOTHING
                """,
                (
                    rpt_id,
                    rpt.get("snapshot_id", ""),
                    rpt.get("policy_version", "policy-v1.0.0"),
                    rpt.get("status", "draft"),
                    rpt.get("named_owner"),
                    rpt.get("decision_reason", ""),
                    Json(bundle if bundle.get("report_id") == rpt_id else {}),
                    rpt.get("updated_at", ""),
                    Json(rpt.get("history", [])),
                ),
            )

        # 4. Quarantine
        if svc.quarantine_dir.exists():
            cur.execute("SELECT COUNT(*) FROM quarantine_items")
            if cur.fetchone()[0] == 0:
                for qcsv in sorted(svc.quarantine_dir.glob("*.csv")):
                    with qcsv.open("r", encoding="utf-8", newline="") as f:
                        for row in csv.DictReader(f):
                            cur.execute(
                                "INSERT INTO quarantine_items (source_file, record_id, reason, raw_preview) VALUES (%s,%s,%s,%s)",
                                (
                                    qcsv.name,
                                    row.get("record_id") or "MISSING",
                                    row.get("quarantine_reason") or row.get("reason") or "invalid",
                                    (row.get("text") or "")[:200],
                                ),
                            )
        conn.commit()
        print(f"Synced {len(records)} items to PostgreSQL.")
    finally:
        conn.close()


if __name__ == "__main__":
    db_url = os.environ.get("DATABASE_URL", "postgresql://voc:voc@localhost:5432/voc_insight")
    sync_to_postgres(db_url)
