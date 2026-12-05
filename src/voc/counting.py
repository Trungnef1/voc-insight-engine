"""Đếm xác định (DAT 05-07, ANL 06, ANL 07). Không dùng LLM cho bất kỳ con số nào."""
from decimal import Decimal, ROUND_HALF_UP


CSAT_SCALES = {
    "1-5": (1, 5, 4),
    "1-10": (1, 10, 8),
    "0-10": (0, 10, 8),
}


def _round_half_up_1(value):
    """Làm tròn 1 chữ số thập phân theo quy tắc nửa lên (docs/counting-policy.md)."""
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def count_units(rows):
    """Tách riêng item, case, customer; khóa trống = unknown, không gộp."""
    items = len(rows)
    cases = {r["case_key"].strip() for r in rows if (r.get("case_key") or "").strip()}
    customers = {r["customer_key"].strip() for r in rows if (r.get("customer_key") or "").strip()}
    return {
        "items": items,
        "cases": len(cases),
        "known_customers": len(customers),
        "unknown_case_items": sum(1 for r in rows if not (r.get("case_key") or "").strip()),
        "unknown_customer_items": sum(1 for r in rows if not (r.get("customer_key") or "").strip()),
    }


def theme_share(labels_per_item, theme, denominator):
    """Phần trăm theme trên mẫu số đã nêu rõ; đa nhãn nên tổng có thể > 100%."""
    if denominator <= 0:
        return None
    hits = sum(1 for labels in labels_per_item if theme in labels)
    return _round_half_up_1(100 * hits / denominator)


def nps(ratings):
    """NPS chuẩn 0-10: %9-10 trừ %0-6, mẫu số gồm cả 7-8.
    Chỉ nhận rating thật; trả None nếu không có rating hợp lệ."""
    valid = []
    for r in ratings:
        s = str(r).strip() if r is not None else ""
        if s.isdigit() and 0 <= int(s) <= 10:
            valid.append(int(s))
    if not valid:
        return None
    n = len(valid)
    promoters = sum(1 for v in valid if v >= 9)
    detractors = sum(1 for v in valid if v <= 6)
    return _round_half_up_1(100 * promoters / n - 100 * detractors / n)


def csat(rating_entries, scale="1-5", satisfied_min=None):
    """ANL 07: Tính CSAT chỉ từ trường rating khảo sát thật cùng thang điểm đã ký duyệt.

    Không bao giờ suy CSAT từ sentiment hay trộn lẫn các thang điểm không tương thích.
    """
    scale_clean = (scale or "1-5").strip()
    if scale_clean not in CSAT_SCALES:
        raise ValueError(f"Thang điểm CSAT không được hỗ trợ: {scale_clean}")
    low, high, default_sat = CSAT_SCALES[scale_clean]
    threshold = default_sat if satisfied_min is None else int(satisfied_min)

    valid = []
    missing = 0
    incompatible = 0
    for entry in rating_entries:
        if isinstance(entry, dict):
            entry_scale = (entry.get("rating_scale") or "").strip()
            raw_val = entry.get("rating")
            if entry_scale and entry_scale != scale_clean:
                incompatible += 1
                continue
        else:
            raw_val = entry

        s = str(raw_val).strip() if raw_val is not None else ""
        if not s:
            missing += 1
            continue
        if s.isdigit() and low <= int(s) <= high:
            valid.append(int(s))
        else:
            incompatible += 1

    if not valid:
        return None
    satisfied = sum(1 for v in valid if v >= threshold)
    score = _round_half_up_1(100 * satisfied / len(valid))
    return {
        "score_pct": score,
        "satisfied": satisfied,
        "eligible": len(valid),
        "missing": missing,
        "incompatible_excluded": incompatible,
        "scale": scale_clean,
        "satisfied_min": threshold,
        "formula": f"100 * count(rating >= {threshold} in {scale_clean}) / eligible_responses",
    }


def compute_period_trends(items, theme_names=None):
    """ANL 06: So sánh xu hướng theo kỳ (YYYY-MM) với kiểm tra cùng độ phủ nguồn & series break.

    Bản ghi không có event_time hợp lệ bị loại khỏi chuỗi thời gian kèm đếm rõ số lượng loại trừ.
    """
    buckets = {}
    unknown_date_excluded = 0
    for item in items:
        ev = (item.get("event_time") or "").strip()
        if len(ev) < 7 or not ev[:4].isdigit() or ev[4] != "-" or not ev[5:7].isdigit():
            unknown_date_excluded += 1
            continue
        period = ev[:7]
        buckets.setdefault(period, []).append(item)

    sorted_periods = sorted(buckets.keys())
    series = []
    prev_info = None
    any_series_break = False

    for period in sorted_periods:
        p_items = buckets[period]
        units = count_units(p_items)
        channels = sorted({(i.get("channel") or "unknown").strip() or "unknown" for i in p_items})
        schemas = sorted({(i.get("schema_name") or "unknown").strip() or "unknown" for i in p_items})
        theme_counts = {}
        for t in (theme_names or []):
            theme_counts[t] = sum(1 for i in p_items if t in (i.get("themes") or []))

        series_break = False
        break_reasons = []
        comparable = False
        delta_items = None
        delta_pct = None

        if prev_info is not None:
            prev_ch = set(prev_info["channels"])
            cur_ch = set(channels)
            prev_sc = set(prev_info["schemas"])
            cur_sc = set(schemas)
            if prev_ch != cur_ch:
                series_break = True
                missing_ch = sorted(prev_ch - cur_ch)
                added_ch = sorted(cur_ch - prev_ch)
                if missing_ch:
                    break_reasons.append(f"missing_channels:{','.join(missing_ch)}")
                if added_ch:
                    break_reasons.append(f"added_channels:{','.join(added_ch)}")
            if prev_sc != cur_sc:
                series_break = True
                missing_sc = sorted(prev_sc - cur_sc)
                added_sc = sorted(cur_sc - prev_sc)
                if missing_sc:
                    break_reasons.append(f"missing_schemas:{','.join(missing_sc)}")
                if added_sc:
                    break_reasons.append(f"added_schemas:{','.join(added_sc)}")

            if series_break:
                any_series_break = True
            else:
                comparable = True
                delta_items = units["items"] - prev_info["items"]
                if prev_info["items"] > 0:
                    delta_pct = _round_half_up_1(100 * delta_items / prev_info["items"])

        entry = {
            "period": period,
            "items": units["items"],
            "cases": units["cases"],
            "known_customers": units["known_customers"],
            "unknown_case_items": units["unknown_case_items"],
            "unknown_customer_items": units["unknown_customer_items"],
            "channels": channels,
            "schemas": schemas,
            "theme_counts": theme_counts,
            "comparable_to_prev": comparable,
            "series_break": series_break,
            "series_break_reasons": break_reasons,
            "delta_items": delta_items,
            "delta_pct": delta_pct,
            "suppressed": units["known_customers"] < 5,
        }
        series.append(entry)
        prev_info = entry

    return {
        "unit": "items_and_cases_separate",
        "period_count": len(series),
        "unknown_date_excluded": unknown_date_excluded,
        "has_series_break": any_series_break,
        "note": "Chỉ so sánh tỷ lệ biến động khi 2 kỳ liền kề có cùng độ phủ kênh và schema; không suy diễn quan hệ nhân quả (ANL 06).",
        "series": series,
    }
