"""CLI cho VoC Insight Engine.

Dùng:
    python -m voc.cli validate <csv_path> <schema_name>
    python -m voc.cli eval-at03 [--fixtures <jsonl_path>]
    python -m voc.cli evaluate --gold <jsonl_path> [--use-ai]
    python -m voc.cli retention [--raw-days 90] [--corpus-days 365] [--dry-run]
    python -m voc.cli backup --out <backup_dir>
    python -m voc.cli restore --backup <db_path> --target <db_path> [--ledger <json_path>]
    python -m voc.cli export-exit --out <output_dir>
"""
import argparse
import json
import sys

from .counting import count_units
from .evaluation import evaluate_holdout_records, load_jsonl, run_default_at03_suite
from .operations import apply_retention, create_backup, export_portable_exit, restore_backup
from .store import VocStore
from .validator import validate_file


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__)
        return 2

    cmd = argv[0]
    if cmd == "validate":
        if len(argv) != 3:
            print("Dùng: python -m voc.cli validate <csv_path> <schema_name>")
            return 2
        m = validate_file(argv[1], argv[2])
        print(json.dumps(m.summary(), ensure_ascii=False, indent=2))
        print(json.dumps(count_units(m.accepted_rows), ensure_ascii=False, indent=2))
        return 0 if m.reconcile() else 1

    if cmd == "eval-at03":
        parser = argparse.ArgumentParser(prog="voc.cli eval-at03")
        parser.add_argument("--fixtures", default=None)
        args = parser.parse_args(argv[1:])
        res = run_default_at03_suite(path=args.fixtures)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("passed") else 1

    if cmd == "evaluate":
        parser = argparse.ArgumentParser(prog="voc.cli evaluate")
        parser.add_argument("--gold", required=True)
        parser.add_argument("--use-ai", action="store_true")
        args = parser.parse_args(argv[1:])
        records = load_jsonl(args.gold)
        res = evaluate_holdout_records(records, use_ai=args.use_ai)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if (res["at01"]["passed"] and res["at02"]["passed"]) else 1

    if cmd == "retention":
        parser = argparse.ArgumentParser(prog="voc.cli retention")
        parser.add_argument("--db", default=None)
        parser.add_argument("--raw-days", type=int, default=90)
        parser.add_argument("--corpus-days", type=int, default=365)
        parser.add_argument("--dry-run", action="store_true")
        args = parser.parse_args(argv[1:])
        store = VocStore(db_path=args.db)
        res = apply_retention(store, raw_days=args.raw_days, corpus_days=args.corpus_days, dry_run=args.dry_run, actor="cli_admin")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if cmd == "backup":
        parser = argparse.ArgumentParser(prog="voc.cli backup")
        parser.add_argument("--db", default=None)
        parser.add_argument("--out", required=True)
        args = parser.parse_args(argv[1:])
        store = VocStore(db_path=args.db)
        res = create_backup(store, backup_dir=args.out, actor="cli_admin")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if cmd == "restore":
        parser = argparse.ArgumentParser(prog="voc.cli restore")
        parser.add_argument("--backup", required=True)
        parser.add_argument("--target", required=True)
        parser.add_argument("--ledger", default=None)
        args = parser.parse_args(argv[1:])
        res = restore_backup(args.backup, args.target, protected_ledger_path=args.ledger, actor="cli_admin")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if cmd == "export-exit":
        parser = argparse.ArgumentParser(prog="voc.cli export-exit")
        parser.add_argument("--db", default=None)
        parser.add_argument("--out", required=True)
        parser.add_argument("--no-zip", action="store_true")
        args = parser.parse_args(argv[1:])
        store = VocStore(db_path=args.db)
        res = export_portable_exit(store, output_dir=args.out, actor="cli_admin", create_zip=not args.no_zip)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
