"""Rule-based priority flagging, theme tagging, and citation span extraction.

Follows core principles:
- Every theme or priority flag includes exact character offsets in the source text.
- Priority flags are strictly rule-based from configs/priority_keywords.csv.
- Sentiment is a heuristic hint only and never replaces NPS/CSAT.
"""
import csv
from pathlib import Path
import re
import unicodedata


DEFAULT_CONFIG_DIR = Path(__file__).resolve().parents[2] / "configs"

THEME_KEYWORDS = {
    "response_time": [
        "trả lời", "phản hồi", "chậm", "lâu", "chưa ai", "hỗ trợ",
    ],
    "quotation_clarity": [
        "báo giá", "hạng mục", "chi phí", "phần vận chuyển", "rõ ràng",
    ],
    "delivery_communication": [
        "giao hàng", "lịch giao", "trễ", "báo trước", "có hàng", "2 tuần",
    ],
    "product_documentation": [
        "tài liệu", "hướng dẫn", "catalogue", "chứng nhận",
    ],
    "service_coordination": [
        "kỹ thuật viên", "hẹn lịch", "bảo trì", "lắp đặt",
    ],
    "reported_product_concern": [
        "nóng bất thường", "mùi khét", "bốc khói", "cháy", "nổ",
        "chập điện", "giật điện", "quá nhiệt", "dừng sản xuất",
        "ngừng máy", "máy dừng", "sự cố", "hỏng", "lỗi",
        "không lên", "không hoạt động", "không bật", "không chạy",
    ],
}

NEGATIVE_HINTS = [
    "chậm", "trễ", "thiếu", "không ai", "chưa ai", "nóng bất thường",
    "mùi khét", "bốc khói", "cháy", "nổ", "chập điện", "giật điện",
    "quá nhiệt", "dừng sản xuất", "ngừng máy", "máy dừng", "lỗi", "hỏng",
    "không lên", "không hoạt động", "không bật", "không chạy",
    "kém", "tệ",
]

POSITIVE_HINTS = [
    "rõ ràng", "tốt", "nhanh", "hài lòng", "chu đáo", "nhiệt tình",
    "ổn định", "chuyên nghiệp",
]


def _has_vietnamese_diacritics(text):
    for ch in text:
        if ch in "đĐ":
            return True
        if any(unicodedata.category(c) == "Mn" for c in unicodedata.normalize("NFD", ch)):
            return True
    return False


def _is_word_char(ch):
    return ch.isalnum() or ch == "_"


def _has_word_boundaries(text, start, end):
    before_ok = start == 0 or not _is_word_char(text[start - 1])
    after_ok = end == len(text) or not _is_word_char(text[end])
    return before_ok and after_ok


def _normalize_with_map(text):
    """Lowercase and strip Vietnamese diacritics while mapping each index back to text."""
    norm_chars = []
    index_map = []
    for idx, ch in enumerate(text):
        lowered = ch.lower()
        if lowered == "đ":
            norm_chars.append("d")
            index_map.append(idx)
            continue
        decomposed = unicodedata.normalize("NFD", lowered)
        for dch in decomposed:
            if unicodedata.category(dch) != "Mn":
                norm_chars.append(dch)
                index_map.append(idx)
    return "".join(norm_chars), index_map


def _normalize_plain(text):
    norm, _ = _normalize_with_map(text)
    return norm


def _find_all_spans(text, keyword):
    """Find whole-word occurrences of keyword with original (start, end) offsets.

    Uses exact-diacritic case-insensitive matching when text contains Vietnamese
    diacritics. Falls back to accent-insensitive matching ONLY for unaccented
    input text and multi-word keywords to avoid homograph false positives
    (e.g. 'nó' vs 'nổ', 'chạy' vs 'cháy', 'không' vs 'hỏng').
    """
    if not text or not keyword:
        return []
    kw = keyword.strip()
    if not kw:
        return []

    spans = []
    pattern = re.compile(re.escape(kw), re.IGNORECASE)
    for match in pattern.finditer(text):
        start, end = match.start(), match.end()
        if _has_word_boundaries(text, start, end):
            spans.append((start, end, text[start:end]))
    if spans:
        return spans

    if _has_vietnamese_diacritics(text):
        return []

    if " " not in kw:
        return []

    norm_text, idx_map = _normalize_with_map(text)
    norm_kw = _normalize_plain(kw)
    if not norm_kw:
        return []
    pos = 0
    while True:
        found = norm_text.find(norm_kw, pos)
        if found == -1:
            break
        orig_start = idx_map[found]
        orig_end = idx_map[found + len(norm_kw) - 1] + 1
        if _has_word_boundaries(text, orig_start, orig_end):
            spans.append((orig_start, orig_end, text[orig_start:orig_end]))
        pos = found + len(norm_kw)
    return spans


def load_priority_rules(config_dir=None):
    base = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
    path = base / "priority_keywords.csv"
    rules = []
    if not path.exists():
        return rules
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            kw = (row.get("keyword") or "").strip()
            if kw:
                rules.append({
                    "rule_id": (row.get("rule_id") or "").strip(),
                    "group": (row.get("group") or "").strip(),
                    "keyword": kw,
                })
    return rules


def load_taxonomy(config_dir=None):
    base = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
    path = base / "taxonomy_v0.1.csv"
    themes = []
    if not path.exists():
        return themes
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            name = (row.get("theme_name") or "").strip()
            if name:
                themes.append({
                    "theme_id": (row.get("theme_id") or "").strip(),
                    "theme_name": name,
                    "mandatory": (row.get("mandatory") or "").strip().lower() == "yes",
                    "description": (row.get("description") or "").strip(),
                })
    return themes


def analyze_text(text, config_dir=None):
    """Return rule-based priority flags, themes, exact evidence spans, and sentiment hint."""
    text = text or ""
    priority_rules = load_priority_rules(config_dir)

    priority_flags = []
    evidence = []

    for rule in priority_rules:
        spans = _find_all_spans(text, rule["keyword"])
        if spans:
            priority_flags.append({
                "rule_id": rule["rule_id"],
                "group": rule["group"],
                "keyword": rule["keyword"],
            })
            for start, end, quote in spans:
                evidence.append({
                    "type": "priority",
                    "label": f"{rule['rule_id']}:{rule['group']}",
                    "start": start,
                    "end": end,
                    "quote": quote,
                })

    themes = []
    for theme_name, keywords in THEME_KEYWORDS.items():
        matched = False
        for kw in keywords:
            spans = _find_all_spans(text, kw)
            if spans:
                matched = True
                for start, end, quote in spans:
                    evidence.append({
                        "type": "theme",
                        "label": theme_name,
                        "start": start,
                        "end": end,
                        "quote": quote,
                    })
        if matched:
            themes.append(theme_name)

    neg_hits = sum(1 for kw in NEGATIVE_HINTS if _find_all_spans(text, kw))
    pos_hits = sum(1 for kw in POSITIVE_HINTS if _find_all_spans(text, kw))
    if priority_flags or (neg_hits > 0 and pos_hits == 0):
        sentiment_hint = "negative"
    elif pos_hits > 0 and neg_hits == 0:
        sentiment_hint = "positive"
    elif pos_hits > 0 and neg_hits > 0:
        sentiment_hint = "mixed"
    else:
        sentiment_hint = "neutral"

    evidence.sort(key=lambda e: (e["start"], e["end"]))
    return {
        "themes": themes,
        "priority_flags": priority_flags,
        "evidence": evidence,
        "sentiment_hint": sentiment_hint,
    }
