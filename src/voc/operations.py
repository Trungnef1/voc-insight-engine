"""Operational lifecycle controls: Retention (SEC 06), Backup/Restore with Deletion Ledger (NFR 07), and Portable Exit (DEL 06)."""
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import zipfile

from .rules import DEFAULT_CONFIG_DIR, load_keyword_library, load_priority_rules, load_taxonomy


def _utc_now():
    return datetime.now(timezone.utc)


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def apply_retention(store, raw_days=90, corpus_days=365, dry_run=False, actor="admin", now_dt=None):
    """SEC 06: Enforce signed retention schedules (90d redundant raw exports, 12m normalized corpus).

    Removing supporting evidence automatically supersedes affected active reports.
    """
    ref_now = now_dt or _utc_now()
    raw_cutoff = (ref_now - timedelta(days=int(raw_days))).isoformat(timespec="seconds")
    corpus_cutoff = (ref_now - timedelta(days=int(corpus_days))).isoformat(timespec="seconds")

    with store._connect() as conn:
        expired_raw = conn.execute(
            "SELECT COUNT(*) AS c FROM raw_records WHERE received_at < ?",
            (raw_cutoff,),
        ).fetchone()["c"]
        expired_items = conn.execute(
            "SELECT id, record_id FROM items WHERE import_time != '' AND import_time < ? AND is_deleted = 0",
            (corpus_cutoff,),
        ).fetchall()

        superseded_reports = []
        if not dry_run:
            if expired_raw > 0:
                conn.execute("DELETE FROM raw_records WHERE received_at < ?", (raw_cutoff,))
            if expired_items:
                exp_ids = [r["id"] for r in expired_items]
                placeholders = ",".join("?" for _ in exp_ids)
                conn.execute(f"DELETE FROM items WHERE id IN ({placeholders})", exp_ids)
                superseded_reports = store._invalidate_active_reports(
                    conn,
                    "RETENTION_ERASURE",
                    f"Xóa {len(exp_ids)} bản ghi quá hạn lưu trữ ({corpus_days} ngày) theo SEC 06",
                    actor=actor,
                )

    store.audit(
        actor,
        "admin",
        "ops.retention",
        "workspace",
        "retention",
        200,
        {
            "dry_run": bool(dry_run),
            "raw_days": int(raw_days),
            "corpus_days": int(corpus_days),
            "expired_raw_records": expired_raw,
            "expired_items": len(expired_items),
            "superseded_reports": superseded_reports,
        },
    )
    return {
        "dry_run": bool(dry_run),
        "raw_cutoff": raw_cutoff,
        "corpus_cutoff": corpus_cutoff,
        "expired_raw_records": expired_raw,
        "expired_items": len(expired_items),
        "superseded_reports": superseded_reports,
    }


def create_backup(store, backup_dir, actor="admin"):
    """NFR 07 / SEC 06: Create atomic SQLite backup plus separate protected deletion ledger snapshot."""
    out_dir = Path(backup_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = _utc_now().strftime("%Y%m%d_%H%M%S")
    backup_db_path = out_dir / f"voc_backup_{ts}.db"
    ledger_path = out_dir / f"deletion_ledger_{ts}.json"
    manifest_path = out_dir / f"backup_manifest_{ts}.json"

    src_conn = sqlite3.connect(str(store.db_path))
    dst_conn = sqlite3.connect(str(backup_db_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    with store._connect() as conn:
        ledger_rows = [dict(r) for r in conn.execute("SELECT * FROM deletion_ledger ORDER BY deleted_at ASC").fetchall()]
        active_items = conn.execute(
            "SELECT COUNT(*) AS c FROM items WHERE is_deleted = 0 AND is_latest_version = 1"
        ).fetchone()["c"]

    ledger_path.write_text(json.dumps({"deletion_ledger": ledger_rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "created_at": _utc_now().isoformat(timespec="seconds"),
        "created_by": actor,
        "backup_db": backup_db_path.name,
        "backup_db_sha256": _sha256_file(backup_db_path),
        "deletion_ledger_file": ledger_path.name,
        "deletion_ledger_sha256": _sha256_file(ledger_path),
        "deletion_ledger_count": len(ledger_rows),
        "active_items_count": active_items,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    store.audit(actor, "admin", "ops.backup", "backup", backup_db_path.name, 200, manifest)
    return {
        "backup_db_path": str(backup_db_path),
        "deletion_ledger_path": str(ledger_path),
        "manifest_path": str(manifest_path),
        "manifest": manifest,
    }


def restore_backup(backup_db_path, target_db_path, protected_ledger_path=None, config_dir=None, actor="admin"):
    """NFR 07 / SEC 06: Restore DB from backup and IMMEDIATELY reapply protected deletion ledger before serving users."""
    from .store import VocStore

    src = Path(backup_db_path)
    dst = Path(target_db_path)
    if not src.exists():
        raise FileNotFoundError(f"Không tìm thấy file backup: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(src), str(dst))

    restored_store = VocStore(db_path=dst, config_dir=config_dir)
    reapplied_ids = []
    purged_items = 0
    purged_raw = 0
    superseded_reports = []

    if protected_ledger_path:
        lpath = Path(protected_ledger_path)
        if not lpath.exists():
            raise FileNotFoundError(f"Không tìm thấy deletion ledger: {lpath}")
        payload = json.loads(lpath.read_text(encoding="utf-8"))
        entries = payload.get("deletion_ledger") if isinstance(payload, dict) else payload
        if isinstance(entries, list) and entries:
            with restored_store._connect() as conn:
                for entry in entries:
                    rid = (entry.get("record_id") or "").strip()
                    if not rid:
                        continue
                    reapplied_ids.append(rid)
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO deletion_ledger (record_id, deleted_at, deleted_by, batch_id, reason)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            rid,
                            entry.get("deleted_at") or _utc_now().isoformat(timespec="seconds"),
                            entry.get("deleted_by") or actor,
                            entry.get("batch_id") or "RESTORE_REPLAY",
                            entry.get("reason") or "reapplied_after_restore",
                        ),
                    )
                    c1 = conn.execute(
                        "UPDATE items SET is_deleted = 1, deleted_in_batch = 'RESTORE_REPLAY' WHERE record_id = ? AND is_deleted = 0",
                        (rid,),
                    )
                    purged_items += c1.rowcount
                    c2 = conn.execute("DELETE FROM raw_records WHERE record_id = ?", (rid,))
                    purged_raw += c2.rowcount

                if purged_items > 0 or purged_raw > 0:
                    superseded_reports = restored_store._invalidate_active_reports(
                        conn,
                        "RESTORE_DELETION_REPLAY",
                        f"Áp lại deletion ledger sau restore ({len(reapplied_ids)} bản ghi)",
                        actor=actor,
                    )

    restored_store.audit(
        actor,
        "admin",
        "ops.restore",
        "database",
        dst.name,
        200,
        {
            "backup_source": str(src),
            "reapplied_tombstones": len(reapplied_ids),
            "purged_items": purged_items,
            "purged_raw_records": purged_raw,
            "superseded_reports": superseded_reports,
        },
    )
    return {
        "restored_db_path": str(dst),
        "reapplied_tombstones": reapplied_ids,
        "purged_items": purged_items,
        "purged_raw_records": purged_raw,
        "superseded_reports": superseded_reports,
    }


def export_portable_exit(store, output_dir, actor="admin", create_zip=True):
    """DEL 06: Export full portable exit bundle (data, taxonomy, labels, groups, reports, actions, deletion confirmation)."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg_dir = Path(store.config_dir) if store.config_dir else DEFAULT_CONFIG_DIR

    with store._connect() as conn:
        tombstones = [dict(r) for r in conn.execute("SELECT * FROM deletion_ledger ORDER BY deleted_at ASC").fetchall()]
        tombstone_ids = {t["record_id"] for t in tombstones}
        active_items = [
            store._serialize_item(r, role="admin")
            for r in conn.execute(
                "SELECT * FROM items WHERE is_deleted = 0 AND is_latest_version = 1 ORDER BY id ASC"
            ).fetchall()
        ]
        raw_rows = [
            dict(r)
            for r in conn.execute("SELECT * FROM raw_records ORDER BY id ASC").fetchall()
            if r["record_id"] not in tombstone_ids
        ]
        reports = store.list_reports(role="admin")
        actions = store.list_actions()
        groups = store.list_groups(include_reversed=True)
        audit_logs = store.list_audit_logs(limit=500)

    # Verify zero tombstoned record leaks in exported active items or raw records
    leaked_active = [i["record_id"] for i in active_items if i["record_id"] in tombstone_ids]
    leaked_raw = [r["record_id"] for r in raw_rows if r["record_id"] in tombstone_ids]
    if leaked_active or leaked_raw:
        raise RuntimeError(f"DEL 06 integrity error: tombstoned records leaked ({leaked_active + leaked_raw})")

    files_written = []

    def _write_json(name, obj):
        p = out_dir / name
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        files_written.append(p)

    def _write_jsonl(name, records):
        p = out_dir / name
        with p.open("w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        files_written.append(p)

    _write_jsonl("items.jsonl", active_items)
    _write_jsonl("raw_records.jsonl", raw_rows)
    _write_json("feedback_groups.json", {"groups": groups})
    _write_json("reports.json", {"reports": reports})
    _write_json("action_proposals.json", {"actions": actions})
    _write_json("deletion_confirmation.json", {"confirmed_at": _utc_now().isoformat(timespec="seconds"), "deletion_ledger": tombstones, "tombstoned_leak_count": 0})
    _write_jsonl("audit_logs.jsonl", audit_logs)
    _write_json("keyword_library.json", load_keyword_library(cfg_dir))
    _write_json("taxonomy.json", {"themes": load_taxonomy(cfg_dir)})
    _write_json("priority_rules.json", {"priority_rules": load_priority_rules(cfg_dir)})

    # Also write flat CSV of active items for spreadsheet portability
    csv_path = out_dir / "items.csv"
    csv_fields = [
        "id", "batch_id", "record_id", "record_version", "schema_name", "event_time",
        "channel", "author_role", "customer_key", "case_key", "status",
        "sentiment_hint", "review_status", "override_reason", "text",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for item in active_items:
            writer.writerow({k: item.get(k, "") for k in csv_fields})
    files_written.append(csv_path)

    manifest = {
        "exported_at": _utc_now().isoformat(timespec="seconds"),
        "exported_by": actor,
        "counts": {
            "active_items": len(active_items),
            "raw_records": len(raw_rows),
            "groups": len(groups),
            "reports": len(reports),
            "actions": len(actions),
            "deletion_ledger": len(tombstones),
            "tombstoned_leak_count": 0,
        },
        "files": {p.name: _sha256_file(p) for p in files_written},
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    files_written.append(manifest_path)

    zip_path = None
    if create_zip:
        zip_path = out_dir / "voc_portable_exit.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in files_written:
                zf.write(p, arcname=p.name)

    store.audit(actor, "admin", "ops.export_exit", "exit_bundle", str(out_dir), 200, manifest["counts"])
    return {
        "output_dir": str(out_dir),
        "zip_path": str(zip_path) if zip_path else "",
        "manifest": manifest,
    }
