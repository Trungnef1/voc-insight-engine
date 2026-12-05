# DEPRECATED — Tài Liệu Tham Khảo Lưu Trữ (`5_layer_core`)

Thư mục `5_layer_core/` chỉ được giữ lại làm **tài liệu tham khảo kiến trúc và bộ sinh dữ liệu tổng hợp**.

- **Trục thực thi chính thức duy nhất:** `src/voc/` (chạy qua `PYTHONPATH=src python -m voc.web.app`).
- **Nguồn Taxonomy duy nhất (G1):** `configs/taxonomy_v0.1.csv` (6 chủ đề B2B chuẩn).
- Các cơ chế kiểm soát nạp dữ liệu tốt từ Layer 1 (cross-batch idempotency, bảo vệ `record_version`, append-only immutable original store, `strip_quoted_history`, kiểm tra `stale > 2 ngày làm việc`, `deletion_ledger` / tombstone và tự động vô hiệu hóa báo cáo `superseded`) đã được chuẩn hóa và tích hợp trực tiếp vào `src/voc/intake_controls.py` và `src/voc/store.py`.
