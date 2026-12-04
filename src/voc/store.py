"""SQLite-backed workspace store for VoC batches, items, and human review decisions."""
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sqlite3
import uuid

from .ai_client import analyze_with_ai_fallback
from .counting import count_units, nps, theme_share
from .rules import analyze_text, load_taxonomy
from .schemas import SCHEMAS
from .validator import validate_rows


DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "runtime" / "voc_workspace.db"
DEFAULT_SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data" / "sample"
VALID_ROLES = {"analyst", "reviewer", "admin"}


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _can_view_restricted(role):
    return (role or "analyst").strip().lower() in {"reviewer", "admin"}


class VocStore:
    def __init__(self, db_path=None, config_dir=None):
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.config_dir = config_dir
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self):
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS batches (
                    batch_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    schema_name TEXT NOT NULL,
                    received INTEGER NOT NULL,
                    accepted INTEGER NOT NULL,
                    quarantined INTEGER NOT NULL,
                    duplicate_retries INTEGER NOT NULL,
                    unknown_date INTEGER NOT NULL,
                    unanalyzed INTEGER NOT NULL,
                    reasons_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    batch_id TEXT NOT NULL,
                    record_id TEXT NOT NULL,
                    record_version TEXT NOT NULL,
                    schema_name TEXT NOT NULL,
                    source_system TEXT NOT NULL,
                    event_time TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    author_role TEXT NOT NULL,
                    customer_key TEXT NOT NULL,
                    case_key TEXT NOT NULL,
                    text TEXT NOT NULL,
                    rating TEXT NOT NULL,
                    access_label TEXT NOT NULL,
                    status TEXT NOT NULL,
                    quarantine_reason TEXT NOT NULL,
                    themes_json TEXT NOT NULL,
                    priority_flags_json TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    sentiment_hint TEXT NOT NULL,
                    review_status TEXT NOT NULL DEFAULT 'pending',
                    review_note TEXT NOT NULL DEFAULT '',
                    reviewed_at TEXT NOT NULL DEFAULT '',
                    override_reason TEXT NOT NULL DEFAULT '',
                    override_by_role TEXT NOT NULL DEFAULT '',
                    override_at TEXT NOT NULL DEFAULT '',
                    aspect_sentiments_json TEXT NOT NULL DEFAULT '{}',
                    predicted_themes_json TEXT NOT NULL DEFAULT '[]',
                    predicted_aspect_sentiments_json TEXT NOT NULL DEFAULT '{}',
                    adjudication_status TEXT NOT NULL DEFAULT 'resolved',
                    FOREIGN KEY (batch_id) REFERENCES batches(batch_id)
                );

                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    created_by_role TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft',
                    summary_json TEXT NOT NULL,
                    citations_json TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS action_proposals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    theme_name TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    due_date TEXT NOT NULL DEFAULT '',
                    evidence_ref TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'proposed',
                    created_at TEXT NOT NULL,
                    outcome_note TEXT NOT NULL DEFAULT '',
                    completed_at TEXT NOT NULL DEFAULT ''
                );
                """
            )
            self._ensure_columns(
                conn,
                "items",
                [
                    ("override_reason", "TEXT NOT NULL DEFAULT ''"),
                    ("override_by_role", "TEXT NOT NULL DEFAULT ''"),
                    ("override_at", "TEXT NOT NULL DEFAULT ''"),
                    ("aspect_sentiments_json", "TEXT NOT NULL DEFAULT '{}'"),
                    ("predicted_themes_json", "TEXT NOT NULL DEFAULT '[]'"),
                    ("predicted_aspect_sentiments_json", "TEXT NOT NULL DEFAULT '{}'"),
                    ("adjudication_status", "TEXT NOT NULL DEFAULT 'resolved'"),
                ],
            )
            self._ensure_columns(
                conn,
                "action_proposals",
                [
                    ("outcome_note", "TEXT NOT NULL DEFAULT ''"),
                    ("completed_at", "TEXT NOT NULL DEFAULT ''"),
                ],
            )

    @staticmethod
    def _ensure_columns(conn, table, columns):
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        for col_name, col_def in columns:
            if col_name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")

    def reset(self):
        with self._connect() as conn:
            conn.execute("DELETE FROM items")
            conn.execute("DELETE FROM batches")
            conn.execute("DELETE FROM reports")
            conn.execute("DELETE FROM action_proposals")

    def ingest_rows(self, rows, schema_name, source_name="manual"):
        manifest = validate_rows(rows, schema_name)
        batch_id = f"B-{uuid.uuid4().hex[:8]}"
        created_at = _utc_now()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO batches (
                    batch_id, created_at, source_name, schema_name,
                    received, accepted, quarantined, duplicate_retries,
                    unknown_date, unanalyzed, reasons_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch_id,
                    created_at,
                    source_name,
                    schema_name,
                    manifest.received,
                    manifest.accepted,
                    manifest.quarantined,
                    manifest.duplicate_retries,
                    manifest.unknown_date,
                    manifest.unanalyzed,
                    json.dumps(manifest.reasons, ensure_ascii=False),
                ),
            )

            for row in manifest.accepted_rows:
                analysis = analyze_with_ai_fallback(row.get("text") or "", config_dir=self.config_dir)
                conn.execute(
                    """
                    INSERT INTO items (
                        batch_id, record_id, record_version, schema_name,
                        source_system, event_time, channel, author_role,
                        customer_key, case_key, text, rating, access_label,
                        status, quarantine_reason, themes_json,
                        priority_flags_json, evidence_json, sentiment_hint,
                        review_status, aspect_sentiments_json,
                        predicted_themes_json, predicted_aspect_sentiments_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        batch_id,
                        (row.get("record_id") or "").strip(),
                        (row.get("record_version") or "").strip(),
                        schema_name,
                        (row.get("source_system") or "").strip(),
                        (row.get("event_time") or "").strip(),
                        (row.get("channel") or "").strip(),
                        (row.get("author_role") or "unknown").strip() or "unknown",
                        (row.get("customer_key") or "").strip(),
                        (row.get("case_key") or "").strip(),
                        row.get("text") or "",
                        (row.get("rating") or "").strip(),
                        (row.get("access_label") or "").strip(),
                        "accepted",
                        "",
                        json.dumps(analysis["themes"], ensure_ascii=False),
                        json.dumps(analysis["priority_flags"], ensure_ascii=False),
                        json.dumps(analysis["evidence"], ensure_ascii=False),
                        analysis["sentiment_hint"],
                        "pending",
                        json.dumps(analysis.get("aspect_sentiments") or {}, ensure_ascii=False),
                        json.dumps(analysis["themes"], ensure_ascii=False),
                        json.dumps(analysis.get("aspect_sentiments") or {}, ensure_ascii=False),
                    ),
                )

            for row in manifest.quarantined_rows:
                conn.execute(
                    """
                    INSERT INTO items (
                        batch_id, record_id, record_version, schema_name,
                        source_system, event_time, channel, author_role,
                        customer_key, case_key, text, rating, access_label,
                        status, quarantine_reason, themes_json,
                        priority_flags_json, evidence_json, sentiment_hint,
                        review_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        batch_id,
                        (row.get("record_id") or "").strip(),
                        (row.get("record_version") or "").strip(),
                        schema_name,
                        (row.get("source_system") or "").strip(),
                        (row.get("event_time") or "").strip(),
                        (row.get("channel") or "").strip(),
                        (row.get("author_role") or "").strip(),
                        (row.get("customer_key") or "").strip(),
                        (row.get("case_key") or "").strip(),
                        row.get("text") or "",
                        (row.get("rating") or "").strip(),
                        (row.get("access_label") or "").strip(),
                        "quarantined",
                        row.get("_reason") or "unknown",
                        "[]",
                        "[]",
                        "[]",
                        "neutral",
                        "pending",
                    ),
                )

        with self._connect() as conn:
            created_rows = [
                self._serialize_item(r)
                for r in conn.execute(
                    "SELECT * FROM items WHERE batch_id = ? ORDER BY id ASC",
                    (batch_id,),
                ).fetchall()
            ]

        return {
            "batch_id": batch_id,
            "manifest": manifest.summary(),
            "reconciled": manifest.reconcile(),
            "units": count_units(manifest.accepted_rows),
            "created_items": created_rows,
        }

    def ingest_csv_text(self, csv_text, schema_name, source_name="upload.csv"):
        if schema_name not in SCHEMAS:
            raise ValueError(f"Schema không hợp lệ: {schema_name}")
        cleaned = csv_text.lstrip("\ufeff")
        reader = csv.DictReader(io.StringIO(cleaned))
        missing = [c for c in SCHEMAS[schema_name] if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"Thiếu cột: {missing}")
        return self.ingest_rows(list(reader), schema_name, source_name=source_name)

    def ingest_single_feedback(self, payload, source_name="web_form"):
        schema_name = (payload.get("schema") or "service_case_feedback").strip()
        if schema_name not in SCHEMAS:
            raise ValueError(f"Schema không hợp lệ: {schema_name}")

        now = _utc_now()
        record_id = (payload.get("record_id") or f"WEB-{uuid.uuid4().hex[:6].upper()}").strip()
        row = {col: "" for col in SCHEMAS[schema_name]}
        row.update({
            "record_id": record_id,
            "record_version": str(payload.get("record_version") or "1").strip(),
            "source_system": (payload.get("source_system") or source_name).strip(),
            "event_time": (payload.get("event_time") if "event_time" in payload else now) or "",
            "extraction_time": now,
            "import_time": now,
            "channel": (payload.get("channel") or "web").strip(),
            "author_role": (payload.get("author_role") or "customer").strip(),
            "customer_key": (payload.get("customer_key") or "").strip(),
            "case_key": (payload.get("case_key") or "").strip(),
            "text": payload.get("text") or "",
            "access_label": (payload.get("access_label") or "internal").strip(),
        })
        if schema_name == "survey_response":
            row["question_id"] = (payload.get("question_id") or "Q1").strip()
            row["rating"] = str(payload.get("rating") if payload.get("rating") is not None else "").strip()
            row["rating_scale"] = (payload.get("rating_scale") or "0-10").strip()
        elif schema_name == "service_case_feedback":
            row["product_id"] = (payload.get("product_id") or "").strip()
            row["site"] = (payload.get("site") or "").strip()
            row["case_status"] = (payload.get("case_status") or "open").strip()

        return self.ingest_rows([row], schema_name, source_name=source_name)

    def load_sample_data(self, sample_dir=None):
        base = Path(sample_dir) if sample_dir else DEFAULT_SAMPLE_DIR
        results = []
        mapping = [
            ("service_case_feedback.csv", "service_case_feedback"),
            ("survey_response.csv", "survey_response"),
            ("curated_correspondence.csv", "curated_correspondence"),
        ]
        for filename, schema_name in mapping:
            path = base / filename
            if path.exists():
                csv_text = path.read_text(encoding="utf-8-sig")
                results.append(self.ingest_csv_text(csv_text, schema_name, source_name=filename))
        return results

    def _serialize_item(self, row):
        return {
            "id": row["id"],
            "batch_id": row["batch_id"],
            "record_id": row["record_id"],
            "record_version": row["record_version"],
            "schema_name": row["schema_name"],
            "source_system": row["source_system"],
            "event_time": row["event_time"],
            "channel": row["channel"],
            "author_role": row["author_role"],
            "customer_key": row["customer_key"],
            "case_key": row["case_key"],
            "text": row["text"],
            "rating": row["rating"],
            "access_label": row["access_label"],
            "status": row["status"],
            "quarantine_reason": row["quarantine_reason"],
            "themes": json.loads(row["themes_json"]),
            "priority_flags": json.loads(row["priority_flags_json"]),
            "evidence": json.loads(row["evidence_json"]),
            "sentiment_hint": row["sentiment_hint"],
            "review_status": row["review_status"],
            "review_note": row["review_note"],
            "reviewed_at": row["reviewed_at"],
            "override_reason": row["override_reason"],
            "override_by_role": row["override_by_role"],
            "override_at": row["override_at"],
            "aspect_sentiments": json.loads(row["aspect_sentiments_json"] or "{}"),
            "predicted_themes": json.loads(row["predicted_themes_json"] or "[]"),
            "predicted_aspect_sentiments": json.loads(row["predicted_aspect_sentiments_json"] or "{}"),
            "adjudication_status": row["adjudication_status"] or "resolved",
        }

    def list_items(
        self,
        status=None,
        theme=None,
        priority_only=False,
        review_status=None,
        search=None,
        schema_name=None,
        role="admin",
        abstention_only=False,
        adjudication_status=None,
    ):
        query = "SELECT * FROM items WHERE 1=1"
        params = []
        if not _can_view_restricted(role):
            query += " AND LOWER(access_label) != 'restricted'"
        if status in {"accepted", "quarantined"}:
            query += " AND status = ?"
            params.append(status)
        if review_status in {"pending", "approved", "rejected"}:
            query += " AND review_status = ?"
            params.append(review_status)
        if adjudication_status in {"resolved", "unresolved"}:
            query += " AND adjudication_status = ?"
            params.append(adjudication_status)
        if schema_name and schema_name in SCHEMAS:
            query += " AND schema_name = ?"
            params.append(schema_name)
        query += " ORDER BY id DESC"

        with self._connect() as conn:
            rows = [self._serialize_item(r) for r in conn.execute(query, params).fetchall()]

        if priority_only:
            rows = [r for r in rows if r["priority_flags"]]
        if abstention_only:
            rows = [r for r in rows if not r["themes"]]
        if theme:
            rows = [r for r in rows if theme in r["themes"]]
        if search:
            q = search.strip().lower()
            rows = [
                r for r in rows
                if q in r["text"].lower()
                or q in r["record_id"].lower()
                or q in r["customer_key"].lower()
                or q in r["case_key"].lower()
            ]
        return rows

    def update_themes(
        self,
        item_id,
        themes,
        sentiment_hint=None,
        reason="",
        role="admin",
        aspect_sentiments=None,
        adjudication_status=None,
    ):
        if not isinstance(themes, list):
            raise ValueError("themes phải là danh sách.")
        cleaned = [str(t).strip() for t in themes if str(t).strip()]
        valid_sentiments = {"negative", "positive", "mixed", "neutral"}
        override_reason = (reason or "").strip()
        override_role = (role or "admin").strip().lower()
        now = _utc_now()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM items WHERE id = ?", (int(item_id),)).fetchone()
            if not row:
                raise KeyError(f"Không tìm thấy item id={item_id}")
            if not _can_view_restricted(override_role) and (row["access_label"] or "").strip().lower() == "restricted":
                raise PermissionError("Vai trò hiện tại không có quyền chỉnh sửa bản ghi restricted.")
            next_sentiment = (
                sentiment_hint.strip()
                if isinstance(sentiment_hint, str) and sentiment_hint.strip() in valid_sentiments
                else row["sentiment_hint"]
            )
            existing_aspects = json.loads(row["aspect_sentiments_json"] or "{}")
            next_aspects = {}
            if isinstance(aspect_sentiments, dict):
                for t in cleaned:
                    val = str(aspect_sentiments.get(t) or existing_aspects.get(t) or next_sentiment).strip().lower()
                    next_aspects[t] = val if val in valid_sentiments else next_sentiment
            else:
                for t in cleaned:
                    next_aspects[t] = existing_aspects.get(t) or next_sentiment

            next_adj = row["adjudication_status"] or "resolved"
            if adjudication_status is not None:
                adj_clean = str(adjudication_status).strip().lower()
                if adj_clean not in {"resolved", "unresolved"}:
                    raise ValueError(f"Trạng thái trọng tài không hợp lệ: {adjudication_status}")
                next_adj = adj_clean

            conn.execute(
                """
                UPDATE items
                SET themes_json = ?, sentiment_hint = ?, aspect_sentiments_json = ?,
                    adjudication_status = ?,
                    override_reason = ?, override_by_role = ?, override_at = ?
                WHERE id = ?
                """,
                (
                    json.dumps(cleaned, ensure_ascii=False),
                    next_sentiment,
                    json.dumps(next_aspects, ensure_ascii=False),
                    next_adj,
                    override_reason,
                    override_role,
                    now,
                    int(item_id),
                ),
            )
            updated = conn.execute("SELECT * FROM items WHERE id = ?", (int(item_id),)).fetchone()
        return self._serialize_item(updated)

    def get_theme_evaluation(self, role="admin"):
        """Compare initial predicted themes/aspects against human-edited labels (AT 01 / AT 02)."""
        items = self.list_items(status="accepted", role=role)
        taxonomy = load_taxonomy(self.config_dir)
        theme_names = [t["theme_name"] for t in taxonomy] or [
            "response_time",
            "quotation_clarity",
            "delivery_communication",
            "product_documentation",
            "service_coordination",
            "reported_product_concern",
        ]

        per_theme = []
        f1_values = []
        for t in theme_names:
            tp = fp = fn = pos_cnt = neg_cnt = 0
            for item in items:
                gold = set(item["themes"])
                pred = set(item["predicted_themes"] or [])
                if t in gold and t in pred:
                    tp += 1
                elif t in pred and t not in gold:
                    fp += 1
                elif t in gold and t not in pred:
                    fn += 1
                if t in gold:
                    s = (item["aspect_sentiments"] or {}).get(t) or item["sentiment_hint"]
                    if s == "positive":
                        pos_cnt += 1
                    elif s == "negative":
                        neg_cnt += 1
            support = tp + fn
            prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
            if support > 0:
                f1_values.append(f1)
            per_theme.append({
                "theme_name": t,
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "support": support,
                "precision": round(prec, 3),
                "recall": round(rec, 3),
                "f1": round(f1, 3),
                "positive_count": pos_cnt,
                "negative_count": neg_cnt,
            })

        macro_f1 = round(sum(f1_values) / len(f1_values), 3) if f1_values else 0.0
        abstention_count = sum(1 for i in items if not i["themes"])
        unresolved_count = sum(1 for i in items if i["adjudication_status"] == "unresolved")
        overridden_count = sum(1 for i in items if i["override_at"])
        return {
            "evaluated_items": len(items),
            "macro_f1": macro_f1,
            "abstention_count": abstention_count,
            "unresolved_count": unresolved_count,
            "overridden_count": overridden_count,
            "themes": per_theme,
        }

    def update_review(self, item_id, review_status, review_note=""):
        if review_status not in {"pending", "approved", "rejected"}:
            raise ValueError(f"Trạng thái duyệt không hợp lệ: {review_status}")
        reviewed_at = "" if review_status == "pending" else _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE items
                SET review_status = ?, review_note = ?, reviewed_at = ?
                WHERE id = ?
                """,
                (review_status, (review_note or "").strip(), reviewed_at, int(item_id)),
            )
            if cur.rowcount == 0:
                raise KeyError(f"Không tìm thấy item id={item_id}")
            row = conn.execute("SELECT * FROM items WHERE id = ?", (int(item_id),)).fetchone()
        return self._serialize_item(row)

    def get_summary(self, role="admin"):
        allow_restricted = _can_view_restricted(role)
        with self._connect() as conn:
            batches = [dict(r) for r in conn.execute("SELECT * FROM batches ORDER BY created_at DESC").fetchall()]
            if allow_restricted:
                all_items = [self._serialize_item(r) for r in conn.execute("SELECT * FROM items").fetchall()]
            else:
                all_items = [
                    self._serialize_item(r)
                    for r in conn.execute("SELECT * FROM items WHERE LOWER(access_label) != 'restricted'").fetchall()
                ]

        accepted = [i for i in all_items if i["status"] == "accepted"]
        quarantined = [i for i in all_items if i["status"] == "quarantined"]

        units = count_units(accepted)
        labels_per_item = [i["themes"] for i in accepted]
        taxonomy = load_taxonomy(self.config_dir)
        theme_names = [t["theme_name"] for t in taxonomy] or [
            "response_time",
            "quotation_clarity",
            "delivery_communication",
            "product_documentation",
            "service_coordination",
            "reported_product_concern",
        ]

        theme_stats = []
        for tname in theme_names:
            matching_items = [i for i in accepted if tname in i["themes"]]
            distinct_customers = {
                i["customer_key"].strip()
                for i in matching_items
                if (i.get("customer_key") or "").strip()
            }
            hits = len(matching_items)
            theme_stats.append({
                "theme_name": tname,
                "count": hits,
                "share_pct": theme_share(labels_per_item, tname, len(accepted)),
                "distinct_customers": len(distinct_customers),
                "suppressed": False,
                "suppression_reason": "",
            })

        # SEC 04.1: Minimum k=5 known distinct customers per non-empty segment
        primary_suppressed = []
        for seg in theme_stats:
            if seg["count"] > 0 and seg["distinct_customers"] < 5:
                seg["suppressed"] = True
                seg["suppression_reason"] = "below_k5"
                primary_suppressed.append(seg)

        # SEC 04.2: Complementary cell suppression when exactly 1 non-empty cell is suppressed
        complementary_applied = False
        if len(primary_suppressed) == 1:
            unsuppressed_non_empty = [
                s for s in theme_stats if s["count"] > 0 and not s["suppressed"]
            ]
            if unsuppressed_non_empty:
                smallest = min(
                    unsuppressed_non_empty,
                    key=lambda s: (s["distinct_customers"], s["count"]),
                )
                smallest["suppressed"] = True
                smallest["suppression_reason"] = "complementary_cell"
                complementary_applied = True

        # SEC 04.4: Period differencing check (YYYY-MM buckets)
        period_customers = {}
        for item in accepted:
            ev = (item.get("event_time") or "").strip()
            ck = (item.get("customer_key") or "").strip()
            if len(ev) >= 7 and ck:
                period = ev[:7]
                period_customers.setdefault(period, set()).add(ck)
        period_stats = []
        sorted_periods = sorted(period_customers.keys())
        period_diff_safe = len(sorted_periods) >= 2
        for idx, p in enumerate(sorted_periods):
            cset = period_customers[p]
            p_ok = len(cset) >= 5
            if not p_ok:
                period_diff_safe = False
            diff_ok = True
            if idx > 0:
                prev_set = period_customers[sorted_periods[idx - 1]]
                sym_diff = len(cset.symmetric_difference(prev_set))
                if sym_diff < 5:
                    diff_ok = False
                    period_diff_safe = False
            period_stats.append({
                "period": p,
                "distinct_customers": len(cset),
                "suppressed": not p_ok,
                "diff_safe": diff_ok,
            })

        suppressed_theme_names = [s["theme_name"] for s in theme_stats if s["suppressed"]]
        disclosure = {
            "min_customers_k": 5,
            "overall_known_customers": units["known_customers"],
            "overall_threshold_met": units["known_customers"] >= 5,
            "primary_suppressed_count": len(primary_suppressed),
            "complementary_suppression_applied": complementary_applied,
            "suppressed_segments": suppressed_theme_names,
            "ranking_safe": len(suppressed_theme_names) == 0 and units["known_customers"] >= 5,
            "period_differencing_safe": period_diff_safe,
            "periods": period_stats,
            "quote_preview_allowed": allow_restricted,
            "quote_policy_note": "5 khách hàng không làm trích dẫn nguyên văn trở nên an toàn; cần quyền case riêng (Reviewer/Admin) để xem trích dẫn gốc.",
        }

        ratings = [i["rating"] for i in accepted if i["rating"]]
        valid_ratings = [int(r) for r in ratings if str(r).strip().isdigit() and 0 <= int(r) <= 10]
        nps_breakdown = {
            "promoters": sum(1 for v in valid_ratings if v >= 9),
            "passives": sum(1 for v in valid_ratings if 7 <= v <= 8),
            "detractors": sum(1 for v in valid_ratings if v <= 6),
        }
        priority_items = [i for i in accepted if i["priority_flags"]]

        quarantine_reasons = {}
        for q in quarantined:
            reason = q["quarantine_reason"] or "unknown"
            quarantine_reasons[reason] = quarantine_reasons.get(reason, 0) + 1

        review_counts = {
            "pending": sum(1 for i in accepted if i["review_status"] == "pending"),
            "approved": sum(1 for i in accepted if i["review_status"] == "approved"),
            "rejected": sum(1 for i in accepted if i["review_status"] == "rejected"),
        }

        manifest_totals = {
            "batches": len(batches),
            "received": sum(b["received"] for b in batches),
            "accepted": len(accepted),
            "quarantined": len(quarantined),
            "duplicate_retries": sum(b["duplicate_retries"] for b in batches),
            "unknown_date": sum(1 for i in accepted if not i["event_time"]),
            "unanalyzed": sum(b["unanalyzed"] for b in batches),
        }

        return {
            "role": role,
            "can_view_restricted": allow_restricted,
            "disclosure_ok": disclosure["overall_threshold_met"],
            "disclosure": disclosure,
            "manifest": manifest_totals,
            "units": units,
            "nps": nps(ratings),
            "rating_count": len(valid_ratings),
            "nps_breakdown": nps_breakdown,
            "priority_count": len(priority_items),
            "review_counts": review_counts,
            "themes": theme_stats,
            "quarantine_reasons": quarantine_reasons,
            "recent_batches": batches[:10],
        }

    def create_report(self, title, notes="", role="admin"):
        summary = self.get_summary(role=role)
        allow_quotes = _can_view_restricted(role)
        permitted_items = self.list_items(status="accepted", role=role)
        citations = [
            {
                "id": i["id"],
                "record_id": i["record_id"],
                "schema_name": i["schema_name"],
                "customer_key": i["customer_key"] or "unknown",
                "case_key": i["case_key"] or "unknown",
                "themes": i["themes"],
                "priority_flags": i["priority_flags"],
                "text": i["text"] if allow_quotes else "[SEC 04: Trích dẫn nguyên văn bị ẩn - cần quyền case riêng (Reviewer/Admin)]",
                "quote_redacted": not allow_quotes,
                "review_status": i["review_status"],
            }
            for i in permitted_items[:25]
        ]
        now = _utc_now()
        report_title = (title or "").strip() or f"Báo cáo VoC ({now[:10]})"
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO reports (
                    title, created_at, created_by_role, status,
                    summary_json, citations_json, notes, updated_at
                ) VALUES (?, ?, ?, 'draft', ?, ?, ?, ?)
                """,
                (
                    report_title,
                    now,
                    role,
                    json.dumps(summary, ensure_ascii=False),
                    json.dumps(citations, ensure_ascii=False),
                    (notes or "").strip(),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (cur.lastrowid,)).fetchone()
        return self._serialize_report(row, role=role)

    def _serialize_report(self, row, role="admin"):
        allow_quotes = _can_view_restricted(role)
        raw_citations = json.loads(row["citations_json"])
        if allow_quotes:
            citations = raw_citations
        else:
            citations = [
                {
                    **c,
                    "customer_key": "[REDACTED]",
                    "case_key": "[REDACTED]",
                    "text": "[SEC 04: Trích dẫn nguyên văn bị ẩn - cần quyền case riêng (Reviewer/Admin)]",
                    "quote_redacted": True,
                }
                for c in raw_citations
            ]
        return {
            "id": row["id"],
            "title": row["title"],
            "created_at": row["created_at"],
            "created_by_role": row["created_by_role"],
            "status": row["status"],
            "summary": json.loads(row["summary_json"]),
            "citations": citations,
            "notes": row["notes"],
            "updated_at": row["updated_at"],
        }

    def list_reports(self, role="admin"):
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM reports ORDER BY id DESC").fetchall()
        return [self._serialize_report(r, role=role) for r in rows]

    def update_report_status(self, report_id, status, notes=None):
        if status not in {"draft", "under_review", "approved", "rejected", "superseded"}:
            raise ValueError(f"Trạng thái báo cáo không hợp lệ: {status}")
        now = _utc_now()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (int(report_id),)).fetchone()
            if not row:
                raise KeyError(f"Không tìm thấy báo cáo id={report_id}")
            next_notes = row["notes"] if notes is None else (notes or "").strip()
            conn.execute(
                "UPDATE reports SET status = ?, notes = ?, updated_at = ? WHERE id = ?",
                (status, next_notes, now, int(report_id)),
            )
            updated = conn.execute("SELECT * FROM reports WHERE id = ?", (int(report_id),)).fetchone()
        return self._serialize_report(updated)

    def list_actions(self):
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM action_proposals ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]

    def create_action(self, title, theme_name, owner, due_date="", evidence_ref=""):
        title = (title or "").strip()
        if not title:
            raise ValueError("Tiêu đề đề xuất hành động không được trống.")
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO action_proposals (
                    title, theme_name, owner, due_date, evidence_ref, status, created_at
                ) VALUES (?, ?, ?, ?, ?, 'proposed', ?)
                """,
                (
                    title,
                    (theme_name or "").strip() or "general",
                    (owner or "").strip() or "Unassigned",
                    (due_date or "").strip(),
                    (evidence_ref or "").strip(),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM action_proposals WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def update_action_status(self, action_id, status, outcome_note=None):
        if status not in {"proposed", "accepted", "deferred", "rejected", "completed"}:
            raise ValueError(f"Trạng thái hành động không hợp lệ: {status}")
        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM action_proposals WHERE id = ?", (int(action_id),)).fetchone()
            if not existing:
                raise KeyError(f"Không tìm thấy hành động id={action_id}")
            next_outcome = existing["outcome_note"] if outcome_note is None else (outcome_note or "").strip()
            completed_at = _utc_now() if status == "completed" else ""
            conn.execute(
                """
                UPDATE action_proposals
                SET status = ?, outcome_note = ?, completed_at = ?
                WHERE id = ?
                """,
                (status, next_outcome, completed_at, int(action_id)),
            )
            row = conn.execute("SELECT * FROM action_proposals WHERE id = ?", (int(action_id),)).fetchone()
        return dict(row)
