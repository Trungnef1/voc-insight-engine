"""Rule-based priority flagging, theme tagging, and citation span extraction.

Follows core principles:
- Every theme or priority flag includes exact character offsets in the source text.
- Priority flags are strictly rule-based from configs/priority_keywords.csv.
- Sentiment is a heuristic hint only and never replaces NPS/CSAT.
"""
import csv
import json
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
        "nóng bất thường", "máy nóng", "nóng máy", "bị nóng", "mùi khét",
        "bốc khói", "cháy", "nổ", "chập điện", "giật điện", "quá nhiệt",
        "dừng sản xuất", "ngừng máy", "máy dừng", "ngừng quay", "dừng quay",
        "ngừng chạy", "ngừng hoạt động", "đứng máy", "chết máy",
        "sự cố", "hỏng", "lỗi", "không lên", "không hoạt động",
        "không bật", "không chạy", "không quay", "không khởi động",
        "bị kẹt", "kẹt trục", "rung lắc", "kêu to", "rò rỉ", "mất nguồn",
    ],
}

NEGATIVE_HINTS = [
    "chậm", "trễ", "thiếu", "không ai", "chưa ai", "nóng bất thường",
    "máy nóng", "nóng máy", "bị nóng", "mùi khét", "bốc khói", "cháy", "nổ",
    "chập điện", "giật điện", "quá nhiệt", "dừng sản xuất", "ngừng máy",
    "máy dừng", "ngừng quay", "dừng quay", "ngừng chạy", "ngừng hoạt động",
    "đứng máy", "chết máy", "lỗi", "hỏng", "không lên", "không hoạt động",
    "không bật", "không chạy", "không quay", "không khởi động",
    "bị kẹt", "kẹt trục", "rung lắc", "kêu to", "rò rỉ",
    "mất nguồn", "kém", "tệ",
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

    # Single-word keywords require exact diacritics to prevent homograph false positives
    # (e.g. 'nó' vs 'nổ', 'chạy' vs 'cháy', 'không' vs 'hỏng').
    # Multi-word phrases safely fall back to accent-insensitive matching even in mixed-diacritic text
    # (e.g. 'bị qua nhiệt khi mới hoạt động' still matches 'quá nhiệt').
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


def save_priority_rules(rules, config_dir=None):
    if not isinstance(rules, list):
        raise ValueError("priority_rules phải là danh sách.")
    base = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
    base.mkdir(parents=True, exist_ok=True)
    path = base / "priority_keywords.csv"
    cleaned = []
    seen_ids = set()
    for idx, r in enumerate(rules, start=1):
        if not isinstance(r, dict):
            raise ValueError("Mỗi luật ưu tiên phải là JSON object.")
        kw = (r.get("keyword") or "").strip()
        if not kw:
            continue
        rid = (r.get("rule_id") or f"P{idx:02d}").strip()
        if rid in seen_ids:
            raise ValueError(f"Trùng mã luật ưu tiên: {rid}")
        seen_ids.add(rid)
        grp = (r.get("group") or "safety").strip() or "safety"
        cleaned.append({"rule_id": rid, "group": grp, "keyword": kw})
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["rule_id", "group", "keyword"])
        writer.writeheader()
        writer.writerows(cleaned)
    return cleaned


def _dedupe_words(words):
    seen = set()
    out = []
    for w in words:
        clean = str(w or "").strip()
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            out.append(clean)
    return out


MAX_TAXONOMY_THEMES = 12
MAX_THEMES_BEFORE_REVIEW = 5

NEGATION_CUES = {"không", "chưa", "chẳng", "chả", "ko", "k", "hết", "khong", "chua", "chang"}
SELF_NEGATED_PREFIXES = ("không ", "chưa ", "khong ", "chua ")


def _valid_theme_names(config_dir=None):
    taxonomy = load_taxonomy(config_dir)
    if taxonomy:
        return [t["theme_name"] for t in taxonomy[:MAX_TAXONOMY_THEMES]]
    return list(THEME_KEYWORDS.keys())


def load_keyword_library(config_dir=None):
    base = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
    path = base / "keyword_library.json"
    allowed = _valid_theme_names(config_dir)
    defaults = {
        "theme_keywords": {k: list(THEME_KEYWORDS.get(k, [])) for k in allowed},
        "negative_hints": list(NEGATIVE_HINTS),
        "positive_hints": list(POSITIVE_HINTS),
    }
    if not path.exists():
        return defaults
    data = json.loads(path.read_text(encoding="utf-8"))
    theme_kw = {}
    raw_themes = data.get("theme_keywords") if isinstance(data.get("theme_keywords"), dict) else {}
    for k in allowed:
        default_words = defaults["theme_keywords"].get(k, [])
        words = raw_themes.get(k) if isinstance(raw_themes.get(k), list) else default_words
        theme_kw[k] = _dedupe_words(words)
    neg = _dedupe_words(data.get("negative_hints") if isinstance(data.get("negative_hints"), list) else defaults["negative_hints"])
    pos = _dedupe_words(data.get("positive_hints") if isinstance(data.get("positive_hints"), list) else defaults["positive_hints"])
    return {
        "theme_keywords": theme_kw,
        "negative_hints": neg,
        "positive_hints": pos,
    }


def save_keyword_library(library, config_dir=None):
    if not isinstance(library, dict):
        raise ValueError("Dữ liệu thư viện từ ngữ phải là JSON object.")
    base = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
    base.mkdir(parents=True, exist_ok=True)
    raw_themes = library.get("theme_keywords")
    if not isinstance(raw_themes, dict):
        raise ValueError("theme_keywords phải là object.")
    allowed = _valid_theme_names(config_dir)
    theme_kw = {}
    for k in allowed:
        words = raw_themes.get(k, [])
        if not isinstance(words, list):
            raise ValueError(f"Danh sách từ khóa của chủ đề {k} không hợp lệ.")
        theme_kw[k] = _dedupe_words(words)
    neg = _dedupe_words(library.get("negative_hints") or [])
    pos = _dedupe_words(library.get("positive_hints") or [])
    payload = {
        "theme_keywords": theme_kw,
        "negative_hints": neg,
        "positive_hints": pos,
    }
    path = base / "keyword_library.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def load_taxonomy(config_dir=None):
    base = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
    path = base / "taxonomy_v0.1.csv"
    themes = []
    if not path.exists():
        return themes
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            name = (row.get("theme_name") or "").strip()
            if name and len(themes) < MAX_TAXONOMY_THEMES:
                themes.append({
                    "theme_id": (row.get("theme_id") or "").strip(),
                    "theme_name": name,
                    "mandatory": (row.get("mandatory") or "").strip().lower() == "yes",
                    "description": (row.get("description") or "").strip(),
                    "exclusions": (row.get("exclusions") or "").strip(),
                    "example": (row.get("example") or "").strip(),
                })
    return themes


def _is_negated_before(text, span_start):
    """Check if a Vietnamese negation cue appears within 1-3 tokens before span_start in the same clause."""
    before = text[:span_start]
    clause = re.split(r"[.,;!?\n]+|\b(?:nhưng|tuy nhiên)\b", before, flags=re.IGNORECASE)[-1]
    tokens = re.findall(r"[^\W_]+", clause.lower(), flags=re.UNICODE)
    recent = tokens[-3:]
    return any(tok in NEGATION_CUES for tok in recent)


def _score_sentiment_window(window, negative_hints, positive_hints):
    """Score negative/positive hits in a clause with Vietnamese negation handling."""
    neg_hits = 0
    pos_hits = 0
    for kw in negative_hints:
        kw_lower = kw.lower().strip()
        spans = _find_all_spans(window, kw)
        if not spans:
            continue
        if kw_lower.startswith(SELF_NEGATED_PREFIXES):
            neg_hits += 1
        else:
            effective = [s for s in spans if not _is_negated_before(window, s[0])]
            if effective:
                neg_hits += 1
    for kw in positive_hints:
        spans = _find_all_spans(window, kw)
        if not spans:
            continue
        for start, _, _ in spans:
            if _is_negated_before(window, start):
                neg_hits += 1
            else:
                pos_hits += 1
            break
    return neg_hits, pos_hits


def scan_priority_only(text, config_dir=None):
    """Run deterministic priority keyword scan even when full analysis is held (DAT 03, ANL 05)."""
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
    evidence.sort(key=lambda e: (e["start"], e["end"]))
    return priority_flags, evidence


def analyze_text(text, config_dir=None):
    """Return rule-based priority flags, themes, exact evidence spans, and sentiment hint."""
    text = text or ""
    library = load_keyword_library(config_dir)
    theme_keywords = library["theme_keywords"]
    negative_hints = library["negative_hints"]
    positive_hints = library["positive_hints"]

    priority_flags, evidence = scan_priority_only(text, config_dir=config_dir)

    themes = []
    for theme_name, keywords in theme_keywords.items():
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

    clause_break_re = re.compile(r"[.,;!?\n]+|\b(?:nhưng|tuy nhiên)\b", re.IGNORECASE)
    clauses = [c.strip() for c in clause_break_re.split(text) if c.strip()] or [text]
    neg_hits = 0
    pos_hits = 0
    for cl in clauses:
        cn, cp = _score_sentiment_window(cl, negative_hints, positive_hints)
        neg_hits += cn
        pos_hits += cp

    if priority_flags or (neg_hits > 0 and pos_hits == 0):
        sentiment_hint = "negative"
    elif pos_hits > 0 and neg_hits == 0:
        sentiment_hint = "positive"
    elif pos_hits > 0 and neg_hits > 0:
        sentiment_hint = "mixed"
    else:
        sentiment_hint = "neutral"

    evidence.sort(key=lambda e: (e["start"], e["end"]))

    # Per-aspect sentiment heuristic scoped to the clause containing each theme span
    aspect_sentiments = {}
    for theme_name in themes:
        if priority_flags and theme_name == "reported_product_concern":
            aspect_sentiments[theme_name] = "negative"
            continue
        theme_spans = [e for e in evidence if e["type"] == "theme" and e["label"] == theme_name]
        local_neg = 0
        local_pos = 0
        seen_windows = set()
        for sp in theme_spans:
            before = text[: sp["start"]]
            after = text[sp["end"] :]
            prev_breaks = list(clause_break_re.finditer(before))
            win_start = prev_breaks[-1].end() if prev_breaks else 0
            next_break = clause_break_re.search(after)
            win_end = sp["end"] + next_break.start() if next_break else len(text)
            win_key = (win_start, win_end)
            if win_key in seen_windows:
                continue
            seen_windows.add(win_key)
            window = text[win_start:win_end]
            wn, wp = _score_sentiment_window(window, negative_hints, positive_hints)
            local_neg += wn
            local_pos += wp
        if local_neg > 0 and local_pos == 0:
            aspect_sentiments[theme_name] = "negative"
        elif local_pos > 0 and local_neg == 0:
            aspect_sentiments[theme_name] = "positive"
        elif local_pos > 0 and local_neg > 0:
            aspect_sentiments[theme_name] = "mixed"
        else:
            aspect_sentiments[theme_name] = sentiment_hint

    needs_review = False
    needs_review_reason = ""
    if len(themes) == 0:
        needs_review = True
        needs_review_reason = "no_supported_theme"
    elif len(themes) > MAX_THEMES_BEFORE_REVIEW:
        needs_review = True
        needs_review_reason = "exceeds_five_themes"

    return {
        "themes": themes,
        "priority_flags": priority_flags,
        "evidence": evidence,
        "sentiment_hint": sentiment_hint,
        "aspect_sentiments": aspect_sentiments,
        "needs_review": needs_review,
        "needs_review_reason": needs_review_reason,
    }
