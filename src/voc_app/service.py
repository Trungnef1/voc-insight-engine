"""Service layer bridging Python Core (`src/voc`) and 5-Layer Core (`5_layer_core`).

Enforces SongNhat AI-12 RFP boundaries:
- EX-01: No live audio/call processing (controlled static CSV exports only).
- EX-02: No autonomous customer messaging.
- EX-03: No CRM writeback (internal action register only).
- EX-04: No root-cause claims (themes & reported allegations only).
- EX-05: No technical equipment advice.
- EX-06: No employee KPI scoring.
- ANL-07: NPS/CSAT computed strictly from explicit survey rating fields, never from sentiment.
"""

from __future__ import annotations

import csv
import importlib.util
import io
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parents[2]

ROLE_PERMISSIONS: Dict[str, Dict[str, Any]] = {
    "admin": {
        "label": "Admin / VoC Lead",
        "allowed_channels": None,
        "can_review": True,
        "can_approve_reports": True,
        "can_manage_actions": True,
        "can_run_intake": True,
    },
    "reviewer": {
        "label": "Staff Reviewer (Sales & Service)",
        "allowed_channels": None,
        "can_review": True,
        "can_approve_reports": False,
        "can_manage_actions": True,
        "can_run_intake": False,
    },
    "viewer": {
        "label": "Restricted Viewer (Service Only)",
        "allowed_channels": ["ticket", "service_sheet", "portal"],
        "can_review": False,
        "can_approve_reports": False,
        "can_manage_actions": False,
        "can_run_intake": False,
    },
}

EXCLUSION_BOUNDARIES = [
    {"code": "EX-01", "title": "Không xử lý ghi âm cuộc gọi trực tiếp (No Live Calls)", "enforced": True},
    {"code": "EX-02", "title": "Không tự động nhắn tin/phản hồi khách hàng", "enforced": True},
    {"code": "EX-03", "title": "Không ghi ngược dữ liệu vào CRM (No CRM Writeback)", "enforced": True},
    {"code": "EX-04", "title": "Không tự kết luận nguyên nhân gốc rễ (No Root-Cause)", "enforced": True},
    {"code": "EX-05", "title": "Không tư vấn kỹ thuật thiết bị công nghiệp", "enforced": True},
    {"code": "EX-06", "title": "Không chấm điểm / đánh giá KPI nhân viên", "enforced": True},
]


def _load_module(name: str, file_path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(file_path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load module {name} from {file_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class VocService:
    """Facade over the 5-Layer Core and `src/voc` validator/counting modules."""

    def __init__(self, project_root: Optional[Path] = None) -> None:
        self.root = (project_root or DEFAULT_PROJECT_ROOT).resolve()
        self.core_dir = self.root / "5_layer_core"
        self.intake_dir = self.core_dir / "1_controlled_intake" / "intake_output_b2b_pilot"
        self.norm_dir = self.intake_dir / "normalized_store"
        self.quarantine_dir = self.intake_dir / "quarantine_queue"
        self.nlp_dir = self.core_dir / "2_nlp_classification" / "nlp_output"
        self.measure_dir = self.core_dir / "3_measurement_service" / "measurement_output"
        self.workspace_dir = self.core_dir / "4_insight_workspace" / "workspace_output"
        self.gov_dir = self.core_dir / "5_human_review_governance" / "governance_output"

        self.db_path = self.measure_dir / "measurement_store.db"
        self.classifications_path = self.nlp_dir / "classifications.jsonl"
        self.classification_summary_path = self.nlp_dir / "classification_summary.json"
        self.snapshot_path = self.measure_dir / "measurement_snapshot.json"
        self.coverage_path = self.norm_dir / "coverage_report.json"
        self.bundle_path = self.workspace_dir / "report_bundle.json"

        # Lazy-loaded 5-layer engines
        self._gov_mod = _load_module(
            "layer5_governance_engine",
            self.core_dir / "5_human_review_governance" / "governance_engine.py",
        )
        self._measure_mod = _load_module(
            "layer3_measurement_engine",
            self.core_dir / "3_measurement_service" / "measurement_service_engine.py",
        )
        self._workspace_mod = _load_module(
            "layer4_workspace_engine",
            self.core_dir / "4_insight_workspace" / "insight_workspace_engine.py",
        )
        self._intake_mod = _load_module(
            "layer1_intake_engine",
            self.core_dir / "1_controlled_intake" / "controlled_intake_engine.py",
        )
        self._nlp_mod = _load_module(
            "layer2_nlp_engine",
            self.core_dir / "2_nlp_classification" / "nlp_classification_engine.py",
        )
        from voc_app.ai_providers import AIProviderRegistry

        self.ai_registry = AIProviderRegistry(self.root, self._nlp_mod, self._intake_mod)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _gov(self) -> Any:
        return self._gov_mod.GovernanceEngine(self.gov_dir)

    def get_role_policy(self, role: str) -> Dict[str, Any]:
        return ROLE_PERMISSIONS.get(role, ROLE_PERMISSIONS["reviewer"])

    def _load_normalized_index(self) -> Dict[str, Dict[str, str]]:
        db_url = os.environ.get("DATABASE_URL", "").strip()
        if db_url:
            try:
                import psycopg2  # type: ignore

                index: Dict[str, Dict[str, str]] = {}
                with psycopg2.connect(db_url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT record_id, site, full_text, passage_anchor FROM items WHERE status = 'ACTIVE'"
                        )
                        for rid, site, full_text, anchor in cur.fetchall():
                            index[rid] = {
                                "record_id": rid,
                                "site": site or "unknown",
                                "text": full_text or "",
                                "passage_anchor": anchor or "",
                            }
                return index
            except Exception:
                pass
        return self._load_normalized_index_from_files()

    def _load_normalized_index_from_files(self) -> Dict[str, Dict[str, str]]:
        """Read normalized CSVs from 5_layer_core (never PostgreSQL) — used for seeding."""
        index: Dict[str, Dict[str, str]] = {}
        if not self.norm_dir.exists():
            return index
        for csv_path in sorted(self.norm_dir.glob("normalized_*.csv")):
            with csv_path.open("r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    rid = row.get("record_id")
                    if rid:
                        row["_source_file"] = csv_path.name
                        index[rid] = row
        return index

    def _load_classifications(self) -> List[Dict[str, Any]]:
        db_url = os.environ.get("DATABASE_URL", "").strip()
        if db_url:
            try:
                import psycopg2  # type: ignore

                with psycopg2.connect(db_url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT record_id, case_id, customer_id, channel, site, product_id,
                                   event_time, author_role, attribution_type, rating, batch_id,
                                   source_version, taxonomy_version, model_version, label_stage,
                                   needs_review, uncertainty_reason, priority_flag, priority_keywords,
                                   full_text
                            FROM items
                            WHERE status = 'ACTIVE'
                            ORDER BY priority_flag DESC, record_id ASC
                            """
                        )
                        item_rows = cur.fetchall()
                        cur.execute(
                            """
                            SELECT record_id, theme_id, theme_label, sentiment,
                                   evidence_span, span_start, span_end, confidence
                            FROM labels
                            """
                        )
                        labels_by_rec: Dict[str, List[Dict[str, Any]]] = {}
                        for rid, tid, tlabel, sent, span, s_start, s_end, conf in cur.fetchall():
                            labels_by_rec.setdefault(rid, []).append(
                                {
                                    "theme_id": tid,
                                    "theme_label": tlabel,
                                    "sentiment": sent,
                                    "evidence_span": span or "",
                                    "span_start": int(s_start or 0),
                                    "span_end": int(s_end or 0),
                                    "confidence": float(conf or 0.7),
                                }
                            )

                records: List[Dict[str, Any]] = []
                for r in item_rows:
                    rid = r[0]
                    records.append(
                        {
                            "record_id": rid,
                            "case_id": r[1] or "unknown",
                            "customer_id": r[2] or "unknown",
                            "channel": r[3] or "unknown",
                            "site": r[4] or "unknown",
                            "product_id": r[5] or "unknown",
                            "event_time": r[6] or "unknown",
                            "author_role": r[7] or "unknown",
                            "attribution_type": r[8] or "customer_report",
                            "rating": "" if r[9] is None else str(r[9]),
                            "batch_id": r[10] or "",
                            "source_version": r[11] or "",
                            "taxonomy_version": r[12] or "tax-v1.1.0-b2b",
                            "model_version": r[13] or "hybrid-vietnamese",
                            "label_stage": r[14] or "draft",
                            "needs_review": bool(r[15]),
                            "uncertainty_reason": r[16] or "",
                            "priority_flag": bool(r[17]),
                            "priority_keywords": r[18] if isinstance(r[18], list) else [],
                            "_text": r[19] or "",
                            "aspects": labels_by_rec.get(rid, []),
                        }
                    )
                return records
            except Exception:
                pass
        return self._load_classifications_from_files()

    def _load_classifications_from_files(self) -> List[Dict[str, Any]]:
        """Read classifications.jsonl from 5_layer_core (never PostgreSQL) — used for seeding."""
        records: List[Dict[str, Any]] = []
        if not self.classifications_path.exists():
            return records
        with self.classifications_path.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    records.append(json.loads(line))
        return records

    def _save_classifications(self, records: List[Dict[str, Any]]) -> None:
        with self.classifications_path.open("w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def _filter_records(
        self,
        role: str = "admin",
        channel: str = "",
        site: str = "",
        product_id: str = "",
        theme_id: str = "",
        sentiment: str = "",
        period: str = "",
        norm_index: Optional[Dict[str, Dict[str, str]]] = None,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, str]]]:
        if norm_index is None:
            norm_index = self._load_normalized_index()
        policy = self.get_role_policy(role)
        allowed_channels = set(policy["allowed_channels"]) if policy["allowed_channels"] else None

        filtered: List[Dict[str, Any]] = []
        for rec in self._load_classifications():
            ch = rec.get("channel", "unknown")
            if allowed_channels is not None and ch not in allowed_channels:
                continue
            if channel and channel != "all" and ch != channel:
                continue
            norm = norm_index.get(rec["record_id"], {})
            rec_site = norm.get("site") or "unknown"
            if site and site != "all" and rec_site != site:
                continue
            pid = rec.get("product_id") or norm.get("product_id") or "unknown"
            if product_id and product_id != "all" and pid != product_id:
                continue
            if period and period not in ("all", "14d", "30d"):
                et = str(rec.get("event_time", ""))
                if not et.startswith(period):
                    continue
            if theme_id and theme_id != "all":
                if not any(a.get("theme_id") == theme_id for a in rec.get("aspects", [])):
                    continue
            if sentiment and sentiment != "all":
                if not any(a.get("sentiment") == sentiment for a in rec.get("aspects", [])):
                    continue
            rec["_site"] = rec_site
            rec["_text"] = norm.get("text", "")
            rec["_passage_anchor"] = norm.get("passage_anchor", "")
            filtered.append(rec)
        return filtered, norm_index

    def get_overview(
        self,
        role: str = "admin",
        channel: str = "all",
        site: str = "all",
        product_id: str = "all",
        period: str = "all",
    ) -> Dict[str, Any]:
        records, norm_index = self._filter_records(
            role=role, channel=channel, site=site, product_id=product_id, period=period
        )

        # Deterministic unit counts (DAT 06: separate item, case, known_customer)
        item_count = len(records)
        known_cases = {r["case_id"] for r in records if r.get("case_id") and r["case_id"] != "unknown"}
        known_customers = {
            r["customer_id"] for r in records if r.get("customer_id") and r["customer_id"] != "unknown"
        }
        needs_review_count = sum(1 for r in records if r.get("needs_review"))
        priority_count = sum(1 for r in records if r.get("priority_flag"))
        reviewed_count = sum(1 for r in records if r.get("label_stage") == "reviewed")
        unknown_date_count = sum(
            1 for r in records if not r.get("event_time") or str(r.get("event_time")).lower() == "unknown"
        )

        # Sentiment overview across all aspect predictions
        sentiment_totals = Counter({"positive": 0, "neutral": 0, "mixed": 0, "negative": 0})
        theme_counts: Dict[str, Dict[str, Any]] = {}
        site_sentiment: Dict[str, Counter] = defaultdict(Counter)
        channel_counts = Counter()
        daily_trend: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"items": 0, "positive": 0, "negative": 0, "priority": 0}
        )
        ratings: List[float] = []

        for r in records:
            ch = r.get("channel", "unknown")
            channel_counts[ch] += 1
            st = r.get("_site", "unknown")
            et = str(r.get("event_time", ""))
            day_key = et[:10] if len(et) >= 10 and et[:4].isdigit() else "unknown"
            if day_key != "unknown":
                daily_trend[day_key]["items"] += 1
                if r.get("priority_flag"):
                    daily_trend[day_key]["priority"] += 1

            raw_r = str(r.get("rating", "")).strip()
            if raw_r:
                try:
                    ratings.append(float(raw_r))
                except ValueError:
                    pass

            for asp in r.get("aspects", []):
                sent = asp.get("sentiment", "neutral")
                if sent not in sentiment_totals:
                    sent = "neutral"
                sentiment_totals[sent] += 1
                site_sentiment[st][sent] += 1
                if day_key != "unknown" and sent in ("positive", "negative"):
                    daily_trend[day_key][sent] += 1

                tid = asp.get("theme_id", "unknown")
                tlabel = asp.get("theme_label", tid)
                if tid not in theme_counts:
                    theme_counts[tid] = {
                        "theme_id": tid,
                        "theme_label": tlabel,
                        "item_ids": set(),
                        "case_ids": set(),
                        "sentiment_breakdown": Counter({"positive": 0, "neutral": 0, "mixed": 0, "negative": 0}),
                    }
                theme_counts[tid]["item_ids"].add(r["record_id"])
                if r.get("case_id") and r["case_id"] != "unknown":
                    theme_counts[tid]["case_ids"].add(r["case_id"])
                theme_counts[tid]["sentiment_breakdown"][sent] += 1

        theme_metrics = []
        for tid, info in theme_counts.items():
            ic = len(info["item_ids"])
            theme_metrics.append(
                {
                    "theme_id": tid,
                    "theme_label": info["theme_label"],
                    "item_count": ic,
                    "case_count": len(info["case_ids"]),
                    "item_share_pct": round((ic / item_count) * 100.0, 2) if item_count else 0.0,
                    "sentiment_breakdown": dict(info["sentiment_breakdown"]),
                }
            )
        theme_metrics.sort(key=lambda x: x["item_count"], reverse=True)

        # Deterministic Survey NPS (ANL 07: only from explicit survey rating fields)
        survey_nps = self._measure_mod.calculate_nps(ratings)

        # Regional / Site stacked sentiment (fallback to channel if site is uniformly unknown)
        distinct_sites = {s for s in site_sentiment.keys() if s and s != "unknown"}
        if distinct_sites:
            breakdown_source = site_sentiment
            breakdown_mode = "site"
        else:
            breakdown_source = defaultdict(Counter)
            for r in records:
                ch = r.get("channel", "unknown")
                for asp in r.get("aspects", []):
                    s_lbl = asp.get("sentiment", "neutral")
                    breakdown_source[ch][s_lbl if s_lbl in sentiment_totals else "neutral"] += 1
            breakdown_mode = "channel"

        regional_sentiment = []
        for st_name, cnts in sorted(breakdown_source.items(), key=lambda kv: sum(kv[1].values()), reverse=True):
            total_st = sum(cnts.values())
            if total_st == 0:
                continue
            regional_sentiment.append(
                {
                    "site": st_name,
                    "mode": breakdown_mode,
                    "total": total_st,
                    "positive": cnts.get("positive", 0),
                    "neutral": cnts.get("neutral", 0),
                    "mixed": cnts.get("mixed", 0),
                    "negative": cnts.get("negative", 0),
                }
            )

        trend_series = [
            {"date": d, **vals} for d, vals in sorted(daily_trend.items())
        ]

        # Filter dropdown options (unfiltered from all permitted records)
        all_permitted, _ = self._filter_records(role=role, norm_index=norm_index)
        sites_avail = sorted({r.get("_site", "unknown") for r in all_permitted if r.get("_site")})
        channels_avail = sorted({r.get("channel", "unknown") for r in all_permitted})
        products_avail = sorted({r.get("product_id", "unknown") for r in all_permitted if r.get("product_id")})

        coverage = self._read_json_safe(self.coverage_path, {})
        clf_summary = self._read_json_safe(self.classification_summary_path, {})
        registry = self._read_json_safe(self.gov_dir / "report_registry.json", {"reports": {}})
        actions = self._read_json_safe(self.gov_dir / "action_register.json", {"actions": []})

        return {
            "role": role,
            "role_policy": self.get_role_policy(role),
            "batch_meta": {
                "batch_id": coverage.get("batch_id", "N/A"),
                "source_version": coverage.get("source_version", "N/A"),
                "import_time": coverage.get("import_time", "N/A"),
                "is_stale": coverage.get("is_stale", False),
                "taxonomy_version": clf_summary.get("taxonomy_version", "tax-v1.1.0-b2b"),
                "model_version": clf_summary.get("model_version", "lexicon-baseline"),
            },
            "units": {
                "item_count": item_count,
                "known_case_count": len(known_cases),
                "known_customer_count": len(known_customers),
                "needs_review_items": needs_review_count,
                "priority_flagged_items": priority_count,
                "reviewed_items": reviewed_count,
                "reviewed_coverage_pct": round((reviewed_count / item_count) * 100.0, 1) if item_count else 0.0,
                "unknown_event_time_items": unknown_date_count,
            },
            "survey_nps": survey_nps,
            "sentiment_overview": dict(sentiment_totals),
            "channel_counts": dict(channel_counts),
            "theme_metrics": theme_metrics,
            "regional_sentiment": regional_sentiment,
            "trend_series": trend_series,
            "evaluation": clf_summary.get("evaluation", {}),
            "governance_counts": {
                "reports_total": len(registry.get("reports", {})),
                "reports_approved": sum(
                    1 for r in registry.get("reports", {}).values() if r.get("status") == "approved"
                ),
                "actions_total": len(actions.get("actions", [])),
            },
            "filter_options": {
                "channels": channels_avail,
                "sites": sites_avail,
                "products": products_avail,
            },
        }

    def search_explorer(
        self,
        role: str = "admin",
        channel: str = "all",
        site: str = "all",
        product_id: str = "all",
        theme_id: str = "all",
        sentiment: str = "all",
        period: str = "all",
        priority_only: bool = False,
        needs_review_only: bool = False,
        q: str = "",
        page: int = 1,
        page_size: int = 25,
    ) -> Dict[str, Any]:
        records, _ = self._filter_records(
            role=role,
            channel=channel,
            site=site,
            product_id=product_id,
            theme_id=theme_id,
            sentiment=sentiment,
            period=period,
        )
        q_lower = q.strip().lower()
        matched: List[Dict[str, Any]] = []
        for r in records:
            if priority_only and not r.get("priority_flag"):
                continue
            if needs_review_only and not r.get("needs_review"):
                continue
            if q_lower:
                haystack = " ".join(
                    [
                        r.get("record_id", ""),
                        r.get("case_id", ""),
                        r.get("customer_id", ""),
                        r.get("product_id", ""),
                        r.get("_text", ""),
                        " ".join(a.get("evidence_span", "") for a in r.get("aspects", [])),
                    ]
                ).lower()
                if q_lower not in haystack:
                    continue
            matched.append(
                {
                    "record_id": r["record_id"],
                    "case_id": r.get("case_id", "unknown"),
                    "customer_id": r.get("customer_id", "unknown"),
                    "channel": r.get("channel", "unknown"),
                    "site": r.get("_site", "unknown"),
                    "product_id": r.get("product_id", "unknown"),
                    "event_time": r.get("event_time", "unknown"),
                    "author_role": r.get("author_role", "unknown"),
                    "attribution_type": r.get("attribution_type", "customer_report"),
                    "label_stage": r.get("label_stage", "draft"),
                    "needs_review": bool(r.get("needs_review")),
                    "uncertainty_reason": r.get("uncertainty_reason", ""),
                    "priority_flag": bool(r.get("priority_flag")),
                    "priority_keywords": r.get("priority_keywords", []),
                    "aspects": r.get("aspects", []),
                    "text_preview": (r.get("_text") or "")[:220],
                    "full_text": r.get("_text") or "",
                    "passage_anchor": r.get("_passage_anchor", ""),
                }
            )

        total = len(matched)
        start = max(0, (page - 1) * page_size)
        end = start + page_size
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": matched[start:end],
        }

    def get_item_detail(self, record_id: str, role: str = "admin") -> Optional[Dict[str, Any]]:
        records, _ = self._filter_records(role=role)
        for r in records:
            if r["record_id"] == record_id:
                return {
                    "record_id": r["record_id"],
                    "case_id": r.get("case_id", "unknown"),
                    "customer_id": r.get("customer_id", "unknown"),
                    "channel": r.get("channel", "unknown"),
                    "site": r.get("_site", "unknown"),
                    "product_id": r.get("product_id", "unknown"),
                    "event_time": r.get("event_time", "unknown"),
                    "author_role": r.get("author_role", "unknown"),
                    "attribution_type": r.get("attribution_type", "customer_report"),
                    "rating": r.get("rating", ""),
                    "batch_id": r.get("batch_id", ""),
                    "source_version": r.get("source_version", ""),
                    "taxonomy_version": r.get("taxonomy_version", ""),
                    "model_version": r.get("model_version", ""),
                    "label_stage": r.get("label_stage", "draft"),
                    "needs_review": bool(r.get("needs_review")),
                    "uncertainty_reason": r.get("uncertainty_reason", ""),
                    "priority_flag": bool(r.get("priority_flag")),
                    "priority_keywords": r.get("priority_keywords", []),
                    "aspects": r.get("aspects", []),
                    "full_text": r.get("_text", ""),
                    "passage_anchor": r.get("_passage_anchor", ""),
                }
        return None

    def get_review_queue(
        self,
        role: str = "admin",
        filter_mode: str = "needs_review",
        limit: int = 50,
    ) -> Dict[str, Any]:
        records, _ = self._filter_records(role=role)
        queue: List[Dict[str, Any]] = []
        for r in records:
            if filter_mode == "needs_review" and not r.get("needs_review"):
                continue
            if filter_mode == "priority" and not r.get("priority_flag"):
                continue
            if filter_mode == "reviewed" and r.get("label_stage") != "reviewed":
                continue
            queue.append(
                {
                    "record_id": r["record_id"],
                    "case_id": r.get("case_id", "unknown"),
                    "customer_id": r.get("customer_id", "unknown"),
                    "channel": r.get("channel", "unknown"),
                    "site": r.get("_site", "unknown"),
                    "event_time": r.get("event_time", "unknown"),
                    "author_role": r.get("author_role", "unknown"),
                    "attribution_type": r.get("attribution_type", "customer_report"),
                    "label_stage": r.get("label_stage", "draft"),
                    "needs_review": bool(r.get("needs_review")),
                    "uncertainty_reason": r.get("uncertainty_reason", ""),
                    "priority_flag": bool(r.get("priority_flag")),
                    "priority_keywords": r.get("priority_keywords", []),
                    "aspects": r.get("aspects", []),
                    "full_text": r.get("_text", ""),
                }
            )
        # Priority flags first
        queue.sort(key=lambda x: (not x["priority_flag"], not x["needs_review"], x["record_id"]))
        return {
            "total_matching": len(queue),
            "items": queue[:limit],
        }

    def submit_review_decision(
        self,
        record_id: str,
        decision: str,
        reviewer: str,
        new_theme_id: Optional[str] = None,
        new_sentiment: Optional[str] = None,
        reason: str = "",
        role: str = "admin",
    ) -> Dict[str, Any]:
        policy = self.get_role_policy(role)
        if not policy["can_review"]:
            raise PermissionError("Current role is not permitted to perform Staff Review.")
        if decision not in {"approve", "edit", "reject"}:
            raise ValueError("Decision must be approve, edit, or reject.")
        if decision in {"edit", "reject"} and not reason.strip():
            raise ValueError("Reason is mandatory for edit or reject decisions (INS 08).")
        if not reviewer.strip():
            raise ValueError("Reviewer name is required.")

        records = self._load_classifications()
        target = next((r for r in records if r["record_id"] == record_id), None)
        if target is None:
            raise KeyError(f"Record not found: {record_id}")

        old_aspects = target.get("aspects", [])
        old_theme = old_aspects[0]["theme_id"] if old_aspects else "uncategorized"
        old_sentiment = old_aspects[0]["sentiment"] if old_aspects else "neutral"

        theme_labels = self._theme_label_map()
        if decision == "approve":
            target["needs_review"] = False
            target["label_stage"] = "reviewed"
            target["uncertainty_reason"] = ""
            final_theme = old_theme
            final_sentiment = old_sentiment
        elif decision == "edit":
            final_theme = new_theme_id or old_theme
            final_sentiment = new_sentiment or old_sentiment
            span_text = old_aspects[0]["evidence_span"] if old_aspects else (target.get("_text", "")[:80] or "reviewed")
            target["aspects"] = [
                {
                    "theme_id": final_theme,
                    "theme_label": theme_labels.get(final_theme, final_theme),
                    "sentiment": final_sentiment,
                    "evidence_span": span_text,
                    "span_start": old_aspects[0].get("span_start", 0) if old_aspects else 0,
                    "span_end": old_aspects[0].get("span_end", len(span_text)) if old_aspects else len(span_text),
                    "confidence": 1.0,
                }
            ]
            target["needs_review"] = False
            target["label_stage"] = "reviewed"
            target["uncertainty_reason"] = ""
        else:  # reject
            final_theme = "rejected_by_staff"
            final_sentiment = "neutral"
            target["aspects"] = []
            target["needs_review"] = False
            target["label_stage"] = "rejected"
            target["uncertainty_reason"] = f"Rejected: {reason}"

        self._save_classifications(records)

        # Log to Layer 5 Governance (INS 08) & supersede approved/under_review reports
        gov = self._gov()
        correction = gov.record_label_correction(
            record_id=record_id,
            reviewer=reviewer,
            old_theme=old_theme,
            new_theme=final_theme,
            old_sentiment=old_sentiment,
            new_sentiment=final_sentiment,
            reason=reason or f"Staff {decision} verified",
        )

        # Sync SQLite Layer 3 DB deterministically
        with self._conn() as conn:
            self._measure_mod.init_db(conn)
            conn.execute(
                "UPDATE items SET needs_review = ? WHERE record_id = ?",
                (0, record_id),
            )
            conn.execute("DELETE FROM labels WHERE record_id = ?", (record_id,))
            for asp in target.get("aspects", []):
                conn.execute(
                    """
                    INSERT INTO labels (
                        record_id, theme_id, theme_label, sentiment, evidence_span,
                        label_stage, taxonomy_version, model_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record_id,
                        asp["theme_id"],
                        asp["theme_label"],
                        asp["sentiment"],
                        asp.get("evidence_span", ""),
                        target.get("label_stage", "reviewed"),
                        target.get("taxonomy_version", "tax-v1.1.0-b2b"),
                        target.get("model_version", "human-reviewed"),
                    ),
                )
            conn.commit()

        self._sync_records_to_pg([target], self._load_normalized_index())

        return {
            "status": "ok",
            "record_id": record_id,
            "decision": decision,
            "label_stage": target["label_stage"],
            "correction": correction,
        }

    def get_intake_status(self) -> Dict[str, Any]:
        coverage = self._read_json_safe(self.coverage_path, {})
        quarantine_rows: List[Dict[str, Any]] = []
        if self.quarantine_dir.exists():
            for csv_path in sorted(self.quarantine_dir.glob("*.csv")):
                with csv_path.open("r", encoding="utf-8", newline="") as f:
                    for row in csv.DictReader(f):
                        row["_source_file"] = csv_path.name
                        quarantine_rows.append(row)
        return {
            "coverage": coverage,
            "quarantine_count": len(quarantine_rows),
            "quarantine_rows": quarantine_rows[:100],
        }

    def _parse_and_normalize_csv(self, csv_text: str) -> List[Dict[str, str]]:
        """Parse uploaded CSV flexibly (supports comma/semicolon, strips BOM/header spaces,
        defaults record_version='1' when column absent, normalizes staff_note/nps_score)."""
        cleaned = csv_text.lstrip("\ufeff")
        first_line = cleaned.splitlines()[0] if cleaned.splitlines() else ""
        delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
        reader = csv.DictReader(io.StringIO(cleaned), delimiter=delimiter)
        fieldnames = [f.strip() for f in (reader.fieldnames or []) if f]
        has_version_col = "record_version" in fieldnames
        rows: List[Dict[str, str]] = []
        for raw in reader:
            row: Dict[str, str] = {
                (k.strip() if k else ""): (v.strip() if isinstance(v, str) else "")
                for k, v in raw.items()
                if k is not None
            }
            if not has_version_col:
                row["record_version"] = "1"
            if row.get("author_role") == "staff_note":
                row["author_role"] = "staff"
            if not row.get("rating") and row.get("nps_score"):
                row["rating"] = row["nps_score"]
            if not row.get("case_key") and row.get("case_id"):
                row["case_key"] = row["case_id"]
            if not row.get("customer_key") and row.get("customer_id"):
                row["customer_key"] = row["customer_id"]
            rows.append(row)
        return rows

    def validate_uploaded_csv(self, csv_text: str, schema_name: str) -> Dict[str, Any]:
        """Validate a static CSV batch using `src/voc/validator.py` (controlled intake gate)."""
        from voc.validator import validate_rows
        from voc.counting import count_units

        rows = self._parse_and_normalize_csv(csv_text)
        manifest = validate_rows(rows, schema_name)
        units = count_units(manifest.accepted_rows)
        return {
            "schema": schema_name,
            "reconciled": manifest.reconcile(),
            "report": manifest.summary(),
            "units": units,
            "accepted_preview": manifest.accepted_rows[:10],
        }

    def get_reports(self) -> Dict[str, Any]:
        registry = self._read_json_safe(self.gov_dir / "report_registry.json", {"reports": {}})
        bundle = self._read_json_safe(self.bundle_path, {})
        reports_list = sorted(
            registry.get("reports", {}).values(),
            key=lambda x: x.get("updated_at", ""),
            reverse=True,
        )
        return {
            "reports": reports_list,
            "latest_bundle": bundle,
        }

    def _run_measurement_safe(self) -> Dict[str, Any]:
        """Run Layer 3 measurement safely even if called multiple times within the same second."""
        snap_id = f"SNAP_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        if self.db_path.exists():
            with self._conn() as conn:
                conn.execute("DELETE FROM snapshots WHERE snapshot_id = ?", (snap_id,))
                conn.commit()
        inval_path = self.norm_dir / "invalidation_events.jsonl"
        return self._measure_mod.run_measurement(
            self.classifications_path,
            self.measure_dir,
            coverage_path=self.coverage_path,
            invalidation_path=inval_path if inval_path.exists() else None,
        )

    def generate_new_report(self, role: str = "admin") -> Dict[str, Any]:
        policy = self.get_role_policy(role)
        if not policy["can_review"]:
            raise PermissionError("Not permitted to generate reports.")
        # Sync live PostgreSQL items to classifications_path before computing snapshot & bundle
        live_records = self._load_classifications()
        self._save_classifications(live_records)
        snapshot = self._run_measurement_safe()
        bundle = self._workspace_mod.build_report_bundle(
            self.snapshot_path,
            self.classifications_path,
            self.workspace_dir,
            allowed_channels=policy["allowed_channels"],
            use_ollama=False,
        )
        entry = self._gov().register_report(self.bundle_path)

        # Persist generated report directly into PostgreSQL `report_registry` so Rust GET /api/reports sees it immediately
        db_url = os.environ.get("DATABASE_URL", "").strip()
        if db_url:
            try:
                import psycopg2  # type: ignore
                from psycopg2.extras import Json  # type: ignore

                with psycopg2.connect(db_url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO report_registry
                                (report_id, snapshot_id, policy_version, status, named_owner, decision_reason, bundle_json, updated_at, history_json)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (report_id) DO UPDATE SET
                                snapshot_id = EXCLUDED.snapshot_id,
                                status = EXCLUDED.status,
                                bundle_json = EXCLUDED.bundle_json,
                                updated_at = EXCLUDED.updated_at
                            """,
                            (
                                entry["report_id"],
                                entry["snapshot_id"],
                                entry.get("policy_version", "policy-v1.0.0"),
                                entry.get("status", "draft"),
                                entry.get("named_owner"),
                                entry.get("decision_reason", ""),
                                Json(bundle),
                                entry.get("updated_at", datetime.now().isoformat(timespec="seconds")),
                                Json(entry.get("history", [])),
                            ),
                        )
            except Exception as exc:
                print(f"[generate_new_report] PG persist warning: {exc}")

        return {"report": entry, "bundle": bundle, "snapshot_id": snapshot["snapshot_id"]}

    def transition_report(
        self, report_id: str, new_status: str, named_owner: str, reason: str = "", role: str = "admin"
    ) -> Dict[str, Any]:
        policy = self.get_role_policy(role)
        if not policy["can_approve_reports"] and new_status == "approved":
            raise PermissionError("Only Admin/VoC Lead can approve reports (INS 05).")
        return self._gov().transition_report(report_id, new_status, named_owner, reason)

    def get_actions(self) -> List[Dict[str, Any]]:
        data = self._read_json_safe(self.gov_dir / "action_register.json", {"actions": {}})
        raw = data.get("actions", {})
        if isinstance(raw, dict):
            return sorted(raw.values(), key=lambda x: x.get("updated_at", ""), reverse=True)
        return list(raw)

    def create_action(
        self, theme_id: str, proposal: str, owner: str, evidence_record_id: str, role: str = "admin"
    ) -> Dict[str, Any]:
        if not self.get_role_policy(role)["can_manage_actions"]:
            raise PermissionError("Role not permitted to create action proposals.")
        if not proposal.strip():
            raise ValueError("Action proposal title is required.")
        action_id = f"ACT_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        review_date = datetime.now().strftime("%Y-%m-%d")
        evidence_ids = [x.strip() for x in evidence_record_id.split(",") if x.strip()]
        return self._gov().propose_action(
            action_id=action_id,
            theme_id=theme_id or "product_quality",
            title=proposal.strip(),
            evidence_record_ids=evidence_ids,
            owner=owner.strip() or "Service_Lead",
            review_date=review_date,
        )

    def update_action(self, action_id: str, decision: str, outcome_note: str = "", role: str = "admin") -> Dict[str, Any]:
        if not self.get_role_policy(role)["can_manage_actions"]:
            raise PermissionError("Role not permitted to update action proposals.")
        return self._gov().update_action_status(action_id, decision, outcome_note)

    def get_governance_info(self) -> Dict[str, Any]:
        taxonomy = self._read_csv_safe(self.root / "configs" / "taxonomy_v0.1.csv")
        priority_kw = self._read_csv_safe(self.root / "configs" / "priority_keywords.csv")
        corrections: List[Dict[str, Any]] = []
        corr_path = self.gov_dir / "reviewer_corrections.jsonl"
        if corr_path.exists():
            with corr_path.open("r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        corrections.append(json.loads(line))
        corrections.reverse()
        return {
            "taxonomy": taxonomy,
            "priority_keywords": priority_kw,
            "exclusions": EXCLUSION_BOUNDARIES,
            "audit_trail": corrections[:100],
        }

    def get_ai_providers(self) -> List[Dict[str, Any]]:
        return self.ai_registry.list_providers()

    def analyze_text_live(self, text: str, provider_id: str = "lexicon_baseline") -> Dict[str, Any]:
        return self.ai_registry.analyze_text(text=text, provider_id=provider_id)

    def ingest_csv_batch(
        self,
        csv_text: str,
        schema_name: str,
        provider_id: str = "lexicon_baseline",
        role: str = "admin",
    ) -> Dict[str, Any]:
        """Run full controlled intake -> Layer 2 AI classification -> Layer 3 SQLite measurement."""
        if not self.get_role_policy(role)["can_run_intake"]:
            raise PermissionError("Only Admin/VoC Lead can ingest a new batch into the store.")
        from voc.validator import validate_rows

        rows = self._parse_and_normalize_csv(csv_text)
        manifest = validate_rows(rows, schema_name)
        accepted = manifest.accepted_rows
        if not accepted:
            return {"status": "no_accepted_rows", "report": manifest.summary(), "ingested": 0}

        batch_id = f"BATCH_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        existing = self._load_classifications()
        by_id = {r["record_id"]: r for r in existing}

        # Persist normalized texts for source-cited drilldown
        norm_file = self.norm_dir / f"normalized_ingested_{schema_name}.csv"
        fieldnames = [
            "record_id", "case_id", "customer_id", "channel", "event_time",
            "author_role", "text", "product_id", "site", "batch_id", "passage_anchor",
        ]
        norm_rows: List[Dict[str, str]] = []
        if norm_file.exists():
            with norm_file.open("r", encoding="utf-8", newline="") as f:
                norm_rows = list(csv.DictReader(f))
        norm_by_id = {r["record_id"]: r for r in norm_rows if r.get("record_id")}

        ingested_count = 0
        for row in accepted:
            rid = str(row.get("record_id", "")).strip()
            raw_text = str(row.get("text", "")).strip()
            if raw_text:
                ai_res = self.ai_registry.analyze_text(raw_text, provider_id=provider_id)
                redacted = ai_res["redacted_text"]
                aspects = ai_res["aspects"]
                needs_rev = ai_res["needs_review"]
                unc_reason = ai_res["uncertainty_reason"]
                prio_flag = ai_res["priority_flag"]
                prio_kw = ai_res["priority_keywords"]
                model_ver = ai_res["model_version"]
                tax_ver = ai_res["taxonomy_version"]
            else:
                redacted = ""
                aspects = []
                needs_rev = False
                unc_reason = ""
                prio_flag = False
                prio_kw = []
                model_ver = provider_id
                tax_ver = "tax-v1.1.0-b2b"

            author_role = row.get("author_role") or ("customer" if schema_name == "survey_response" else "unknown")
            rec = {
                "record_id": rid,
                "case_id": row.get("case_id") or row.get("case_key") or "unknown",
                "customer_id": row.get("customer_id") or row.get("customer_key") or "unknown",
                "channel": row.get("channel") or ("survey" if schema_name == "survey_response" else "unknown"),
                "product_id": row.get("product_id") or "unknown",
                "event_time": row.get("event_time") or "unknown",
                "author_role": author_role,
                "attribution_type": "staff_observation" if author_role == "staff_note" else "customer_report",
                "rating": row.get("rating", ""),
                "batch_id": batch_id,
                "source_version": f"upload-{schema_name}",
                "taxonomy_version": tax_ver,
                "model_version": model_ver,
                "label_stage": "draft",
                "aspects": aspects,
                "needs_review": needs_rev,
                "uncertainty_reason": unc_reason,
                "priority_flag": prio_flag,
                "priority_keywords": prio_kw,
            }
            by_id[rid] = rec
            norm_by_id[rid] = {
                "record_id": rid,
                "case_id": rec["case_id"],
                "customer_id": rec["customer_id"],
                "channel": rec["channel"],
                "event_time": rec["event_time"],
                "author_role": rec["author_role"],
                "text": redacted,
                "product_id": rec["product_id"],
                "site": row.get("site") or "unknown",
                "batch_id": batch_id,
                "passage_anchor": f"{schema_name}:{rid}",
            }
            ingested_count += 1

        self._save_classifications(list(by_id.values()))
        self.norm_dir.mkdir(parents=True, exist_ok=True)
        with norm_file.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(norm_by_id.values())

        snapshot = self._run_measurement_safe()
        self._gov().supersede_on_dependency_change(f"New batch ingested: {batch_id}")
        ingested_records = [by_id[str(row.get("record_id", "")).strip()] for row in accepted]
        self._sync_records_to_pg(ingested_records, norm_by_id)
        return {
            "status": "ok",
            "batch_id": batch_id,
            "ingested": ingested_count,
            "report": manifest.summary(),
            "snapshot_id": snapshot["snapshot_id"],
        }

    def delete_record(self, record_id: str, role: str = "admin") -> Dict[str, Any]:
        """Delete a VoC record from classifications, normalized index, SQLite, and PostgreSQL/embeddings."""
        if not self.get_role_policy(role)["can_run_intake"]:
            raise PermissionError("Only Admin/VoC Lead can delete records.")
        records = self._load_classifications()
        remaining = [r for r in records if r["record_id"] != record_id]
        if len(remaining) == len(records):
            raise KeyError(f"Record not found: {record_id}")
        self._save_classifications(remaining)

        for norm_file in sorted(self.norm_dir.glob("normalized_*.csv")):
            rows = self._read_csv_safe(norm_file)
            filtered = [r for r in rows if r.get("record_id") != record_id]
            if len(filtered) != len(rows) and rows:
                with norm_file.open("w", encoding="utf-8", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                    writer.writeheader()
                    writer.writerows(filtered)

        with self._conn() as conn:
            self._measure_mod.init_db(conn)
            conn.execute("DELETE FROM labels WHERE record_id = ?", (record_id,))
            conn.execute("DELETE FROM items WHERE record_id = ?", (record_id,))
            conn.commit()
        self._run_measurement_safe()
        self._gov().supersede_on_dependency_change(f"Record deleted: {record_id}")
        self._delete_record_from_pg(record_id)
        return {"status": "deleted", "record_id": record_id}

    def _sync_records_to_pg(
        self,
        records: List[Dict[str, Any]],
        norm_index: Dict[str, Dict[str, str]],
    ) -> None:
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url or not records:
            return
        try:
            import psycopg2  # type: ignore
            from psycopg2.extras import Json  # type: ignore
            from voc_app.copilot import sync_embeddings_to_pg

            conn = psycopg2.connect(database_url)
            conn.autocommit = False
            try:
                cur = conn.cursor()
                for rec in records:
                    rid = rec["record_id"]
                    norm = norm_index.get(rid, {})
                    raw_r = str(rec.get("rating", "")).strip()
                    rating_val = float(raw_r) if raw_r else None
                    batch_id = rec.get("batch_id", "BATCH_DEFAULT")
                    cur.execute(
                        """
                        INSERT INTO batches (batch_id, source_version, load_mode, import_time, is_stale, coverage_json)
                        VALUES (%s, %s, 'incremental', %s, FALSE, %s)
                        ON CONFLICT (batch_id) DO NOTHING
                        """,
                        (batch_id, rec.get("source_version", "upload"), datetime.now().isoformat(), Json({"batch_id": batch_id})),
                    )
                    cur.execute(
                        """
                        INSERT INTO items (
                            record_id, case_id, customer_id, channel, site, product_id,
                            event_time, author_role, attribution_type, rating, batch_id,
                            source_version, taxonomy_version, model_version, label_stage,
                            needs_review, uncertainty_reason, priority_flag, priority_keywords,
                            full_text, passage_anchor, status
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'ACTIVE')
                        ON CONFLICT (record_id) DO UPDATE SET
                            label_stage = EXCLUDED.label_stage,
                            needs_review = EXCLUDED.needs_review,
                            uncertainty_reason = EXCLUDED.uncertainty_reason,
                            priority_flag = EXCLUDED.priority_flag,
                            priority_keywords = EXCLUDED.priority_keywords,
                            full_text = EXCLUDED.full_text,
                            taxonomy_version = EXCLUDED.taxonomy_version,
                            model_version = EXCLUDED.model_version,
                            status = 'ACTIVE'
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
                            batch_id,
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
                    cur.execute("DELETE FROM labels WHERE record_id = %s", (rid,))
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
                conn.commit()
            finally:
                conn.close()
            sync_embeddings_to_pg(records, norm_index)
        except Exception:
            pass

    def _delete_record_from_pg(self, record_id: str) -> None:
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            return
        try:
            import psycopg2  # type: ignore

            conn = psycopg2.connect(database_url)
            conn.autocommit = False
            try:
                cur = conn.cursor()
                cur.execute("DELETE FROM item_embeddings WHERE record_id = %s", (record_id,))
                cur.execute("DELETE FROM labels WHERE record_id = %s", (record_id,))
                cur.execute("DELETE FROM items WHERE record_id = %s", (record_id,))
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass

    def _theme_label_map(self) -> Dict[str, str]:
        mapping = {
            "product_quality": "Chất lượng & Vận hành thiết bị",
            "technical_support": "Hỗ trợ kỹ thuật & Bảo hành",
            "delivery_leadtime": "Tiến độ giao hàng & Cung ứng",
            "customer_service": "Thái độ & Quy trình CSKH",
            "pricing_quotation": "Báo giá & Thanh toán",
            "safety_incident": "An toàn & Sự cố nghiêm trọng",
        }
        return mapping

    @staticmethod
    def _read_json_safe(path: Path, default: Any) -> Any:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        return default

    @staticmethod
    def _read_csv_safe(path: Path) -> List[Dict[str, str]]:
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
