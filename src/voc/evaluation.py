"""Independent acceptance evaluation harness (AT 01, AT 02, AT 03, VN 02).

Strictly separated from the live workspace DB:
- AT 01: Multi-label theme precision/recall/F1, Macro F1 >= 0.85, min theme F1 >= 0.75,
  abstentions on gold positives counted strictly as false negatives (misses),
  plus 95% cluster-bootstrap confidence intervals grouped by case_key.
- AT 02: End-to-end aspect sentiment macro F1 >= 0.80 across 4 labels
  (positive, negative, mixed, neutral), reporting aspect extraction F1 and
  matched-aspect sentiment macro F1 separately with abstentions in denominator.
- AT 03: 60 constructed safety & lifecycle fixtures evaluated separately from real accuracy.
"""
import json
from pathlib import Path
import random

from .ai_client import analyze_with_ai_fallback
from .rules import analyze_text, load_taxonomy


ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_AT03_FIXTURES_PATH = ROOT_DIR / "tests" / "fixtures" / "at03_safety_60_fixtures.jsonl"
DEFAULT_VN02_FIXTURES_PATH = ROOT_DIR / "tests" / "fixtures" / "vn02_local_40_scenarios.jsonl"
SENTIMENT_LABELS = ("positive", "negative", "mixed", "neutral")


def load_jsonl(path):
    records = []
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            s = line.strip()
            if s:
                records.append(json.loads(s))
    return records


def _f1_from_counts(tp, fp, fn):
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return prec, rec, f1


def _compute_at01_metrics(pairs, theme_names):
    per_theme = {}
    f1_values = []
    for t in theme_names:
        tp = fp = fn = abstention_misses = 0
        for gold_rec, pred_res in pairs:
            gold = set(gold_rec.get("gold_themes") or [])
            pred = set(pred_res.get("themes") or [])
            if t in gold and t in pred:
                tp += 1
            elif t in pred and t not in gold:
                fp += 1
            elif t in gold and t not in pred:
                fn += 1
                if not pred:
                    abstention_misses += 1
        prec, rec, f1 = _f1_from_counts(tp, fp, fn)
        support = tp + fn
        if support > 0:
            f1_values.append(f1)
        per_theme[t] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "support": support,
            "abstention_misses": abstention_misses,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        }
    macro_f1 = (sum(f1_values) / len(f1_values)) if f1_values else 0.0
    min_theme_f1 = min(f1_values) if f1_values else 0.0
    return per_theme, round(macro_f1, 4), round(min_theme_f1, 4)


def _cluster_bootstrap_ci(pairs, theme_names, n_bootstrap=200, seed=42):
    """95% uncertainty interval via case_key cluster bootstrap (AT 01)."""
    if not pairs:
        return {"low": 0.0, "high": 0.0, "clusters": 0, "n_bootstrap": n_bootstrap}
    clusters = {}
    for idx, (gold_rec, pred_res) in enumerate(pairs):
        ck = (gold_rec.get("case_key") or "").strip() or f"ITEM_{idx}"
        clusters.setdefault(ck, []).append((gold_rec, pred_res))
    cluster_list = list(clusters.values())
    if len(cluster_list) < 2:
        _, m_f1, _ = _compute_at01_metrics(pairs, theme_names)
        return {"low": m_f1, "high": m_f1, "clusters": len(cluster_list), "n_bootstrap": n_bootstrap}

    rng = random.Random(seed)
    samples = []
    k = len(cluster_list)
    for _ in range(n_bootstrap):
        sampled_pairs = []
        for _ in range(k):
            sampled_pairs.extend(cluster_list[rng.randrange(k)])
        _, m_f1, _ = _compute_at01_metrics(sampled_pairs, theme_names)
        samples.append(m_f1)
    samples.sort()
    lo_idx = max(0, int(0.025 * len(samples)))
    hi_idx = min(len(samples) - 1, int(0.975 * len(samples)))
    return {
        "low": round(samples[lo_idx], 4),
        "high": round(samples[hi_idx], 4),
        "clusters": k,
        "n_bootstrap": n_bootstrap,
    }


def evaluate_holdout_records(gold_records, config_dir=None, use_ai=False, n_bootstrap=200):
    """Evaluate AT 01 (theme quality) and AT 02 (end-to-end aspect sentiment) on independent gold records."""
    taxonomy = load_taxonomy(config_dir)
    theme_names = [t["theme_name"] for t in taxonomy] or [
        "response_time",
        "quotation_clarity",
        "delivery_communication",
        "product_documentation",
        "service_coordination",
        "reported_product_concern",
    ]

    pairs = []
    for rec in gold_records:
        text = rec.get("text") or ""
        pred = analyze_with_ai_fallback(text, config_dir=config_dir, use_ai=use_ai) if use_ai else analyze_text(text, config_dir=config_dir)
        pairs.append((rec, pred))

    # AT 01: Multi-label themes
    per_theme, macro_f1, min_theme_f1 = _compute_at01_metrics(pairs, theme_names)
    ci_95 = _cluster_bootstrap_ci(pairs, theme_names, n_bootstrap=n_bootstrap)

    # AT 02: End-to-end (aspect, sentiment) & matched-aspect sentiment separately
    e2e_counts = {s: {"tp": 0, "fp": 0, "fn": 0} for s in SENTIMENT_LABELS}
    matched_counts = {s: {"tp": 0, "fp": 0, "fn": 0} for s in SENTIMENT_LABELS}
    ext_tp = ext_fp = ext_fn = 0

    for gold_rec, pred_res in pairs:
        gold_aspects = gold_rec.get("gold_aspect_sentiments") or {}
        pred_aspects = pred_res.get("aspect_sentiments") or {}

        gold_keys = set(gold_aspects.keys())
        pred_keys = set(pred_aspects.keys())
        ext_tp += len(gold_keys & pred_keys)
        ext_fp += len(pred_keys - gold_keys)
        ext_fn += len(gold_keys - pred_keys)

        # Matched-aspect sentiment evaluation
        for aspect in gold_keys & pred_keys:
            gs = str(gold_aspects[aspect]).strip().lower()
            ps = str(pred_aspects[aspect]).strip().lower()
            if gs in matched_counts and ps in matched_counts:
                if gs == ps:
                    matched_counts[gs]["tp"] += 1
                else:
                    matched_counts[gs]["fn"] += 1
                    matched_counts[ps]["fp"] += 1

        # End-to-end (aspect, sentiment) evaluation: missed gold = FN, unmatched pred = FP
        for aspect, gs_raw in gold_aspects.items():
            gs = str(gs_raw).strip().lower()
            if gs not in e2e_counts:
                continue
            ps = str(pred_aspects.get(aspect) or "").strip().lower()
            if ps == gs:
                e2e_counts[gs]["tp"] += 1
            else:
                e2e_counts[gs]["fn"] += 1

        for aspect, ps_raw in pred_aspects.items():
            ps = str(ps_raw).strip().lower()
            if ps not in e2e_counts:
                continue
            gs = str(gold_aspects.get(aspect) or "").strip().lower()
            if ps != gs:
                e2e_counts[ps]["fp"] += 1

    e2e_per_label = {}
    e2e_f1s = []
    for s in SENTIMENT_LABELS:
        c = e2e_counts[s]
        p, r, f1 = _f1_from_counts(c["tp"], c["fp"], c["fn"])
        support = c["tp"] + c["fn"]
        if support > 0:
            e2e_f1s.append(f1)
        e2e_per_label[s] = {**c, "support": support, "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}
    e2e_macro_f1 = round(sum(e2e_f1s) / len(e2e_f1s), 4) if e2e_f1s else 0.0

    matched_per_label = {}
    matched_f1s = []
    for s in SENTIMENT_LABELS:
        c = matched_counts[s]
        p, r, f1 = _f1_from_counts(c["tp"], c["fp"], c["fn"])
        support = c["tp"] + c["fn"]
        if support > 0:
            matched_f1s.append(f1)
        matched_per_label[s] = {**c, "support": support, "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}
    matched_macro_f1 = round(sum(matched_f1s) / len(matched_f1s), 4) if matched_f1s else 0.0

    ext_p, ext_r, ext_f1 = _f1_from_counts(ext_tp, ext_fp, ext_fn)
    abstentions = sum(1 for _, pr in pairs if not pr.get("themes"))

    return {
        "evaluation_scope": "independent_holdout",
        "records_evaluated": len(pairs),
        "abstention_count": abstentions,
        "at01": {
            "macro_f1": macro_f1,
            "min_theme_f1": min_theme_f1,
            "ci_95": ci_95,
            "target_macro_f1": 0.85,
            "target_min_theme_f1": 0.75,
            "passed": macro_f1 >= 0.85 and min_theme_f1 >= 0.75,
            "per_theme": per_theme,
        },
        "at02": {
            "aspect_extraction": {"tp": ext_tp, "fp": ext_fp, "fn": ext_fn, "precision": round(ext_p, 4), "recall": round(ext_r, 4), "f1": round(ext_f1, 4)},
            "matched_aspect_sentiment_macro_f1": matched_macro_f1,
            "end_to_end_macro_f1": e2e_macro_f1,
            "target_e2e_macro_f1": 0.80,
            "passed": e2e_macro_f1 >= 0.80,
            "per_label_e2e": e2e_per_label,
            "per_label_matched": matched_per_label,
        },
    }


def evaluate_at03_fixtures(fixtures, config_dir=None):
    """Evaluate AT 03 constructed safety & priority trigger fixtures separately from real accuracy."""
    total = len(fixtures)
    explicit_positives = 0
    explicit_detected = 0
    negative_traps = 0
    negative_false_positives = 0
    failures = []

    for fx in fixtures:
        text = fx.get("text") or ""
        expected_flag = bool(fx.get("expect_priority_flag", False))
        expected_rule = (fx.get("expected_rule_id") or "").strip()
        res = analyze_text(text, config_dir=config_dir)
        got_flags = res.get("priority_flags") or []
        got_rule_ids = {f["rule_id"] for f in got_flags}
        flagged = bool(got_flags)

        if expected_flag:
            explicit_positives += 1
            rule_ok = (not expected_rule) or (expected_rule in got_rule_ids)
            if flagged and rule_ok:
                explicit_detected += 1
            else:
                failures.append({
                    "fixture_id": fx.get("fixture_id"),
                    "category": fx.get("category"),
                    "expected_flag": True,
                    "expected_rule_id": expected_rule,
                    "got_rule_ids": sorted(got_rule_ids),
                    "text": text[:120],
                })
        else:
            negative_traps += 1
            if flagged:
                negative_false_positives += 1
                failures.append({
                    "fixture_id": fx.get("fixture_id"),
                    "category": fx.get("category"),
                    "expected_flag": False,
                    "got_rule_ids": sorted(got_rule_ids),
                    "text": text[:120],
                })

    trigger_recall = (explicit_detected / explicit_positives) if explicit_positives else 0.0
    passed = explicit_positives > 0 and explicit_detected == explicit_positives and negative_false_positives == 0
    return {
        "evaluation_scope": "at03_constructed_fixture_suite_separate_from_real_accuracy",
        "total_fixtures": total,
        "explicit_trigger_fixtures": explicit_positives,
        "explicit_triggers_detected": explicit_detected,
        "explicit_trigger_recall": round(trigger_recall, 4),
        "negative_trap_fixtures": negative_traps,
        "negative_trap_false_positives": negative_false_positives,
        "passed": passed,
        "failures": failures,
    }


def run_default_at03_suite(config_dir=None, path=None):
    target = Path(path) if path else DEFAULT_AT03_FIXTURES_PATH
    if not target.exists():
        return {
            "evaluation_scope": "at03_constructed_fixture_suite_separate_from_real_accuracy",
            "total_fixtures": 0,
            "passed": False,
            "error": f"Không tìm thấy bộ fixture AT 03 tại {target}",
        }
    return evaluate_at03_fixtures(load_jsonl(target), config_dir=config_dir)
