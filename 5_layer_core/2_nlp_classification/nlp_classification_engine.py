"""Layer 2: NLP & Classification Engine (ANL 01 - ANL 05, B 02, VN 01, AT 01 - AT 03).

RFP Coverage:
- ANL 01: Pluggable baseline/classifier interface (`BaseClassifier`, `DeterministicLexiconClassifier`, `PhoBERTClassifier`).
- ANL 02: Multi-label theme classification with exact evidence spans (`span_start`, `span_end`, `evidence_span`) and `needs_review` abstention.
- ANL 03: Aspect-level sentiment (4 labels: `positive`, `negative`, `mixed`, `neutral`) with Vietnamese negation handling (`VN 01`).
- ANL 04: Attribution separation (`customer_report` vs `staff_observation`) without fabricating root causes.
- ANL 05 / AT 03: Rule-based safety priority flag preservation (`priority_flag` from Layer 1 or `safety_incident`).
- B 02: Draft classification output (`classifications.jsonl`, `review_candidates.csv`, `classification_summary.json`).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import unicodedata
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# [VN 01 / ANL 03] Vietnamese negation cues (diacritic & non-diacritic)
NEGATION_WORDS = {"không", "khong", "ko", "k", "chưa", "chua", "chẳng", "chả", "đâu có", "khỏi"}

# [ANL 03] Positive sentiment lexicon for industrial B2B Vietnamese
POSITIVE_LEXICON = {
    "tốt", "ok", "oke", "okie", "ổn", "ổn định", "mượt", "nhanh", "trâu", "đẹp", "nét",
    "rõ", "rõ ràng", "minh bạch", "nhiệt tình", "chu đáo", "chuyên nghiệp", "vui vẻ",
    "tuyệt vời", "hài lòng", "ưng", "ngon", "xịn", "đỉnh", "mạnh", "khỏe", "đầy đủ",
    "hay", "tích cực", "sáng", "êm", "chạy êm", "cảm ơn", "đạt yêu cầu",
}

# [ANL 03] Negative sentiment lexicon for industrial B2B Vietnamese (diacritic & non-diacritic)
NEGATIVE_LEXICON = {
    "kém", "tệ", "xấu", "chậm", "hơi chậm", "hơi lâu", "trễ", "tre", "lag", "giật", "đơ",
    "treo", "lỗi", "hỏng", "hư", "rè", "mờ", "tối", "yếu", "nóng", "quá nhiệt", "nóng bất thường",
    "khét", "mùi khét", "cháy", "nổ", "chập điện", "rò rỉ", "khẩn cấp", "thất vọng", "chán",
    "bực", "ức chế", "lừa", "tụt", "hao", "nhòe", "chập chờn", "khó chịu", "ồn", "rung",
    "rung lắc", "thiếu", "chưa đầy đủ", "không thấy", "khong thay",
}


def normalize_nfc(text: str) -> str:
    """[VN 01] Normalize Vietnamese Unicode text to NFC form before matching."""
    return unicodedata.normalize("NFC", text or "")


def find_evidence_span(text: str, keyword: str) -> Tuple[int, int, str]:
    """[ANL 02] Return (start, end, exact_substring) around the matched keyword for grounding."""
    lower_text = text.lower()
    idx = lower_text.find(keyword.lower())
    if idx == -1:
        return 0, min(len(text), 80), text[:80]
    start = max(0, idx - 25)
    end = min(len(text), idx + len(keyword) + 35)
    return start, end, text[start:end]


def score_local_sentiment(snippet: str) -> str:
    """[ANL 03 / VN 01] Determine positive/negative/mixed/neutral with Vietnamese negation & multi-word phrases."""
    lower = snippet.lower()
    pos_hits = 0
    neg_hits = 0

    # Match multi-word lexicon phrases first
    for phrase in POSITIVE_LEXICON | NEGATIVE_LEXICON:
        if " " not in phrase:
            continue
        for match in re.finditer(re.escape(phrase), lower):
            prefix_tokens = re.findall(r"[\w]+", lower[max(0, match.start() - 20) : match.start()])[-2:]
            is_negated = any(w in NEGATION_WORDS for w in prefix_tokens)
            if phrase in POSITIVE_LEXICON:
                neg_hits += 1 if is_negated else 0
                pos_hits += 0 if is_negated else 1
            else:
                pos_hits += 1 if is_negated else 0
                neg_hits += 0 if is_negated else 1

    # Match single-word tokens
    tokens = re.findall(r"[\w]+", lower)
    for i, tok in enumerate(tokens):
        window = tokens[max(0, i - 2) : i]
        is_negated = any(w in NEGATION_WORDS for w in window)
        if tok in POSITIVE_LEXICON:
            if is_negated:
                neg_hits += 1
            else:
                pos_hits += 1
        elif tok in NEGATIVE_LEXICON:
            if is_negated:
                pos_hits += 1
            else:
                neg_hits += 1

    if pos_hits > 0 and neg_hits > 0:
        return "mixed"
    if pos_hits > 0:
        return "positive"
    if neg_hits > 0:
        return "negative"
    return "neutral"


@dataclass
class AspectPrediction:
    """[ANL 02 / ANL 03] Single theme-sentiment prediction anchored to an exact text span."""

    theme_id: str
    theme_label: str
    sentiment: str
    evidence_span: str
    span_start: int
    span_end: int
    confidence: float


class BaseClassifier(ABC):
    """[ANL 01] Pluggable classifier interface supporting keyword baseline or fine-tuned models."""

    model_version: str

    @abstractmethod
    def predict(self, text: str) -> List[AspectPrediction]:
        raise NotImplementedError


class DeterministicLexiconClassifier(BaseClassifier):
    """[ANL 01 / ANL 02 / ANL 03] Fast CPU baseline classifier using versioned taxonomy keywords + negation rules."""

    def __init__(self, taxonomy_path: Path) -> None:
        with taxonomy_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        self.taxonomy_version: str = data["taxonomy_version"]
        self.themes: List[Dict[str, Any]] = data["themes"]
        self.model_version = f"lexicon-baseline-{self.taxonomy_version}"

    def predict(self, text: str) -> List[AspectPrediction]:
        """[ANL 02 / ANL 03] Extract all matching themes, evidence spans, local sentiments, and confidence scores."""
        lower_text = text.lower()
        predictions: List[AspectPrediction] = []
        for theme in self.themes:
            matched_kw: Optional[str] = None
            hit_count = 0
            for kw in theme["keywords"]:
                if kw in lower_text:
                    hit_count += 1
                    if matched_kw is None:
                        matched_kw = kw
            if matched_kw is not None:
                s_idx, e_idx, span = find_evidence_span(text, matched_kw)
                sentiment = score_local_sentiment(span)
                conf = min(0.95, 0.55 + 0.1 * hit_count)
                predictions.append(
                    AspectPrediction(
                        theme_id=theme["theme_id"],
                        theme_label=theme["label"],
                        sentiment=sentiment,
                        evidence_span=span,
                        span_start=s_idx,
                        span_end=e_idx,
                        confidence=round(conf, 3),
                    )
                )
        return predictions


class PhoBERTClassifier(BaseClassifier):
    """[ANL 01] Adapter stub for local fine-tuned PhoBERT (FP16 on GPU)."""

    def __init__(self, model_dir: Path, taxonomy_path: Path) -> None:
        self.model_dir = model_dir
        self.taxonomy_path = taxonomy_path
        self.model_version = "phobert-fp16-v1.0.0"

    def predict(self, text: str) -> List[AspectPrediction]:
        raise NotImplementedError(
            "PhoBERTClassifier requires a fine-tuned checkpoint and PyTorch/Transformers."
        )


def evaluate_against_ground_truth(
    classifications_path: Path,
    ground_truth_path: Path,
) -> Dict[str, Any]:
    """[AT 01 / AT 02 / AT 03] Compute Theme Macro F1, Sentiment Macro F1, and Safety Priority Recall."""
    gt_map: Dict[str, Dict[str, Any]] = {}
    with ground_truth_path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                obj = json.loads(line)
                gt_map[obj["record_id"]] = obj

    preds_map: Dict[str, Dict[str, Any]] = {}
    with classifications_path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                obj = json.loads(line)
                preds_map[obj["record_id"]] = obj

    matched_ids = [rid for rid in preds_map if rid in gt_map]
    themes = sorted({gt_map[rid]["theme_id"] for rid in matched_ids})
    sentiments = ["positive", "negative", "mixed", "neutral"]

    # [AT 01] Per-theme F1 (multi-label match: true theme present in predicted aspects)
    theme_f1: Dict[str, float] = {}
    for th in themes:
        tp = fp = fn = 0
        for rid in matched_ids:
            y_true = gt_map[rid]["theme_id"] == th
            y_pred = any(a["theme_id"] == th for a in preds_map[rid].get("aspects", []))
            if y_true and y_pred:
                tp += 1
            elif not y_true and y_pred:
                fp += 1
            elif y_true and not y_pred:
                fn += 1
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        theme_f1[th] = round((2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0, 4)

    # [AT 02] Aspect sentiment Macro F1 on primary/matched theme
    sent_f1: Dict[str, float] = {}
    for s in sentiments:
        tp = fp = fn = 0
        for rid in matched_ids:
            true_theme = gt_map[rid]["theme_id"]
            true_sent = gt_map[rid]["sentiment"]
            aspects = preds_map[rid].get("aspects", [])
            matched_asp = next((a for a in aspects if a["theme_id"] == true_theme), None)
            pred_sent = matched_asp["sentiment"] if matched_asp else (aspects[0]["sentiment"] if aspects else "neutral")
            if true_sent == s and pred_sent == s:
                tp += 1
            elif true_sent != s and pred_sent == s:
                fp += 1
            elif true_sent == s and pred_sent != s:
                fn += 1
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        sent_f1[s] = round((2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0, 4)

    # [AT 03] Safety incident priority flag recall
    safety_ids = [rid for rid in matched_ids if gt_map[rid].get("priority_flag")]
    safety_flagged = sum(1 for rid in safety_ids if preds_map[rid].get("priority_flag"))

    return {
        "evaluated_records": len(matched_ids),
        "at01_theme_macro_f1": round(sum(theme_f1.values()) / len(theme_f1), 4) if theme_f1 else 0.0,
        "at01_per_theme_f1": theme_f1,
        "at02_sentiment_macro_f1": round(sum(sent_f1.values()) / len(sent_f1), 4) if sent_f1 else 0.0,
        "at02_per_sentiment_f1": sent_f1,
        "at03_safety_total": len(safety_ids),
        "at03_safety_flagged": safety_flagged,
        "at03_safety_recall": round(safety_flagged / len(safety_ids), 4) if safety_ids else 0.0,
    }


def classify_records(
    input_dir: Path,
    output_dir: Path,
    classifier: BaseClassifier,
    taxonomy_version: str,
    ground_truth_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """[B 02 / ANL 01-05] Classify Layer 1 normalized CSVs into draft JSONL, review queue, and summary."""
    output_dir.mkdir(parents=True, exist_ok=True)
    out_jsonl = output_dir / "classifications.jsonl"
    review_csv = output_dir / "review_candidates.csv"
    summary_json = output_dir / "classification_summary.json"

    normalized_files = sorted(input_dir.glob("normalized_*.csv"))
    if not normalized_files:
        raise FileNotFoundError(f"No normalized_*.csv files found in {input_dir}")

    total_records = 0
    needs_review_count = 0
    priority_count = 0
    theme_counts: Counter[str] = Counter()
    sentiment_counts: Counter[str] = Counter()
    review_rows: List[Dict[str, Any]] = []

    with out_jsonl.open("w", encoding="utf-8") as f_out:
        for csv_path in normalized_files:
            with csv_path.open("r", encoding="utf-8", newline="") as f_in:
                reader = csv.DictReader(f_in)
                for row in reader:
                    total_records += 1
                    text = normalize_nfc(row.get("text") or "")
                    author_role = row.get("author_role") or "unknown"
                    # [ANL 04 / DAT 01] Keep staff observations separate from direct customer reports
                    attribution_type = (
                        "staff_observation"
                        if author_role == "staff_note"
                        else "customer_report"
                    )
                    priority_flag = str(row.get("priority_flag", "")).lower() == "true"

                    preds = classifier.predict(text)

                    # [ANL 05 / AT 03] Safety incident or Layer 1 priority_flag stays active
                    if any(p.theme_id == "safety_incident" for p in preds):
                        priority_flag = True

                    # [ANL 02] Abstention / needs_review gating
                    needs_review = False
                    uncertainty_reason = ""
                    if not preds:
                        needs_review = True
                        uncertainty_reason = "no_supported_theme"
                    elif len(preds) > 5:
                        needs_review = True
                        uncertainty_reason = "exceeds_five_themes"
                    elif any(p.sentiment == "neutral" and p.confidence < 0.7 for p in preds):
                        needs_review = True
                        uncertainty_reason = "low_confidence_sentiment"

                    if needs_review:
                        needs_review_count += 1
                    if priority_flag:
                        priority_count += 1

                    for p in preds:
                        theme_counts[p.theme_id] += 1
                        sentiment_counts[p.sentiment] += 1

                    record_obj = {
                        "record_id": row["record_id"],
                        "case_id": row.get("case_id", "unknown"),
                        "customer_id": row.get("customer_id", "unknown"),
                        "channel": row.get("channel", "unknown"),
                        "product_id": row.get("product_id", ""),
                        "event_time": row.get("event_time", "unknown"),
                        "author_role": author_role,
                        "attribution_type": attribution_type,
                        "rating": row.get("rating", ""),
                        "batch_id": row.get("batch_id", ""),
                        "source_version": row.get("source_version", ""),
                        "taxonomy_version": taxonomy_version,
                        "model_version": classifier.model_version,
                        "label_stage": "draft",
                        "aspects": [p.__dict__ for p in preds],
                        "needs_review": needs_review,
                        "uncertainty_reason": uncertainty_reason,
                        "priority_flag": priority_flag,
                        "priority_keywords": row.get("priority_keywords", ""),
                    }
                    f_out.write(json.dumps(record_obj, ensure_ascii=False) + "\n")

                    if needs_review or priority_flag:
                        review_rows.append(
                            {
                                "record_id": row["record_id"],
                                "case_id": row.get("case_id", "unknown"),
                                "channel": row.get("channel", "unknown"),
                                "author_role": author_role,
                                "priority_flag": priority_flag,
                                "needs_review": needs_review,
                                "uncertainty_reason": uncertainty_reason,
                                "themes": "|".join(p.theme_id for p in preds),
                                "text_preview": text[:160],
                            }
                        )

    if review_rows:
        with review_csv.open("w", encoding="utf-8", newline="") as f_rev:
            writer = csv.DictWriter(f_rev, fieldnames=list(review_rows[0].keys()))
            writer.writeheader()
            writer.writerows(review_rows)

    summary: Dict[str, Any] = {
        "taxonomy_version": taxonomy_version,
        "model_version": classifier.model_version,
        "total_records_classified": total_records,
        "needs_review_count": needs_review_count,
        "priority_flagged_count": priority_count,
        "theme_counts": dict(theme_counts),
        "sentiment_counts": dict(sentiment_counts),
    }
    if ground_truth_path is not None and ground_truth_path.exists():
        summary["evaluation"] = evaluate_against_ground_truth(out_jsonl, ground_truth_path)

    with summary_json.open("w", encoding="utf-8") as f_sum:
        json.dump(summary, f_sum, ensure_ascii=False, indent=2)
    return summary


def main() -> None:
    """[B 02] CLI entry point for Layer 2 NLP Classification Engine."""
    parser = argparse.ArgumentParser(description="Run Layer 2 NLP Classification Engine")
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--taxonomy",
        default=Path(__file__).parent / "taxonomy_v1.json",
        type=Path,
    )
    parser.add_argument(
        "--ground-truth",
        default=None,
        type=Path,
        help="Optional ground_truth_labels.jsonl to compute AT 01 / AT 02 / AT 03 metrics.",
    )
    args = parser.parse_args()

    classifier = DeterministicLexiconClassifier(args.taxonomy)
    summary = classify_records(
        args.input_dir,
        args.output_dir,
        classifier,
        classifier.taxonomy_version,
        ground_truth_path=args.ground_truth,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
