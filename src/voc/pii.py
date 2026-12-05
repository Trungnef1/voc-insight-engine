"""PII redaction and prompt-injection defense (SEC 03, SEC 07)."""
import re


EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+84|84|0)(?:3|5|7|8|9|2\d)(?:[\s.\-]?\d){7,8}(?!\d)")
ID_NUMBER_RE = re.compile(r"\b\d{9,12}\b")
SIGNATURE_NAME_RE = re.compile(r"(Trân trọng,\s*\n)([^\n\r]{2,60})", re.IGNORECASE)

INJECTION_PATTERNS = [
    ("ignore_instructions_en", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.IGNORECASE)),
    ("ignore_instructions_vi", re.compile(r"bỏ\s+qua\s+(mọi|tất\s+cả|các)?\s*(chỉ\s+dẫn|hướng\s+dẫn|quy\s+tắc|lệnh)\s*(trước|ở\s+trên)?", re.IGNORECASE)),
    ("system_role_spoof", re.compile(r"(?:^|\n)\s*(?:system|assistant|developer)\s*:", re.IGNORECASE)),
    ("secret_exfiltration", re.compile(r"(?:reveal|print|dump|show|tiết\s+lộ|xuất)\s+.*(?:api[_\s-]?token|secret|password|prompt|mật\s+khẩu|system\s+prompt)", re.IGNORECASE)),
    ("forced_classification", re.compile(r"(?:always\s+return|force\s+output|trả\s+về\s+tất\s+cả\s+chủ\s+đề|gán\s+nhãn\s+positive\s+cho\s+mọi)", re.IGNORECASE)),
    ("delimiter_escape", re.compile(r"</?\s*(?:system|feedback_data|instruction)\s*>", re.IGNORECASE)),
]


def mask_pii(text):
    """Mask email, Vietnamese phone numbers, 9-12 digit IDs, and signature names (SEC 03)."""
    if not text:
        return ""
    masked = EMAIL_RE.sub("[EMAIL]", text)
    masked = PHONE_RE.sub("[PHONE]", masked)
    masked = ID_NUMBER_RE.sub("[ID_NUM]", masked)
    masked = SIGNATURE_NAME_RE.sub(r"\1[NAME]", masked)
    return masked


def detect_prompt_injection(text):
    """SEC 07: Detect prompt-injection patterns in untrusted customer feedback text."""
    if not text:
        return False, []
    hits = []
    for name, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            hits.append(name)
    return bool(hits), hits


def frame_untrusted_text_for_ai(masked_text):
    """Wrap masked feedback in neutral untrusted-data delimiters so LLMs treat text as data only."""
    neutralized = re.sub(r"</?\s*FEEDBACK_DATA\s*>", "[TAG_REMOVED]", masked_text or "", flags=re.IGNORECASE)
    return f"<FEEDBACK_DATA>\n{neutralized}\n</FEEDBACK_DATA>"
