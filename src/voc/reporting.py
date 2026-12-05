"""Structured source-cited report builder, de-identified paraphrases, overflow hold, and AT 05 verifier."""
import json
import re

from .intake_controls import estimate_tokens
from .pii import mask_pii


MAX_REPORT_CONTEXT_ITEMS = 25
MAX_REPORT_INPUT_TOKENS = 24000

THEME_VN_LABELS = {
    "response_time": "Thời gian phản hồi",
    "quotation_clarity": "Rõ ràng báo giá",
    "delivery_communication": "Thông tin giao hàng",
    "product_documentation": "Tài liệu sản phẩm",
    "service_coordination": "Phối hợp dịch vụ",
    "reported_product_concern": "Vấn đề sản phẩm được phản ánh",
}

PROHIBITED_DIAGNOSIS_PATTERNS = [
    re.compile(r"chắc chắn do lỗi kỹ thuật", re.IGNORECASE),
    re.compile(r"xác nhận nguyên nhân gốc", re.IGNORECASE),
    re.compile(r"kết luận lỗi bảo hành", re.IGNORECASE),
    re.compile(r"xếp hạng nhân viên kém", re.IGNORECASE),
]


def _can_view_exact_quotes(role):
    return (role or "analyst").strip().lower() in {"reviewer", "admin"}


def _attribution_type(author_role):
    r = (author_role or "unknown").strip().lower()
    if r == "customer":
        return "customer_report"
    if r == "staff":
        return "staff_observation"
    return "unknown_speaker"


def deidentify_paraphrase(item):
    """INS 03 / DAT 01 / ANL 04: Build a de-identified paraphrase preserving attribution without diagnosis."""
    attr = _attribution_type(item.get("author_role"))
    prefix = (
        "Khách hàng phản ánh"
        if attr == "customer_report"
        else ("Nhân viên ghi nhận nội bộ" if attr == "staff_observation" else "Nguồn chưa xác định tác giả nêu")
    )
    themes = item.get("themes") or []
    theme_str = ", ".join(THEME_VN_LABELS.get(t, t) for t in themes) if themes else "nội dung chưa phân loại chủ đề"
    sent = (item.get("sentiment_hint") or "neutral").strip().lower()
    sent_vn = {"negative": "tiêu cực", "positive": "tích cực", "mixed": "hỗn hợp", "neutral": "trung lập"}.get(sent, sent)
    pflags = item.get("priority_flags") or []
    priority_note = f"; có gắn cờ rà soát ưu tiên ({', '.join(f['rule_id'] for f in pflags)})" if pflags else ""
    channel = (item.get("channel") or "không rõ kênh").strip()
    return f"{prefix} qua kênh {channel} liên quan đến {theme_str} (sắc thái khía cạnh: {sent_vn}{priority_note})."


def _extract_grounded_span(item, theme_name, allow_exact_quotes):
    """Extract an exact verified character span for theme_name from item, plus de-identified paraphrase."""
    raw_text = item.get("text") or ""
    evidence = item.get("evidence") or []
    chosen = None
    for ev in evidence:
        if ev.get("type") == "theme" and ev.get("label") == theme_name:
            s = int(ev.get("start", 0))
            e = int(ev.get("end", 0))
            if 0 <= s < e <= len(raw_text):
                chosen = (s, e, raw_text[s:e])
                break
    if chosen is None and raw_text:
        end_idx = min(len(raw_text), 120)
        chosen = (0, end_idx, raw_text[:end_idx])

    start, end, exact_quote = chosen if chosen else (0, 0, "")
    aspect_sent = (item.get("aspect_sentiments") or {}).get(theme_name) or item.get("sentiment_hint") or "neutral"
    attr = _attribution_type(item.get("author_role"))
    paraphrase = deidentify_paraphrase(item)
    return {
        "record_id": item.get("record_id") or "",
        "item_id": item.get("id"),
        "author_role": item.get("author_role") or "unknown",
        "attribution_type": attr,
        "sentiment": aspect_sent,
        "start": start,
        "end": end,
        "quote": mask_pii(exact_quote) if allow_exact_quotes else "[SEC 04: Trích dẫn nguyên văn bị ẩn - xem paraphrase ẩn danh]",
        "exact_span_verified": bool(exact_quote and raw_text[start:end] == exact_quote),
        "paraphrase": paraphrase,
        "quote_redacted": not allow_exact_quotes,
        "illustrative": True,
    }


def build_structured_report(
    summary,
    permitted_items,
    title,
    notes="",
    role="analyst",
    max_context_items=MAX_REPORT_CONTEXT_ITEMS,
    max_input_tokens=MAX_REPORT_INPUT_TOKENS,
):
    """INS 01, INS 02, INS 03: Build a 3-section grounded report with overflow protection & counter-examples."""
    allow_quotes = _can_view_exact_quotes(role)
    units = summary.get("units") or {}
    manifest = summary.get("manifest") or {}
    disclosure = summary.get("disclosure") or {}
    trends = summary.get("trends") or {}

    # 1. Observed Facts (100% deterministic aggregates)
    observed_facts = [
        {
            "fact_id": "FACT-01",
            "metric": "accepted_items",
            "value": units.get("items", 0),
            "denominator": manifest.get("denominator_accepted", units.get("items", 0)),
            "statement": f"Tổng số phản hồi hợp lệ trong phạm vi quyền: {units.get('items', 0)} items ({units.get('cases', 0)} vụ việc định danh, {units.get('known_customers', 0)} khách hàng định danh).",
            "source_type": "deterministic_aggregate",
        },
        {
            "fact_id": "FACT-02",
            "metric": "exclusions_and_unknowns",
            "value": {
                "quarantined": manifest.get("quarantined", 0),
                "unanalyzed": manifest.get("unanalyzed", 0),
                "unknown_date": manifest.get("unknown_date", 0),
                "unknown_case_items": units.get("unknown_case_items", 0),
                "unknown_customer_items": units.get("unknown_customer_items", 0),
            },
            "statement": f"Loại trừ & dữ liệu chưa rõ: {manifest.get('quarantined', 0)} bản ghi cách ly, {manifest.get('unanalyzed', 0)} chưa phân tích, {manifest.get('unknown_date', 0)} không rõ ngày sự kiện.",
            "source_type": "deterministic_aggregate",
        },
        {
            "fact_id": "FACT-03",
            "metric": "priority_count",
            "value": summary.get("priority_count", 0),
            "statement": f"Số bản ghi kích hoạt cờ rà soát ưu tiên bằng luật xác định: {summary.get('priority_count', 0)}.",
            "source_type": "deterministic_aggregate",
        },
        {
            "fact_id": "FACT-04",
            "metric": "survey_metrics",
            "value": {"nps": summary.get("nps"), "csat": summary.get("csat")},
            "statement": (
                f"Chỉ số khảo sát thực tế: NPS = {'N/A' if summary.get('nps') is None else summary.get('nps')} "
                f"(n={summary.get('rating_count', 0)}); "
                f"CSAT = {'N/A' if not summary.get('csat') else str(summary['csat']['score_pct']) + '%'}."
            ),
            "source_type": "deterministic_aggregate",
        },
    ]
    if trends.get("period_count", 0) > 0:
        observed_facts.append({
            "fact_id": "FACT-05",
            "metric": "period_comparability",
            "value": {
                "period_count": trends.get("period_count", 0),
                "has_series_break": trends.get("has_series_break", False),
                "unknown_date_excluded": trends.get("unknown_date_excluded", 0),
            },
            "statement": (
                f"Chuỗi thời gian gồm {trends.get('period_count', 0)} kỳ tháng "
                f"(loại trừ {trends.get('unknown_date_excluded', 0)} bản ghi không rõ ngày; "
                f"series break: {'CÓ' if trends.get('has_series_break') else 'KHÔNG'})."
            ),
            "source_type": "deterministic_aggregate",
        })

    # Context Overflow Detection (INS 03)
    total_tokens = sum(estimate_tokens(i.get("text") or "") for i in permitted_items)
    overflow_detected = len(permitted_items) > max_context_items or total_tokens > max_input_tokens
    bounded_items = permitted_items[:max_context_items]

    # Priority issue list ALWAYS retains 100% of authorized priority items (NEVER dropped on overflow!)
    priority_issue_list = []
    for item in permitted_items:
        if item.get("priority_flags"):
            priority_issue_list.append({
                "record_id": item.get("record_id") or "",
                "item_id": item.get("id"),
                "event_time": item.get("event_time") or "unknown",
                "author_role": item.get("author_role") or "unknown",
                "attribution_type": _attribution_type(item.get("author_role")),
                "priority_flags": item.get("priority_flags") or [],
                "review_status": item.get("review_status") or "pending",
                "paraphrase": deidentify_paraphrase(item),
                "quote": mask_pii(item.get("text") or "")[:240] if allow_quotes else "[SEC 04: Ẩn nguyên văn]",
                "quote_redacted": not allow_quotes,
            })

    overflow_control = {
        "overflow_detected": overflow_detected,
        "narrative_held": overflow_detected,
        "permitted_items_total": len(permitted_items),
        "context_item_cap": max_context_items,
        "total_tokens_estimated": total_tokens,
        "token_cap": max_input_tokens,
        "priority_items_preserved": len(priority_issue_list),
        "note": (
            "Vượt giới hạn ngữ cảnh báo cáo (INS 03): tạm giữ phần diễn giải tự do và cung cấp đầy đủ danh sách vụ việc ưu tiên được cấp quyền (không bỏ sót)."
            if overflow_detected
            else "Trong giới hạn ngữ cảnh báo cáo."
        ),
    }

    # 2. Customer Allegations (per-theme grounded claims + contradictory/minority counter-examples)
    customer_allegations = []
    for idx, tseg in enumerate(summary.get("themes") or [], start=1):
        tname = tseg["theme_name"]
        tlabel = THEME_VN_LABELS.get(tname, tname)
        suppressed = bool(tseg.get("suppressed"))
        matching = [i for i in bounded_items if tname in (i.get("themes") or [])]

        # Skip empty themes with 0 count when not suppressed
        if not suppressed and (tseg.get("count") or 0) == 0 and not matching:
            continue

        neg_items = [
            i for i in matching
            if ((i.get("aspect_sentiments") or {}).get(tname) or i.get("sentiment_hint")) in {"negative", "mixed"}
        ]
        pos_or_neutral_items = [
            i for i in matching
            if ((i.get("aspect_sentiments") or {}).get(tname) or i.get("sentiment_hint")) in {"positive", "neutral"}
        ]

        # Primary evidence spans (up to 3) + minority/counter-examples (up to 2)
        if neg_items:
            primary_pool = neg_items[:3]
            counter_pool = pos_or_neutral_items[:2]
        else:
            primary_pool = pos_or_neutral_items[:3]
            counter_pool = []

        evidence_spans = [] if suppressed else [_extract_grounded_span(i, tname, allow_quotes) for i in primary_pool]
        counter_examples = [] if suppressed else [_extract_grounded_span(i, tname, allow_quotes) for i in counter_pool]

        if suppressed:
            statement = f"Chủ đề '{tlabel}' bị ẩn số liệu và trích dẫn theo quy định bảo vệ nhóm nhỏ SEC 04 ({tseg.get('suppression_reason')})."
        else:
            statement = (
                f"Khách hàng/nguồn phản hồi nêu chủ đề '{tlabel}' trong {tseg.get('count')} bản ghi "
                f"({tseg.get('share_pct')}% trên mẫu số {manifest.get('denominator_accepted', units.get('items', 0))} bản ghi hợp lệ); "
                f"đây là phản ánh được ghi nhận, chưa phải kết luận nguyên nhân gốc."
            )

        customer_allegations.append({
            "claim_id": f"CLM-{idx:02d}",
            "theme_name": tname,
            "theme_label": tlabel,
            "suppressed": suppressed,
            "suppression_reason": tseg.get("suppression_reason") or "",
            "statement": statement,
            "aggregate_ref": {
                "count": None if suppressed else tseg.get("count"),
                "share_pct": None if suppressed else tseg.get("share_pct"),
                "denominator": manifest.get("denominator_accepted", units.get("items", 0)),
                "distinct_customers": None if suppressed else tseg.get("distinct_customers"),
            },
            "evidence_spans": evidence_spans,
            "counter_examples": counter_examples,
            "has_contradictory_evidence": bool(evidence_spans and counter_examples),
        })

    # 3. Analyst Hypotheses (strictly separated from facts & allegations)
    analyst_hypotheses = []
    if (notes or "").strip():
        analyst_hypotheses.append({
            "hypothesis_id": "HYP-01",
            "status": "hypothesis_unverified",
            "text": (notes or "").strip(),
            "disclaimer": "Giả thuyết nội bộ do chuyên viên ghi nhận; không thay thế chẩn đoán kỹ thuật hay xác nhận trách nhiệm bảo hành (ANL 04).",
        })
    else:
        analyst_hypotheses.append({
            "hypothesis_id": "HYP-01",
            "status": "hypothesis_unverified",
            "text": "Chưa có giả thuyết bổ sung. Mọi đề xuất cải tiến cần chủ sở hữu nghiệp vụ xác minh thực tế trước khi triển khai.",
            "disclaimer": "Giả thuyết nội bộ; không chứng minh quan hệ nhân quả (ANL 04 / INS 07).",
        })

    return {
        "schema_version": "report-v2-rfp-grounded",
        "title": title,
        "disclosure_summary": {
            "overall_threshold_met": disclosure.get("overall_threshold_met", False),
            "quote_preview_allowed": allow_quotes,
            "shared_mode_enforced": disclosure.get("shared_mode_enforced", True),
        },
        "overflow_control": overflow_control,
        "observed_facts": observed_facts,
        "customer_allegations": customer_allegations,
        "analyst_hypotheses": analyst_hypotheses,
        "priority_issue_list": priority_issue_list,
    }


def redact_structured_report_for_role(structured, role):
    """Re-apply SEC 04 / INS 03 masking to structured report based on caller's current role."""
    if not isinstance(structured, dict) or not structured:
        return {}
    allow_quotes = _can_view_exact_quotes(role)
    cloned = json.loads(json.dumps(structured, ensure_ascii=False))
    if not allow_quotes:
        if isinstance(cloned.get("disclosure_summary"), dict):
            cloned["disclosure_summary"]["quote_preview_allowed"] = False
            cloned["disclosure_summary"]["shared_mode_enforced"] = True
        for claim in cloned.get("customer_allegations") or []:
            if claim.get("suppressed"):
                claim["evidence_spans"] = []
                claim["counter_examples"] = []
                if isinstance(claim.get("aggregate_ref"), dict):
                    claim["aggregate_ref"]["count"] = None
                    claim["aggregate_ref"]["share_pct"] = None
                    claim["aggregate_ref"]["distinct_customers"] = None
            for sp in (claim.get("evidence_spans") or []) + (claim.get("counter_examples") or []):
                sp["quote"] = "[SEC 04: Trích dẫn nguyên văn bị ẩn - xem paraphrase ẩn danh]"
                sp["quote_redacted"] = True
        for p in cloned.get("priority_issue_list") or []:
            p["quote"] = "[SEC 04: Ẩn nguyên văn]"
            p["quote_redacted"] = True
    return cloned


def verify_report_grounding(report, permitted_items, summary_ref):
    """AT 05: Verify material claims against exact source items and deterministic aggregates."""
    structured = report.get("structured") or {}
    items_by_rec = {i.get("record_id"): i for i in permitted_items if i.get("record_id")}
    themes_by_name = {t["theme_name"]: t for t in (summary_ref.get("themes") or [])}

    total_claims = 0
    supported_claims = 0
    fabricated_quotes = 0
    attribution_errors = 0
    prohibited_claims = 0

    # 1. Verify observed facts against summary_ref
    for fact in structured.get("observed_facts") or []:
        total_claims += 1
        metric = fact.get("metric")
        val = fact.get("value")
        ok = False
        if metric == "accepted_items":
            ok = val == (summary_ref.get("units") or {}).get("items", 0)
        elif metric == "priority_count":
            ok = val == summary_ref.get("priority_count", 0)
        elif metric == "exclusions_and_unknowns":
            m = summary_ref.get("manifest") or {}
            ok = isinstance(val, dict) and val.get("quarantined") == m.get("quarantined", 0)
        elif metric == "survey_metrics":
            ok = isinstance(val, dict) and val.get("nps") == summary_ref.get("nps")
        elif metric == "period_comparability":
            tr = summary_ref.get("trends") or {}
            ok = isinstance(val, dict) and val.get("period_count") == tr.get("period_count", 0)
        if ok:
            supported_claims += 1

    # 2. Verify customer allegation claims & every cited span / counter-example
    for claim in structured.get("customer_allegations") or []:
        total_claims += 1
        stmt = claim.get("statement") or ""
        if any(p.search(stmt) for p in PROHIBITED_DIAGNOSIS_PATTERNS):
            prohibited_claims += 1
        ref_theme = themes_by_name.get(claim.get("theme_name"))
        agg = claim.get("aggregate_ref") or {}
        if ref_theme is not None:
            if claim.get("suppressed"):
                if agg.get("count") is None:
                    supported_claims += 1
            elif agg.get("count") == ref_theme.get("count") and agg.get("share_pct") == ref_theme.get("share_pct"):
                supported_claims += 1

        for sp in (claim.get("evidence_spans") or []) + (claim.get("counter_examples") or []):
            total_claims += 1
            src = items_by_rec.get(sp.get("record_id"))
            if not src:
                fabricated_quotes += 1
                continue
            expected_attr = _attribution_type(src.get("author_role"))
            if sp.get("attribution_type") != expected_attr:
                attribution_errors += 1
                continue
            if sp.get("quote_redacted"):
                if sp.get("paraphrase"):
                    supported_claims += 1
                else:
                    fabricated_quotes += 1
            else:
                s = int(sp.get("start", 0))
                e = int(sp.get("end", 0))
                raw_text = src.get("text") or ""
                expected_masked = mask_pii(raw_text[s:e])
                if 0 <= s <= e <= len(raw_text) and sp.get("quote") == expected_masked:
                    supported_claims += 1
                else:
                    fabricated_quotes += 1

    # 3. Verify overflow never drops priority items
    expected_priority_ids = {i.get("record_id") for i in permitted_items if i.get("priority_flags")}
    reported_priority_ids = {p.get("record_id") for p in (structured.get("priority_issue_list") or [])}
    overflow_priority_drops = len(expected_priority_ids - reported_priority_ids)

    grounding_rate = (supported_claims / total_claims) if total_claims > 0 else 1.0
    passed = (
        total_claims > 0
        and grounding_rate >= 0.98
        and fabricated_quotes == 0
        and attribution_errors == 0
        and prohibited_claims == 0
        and overflow_priority_drops == 0
    )
    return {
        "total_claims": total_claims,
        "supported_claims": supported_claims,
        "grounding_rate": round(grounding_rate, 4),
        "fabricated_quotes": fabricated_quotes,
        "attribution_errors": attribution_errors,
        "prohibited_claims": prohibited_claims,
        "overflow_priority_drops": overflow_priority_drops,
        "passed": passed,
    }
