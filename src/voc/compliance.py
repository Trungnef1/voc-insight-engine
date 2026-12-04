"""Live mapping between RFP requirements (docs/compliance-matrix.csv) and implemented code."""
import csv
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_MATRIX_PATH = ROOT_DIR / "docs" / "compliance-matrix.csv"
DEFAULT_RFP_HTML_PATH = (
    ROOT_DIR
    / "Voice of Customer Insight Engine"
    / "SongNhat_Vietnam_Voice_of_Customer_Insight_Engine_RFP.bilingual.html"
)

RFP_IMPLEMENTATION_MAP = {
    "DAT 01": ("done", ["src/voc/schemas.py", "src/voc/store.py"], "/employee", "Giữ record_id, record_version, event_time, author_role."),
    "DAT 02": ("done", ["src/voc/validator.py", "src/voc/store.py"], "/employee", "Đối soát manifest received = accepted + quarantined + duplicate_retries."),
    "DAT 03": ("done", ["src/voc/validator.py", "src/voc/schemas.py"], "/employee", "Không cắt cụt âm thầm (>8000 ký tự đưa vào quarantine)."),
    "DAT 04": ("done", ["src/voc/counting.py", "src/voc/store.py"], "/employee/measurement", "Giữ customer_key/case_key từ nguồn, không tự gộp."),
    "DAT 05": ("partial", ["src/voc/validator.py"], "/employee", "Đã chặn retry trùng lặp; chưa tách riêng forwarded/recurring."),
    "DAT 06": ("done", ["src/voc/counting.py", "src/voc/web/static/measurement.js"], "/employee/measurement", "Tách riêng item, case, known_customer."),
    "DAT 07": ("done", ["src/voc/validator.py", "src/voc/store.py"], "/employee", "Phân biệt event_time, extraction_time, import_time; giữ unknown_date."),
    "DAT 08": ("pending", ["src/voc/store.py"], "/employee", "Chưa có luồng tombstone/vô hiệu hóa số liệu khi sửa nguồn."),
    "ANL 01": ("done", ["src/voc/rules.py", "src/voc/ai_client.py"], "/employee/lexicon", "Baseline từ khóa + cấu hình từ điển + kết nối Colab Pro AI."),
    "ANL 02": ("done", ["src/voc/rules.py", "src/voc/web/static/classification.js"], "/employee/classification", "Theme kèm evidence span và lọc ca chưa gán chủ đề."),
    "ANL 03": ("done", ["src/voc/rules.py", "src/voc/store.py"], "/employee/classification", "Cảm xúc 4 nhãn theo từng khía cạnh (aspect_sentiments)."),
    "ANL 04": ("done", ["configs/taxonomy_v0.1.csv", "src/voc/rules.py"], "/employee/classification", "Chỉ ghi nhận phản ánh, không kết luận lỗi/nguyên nhân."),
    "ANL 05": ("done", ["configs/priority_keywords.csv", "src/voc/rules.py"], "/employee/lexicon", "Cờ ưu tiên bằng luật độc lập, không bị tắt bởi AI."),
    "ANL 06": ("partial", ["src/voc/store.py", "src/voc/web/static/measurement.js"], "/employee/measurement", "Đã kiểm soát đa kỳ SEC 04.4; chưa có biểu đồ so sánh cùng kỳ."),
    "ANL 07": ("done", ["src/voc/counting.py"], "/employee/measurement", "NPS chỉ tính từ rating 0-10 thật, không quy đổi sentiment."),
    "ANL 08": ("done", ["src/voc/rules.py", "src/voc/ai_client.py"], "/employee/classification", "Không suy đoán churn, ý định mua hay hiệu suất nhân viên."),
    "INS 01": ("done", ["src/voc/store.py", "src/voc/web/static/reports.js"], "/employee/reports", "Cấu trúc báo cáo gồm KPI, phân bổ chủ đề, ghi chú và trích dẫn."),
    "INS 02": ("done", ["src/voc/store.py", "src/voc/web/static/reports.js"], "/employee/reports", "Mỗi trích dẫn trỏ về record_id, customer_key, case_key."),
    "INS 03": ("done", ["src/voc/store.py"], "/employee/reports", "Ẩn trích dẫn/mã khách với analyst; chưa tự masking PII trong quote báo cáo."),
    "INS 04": ("done", ["src/voc/counting.py", "src/voc/store.py"], "/employee/measurement", "100% số liệu do code Python tính."),
    "INS 05": ("done", ["src/voc/store.py", "src/voc/web/static/reports.js"], "/employee/reports", "Luồng draft -> under_review -> approved/rejected."),
    "INS 06": ("done", ["src/voc/store.py", "src/voc/web/static/review.js"], "/employee/review", "Sổ đề xuất hành động nội bộ kèm owner, due_date, evidence_ref."),
    "INS 07": ("done", ["src/voc/store.py", "src/voc/web/static/review.js"], "/employee/review", "Ghi nhận outcome_note và completed_at khi hoàn tất hành động."),
    "INS 08": ("done", ["src/voc/store.py", "src/voc/web/static/classification.js"], "/employee/classification", "Sửa nhãn bắt buộc/lưu override_reason, role và timestamp."),
    "SEC 01": ("partial", ["src/voc/web/app.py", "src/voc/store.py"], "/employee", "Phân quyền server-side theo X-Voc-Role; chưa có đăng nhập/session thật."),
    "SEC 02": ("pending", ["src/voc/web/app.py"], "/employee", "Chưa có cơ chế thu hồi phiên/token người dùng."),
    "SEC 03": ("done", ["src/voc/pii.py", "src/voc/ai_client.py"], "/employee/lexicon", "Che email, SĐT, CCCD trước khi gửi sang Colab Pro AI."),
    "SEC 04": ("done", ["src/voc/store.py", "src/voc/web/static/measurement.js"], "/employee/measurement", "Đủ 5 lớp k>=5, ô bù trừ, ranking, chênh kỳ, quyền quote."),
    "SEC 05": ("partial", ["docs/data-policy.md"], "/employee/compliance", "Đã có nháp chính sách dữ liệu; chờ xác nhận pháp lý."),
    "SEC 06": ("pending", ["src/voc/store.py"], "/employee", "Mới có reset toàn phiên; chưa có lịch xóa/retention tự động."),
    "SEC 07": ("partial", ["src/voc/ai_client.py", "src/voc/web/app.py"], "/employee/lexicon", "Có Bearer token + timeout + fallback; cần thêm kiểm thử injection."),
    "SEC 08": ("pending", ["docs/compliance-matrix.csv"], "/employee/compliance", "Chờ xác nhận áp dụng AI/privacy/cyber ở cổng kiểm soát."),
    "AT 01": ("partial", ["src/voc/store.py", "src/voc/web/static/classification.js"], "/employee/classification", "Đã tính Macro F1/Precision/Recall trực tiếp; chưa chạy trên holdout 600 mẫu."),
    "AT 02": ("partial", ["src/voc/rules.py", "src/voc/web/static/classification.js"], "/employee/classification", "Đã hỗ trợ aspect_sentiments 4 nhãn; chưa đo F1 riêng trên holdout."),
    "AT 03": ("partial", ["tests/test_rules.py", "configs/priority_keywords.csv"], "/employee/lexicon", "Unit test cờ an toàn pass; chưa nạp đủ bộ 60 ca fixture."),
    "AT 04": ("done", ["tests/test_counting.py", "tests/test_validator.py"], "/employee/measurement", "Pass toàn bộ unit test đếm đơn vị và công thức NPS."),
    "AT 05": ("partial", ["src/voc/ai_client.py", "src/voc/store.py"], "/employee/reports", "Trích dẫn AI được kiểm khớp nguyên văn; chưa đo tỷ lệ >= 98%."),
    "AT 06": ("partial", ["tests/test_web.py"], "/employee/measurement", "Đã test RBAC SEC 01/04 và PII masking; chưa test tải/pentest."),
    "AT 07": ("done", ["tests/test_validator.py"], "/employee", "Đã test không cắt cụt âm thầm và quarantine."),
    "AT 08": ("pending", [], "/employee/compliance", "Đo thời gian xử lý thực tế ở giai đoạn pilot."),
    "DEL 01": ("partial", ["docs/data-policy.md"], "/employee/compliance", "Tài liệu discovery và mẫu CSV."),
    "DEL 02": ("done", ["docs/architecture.md", "docs/counting-policy.md"], "/employee/compliance", "Hoàn thành tài liệu kiến trúc và chính sách đếm."),
    "DEL 03": ("done", ["src/voc/web/app.py", "src/voc/web/static/reports.js"], "/employee/reports", "Đủ 5 bước pilot, dashboard và xuất Markdown/CSV/PDF."),
    "DEL 04": ("pending", [], "/employee/compliance", "Đánh giá độc lập ở tuần 9-12."),
    "DEL 05": ("pending", [], "/employee/compliance", "Bàn giao cuối kỳ."),
    "DEL 06": ("partial", ["src/voc/web/static/reports.js"], "/employee/reports", "Đã hỗ trợ xuất báo cáo MD/CSV; chưa có xuất toàn bộ DB."),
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
        "rfp_available": DEFAULT_RFP_HTML_PATH.exists(),
    }
    return {"summary": summary, "items": items}
