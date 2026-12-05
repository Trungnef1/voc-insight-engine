"""Controlled intake utilities ported and hardened from 5_layer_core (DAT 01-08, SEC 03)."""
from datetime import datetime, timedelta
import hashlib
import json
import re


QUOTE_STRIP_RULE_VERSION = "quote-strip-v1.0.0"
MAX_PASS_INPUT_TOKENS = 4000
STALE_BUSINESS_DAYS_LIMIT = 2

QUOTED_HISTORY_RE = re.compile(
    r"(\r?\n\s*-{3,}\s*Original Message\s*-{3,}.*|\r?\n\s*On .+ wrote:\s*.*|\r?\n\s*Vào .+ đã viết:\s*.*)",
    re.DOTALL | re.IGNORECASE,
)


def parse_iso_datetime(value):
    """Parse ISO 8601 datetime string safely; return naive datetime or None."""
    val = (value or "").strip()
    if not val or val.lower() == "unknown":
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        return dt.replace(tzinfo=None)
    except ValueError:
        return None


def count_business_days(start_dt, end_dt):
    """Count weekdays (Mon-Fri) between start_dt and end_dt."""
    if not start_dt or not end_dt or end_dt <= start_dt:
        return 0
    days = 0
    cur = start_dt.date()
    end_date = end_dt.date()
    while cur < end_date:
        cur += timedelta(days=1)
        if cur.weekday() < 5:
            days += 1
    return days


def is_stale_extraction(extraction_time, import_time, max_business_days=STALE_BUSINESS_DAYS_LIMIT):
    """DAT 07: Stale means extraction older than two business days before import."""
    ext_dt = parse_iso_datetime(extraction_time)
    imp_dt = parse_iso_datetime(import_time)
    if not ext_dt or not imp_dt:
        return False
    return count_business_days(ext_dt, imp_dt) > max_business_days


def strip_quoted_history(text):
    """DAT 03: Strip approved quoted email history via versioned rule while preserving original."""
    text = text or ""
    match = QUOTED_HISTORY_RE.search(text)
    if not match:
        return text, "", ""
    idx = match.start()
    return text[:idx].rstrip(), text[idx:], QUOTE_STRIP_RULE_VERSION


def estimate_tokens(text):
    """Conservative token estimator for Vietnamese/English mixed technical text."""
    if not text:
        return 0
    word_count = len(re.findall(r"\S+", text))
    char_est = (len(text) + 3) // 4
    return max(word_count, char_est)


def compute_content_hash(row):
    """Deterministic SHA-256 fingerprint of a row's core content fields for cross-batch idempotency."""
    canonical = {
        "record_id": (row.get("record_id") or "").strip(),
        "record_version": (row.get("record_version") or "").strip(),
        "source_system": (row.get("source_system") or "").strip(),
        "event_time": (row.get("event_time") or "").strip(),
        "channel": (row.get("channel") or "").strip(),
        "author_role": (row.get("author_role") or "").strip(),
        "customer_key": (row.get("customer_key") or "").strip(),
        "case_key": (row.get("case_key") or "").strip(),
        "text": row.get("text") or "",
        "rating": (row.get("rating") or "").strip(),
        "access_label": (row.get("access_label") or "").strip(),
    }
    raw = json.dumps(canonical, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def parse_version_tuple(version_str):
    """Parse version strings like '1', '2', 'v2', '1.2.3' into comparable integer tuples."""
    raw = (version_str or "").strip()
    nums = [int(n) for n in re.findall(r"\d+", raw)]
    if nums:
        return tuple(nums)
    return (0,)
