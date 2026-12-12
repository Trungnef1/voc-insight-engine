# SONGNHAT VOC — RELEASE READINESS REPORT (RFP AI-12 FULL COMPLIANCE)

**Nhánh kiểm thử:** `feature/ui-remaster`  
**Môi trường kiểm thử:** Docker Compose thật (`db-1`, `ai-engine-1`, `backend-1`)  
**Kết luận tổng thể:** **PASS toàn bộ hạng mục phần mềm cốt lõi (Frontend + Rust Backend RBAC + PostgreSQL + Python AI Core) — sẵn sàng cho G2 Pilot & Nghiệm thu độc lập trên dữ liệu thật.**

---

## 1. Bảng đánh giá nghiệm thu (PASS / PENDING REAL DATA)

| Nhóm kiểm tra | Trạng thái | Chi tiết xác minh thực tế |
|---|---|---|
| **Visual Quality & Landing V5.1 (UI-01–UI-10)** | **PASS** | Light/Dark mode, responsive, không tràn ngang, `prefers-reduced-motion`, 9 màn hình Workspace + nút xuất **PDF/Markdown/CSV/JSON** có xác thực Bearer token. |
| **Backend API RBAC Enforcement (`SEC 01`)** | **PASS** | Đã khóa chặt toàn bộ route trong `rust_dashboard/src/routes.rs`: `POST /api/reports/generate`, `POST /api/reports/:id/transition`, `GET /api/item/:id`, `GET /api/review/queue`, `GET /api/reports/export`, `GET /api/governance/portable-exit`, `POST /api/actions`, `DELETE /api/item/:id` đều kiểm tra vai trò và `allowed_channels` từ token máy chủ. |
| **Session Revocation (`SEC 02`)** | **PASS** | Bổ sung `POST /api/auth/logout`, `POST /api/auth/revoke` và bảng `revoked_tokens` / `revoked_users` (`003_rfp_compliance.sql`). Token thu hồi bị chặn `401` ngay lập tức (fail-closed). |
| **Disclosure Control `< 5` khách hàng (`SEC 04`)** | **PASS** | `GET /api/overview` tính `distinct_customer_count` cho từng chủ đề/kênh và tự động ẩn phân khúc `< 5` khách hàng định danh đối với vai trò `viewer`. |
| **Deletion Ledger & Report Invalidation (`DAT 08` / `SEC 06`)** | **PASS** | `DELETE /api/item/:id` ghi sổ `deletion_ledger` và tự động chuyển báo cáo `approved`/`under_review` sang `superseded` kèm lịch sử `history_json`. |
| **3 Góc nhìn Đo lường & So sánh kỳ (`DAT 06` / `ANL 06`)** | **PASS** | `GET /api/overview` tách rõ `new_case_cohorts`, `dated_item_activity`, `open_issues`, bổ sung `period_comparison` phát hiện `series_break` và bỏ toàn bộ giá trị hardcode. |
| **PDF Export & Portable Exit (`DEL 03` / `DEL 06`)** | **PASS** | `GET /api/reports/export?format=pdf` sinh file `%PDF-1.4` hợp lệ; `GET /api/governance/portable-exit` xuất trọn gói dữ liệu thoát (Admin only). |
| **Token Budget & Usage Ledger (`NFR 05`)** | **PASS** | `AIProviderRegistry` áp giới hạn 2 pass / 4.000 input / 600 output token mỗi mục (giữ quét ưu tiên `ANL 05` khi vượt giới hạn) và ghi `token_usage_ledger`. |
| **Automated RFP Tests (`AT 03`, `AT 04`, `AT 06`, `VN 02`)** | **PASS** | `tests/test_rfp_compliance.py` kiểm thử 60 fixture an toàn (100% recall), 40 ca tiếng Việt địa phương, NPS xác định, RBAC, revocation, PDF và Portable Exit. |
| **Nghiệm thu dữ liệu thật & Quan sát 20 ngày (`AT 01/02/05/08`, `G3`)** | **CHỜ DỮ LIỆU THẬT** | Cần tập holdout thật >= 600 mẫu của Song Nhật, đánh giá độc lập 20 ngày làm việc và load test 50.000 bản ghi trên hạ tầng đích. |
