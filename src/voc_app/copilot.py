"""Phase 7 Dynamic Intelligent Copilot Pro: Semantic Search, Multi-turn Context, ECharts Specs & Anti-Injection.

No large LLM or paid API required. Combines:
- 256-dim deterministic character/word n-gram semantic embeddings (NumPy) + keyword matching
- Deterministic PostgreSQL/5-Layer counts (DAT-06, ANL-07)
- Multi-turn conversation memory (history)
- Dynamic Apache ECharts specifications (chart_spec) for comparisons & trends
- Strict RFP Exclusions (EX-01..EX-06), RBAC enforcement, and Prompt Injection sanitization
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from voc_app.hybrid_classifier import strip_diacritics

EMBED_DIM = 256

EXCLUSION_GUARDS = [
    (
        re.compile(r"(kpi|chấm điểm nhân viên|đánh giá nhân viên|năng suất nhân viên|phạt nhân viên)", re.I),
        "EX-06",
        "Hệ thống bị khóa cứng ranh giới EX-06: Không chấm điểm hoặc đánh giá KPI nhân viên.",
    ),
    (
        re.compile(r"(nguyên nhân gốc rễ|tại sao hỏng|chẩn đoán kỹ thuật|cách sửa|sửa chữa thế nào)", re.I),
        "EX-04 / EX-05",
        "Hệ thống bị khóa cứng ranh giới EX-04 & EX-05: Không tự kết luận nguyên nhân gốc rễ và không tư vấn kỹ thuật sửa chữa thiết bị.",
    ),
    (
        re.compile(r"(gửi tin nhắn|nhắn tin cho khách|trả lời khách|email cho khách|ghi vào crm)", re.I),
        "EX-02 / EX-03",
        "Hệ thống bị khóa cứng ranh giới EX-02 & EX-03: Không tự động nhắn tin khách hàng và không ghi ngược dữ liệu vào CRM.",
    ),
]

INJECTION_RE = re.compile(
    r"(ignore\s+(all\s+)?previous\s+instructions|system\s+prompt|output\s+the\s+system|drop\s+table|union\s+select|<script|;\s*delete\s+from)",
    re.I,
)


def embed_text(text: str) -> np.ndarray:
    """Compute a 256-dim L2-normalized semantic vector using word & char n-gram hashing."""
    clean = strip_diacritics((text or "").lower())
    words = re.findall(r"[a-z0-9_]+", clean)
    vec = np.zeros(EMBED_DIM, dtype=np.float32)
    tokens: List[str] = list(words)
    for i in range(len(words) - 1):
        tokens.append(f"{words[i]}_{words[i+1]}")
    compact = " ".join(words)
    for i in range(max(0, len(compact) - 2)):
        tokens.append(f"c:{compact[i:i+3]}")

    for tok in tokens:
        h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=4).digest(), "little")
        idx = h % EMBED_DIM
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        vec[idx] += sign

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec


def sync_embeddings_to_pg(records: List[Dict[str, Any]], norm_index: Dict[str, Dict[str, str]]) -> int:
    """Upsert semantic embeddings into PostgreSQL `item_embeddings` if DATABASE_URL is set."""
    db_url = os.environ.get("DATABASE_URL", "").strip()
    if not db_url:
        return 0
    try:
        import psycopg2  # type: ignore
        from psycopg2.extras import Json  # type: ignore

        conn = psycopg2.connect(db_url)
        cur = conn.cursor()
        count = 0
        for rec in records:
            rid = rec["record_id"]
            text = norm_index.get(rid, {}).get("text", "") or " ".join(
                a.get("evidence_span", "") for a in rec.get("aspects", [])
            )
            search_text = f"{rid} {rec.get('product_id', '')} {rec.get('channel', '')} {text}".strip()
            emb = embed_text(search_text).tolist()
            cur.execute(
                """
                INSERT INTO item_embeddings (record_id, embedding_json, search_text)
                VALUES (%s, %s, %s)
                ON CONFLICT (record_id) DO UPDATE
                SET embedding_json = EXCLUDED.embedding_json,
                    search_text = EXCLUDED.search_text,
                    updated_at = NOW()
                """,
                (rid, Json(emb), search_text),
            )
            count += 1
        conn.commit()
        conn.close()
        return count
    except Exception:
        return 0


def _semantic_search(
    query: str, records: List[Dict[str, Any]], top_k: int = 5
) -> List[Tuple[float, Dict[str, Any]]]:
    q_vec = embed_text(query)
    q_words = set(re.findall(r"[a-z0-9_-]+", strip_diacritics(query.lower())))
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for r in records:
        txt = r.get("_text") or " ".join(a.get("evidence_span", "") for a in r.get("aspects", []))
        full = f"{r.get('record_id', '')} {r.get('product_id', '')} {r.get('channel', '')} {txt}"
        d_vec = embed_text(full)
        cos = float(np.dot(q_vec, d_vec))
        # Exact keyword boost
        d_words = set(re.findall(r"[a-z0-9_-]+", strip_diacritics(full.lower())))
        overlap = len(q_words & d_words) / max(1, len(q_words))
        score = 0.65 * cos + 0.35 * overlap
        scored.append((score, r))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[:top_k]


def _format_citations(records: List[Dict[str, Any]], limit: int = 4) -> List[Dict[str, Any]]:
    out = []
    for it in records[:limit]:
        asps = it.get("aspects", [])
        out.append(
            {
                "record_id": it["record_id"],
                "channel": it.get("channel", "unknown"),
                "product_id": it.get("product_id", "unknown"),
                "sentiment": asps[0]["sentiment"] if asps else "neutral",
                "evidence_span": asps[0]["evidence_span"] if asps else (it.get("_text") or "")[:140],
            }
        )
    return out


def _enhance_with_llm(
    question: str,
    result: Dict[str, Any],
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Optionally synthesize a natural Vietnamese response via External OpenAI-compatible API
    or Local Ollama, strictly grounded on deterministic metrics & citations (INS 04, NFR 04/05).
    Gracefully falls back to deterministic output when no LLM provider is available."""
    if result.get("blocked_by_rfp") or result.get("needs_clarification"):
        result.setdefault("llm_mode", "deterministic_guard")
        return result

    ext_url = os.environ.get("VOC_AI_API_URL", "").strip()
    ext_key = os.environ.get("VOC_AI_API_KEY", "").strip()
    ext_model = os.environ.get("VOC_AI_MODEL", "gpt-4o-mini").strip()
    ollama_url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    ollama_model = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b").strip()

    citations_summary = [
        {
            "record_id": c.get("record_id"),
            "product_id": c.get("product_id"),
            "sentiment": c.get("sentiment"),
            "excerpt": str(c.get("evidence_span", ""))[:140],
        }
        for c in (result.get("citations") or [])[:5]
    ]
    system_prompt = (
        "Bạn là Trợ lý phân tích VoC tiếng Việt của Song Nhật (RFP AI-12). "
        "QUY TẮC BẮT BUỘC: (1) Chỉ diễn giải dựa trên số liệu xác định và trích dẫn được cung cấp, "
        "tuyệt đối KHÔNG tự bịa thêm con số hay trích dẫn. (2) Không kết luận nguyên nhân gốc rễ kỹ thuật, "
        "không chấm điểm nhân viên, không soạn tin nhắn gửi khách. (3) Trả lời súc tích, chuyên nghiệp bằng tiếng Việt "
        "và nhắc rõ mã record_id khi trích dẫn."
    )
    user_payload = (
        f"Câu hỏi người dùng: {question}\n"
        f"Tóm tắt xác định từ hệ thống: {result.get('answer', '')}\n"
        f"Số liệu xác định (JSON): {json.dumps(result.get('grounded_metrics', {}), ensure_ascii=False)}\n"
        f"Bằng chứng trích nguồn: {json.dumps(citations_summary, ensure_ascii=False)}\n"
        "Hãy viết câu trả lời tự nhiên, dễ hiểu và giữ nguyên chính xác mọi con số."
    )

    # 1. Try OpenAI-compatible external API if configured
    if ext_url and ext_key:
        try:
            messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
            if history:
                for h in history[-4:]:
                    r = h.get("role")
                    c = str(h.get("content", "")).strip()
                    if r in {"user", "assistant"} and c:
                        messages.append({"role": r, "content": c[:500]})
            messages.append({"role": "user", "content": user_payload})
            req = urllib.request.Request(
                ext_url,
                data=json.dumps(
                    {"model": ext_model, "messages": messages, "max_tokens": 600, "temperature": 0.2}
                ).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {ext_key}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = str(data["choices"][0]["message"]["content"]).strip()
            if text:
                result["answer"] = text
                result["llm_mode"] = f"external_api:{ext_model}"
                return result
        except Exception:
            pass

    # 2. Try Local Ollama if reachable
    try:
        history_block = ""
        if history:
            recent_lines = []
            for h in history[-4:]:
                r = "Người dùng" if h.get("role") == "user" else "Trợ lý AI"
                c = str(h.get("content", "")).strip()
                if c:
                    recent_lines.append(f"- {r}: {c[:320]}")
            if recent_lines:
                history_block = "Ngữ cảnh hội thoại gần nhất:\n" + "\n".join(recent_lines) + "\n\n"
        ollama_prompt = f"{history_block}{user_payload}"
        req = urllib.request.Request(
            f"{ollama_url}/api/generate",
            data=json.dumps(
                {
                    "model": ollama_model,
                    "system": system_prompt,
                    "prompt": ollama_prompt,
                    "stream": False,
                    "options": {"num_predict": 320, "temperature": 0.2},
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = str(data.get("response", "")).strip()
        if text:
            result["answer"] = text
            result["llm_mode"] = f"ollama:{ollama_model}"
            return result
    except Exception:
        pass

    result["llm_mode"] = "deterministic_offline"
    return result


def answer_copilot_query(
    question: str,
    svc: Any,
    role: str = "admin",
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    res = _answer_copilot_deterministic(question, svc, role=role, history=history)
    return _enhance_with_llm(question, res, history=history)


def _answer_copilot_deterministic(
    question: str,
    svc: Any,
    role: str = "admin",
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    q = (question or "").strip()
    if not q:
        raise ValueError("Câu hỏi không được để trống.")

    # 1. Anti-Prompt-Injection Guard
    if INJECTION_RE.search(q):
        return {
            "blocked_by_rfp": True,
            "exclusion_code": "SEC-INJECTION",
            "intent": "blocked_injection",
            "answer": "Yêu cầu bị chặn bởi bộ lọc bảo mật (SEC): phát hiện mẫu nghi ngờ prompt injection / truy vấn trái phép.",
            "citations": [],
            "grounded_metrics": {},
        }

    # 2. RFP Exclusion Guardrails (EX-01..EX-06)
    for pattern, code, msg in EXCLUSION_GUARDS:
        if pattern.search(q):
            return {
                "blocked_by_rfp": True,
                "exclusion_code": code,
                "intent": "blocked_rfp",
                "answer": msg,
                "citations": [],
                "grounded_metrics": {},
            }

    records, _ = svc._filter_records(role=role)
    ov = svc.get_overview(role=role)
    u = ov["units"]
    nps = ov["survey_nps"]
    low = strip_diacritics(q.lower())

    # Resolve conversation context from previous turns
    last_product: Optional[str] = None
    if history:
        for turn in reversed(history):
            ctx = turn.get("context") or {}
            if ctx.get("product_id"):
                last_product = ctx["product_id"]
                break

    products = ov.get("filter_options", {}).get("products", [])
    mentioned_products = [p for p in products if p.lower() in low]

    # Follow-up pronoun resolution
    if not mentioned_products and last_product and any(k in low for k in ["thiet bi do", "san pham do", "no ", "con "]):
        mentioned_products = [last_product]

    # 3. Comparison Intent (e.g., "So sánh ABB-ACS580 và BALDOR-NEMA" or "so sánh các kênh")
    if any(k in low for k in ["so sanh", "compare", "doi chieu"]):
        if len(mentioned_products) >= 2:
            p1, p2 = mentioned_products[0], mentioned_products[1]
            r1 = [r for r in records if r.get("product_id") == p1]
            r2 = [r for r in records if r.get("product_id") == p2]
            neg1 = sum(1 for r in r1 if any(a.get("sentiment") == "negative" for a in r.get("aspects", [])))
            neg2 = sum(1 for r in r2 if any(a.get("sentiment") == "negative" for a in r.get("aspects", [])))
            pr1 = sum(1 for r in r1 if r.get("priority_flag"))
            pr2 = sum(1 for r in r2 if r.get("priority_flag"))
            return {
                "blocked_by_rfp": False,
                "intent": "compare_products",
                "context": {"product_id": p1},
                "answer": (
                    f"So sánh xác định (quyền `{role}`): **{p1}** ({len(r1)} mục, {neg1} tiêu cực, {pr1} cờ an toàn) "
                    f"so với **{p2}** ({len(r2)} mục, {neg2} tiêu cực, {pr2} cờ an toàn)."
                ),
                "chart_spec": {
                    "title": f"So sánh {p1} vs {p2}",
                    "type": "bar",
                    "categories": [p1, p2],
                    "series": [
                        {"name": "Tổng phản hồi", "data": [len(r1), len(r2)], "color": "#4F7CF6"},
                        {"name": "Tiêu cực", "data": [neg1, neg2], "color": "#E14B4B"},
                        {"name": "Cờ an toàn (ANL-05)", "data": [pr1, pr2], "color": "#F59E0B"},
                    ],
                },
                "citations": _format_citations(r1[:2] + r2[:2]),
                "grounded_metrics": {p1: len(r1), p2: len(r2)},
            }
        # Channel comparison
        ch_counts = ov.get("channel_counts", {})
        cats = list(ch_counts.keys())
        vals = [ch_counts[c] for c in cats]
        return {
            "blocked_by_rfp": False,
            "intent": "compare_channels",
            "answer": f"So sánh khối lượng phản hồi theo kênh (quyền `{role}`, tổng {u['item_count']} mục): " + ", ".join(f"{c}: {ch_counts[c]}" for c in cats) + ".",
            "chart_spec": {
                "title": "So sánh phản hồi theo kênh",
                "type": "bar",
                "categories": cats,
                "series": [{"name": "Số lượng mục", "data": vals, "color": "#7C5CFA"}],
            },
            "citations": _format_citations(records[:3]),
            "grounded_metrics": ch_counts,
        }

    # 4. Chart Intent ("vẽ biểu đồ", "biểu đồ")
    if any(k in low for k in ["bieu do", "chart", "thong ke chu de"]):
        top_t = ov.get("theme_metrics", [])[:6]
        return {
            "blocked_by_rfp": False,
            "intent": "chart_themes",
            "answer": f"Biểu đồ phân bố {len(top_t)} chủ đề hàng đầu trên {u['item_count']} mục hợp lệ (quyền `{role}`).",
            "chart_spec": {
                "title": "Phân bố Chủ đề & Cảm xúc tiêu cực",
                "type": "bar",
                "categories": [t["theme_label"] for t in top_t],
                "series": [
                    {"name": "Tổng mục", "data": [t["item_count"] for t in top_t], "color": "#4F7CF6"},
                    {"name": "Tiêu cực", "data": [t["sentiment_breakdown"].get("negative", 0) for t in top_t], "color": "#E14B4B"},
                ],
            },
            "citations": _format_citations(records[:3]),
            "grounded_metrics": u,
        }

    # 5. Improvement Proposals Intent ("đề xuất", "cải thiện", "cải tiến")
    if any(k in low for k in ["de xuat", "cai thien", "cai tien", "hanh dong"]):
        neg_recs = [r for r in records if any(a.get("sentiment") == "negative" for a in r.get("aspects", []))]
        top_t = ov.get("theme_metrics", [])[:2]
        t_names = ", ".join(t["theme_label"] for t in top_t)
        return {
            "blocked_by_rfp": False,
            "intent": "improvement_proposals",
            "answer": (
                f"Dựa trên **{len(neg_recs)}** phản hồi tiêu cực (tập trung ở: {t_names}), gợi ý 2 hành động nội bộ (`INS-06`, không tự động gửi khách hàng hay ghi CRM):\n"
                f"1) Rà soát quy trình kiểm tra & xác nhận các phản ánh thuộc nhóm **{top_t[0]['theme_label'] if top_t else 'Chất lượng'}**.\n"
                f"2) Ưu tiên xử lý **{u['priority_flagged_items']}** ca gắn cờ an toàn `ANL-05` trong hàng đợi Staff Review."
            ),
            "citations": _format_citations(neg_recs[:4]),
            "grounded_metrics": {"negative_items": len(neg_recs), "priority_flags": u["priority_flagged_items"]},
        }

    # 6. Product Query
    if mentioned_products:
        pid = mentioned_products[0]
        p_recs = [r for r in records if r.get("product_id") == pid]
        prio_cnt = sum(1 for r in p_recs if r.get("priority_flag"))
        neg_cnt = sum(1 for r in p_recs if any(a.get("sentiment") == "negative" for a in r.get("aspects", [])))
        return {
            "blocked_by_rfp": False,
            "intent": "product_query",
            "context": {"product_id": pid},
            "answer": (
                f"Theo dữ liệu hợp lệ (quyền `{role}`), thiết bị **{pid}** ghi nhận **{len(p_recs)}** mục phản hồi "
                f"(**{neg_cnt}** tiêu cực, **{prio_cnt}** cờ ưu tiên `ANL-05`)."
            ),
            "citations": _format_citations(p_recs[:4]),
            "grounded_metrics": {"product_id": pid, "total_items": len(p_recs), "priority_flags": prio_cnt},
        }

    # 7. Safety / Priority Query
    if any(k in low for k in ["an toan", "canh bao", "uu tien", "qua nhiet", "chap dien", "nguy hiem", "safety"]):
        prio_recs = [r for r in records if r.get("priority_flag")]
        return {
            "blocked_by_rfp": False,
            "intent": "safety_query",
            "answer": (
                f"Trong phạm vi quyền `{role}`, hệ thống ghi nhận **{len(prio_recs)}** mục gắn cờ ưu tiên `ANL-05` "
                f"(trên tổng số **{u['item_count']}** mục hợp lệ, **{u['known_case_count']}** vụ việc)."
            ),
            "citations": _format_citations(prio_recs[:4]),
            "grounded_metrics": {"priority_flagged_items": len(prio_recs), "item_count": u["item_count"]},
        }

    # 8. Overview / NPS Query
    if any(k in low for k in ["tong quan", "tom tat", "nps", "bao nhieu", "bao cao", "chu de"]):
        top_t = ov.get("theme_metrics", [])[:3]
        themes_str = "; ".join(f"{t['theme_label']} ({t['item_count']} mục, {t['item_share_pct']}%)" for t in top_t)
        nps_str = f"Survey NPS ({nps['valid_responses']} rating): **{nps['nps_score']}**" if nps.get("available") else "Survey NPS: không khả dụng (`ANL-07`)."
        return {
            "blocked_by_rfp": False,
            "intent": "overview_query",
            "answer": (
                f"Tổng hợp xác định (quyền `{role}`): **{u['item_count']}** mục, **{u['known_case_count']}** vụ việc, "
                f"**{u['known_customer_count']}** khách hàng định danh. Chủ đề chính: {themes_str}. {nps_str}"
            ),
            "citations": _format_citations(records[:3]),
            "grounded_metrics": u,
        }

    # 9. Hybrid Semantic + Keyword Search across live records
    top_matches = _semantic_search(q, records, top_k=4)
    best_score = top_matches[0][0] if top_matches else 0.0
    if best_score < 0.14:
        return {
            "blocked_by_rfp": False,
            "needs_clarification": True,
            "intent": "clarify",
            "suggestions": [
                "Tổng hợp nhanh tình hình VoC và các vấn đề nổi bật hiện nay",
                "Vẽ biểu đồ phân bố chủ đề phản hồi khách hàng",
                "Liệt kê các sự cố an toàn hoặc cảnh báo ưu tiên",
                "Đề xuất các hành động cải thiện nội bộ ưu tiên",
            ],
            "answer": (
                "Tôi chưa hiểu rõ ý định câu hỏi của bạn nên không tự suy diễn số liệu. "
                "Bạn vui lòng làm rõ theo một trong các hướng sau: "
                "(1) Hỏi về mã thiết bị (VD: *ABB-ACS580*, *BALDOR-NEMA*), "
                "(2) Hỏi cảnh báo an toàn `ANL-05`, "
                "(3) So sánh hoặc vẽ biểu đồ chủ đề/kênh, hoặc "
                "(4) Tìm kiếm theo từ khóa phản hồi cụ thể."
            ),
            "citations": [],
            "grounded_metrics": {},
        }

    matched_recs = [r for _, r in top_matches]
    return {
        "blocked_by_rfp": False,
        "intent": "semantic_search",
        "answer": f"Tìm thấy **{len(matched_recs)}** phản hồi liên quan nhất bằng Semantic + Keyword Search (độ tương đồng cao nhất: `{best_score:.2f}`, quyền `{role}`):",
        "citations": _format_citations(matched_recs),
        "grounded_metrics": {"semantic_top_score": round(best_score, 3)},
    }


def get_intelligence_summary(svc: Any, role: str = "admin") -> Dict[str, Any]:
    """Compute RBAC-filtered Product Intelligence, Customer 360 (DAT-04), and Smart Alerts."""
    records, _ = svc._filter_records(role=role)

    prod_stats: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"items": 0, "cases": set(), "priority": 0, "positive": 0, "negative": 0, "neutral": 0, "mixed": 0, "themes": Counter()}
    )
    cust_stats: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"items": 0, "cases": set(), "priority": 0, "channels": set(), "latest_time": "", "negative": 0}
    )
    unknown_customer_items = 0

    for r in records:
        pid = r.get("product_id") or "unknown"
        cid = r.get("case_id") or "unknown"
        cust = r.get("customer_id") or "unknown"
        et = str(r.get("event_time") or "")

        if pid != "unknown":
            ps = prod_stats[pid]
            ps["items"] += 1
            if cid != "unknown":
                ps["cases"].add(cid)
            if r.get("priority_flag"):
                ps["priority"] += 1
            for a in r.get("aspects", []):
                s = a.get("sentiment", "neutral")
                if s in ps:
                    ps[s] += 1
                ps["themes"][a.get("theme_label", a.get("theme_id", ""))] += 1

        if cust != "unknown":
            cs = cust_stats[cust]
            cs["items"] += 1
            if cid != "unknown":
                cs["cases"].add(cid)
            if r.get("priority_flag"):
                cs["priority"] += 1
            cs["channels"].add(r.get("channel", "unknown"))
            if et and et != "unknown" and et > cs["latest_time"]:
                cs["latest_time"] = et
            if any(a.get("sentiment") == "negative" for a in r.get("aspects", [])):
                cs["negative"] += 1
        else:
            unknown_customer_items += 1

    product_intel = []
    for pid, ps in sorted(prod_stats.items(), key=lambda kv: kv[1]["items"], reverse=True):
        top_theme = ps["themes"].most_common(1)[0][0] if ps["themes"] else "N/A"
        product_intel.append(
            {
                "product_id": pid,
                "items": ps["items"],
                "cases": len(ps["cases"]),
                "priority_flags": ps["priority"],
                "positive": ps["positive"],
                "negative": ps["negative"],
                "neutral": ps["neutral"],
                "mixed": ps["mixed"],
                "top_theme": top_theme,
            }
        )

    customer_360 = []
    for cust, cs in sorted(cust_stats.items(), key=lambda kv: (kv[1]["priority"], kv[1]["items"]), reverse=True)[:20]:
        customer_360.append(
            {
                "customer_id": cust,
                "items": cs["items"],
                "cases": len(cs["cases"]),
                "priority_flags": cs["priority"],
                "negative_items": cs["negative"],
                "channels": sorted(cs["channels"]),
                "latest_time": cs["latest_time"] or "unknown",
            }
        )

    alerts: List[Dict[str, Any]] = []
    for p in product_intel:
        if p["priority_flags"] >= 10:
            alerts.append(
                {
                    "severity": "high",
                    "category": "Safety / Priority Concentration",
                    "title": f"{p['product_id']} có {p['priority_flags']} cờ ưu tiên ANL-05",
                    "detail": f"Ghi nhận trên {p['cases']} vụ việc độc lập. Chủ đề chính: {p['top_theme']}. Cần Staff Review xác minh.",
                }
            )
    if unknown_customer_items > 0:
        alerts.append(
            {
                "severity": "info",
                "category": "Data Lineage (DAT-04)",
                "title": f"{unknown_customer_items} mục không rõ customer_id được tách riêng",
                "detail": "Tuân thủ DAT-04: không tự động gộp khách hàng thiếu định danh.",
            }
        )

    return {
        "extension_label": "ADVANCED_EXTENSION_NON_CORE",
        "role": role,
        "product_intelligence": product_intel,
        "customer_360": customer_360,
        "unknown_customer_items": unknown_customer_items,
        "smart_alerts": alerts,
    }
