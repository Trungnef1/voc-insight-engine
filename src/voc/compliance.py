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
    "DAT 05": ("partial", ["src/voc/validator.py", "src/voc/store.py"], "/employee", "Đã chặn retry xuyên batch và lưu cờ is_forwarded/thread_id; chưa có UI gom nhóm thủ công."),
    "DAT 06": ("done", ["src/voc/counting.py", "src/voc/store.py"], "/employee/measurement", "Tách item/case/known_customer, làm tròn half-up theo docs/counting-policy.md."),
    "DAT 07": ("done", ["src/voc/intake_controls.py", "src/voc/store.py"], "/employee", "Tách event/extraction/import_time, giữ unknown_date, phát hiện batch stale >2 ngày làm việc."),
    "DAT 08": ("done", ["src/voc/store.py", "tests/test_intake_lifecycle.py"], "/employee/reports", "Sửa nguồn/nhãn hoặc tombstone tự động chuyển báo cáo liên quan sang superseded."),
    "ANL 01": ("partial", ["src/voc/rules.py", "src/voc/ai_client.py"], "/employee/lexicon", "Baseline từ khóa (phủ định TV) + Colab Pro AI; chờ so sánh định lượng trên holdout thật G1."),
    "ANL 02": ("done", ["src/voc/rules.py", "src/voc/web/static/classification.js"], "/employee/classification", "Taxonomy động (<=12 chủ đề), exact span, abstention và gắn cờ needs_review khi >5 chủ đề."),
    "ANL 03": ("done", ["src/voc/rules.py", "src/voc/store.py"], "/employee/classification", "Cảm xúc 4 nhãn theo khía cạnh kèm xử lý phủ định tiếng Việt cục bộ."),
    "ANL 04": ("done", ["configs/taxonomy_v0.1.csv", "src/voc/rules.py"], "/employee/classification", "Chỉ ghi nhận phản ánh, không kết luận lỗi/nguyên nhân kỹ thuật."),
    "ANL 05": ("done", ["configs/priority_keywords.csv", "src/voc/rules.py", "tests/fixtures/at03_safety_60_fixtures.jsonl"], "/employee/lexicon", "Cờ ưu tiên xác định độc lập, quét cả bản ghi quarantine, đạt 60/60 bộ AT 03."),
    "ANL 06": ("partial", ["src/voc/store.py", "src/voc/web/static/measurement.js"], "/employee/measurement", "Đã kiểm soát chênh kỳ SEC 04.4; chưa có biểu đồ chuỗi thời gian so sánh cùng kỳ."),
    "ANL 07": ("partial", ["src/voc/counting.py"], "/employee/measurement", "NPS 0-10 chuẩn từ rating thật (giữ 7-8 ở mẫu số); chưa có công thức CSAT tùy biến G1."),
    "ANL 08": ("done", ["src/voc/rules.py", "src/voc/ai_client.py"], "/employee/classification", "Không suy đoán churn, ý định mua hay hiệu suất nhân viên."),
    "INS 01": ("partial", ["src/voc/store.py", "src/voc/web/static/reports.js"], "/employee/reports", "Báo cáo gồm KPI, phân bổ chủ đề, ghi chú và trích dẫn; cần tách rõ mục giả thuyết/cáo buộc."),
    "INS 02": ("partial", ["src/voc/store.py", "src/voc/web/static/reports.js"], "/employee/reports", "Phụ lục trích dẫn trỏ về record_id/case_key; chưa gắn từng nhận định narrative tới offset span."),
    "INS 03": ("partial", ["src/voc/store.py", "src/voc/pii.py"], "/employee/reports", "Đã ẩn trích dẫn với analyst và mask PII trên trích dẫn báo cáo; chưa có paraphrase tự động."),
    "INS 04": ("done", ["src/voc/counting.py", "src/voc/store.py"], "/employee/measurement", "100% số liệu do code Python tính xác định (Decimal ROUND_HALF_UP)."),
    "INS 05": ("done", ["src/voc/store.py", "src/voc/web/static/reports.js"], "/employee/reports", "Khóa máy trạng thái draft -> under_review -> approved/rejected và tự superseded khi dữ liệu đổi."),
    "INS 06": ("done", ["src/voc/store.py", "src/voc/web/static/review.js"], "/employee/review", "Sổ đề xuất hành động nội bộ kèm owner, due_date, evidence_ref."),
    "INS 07": ("done", ["src/voc/store.py", "src/voc/web/static/review.js"], "/employee/review", "Hỗ trợ proposed/accepted/implemented/outcome_reviewed, bắt buộc bằng chứng kết quả."),
    "INS 08": ("done", ["src/voc/store.py", "src/voc/web/static/classification.js"], "/employee/classification", "Sửa nhãn lưu lý do/vai trò/thời điểm, không tự retrain, tự vô hiệu báo cáo cũ."),
    "SEC 01": ("done", ["src/voc/auth.py", "src/voc/web/app.py"], "/employee", "Xác thực PBKDF2 + session token HttpOnly/Bearer, RBAC server-side fail-closed, audit log."),
    "SEC 02": ("done", ["src/voc/auth.py", "src/voc/web/app.py", "tests/test_auth_sec.py"], "/employee", "Thu hồi phiên/tài khoản tức thời (0ms không cache), chặn ngay mọi request kế tiếp."),
    "SEC 03": ("done", ["src/voc/pii.py", "src/voc/ai_client.py", "src/voc/store.py"], "/employee/lexicon", "Che email/SĐT/CCCD trước khi gửi Colab AI, trên chế độ analyst và trích dẫn báo cáo."),
    "SEC 04": ("done", ["src/voc/store.py", "tests/test_auth_sec.py"], "/employee/measurement", "Cưỡng chế phía server: strip số liệu thô khỏi JSON khi k<5, ô bù trừ, chênh kỳ và ẩn quote."),
    "SEC 05": ("partial", ["docs/data-policy.md"], "/employee/compliance", "Đã có nháp chính sách dữ liệu; chờ chủ sở hữu pháp lý VN xác nhận trước dữ liệu thật."),
    "SEC 06": ("partial", ["src/voc/store.py"], "/employee", "Đã có deletion_ledger + tombstone chặn nạp lại; chưa có lịch xóa tự động 90d/12m & restore."),
    "SEC 07": ("partial", ["src/voc/auth.py", "src/voc/ai_client.py"], "/employee/lexicon", "Đã có audit_logs, PBKDF2, Bearer token, timeout/fallback; cần thêm pentest & mã hóa disk."),
    "SEC 08": ("pending", ["docs/compliance-matrix.csv"], "/employee/compliance", "Chờ xác nhận áp dụng pháp lý AI/privacy/cyber ở cổng G1/G4."),
    "AT 01": ("partial", ["src/voc/evaluation.py", "tests/test_evaluation_at.py"], "/employee/classification", "Đã tách bộ đánh giá độc lập (abstention=miss + 95% CI cụm case); chờ holdout 600 mẫu thật."),
    "AT 02": ("partial", ["src/voc/evaluation.py", "tests/test_evaluation_at.py"], "/employee/classification", "Đã có bộ chấm end-to-end & matched aspect sentiment 4 nhãn; chờ holdout 600 mẫu thật."),
    "AT 03": ("done", ["src/voc/evaluation.py", "tests/fixtures/at03_safety_60_fixtures.jsonl"], "/employee/lexicon", "Pass 60/60 bộ fixture an toàn độc lập (0 false positive trên bẫy homograph)."),
    "AT 04": ("done", ["tests/test_counting.py", "tests/test_intake_lifecycle.py", "tests/test_evaluation_at.py"], "/employee/measurement", "Pass toàn bộ unit test đếm đơn vị, làm tròn half-up, NPS và 40 kịch bản VN 02."),
    "AT 05": ("partial", ["src/voc/ai_client.py", "src/voc/store.py"], "/employee/reports", "Trích dẫn AI kiểm khớp nguyên văn; chờ chấm 40 kịch bản báo cáo / 200 nhận định ở G3."),
    "AT 06": ("partial", ["tests/test_auth_sec.py", "tests/test_intake_lifecycle.py"], "/employee/measurement", "Đã test RBAC, revocation tức thời, SEC 04 server-side, tombstone; chờ pentest & restore."),
    "AT 07": ("partial", ["tests/test_validator.py", "tests/test_intake_lifecycle.py"], "/employee", "Đã test không cắt cụt âm thầm, token hold và đối soát; chờ load test 10k/50k Annex D."),
    "AT 08": ("pending", [], "/employee/compliance", "Đo thời gian xử lý thực tế trên 50 tác vụ / 6 nhân sự ở giai đoạn quan sát Tuần 7-10."),
    "DEL 01": ("pending", ["docs/data-policy.md"], "/employee/compliance", "Chờ khảo sát dữ liệu thật 4 tuần và bài toán kinh tế Annex E cho G0."),
    "DEL 02": ("partial", ["docs/architecture.md", "docs/counting-policy.md"], "/employee/compliance", "Đã chốt taxonomy_v0.1.csv và counting-policy; cần hoàn thiện tài liệu thiết kế chi tiết."),
    "DEL 03": ("done", ["src/voc/web/app.py", "src/voc/store.py"], "/employee/reports", "Đủ 5 bước pilot trên 1 trục src/voc duy nhất, auth thật, SEC 04 server-side, xuất MD/CSV/PDF."),
    "DEL 04": ("pending", [], "/employee/compliance", "Hồ sơ đánh giá độc lập sau 20 ngày quan sát (G3)."),
    "DEL 05": ("pending", [], "/employee/compliance", "Bàn giao cuối kỳ, đào tạo & runbook vận hành (G4)."),
    "DEL 06": ("partial", ["src/voc/web/static/reports.js"], "/employee/reports", "Đã hỗ trợ xuất báo cáo MD/CSV; cần bổ sung lệnh xuất toàn bộ DB/metadata cho exit."),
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
