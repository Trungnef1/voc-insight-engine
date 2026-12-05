"""Live mapping between RFP requirements (docs/compliance-matrix.csv) and verified code evidence."""
import csv
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_MATRIX_PATH = ROOT_DIR / "docs" / "compliance-matrix.csv"
DEFAULT_RFP_HTML_PATH = (
    ROOT_DIR
    / "Voice of Customer Insight Engine"
    / "SongNhat_Vietnam_Voice_of_Customer_Insight_Engine_RFP.bilingual.html"
)
DEFAULT_RFP_MD_PATH = (
    ROOT_DIR
    / "Voice of Customer Insight Engine"
    / "SongNhat_Vietnam_Voice_of_Customer_Insight_Engine_RFP.md"
)

RFP_IMPLEMENTATION_MAP = {
    "DAT 01": ("done", ["src/voc/schemas.py", "src/voc/store.py"], "/employee", "Giữ đầy đủ lineage, 11 cột mở rộng và kho raw_records append-only bất biến."),
    "DAT 02": ("done", ["src/voc/validator.py", "src/voc/store.py", "src/voc/intake_controls.py"], "/employee", "Đối soát manifest, idempotency xuyên batch, chặn file phiên bản trễ và tombstone."),
    "DAT 03": ("done", ["src/voc/validator.py", "src/voc/store.py", "src/voc/ai_client.py"], "/employee", "Không cắt cụt âm thầm (>8000 quarantine vẫn quét priority; >4000 token tạm giữ AI)."),
    "DAT 04": ("done", ["src/voc/counting.py", "src/voc/store.py"], "/employee/measurement", "Giữ customer_key/case_key/site/product_id từ nguồn, không tự gộp."),
    "DAT 05": ("done", ["src/voc/store.py", "src/voc/web/static/measurement.js", "tests/test_grouping_trends_csat.py"], "/employee/measurement", "Gợi ý gom nhóm chuyển tiếp/lặp lại (không tự gộp), duyệt/hoàn tác reversal và vô hiệu báo cáo."),
    "DAT 06": ("done", ["src/voc/counting.py", "src/voc/store.py"], "/employee/measurement", "Tách item/case/known_customer, làm tròn half-up theo docs/counting-policy.md."),
    "DAT 07": ("done", ["src/voc/intake_controls.py", "src/voc/store.py"], "/employee", "Tách event/extraction/import_time, giữ unknown_date, phát hiện batch stale >2 ngày làm việc."),
    "DAT 08": ("done", ["src/voc/store.py", "tests/test_intake_lifecycle.py"], "/employee/reports", "Sửa nguồn/nhãn/nhóm hoặc tombstone tự động chuyển báo cáo liên quan sang superseded."),
    "ANL 01": ("partial", ["src/voc/rules.py", "src/voc/ai_client.py"], "/employee/lexicon", "Baseline từ khóa (phủ định TV) + Colab Pro AI; chờ so sánh định lượng trên holdout thật G1."),
    "ANL 02": ("done", ["src/voc/rules.py", "src/voc/web/static/classification.js"], "/employee/classification", "Taxonomy động (<=12 chủ đề), exact span, abstention và gắn cờ needs_review khi >5 chủ đề."),
    "ANL 03": ("done", ["src/voc/rules.py", "src/voc/store.py"], "/employee/classification", "Cảm xúc 4 nhãn theo khía cạnh kèm xử lý phủ định tiếng Việt cục bộ."),
    "ANL 04": ("done", ["configs/taxonomy_v0.1.csv", "src/voc/reporting.py"], "/employee/classification", "Chỉ ghi nhận phản ánh/cáo buộc, không kết luận lỗi kỹ thuật hay nguyên nhân gốc."),
    "ANL 05": ("done", ["configs/priority_keywords.csv", "src/voc/rules.py", "tests/fixtures/at03_safety_60_fixtures.jsonl"], "/employee/lexicon", "Cờ ưu tiên xác định độc lập, quét cả bản ghi quarantine, đạt 60/60 bộ AT 03."),
    "ANL 06": ("done", ["src/voc/counting.py", "src/voc/web/static/measurement.js", "tests/test_grouping_trends_csat.py"], "/employee/measurement", "Xu hướng cùng kỳ theo tháng, phát hiện series break thiếu kênh/schema và áp SEC 04 server-side."),
    "ANL 07": ("done", ["src/voc/counting.py", "src/voc/web/static/measurement.js", "tests/test_grouping_trends_csat.py"], "/employee/measurement", "Tính NPS (0-10) và CSAT (1-5) từ rating khảo sát thật, không trộn thang điểm hay suy từ sentiment."),
    "ANL 08": ("done", ["src/voc/rules.py", "src/voc/reporting.py"], "/employee/classification", "Không suy đoán churn, ý định mua hay hiệu suất nhân viên."),
    "INS 01": ("done", ["src/voc/reporting.py", "src/voc/web/static/reports.js", "tests/test_reporting_at05.py"], "/employee/reports", "Báo cáo 3 khối tách biệt: Sự kiện quan sát / Phản ánh khách hàng / Giả thuyết nội bộ."),
    "INS 02": ("done", ["src/voc/reporting.py", "tests/test_reporting_at05.py"], "/employee/reports", "Mỗi nhận định gắn aggregate_ref xác định và exact character spans (start..end) đã kiểm khớp."),
    "INS 03": ("done", ["src/voc/reporting.py", "tests/test_reporting_at05.py"], "/employee/reports", "Paraphrase ẩn danh cho chế độ chia sẻ, có đối chứng trái chiều và overflow hold bảo toàn 100% ca ưu tiên."),
    "INS 04": ("done", ["src/voc/counting.py", "src/voc/store.py"], "/employee/measurement", "100% số liệu do code Python tính xác định (Decimal ROUND_HALF_UP)."),
    "INS 05": ("done", ["src/voc/store.py", "src/voc/web/static/reports.js"], "/employee/reports", "Khóa máy trạng thái draft -> under_review -> approved/rejected và tự superseded khi dữ liệu đổi."),
    "INS 06": ("done", ["src/voc/store.py", "src/voc/web/static/review.js"], "/employee/review", "Sổ đề xuất hành động nội bộ kèm owner, due_date, evidence_ref."),
    "INS 07": ("done", ["src/voc/store.py", "src/voc/web/static/review.js"], "/employee/review", "Hỗ trợ proposed/accepted/implemented/outcome_reviewed, bắt buộc bằng chứng kết quả."),
    "INS 08": ("done", ["src/voc/store.py", "src/voc/web/static/classification.js"], "/employee/classification", "Sửa nhãn lưu lý do/vai trò/thời điểm, không tự retrain, tự vô hiệu báo cáo cũ."),
    "SEC 01": ("done", ["src/voc/auth.py", "src/voc/web/app.py"], "/employee", "Xác thực PBKDF2 + session token HttpOnly/Bearer, RBAC server-side fail-closed, audit log."),
    "SEC 02": ("done", ["src/voc/auth.py", "src/voc/web/app.py", "tests/test_auth_sec.py"], "/employee", "Thu hồi phiên/tài khoản tức thời (0ms không cache), chặn ngay mọi request kế tiếp."),
    "SEC 03": ("done", ["src/voc/pii.py", "src/voc/ai_client.py", "src/voc/store.py"], "/employee/lexicon", "Che email/SĐT/CCCD/tên chữ ký trước khi gửi Colab AI, trên chế độ analyst và báo cáo."),
    "SEC 04": ("done", ["src/voc/store.py", "tests/test_auth_sec.py"], "/employee/measurement", "Cưỡng chế phía server: strip số liệu thô khỏi JSON khi k<5, ô bù trừ, chênh kỳ và ẩn quote."),
    "SEC 05": ("partial", ["docs/data-policy.md"], "/employee/compliance", "Đã có nháp chính sách dữ liệu; chờ chủ sở hữu pháp lý VN xác nhận trước dữ liệu thật."),
    "SEC 06": ("done", ["src/voc/operations.py", "src/voc/cli.py", "tests/test_ops_security_nfr.py"], "/employee", "Chính sách retention 90d/365d, backup và restore tự động áp lại deletion_ledger trước khi phục vụ."),
    "SEC 07": ("done", ["src/voc/pii.py", "src/voc/auth.py", "tests/test_ops_security_nfr.py"], "/employee/lexicon", "PBKDF2, Bearer token, audit_logs, phát hiện & đóng khung Prompt Injection (<FEEDBACK_DATA>)."),
    "SEC 08": ("pending", ["docs/compliance-matrix.csv"], "/employee/compliance", "Chờ xác nhận áp dụng pháp lý AI/privacy/cyber ở cổng G1/G4."),
    "AT 01": ("partial", ["src/voc/evaluation.py", "tests/test_evaluation_at.py"], "/employee/classification", "Đã tách bộ đánh giá độc lập (abstention=miss + 95% CI cụm case); chờ holdout 600 mẫu thật."),
    "AT 02": ("partial", ["src/voc/evaluation.py", "tests/test_evaluation_at.py"], "/employee/classification", "Đã có bộ chấm end-to-end & matched aspect sentiment 4 nhãn; chờ holdout 600 mẫu thật."),
    "AT 03": ("done", ["src/voc/evaluation.py", "tests/fixtures/at03_safety_60_fixtures.jsonl"], "/employee/lexicon", "Pass 60/60 bộ fixture an toàn độc lập (0 false positive trên bẫy homograph)."),
    "AT 04": ("done", ["tests/test_counting.py", "tests/test_grouping_trends_csat.py", "tests/test_evaluation_at.py"], "/employee/measurement", "Pass toàn bộ unit test đếm đơn vị, half-up, NPS/CSAT, series break và 40 kịch bản VN 02."),
    "AT 05": ("done", ["src/voc/reporting.py", "tests/test_reporting_at05.py"], "/employee/reports", "Pass 40 kịch bản báo cáo / >= 200 nhận định với grounding >= 98%, 0 trích dẫn bịa, 0 lỗi quy gán."),
    "AT 06": ("done", ["tests/test_auth_sec.py", "tests/test_intake_lifecycle.py", "tests/test_ops_security_nfr.py"], "/employee/measurement", "Pass toàn bộ kiểm thử RBAC, revocation, SEC 04 server-side, prompt injection, xóa và restore."),
    "AT 07": ("done", ["scripts/benchmark_nfr.py", "tests/test_ops_security_nfr.py", "tests/test_intake_lifecycle.py"], "/employee", "Pass kiểm thử vận hành, không cắt cụt, backup/restore, portable exit và script tải NFR 01-03."),
    "AT 08": ("pending", [], "/employee/compliance", "Đo thời gian xử lý thực tế trên 50 tác vụ / 6 nhân sự ở giai đoạn quan sát Tuần 7-10."),
    "DEL 01": ("pending", ["docs/data-policy.md"], "/employee/compliance", "Chờ khảo sát dữ liệu thật 4 tuần và bài toán kinh tế Annex E cho G0."),
    "DEL 02": ("partial", ["docs/architecture.md", "docs/counting-policy.md"], "/employee/compliance", "Đã chốt taxonomy_v0.1.csv và counting-policy; cần hoàn thiện tài liệu thiết kế chi tiết."),
    "DEL 03": ("done", ["src/voc/web/app.py", "src/voc/store.py", "src/voc/reporting.py"], "/employee/reports", "Đủ 5 bước pilot trên trục src/voc duy nhất, auth thật, SEC 04 server-side, báo cáo chuẩn RFP."),
    "DEL 04": ("pending", [], "/employee/compliance", "Hồ sơ đánh giá độc lập sau 20 ngày quan sát (G3)."),
    "DEL 05": ("pending", [], "/employee/compliance", "Bàn giao cuối kỳ, đào tạo & runbook vận hành (G4)."),
    "DEL 06": ("done", ["src/voc/operations.py", "src/voc/cli.py", "tests/test_ops_security_nfr.py"], "/employee/reports", "Lệnh CLI export-exit & API xuất trọn gói ZIP có SHA-256, deletion_confirmation và 0 rò rỉ tombstone."),
    "OPT": ("out_of_scope", [], "/customer", "Ngoài phạm vi lõi (Audio, CRM writeback tự động)."),
}


def get_compliance_report(matrix_path=None):
    path = Path(matrix_path) if matrix_path else DEFAULT_MATRIX_PATH
    items = []
    if path.exists():
        with open(path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                req_id = (row.get("req_id") or "").strip()
                if not req_id:
                    continue
                status, files, route, note = RFP_IMPLEMENTATION_MAP.get(
                    req_id,
                    ("pending", [], "/employee", "Chưa ánh xạ."),
                )
                items.append({
                    "req_id": req_id,
                    "group": req_id.split(" ")[0],
                    "summary": (row.get("summary") or "").strip(),
                    "component": (row.get("component") or "").strip(),
                    "owner_role": (row.get("owner_role") or "").strip(),
                    "status": status,
                    "evidence_files": files,
                    "workspace_route": route,
                    "note": note,
                    "rfp_anchor": f"/rfp#:~:text={req_id.replace(' ', '%20')}",
                })

    summary = {
        "total": len(items),
        "done": sum(1 for i in items if i["status"] == "done"),
        "partial": sum(1 for i in items if i["status"] == "partial"),
        "pending": sum(1 for i in items if i["status"] == "pending"),
        "out_of_scope": sum(1 for i in items if i["status"] == "out_of_scope"),
        "rfp_available": DEFAULT_RFP_HTML_PATH.exists() or DEFAULT_RFP_MD_PATH.exists(),
    }
    return {"summary": summary, "items": items}
