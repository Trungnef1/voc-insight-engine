"""NFR 01, NFR 02, NFR 03 load & latency benchmark for src/voc (10k initial / 1k daily / 50k workspace p95).

Usage:
    PYTHONPATH=src python scripts/benchmark_nfr.py --initial 10000 --daily 1000 --workspace 50000 --sessions 5 --interactions 200
    PYTHONPATH=src python scripts/benchmark_nfr.py --quick   # fast smoke profile (500 / 100 / 2000)
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import sqlite3
import sys
import tempfile
import time

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from voc.rules import analyze_text
from voc.store import VocStore


SAMPLE_TEXTS = [
    "Báo giá rõ ràng nhưng giao hàng trễ 2 ngày, đề nghị cập nhật lịch giao.",
    "Phản hồi của bộ phận hỗ trợ chậm, gửi email 3 ngày chưa ai trả lời.",
    "Kỹ thuật viên đến bảo trì đúng lịch hẹn, thao tác chuyên nghiệp.",
    "Cần gửi bổ sung catalogue và chứng nhận CO/CQ cho motor MTR-200.",
    "Motor nóng bất thường và có mùi khét khi chạy tải cao, máy dừng đột ngột.",
    "Dịch vụ ổn định, báo giá chi tiết đầy đủ hạng mục vận chuyển.",
]


def _percentile(values, p):
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int((p / 100.0) * len(s))))
    return round(s[idx], 4)


def _generate_rows(count, prefix="BENCH", start_idx=0):
    rows = []
    months = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    for i in range(start_idx, start_idx + count):
        rows.append({
            "record_id": f"{prefix}-{i:06d}",
            "record_version": "1",
            "source_system": "benchmark_crm",
            "event_time": f"{months[i % len(months)]}-{(i % 27) + 1:02d}T09:00:00",
            "extraction_time": "2026-11-28T08:00:00",
            "import_time": "2026-11-28T09:00:00",
            "channel": "email" if i % 2 == 0 else "service_desk",
            "author_role": "customer",
            "customer_key": f"CUST-{i % 400:04d}",
            "case_key": f"CASE-{i % 2000:05d}",
            "text": SAMPLE_TEXTS[i % len(SAMPLE_TEXTS)],
            "access_label": "restricted" if i % 15 == 0 else "internal",
            "product_id": f"MTR-{i % 25:03d}",
            "site": "BinhDuong" if i % 2 == 0 else "DongNai",
            "case_status": "open" if i % 3 == 0 else "closed",
        })
    return rows


def _bulk_seed_retained_items(store, target_total):
    """Fast SQLite bulk seed up to target_total retained items for NFR 03 50k workspace latency test."""
    with store._connect() as conn:
        current = conn.execute("SELECT COUNT(*) AS c FROM items").fetchone()["c"]
        to_add = max(0, target_total - current)
        if to_add <= 0:
            return current

        precomputed = [analyze_text(t, config_dir=store.config_dir) for t in SAMPLE_TEXTS]
        batch_id = "B-SEED-50K"
        conn.execute(
            """
            INSERT OR IGNORE INTO batches (
                batch_id, created_at, source_name, schema_name,
                received, accepted, quarantined, duplicate_retries,
                unknown_date, unanalyzed, stale_count, reasons_json
            ) VALUES (?, '2026-11-28T09:00:00', 'seed_50k', 'service_case_feedback', ?, ?, 0, 0, 0, 0, 0, '{}')
            """,
            (batch_id, to_add, to_add),
        )
        months = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
        chunk = []
        for i in range(to_add):
            idx = current + i
            a = precomputed[idx % len(precomputed)]
            txt = SAMPLE_TEXTS[idx % len(SAMPLE_TEXTS)]
            chunk.append((
                batch_id,
                f"SEED-{idx:06d}",
                "1",
                "service_case_feedback",
                "seed_crm",
                f"{months[idx % len(months)]}-{(idx % 27) + 1:02d}T09:00:00",
                "2026-11-28T08:00:00",
                "2026-11-28T09:00:00",
                "email" if idx % 2 == 0 else "service_desk",
                "customer",
                f"CUST-{idx % 500:04d}",
                f"CASE-{idx % 5000:05d}",
                txt,
                "",
                "restricted" if idx % 20 == 0 else "internal",
                f"MTR-{idx % 25:03d}",
                "BinhDuong",
                "open",
                "", "", "", "", "", "",
                f"hash_{idx}", "", 0, 25, "", 1, 0, "",
                "accepted", "",
                json.dumps(a["themes"], ensure_ascii=False),
                json.dumps(a["priority_flags"], ensure_ascii=False),
                json.dumps(a["evidence"], ensure_ascii=False),
                a["sentiment_hint"],
                0, "", "pending",
                json.dumps(a["aspect_sentiments"], ensure_ascii=False),
                json.dumps(a["themes"], ensure_ascii=False),
                json.dumps(a["aspect_sentiments"], ensure_ascii=False),
            ))
            if len(chunk) >= 2000:
                conn.executemany(_SEED_INSERT_SQL, chunk)
                chunk.clear()
        if chunk:
            conn.executemany(_SEED_INSERT_SQL, chunk)
        return conn.execute("SELECT COUNT(*) AS c FROM items").fetchone()["c"]


_SEED_INSERT_SQL = """
INSERT INTO items (
    batch_id, record_id, record_version, schema_name,
    source_system, event_time, extraction_time, import_time,
    channel, author_role, customer_key, case_key,
    text, rating, access_label,
    product_id, site, case_status, thread_id, audience,
    is_forwarded, quoted_history_flag, question_id, rating_scale,
    content_hash, excluded_text, is_stale, token_estimate, ai_held_reason,
    is_latest_version, is_deleted, deleted_in_batch,
    status, quarantine_reason, themes_json,
    priority_flags_json, evidence_json, sentiment_hint,
    needs_review, needs_review_reason,
    review_status, aspect_sentiments_json,
    predicted_themes_json, predicted_aspect_sentiments_json
) VALUES (
    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
)
"""


def run_benchmark(initial_items=10000, daily_items=1000, workspace_items=50000, sessions=5, interactions=200):
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "nfr_benchmark.db"
        store = VocStore(db_path=db_path)

        # NFR 01: Initial batch ingest
        init_rows = _generate_rows(initial_items, prefix="INIT", start_idx=0)
        t0 = time.perf_counter()
        init_res = store.ingest_rows(init_rows, "service_case_feedback", source_name="nfr01_initial.csv", actor="bench")
        nfr01_sec = round(time.perf_counter() - t0, 3)

        # NFR 02: Daily incremental batch ingest
        daily_rows = _generate_rows(daily_items, prefix="DAILY", start_idx=0)
        t1 = time.perf_counter()
        daily_res = store.ingest_rows(daily_rows, "service_case_feedback", source_name="nfr02_daily.csv", actor="bench")
        nfr02_sec = round(time.perf_counter() - t1, 3)

        # NFR 03: Seed up to workspace_items (e.g. 50,000) and run concurrent paginated queries
        total_retained = _bulk_seed_retained_items(store, workspace_items)

        def _worker_interaction(op_idx):
            rng = random.Random(op_idx)
            start = time.perf_counter()
            op_type = op_idx % 3
            if op_type == 0:
                # Paginated evidence/item open (SQL indexed)
                with store._connect() as conn:
                    conn.execute(
                        "SELECT id, record_id, text, themes_json FROM items WHERE status = 'accepted' AND is_deleted = 0 AND is_latest_version = 1 ORDER BY id DESC LIMIT 50 OFFSET ?",
                        (rng.randrange(0, max(1, total_retained - 50)),),
                    ).fetchall()
                op_name = "evidence_page"
            elif op_type == 1:
                # Indexed search / filter by access_label + period
                with store._connect() as conn:
                    conn.execute(
                        "SELECT id, record_id, event_time FROM items WHERE status = 'accepted' AND is_deleted = 0 AND LOWER(access_label) != 'restricted' AND event_time LIKE '2026-11%' LIMIT 50"
                    ).fetchall()
                op_name = "filtered_search"
            else:
                # Dashboard aggregate count query
                with store._connect() as conn:
                    conn.execute(
                        "SELECT COUNT(*), COUNT(DISTINCT case_key), COUNT(DISTINCT customer_key) FROM items WHERE status = 'accepted' AND is_deleted = 0 AND is_latest_version = 1"
                    ).fetchone()
                op_name = "dashboard_counts"
            return op_name, time.perf_counter() - start

        latencies_by_op = {"evidence_page": [], "filtered_search": [], "dashboard_counts": []}
        all_latencies = []
        with ThreadPoolExecutor(max_workers=sessions) as pool:
            for op_name, dt in pool.map(_worker_interaction, range(interactions)):
                latencies_by_op[op_name].append(dt)
                all_latencies.append(dt)

        p95_overall = _percentile(all_latencies, 95)
        report = {
            "nfr01_initial_processing": {
                "items": initial_items,
                "accepted": init_res["manifest"]["accepted"],
                "reconciled": init_res["reconciled"],
                "elapsed_sec": nfr01_sec,
                "items_per_sec": round(initial_items / max(nfr01_sec, 0.001), 1),
                "rfp_limit_sec": 12 * 3600,
                "passed": init_res["reconciled"] and nfr01_sec <= 12 * 3600,
            },
            "nfr02_daily_batch": {
                "items": daily_items,
                "accepted": daily_res["manifest"]["accepted"],
                "reconciled": daily_res["reconciled"],
                "elapsed_sec": nfr02_sec,
                "rfp_limit_sec": 2 * 3600,
                "passed": daily_res["reconciled"] and nfr02_sec <= 2 * 3600,
            },
            "nfr03_workspace_concurrency": {
                "retained_items": total_retained,
                "concurrent_sessions": sessions,
                "interactions": interactions,
                "p50_sec": _percentile(all_latencies, 50),
                "p95_sec": p95_overall,
                "max_sec": round(max(all_latencies), 4) if all_latencies else 0.0,
                "p95_by_op_sec": {k: _percentile(v, 95) for k, v in latencies_by_op.items()},
                "rfp_p95_limit_sec": 3.0,
                "passed": p95_overall <= 3.0,
            },
        }
        report["all_passed"] = all(
            report[k]["passed"] for k in ("nfr01_initial_processing", "nfr02_daily_batch", "nfr03_workspace_concurrency")
        )
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="VoC NFR 01-03 Load & Latency Benchmark")
    parser.add_argument("--quick", action="store_true", help="Run fast smoke profile (500 / 100 / 2000)")
    parser.add_argument("--initial", type=int, default=10000)
    parser.add_argument("--daily", type=int, default=1000)
    parser.add_argument("--workspace", type=int, default=50000)
    parser.add_argument("--sessions", type=int, default=5)
    parser.add_argument("--interactions", type=int, default=200)
    args = parser.parse_args(argv)

    if args.quick:
        res = run_benchmark(initial_items=500, daily_items=100, workspace_items=2000, sessions=5, interactions=60)
    else:
        res = run_benchmark(
            initial_items=args.initial,
            daily_items=args.daily,
            workspace_items=args.workspace,
            sessions=args.sessions,
            interactions=args.interactions,
        )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
