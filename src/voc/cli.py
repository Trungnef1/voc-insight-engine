"""CLI cho VoC Insight Engine.

Dùng:
    python -m voc.cli validate <csv_path> <schema_name>
    python -m voc.cli eval-at03 [--fixtures <jsonl_path>]
    python -m voc.cli evaluate --gold <jsonl_path> [--use-ai]
"""
import argparse
import json
import sys

from .counting import count_units
from .evaluation import evaluate_holdout_records, load_jsonl, run_default_at03_suite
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

    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
