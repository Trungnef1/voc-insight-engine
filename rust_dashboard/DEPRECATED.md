# DEPRECATED — Trình Xem Tĩnh Tham Khảo (`rust_dashboard`)

Thư mục `rust_dashboard/` chỉ là **trình xem đọc tĩnh (read-only viewer)** cho các tệp JSON/CSV của nhánh lưu trữ `5_layer_core/`, không hỗ trợ xác thực (`SEC 01/02`), ẩn nhóm nhỏ (`SEC 04`) hay tương tác kiểm duyệt (`INS 05–08`).

- **Giao diện Web chính thức duy nhất:** `src/voc/web/` (chạy qua `PYTHONPATH=src python -m voc.web.app --host 127.0.0.1 --port 8000`).
