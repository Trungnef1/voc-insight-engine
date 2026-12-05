# Voice of Customer Insight Engine (SongNhat RFP)

Hệ thống phân tích phản hồi khách hàng công nghiệp tiếng Việt theo đặc tả RFP của SongNhat: tiếp nhận dữ liệu có kiểm soát (3 schema CSV), phân loại 6 chủ đề B2B & cảm xúc khía cạnh, đếm số liệu xác định không dùng LLM, bảo vệ tiết lộ nhóm nhỏ (`SEC 04`) ở phía server, và sinh báo cáo 3 khối trích dẫn nguồn để con người kiểm duyệt.

> **Lưu ý:** Dữ liệu mẫu trong repo là **tổng hợp (giả lập)**, không phải dữ liệu thật của SongNhat.

## Nguyên tắc cốt lõi (RFP Mandatory Pass Gates)
1. **Truy nguyên nguồn gốc (`DAT 01`, `INS 02`):** Mọi nhận định đều trỏ về số liệu xác định và đoạn trích nguyên văn (`start..end`); tách biệt phản ánh khách hàng và ghi chú nhân viên.
2. **Toàn vẹn dữ liệu & vòng đời (`DAT 02–08`, `INS 05`):** Không cắt cụt âm thầm, idempotency xuyên batch, chặn file phiên bản trễ, kho `raw_records` append-only, deletion tombstone và tự động chuyển báo cáo cũ sang `superseded` khi nguồn/nhãn/nhóm thay đổi.
3. **Số liệu xác định (`DAT 06`, `ANL 06–07`, `INS 04`):** 100% số liệu do code Python tính (`Decimal ROUND_HALF_UP`), tách riêng `item / case / customer`; NPS (0–10) & CSAT (1–5) chỉ tính từ rating khảo sát thật; cảnh báo *series break* cùng kỳ.
4. **Cờ ưu tiên độc lập (`ANL 05`, `AT 03`):** Quét từ khóa an toàn/dừng máy bằng luật xác định trên cả bản ghi quarantine, không bị tắt bởi AI.
5. **Bảo mật & Tiết lộ (`SEC 01–04`, `SEC 06–07`):** Xác thực `PBKDF2` + phiên `HttpOnly`/`Bearer`, thu hồi phiên tức thời (fail-closed), che PII & chống Prompt Injection, cưỡng chế ẩn nhóm nhỏ `< 5` khách & ô bù trừ **ngay trên server**, retention 90d/365d và backup/restore áp lại `deletion_ledger`.
6. **Con người kiểm soát (`INS 05–08`):** Không tự gửi khách hàng, không CRM writeback, không chẩn đoán lỗi kỹ thuật, không chấm điểm nhân viên, không tự retrain.

---

## Cấu trúc thư mục
```text
src/voc/             Trục ứng dụng chính duy nhất (Python 3.11+ stdlib + SQLite, 0 pip deps)
  ├── auth.py        Xác thực PBKDF2, quản lý phiên, thu hồi tức thời (SEC 01/02) & audit_logs
  ├── intake_controls.py  Quoted history stripping, stale >2 ngày, token cap, version compare
  ├── validator.py   Kiểm tra 3 schema CSV & đối soát manifest
  ├── rules.py       Bộ luật 6 chủ đề chuẩn (tối đa 12), phủ định TV & cờ ưu tiên xác định
  ├── pii.py         Che PII (SEC 03) & phát hiện/đóng khung Prompt Injection (SEC 07)
  ├── ai_client.py   Kết nối tùy chọn Google Colab Pro AI có fallback xác định
  ├── counting.py    Đếm đơn vị, NPS, CSAT, xu hướng cùng kỳ & series break (ANL 06/07)
  ├── reporting.py   Báo cáo 3 khối chuẩn RFP, paraphrase ẩn danh, overflow hold & AT 05 verifier
  ├── operations.py  Retention (SEC 06), Backup/Restore + deletion ledger (NFR 07), Exit ZIP (DEL 06)
  ├── evaluation.py  Đánh giá độc lập AT 01 (95% CI cụm case), AT 02 & AT 03 (60 ca an toàn)
  ├── store.py       SQLite store, SEC 04 server-side masking, gom nhóm DAT 05 & invalidation
  ├── cli.py         CLI: validate, eval-at03, evaluate, retention, backup, restore, export-exit
  └── web/           HTTP server & giao diện 7 trang Nhân viên + Cổng Khách hàng
scripts/             benchmark_nfr.py (kiểm thử tải NFR 01–03: 10k / 1k / 50k bản ghi)
tests/               47 unit/integration tests + fixtures (AT 03: 60 ca, VN 02: 40 kịch bản)
configs/             taxonomy_v0.1.csv (nguồn Taxonomy duy nhất), priority_keywords.csv
data/sample/         3 file CSV mẫu tổng hợp
docs/                DEMO_SETUP.md, compliance-matrix.csv, counting-policy.md, data-policy.md
notebooks/           02_colab_pro_ai_server.ipynb (Colab Pro GPU AI server tùy chọn)
5_layer_core/        [DEPRECATED] Tài liệu tham khảo lưu trữ (xem 5_layer_core/DEPRECATED.md)
rust_dashboard/      [DEPRECATED] Trình xem tĩnh tham khảo (xem rust_dashboard/DEPRECATED.md)
```

---

## Khởi chạy nhanh Web Local (2 bước — không cần `pip install`)

### Windows (PowerShell)
```powershell
$env:PYTHONPATH="src"
python -m voc.web.app --host 127.0.0.1 --port 8000
```

### macOS / Linux
```bash
PYTHONPATH=src python3 -m voc.web.app --host 127.0.0.1 --port 8000
```

- Mở **http://127.0.0.1:8000/** → vào **Không gian Nhân viên** → bấm 1 click đăng nhập bằng 1 trong 3 tài khoản Demo được tạo tự động (`admin`/`admin123`, `reviewer`/`reviewer123`, `analyst`/`analyst123`) → vào `01_INTAKE` bấm **Nạp 3 file CSV mẫu**.
- Cổng Khách hàng chạy độc lập tại **http://127.0.0.1:8000/customer**.
- Xem hướng dẫn chi tiết, kết nối Google Colab Pro và cấu hình Production tại [docs/DEMO_SETUP.md](docs/DEMO_SETUP.md).

---

## Kiểm thử, Đánh giá & Vận hành (CLI)
```powershell
$env:PYTHONPATH="src"

# 1. Toàn bộ 47 unit & integration tests (SEC 01/02/04, DAT 01-08, AT 03/05, VN 02, Ops)
python -m unittest discover -s tests -v

# 2. Đánh giá độc lập AT 03 (60 ca an toàn) & holdout AT 01/02
python -m voc.cli eval-at03
python -m voc.cli evaluate --gold <holdout.jsonl>

# 3. Benchmark tải NFR 01-03 (10k initial / 1k daily / 50k retained, 5 phiên đồng thời)
python scripts/benchmark_nfr.py --quick
python scripts/benchmark_nfr.py --initial 10000 --daily 1000 --workspace 50000 --sessions 5 --interactions 200

# 4. Vòng đời dữ liệu: Retention, Backup/Restore & Xuất gói thoát hệ thống (DEL 06)
python -m voc.cli retention --raw-days 90 --corpus-days 365 --dry-run
python -m voc.cli backup --out data/runtime/backups
python -m voc.cli restore --backup <backup.db> --target <restored.db> --ledger <deletion_ledger.json>
python -m voc.cli export-exit --out data/runtime/exit_bundle
```

## Cấu hình Production (Biến môi trường)
- `VOC_DEMO_ACCOUNTS_ENABLED=false` (tắt nút đăng nhập nhanh Demo trên giao diện).
- `VOC_ADMIN_PASSWORD`, `VOC_REVIEWER_PASSWORD`, `VOC_ANALYST_PASSWORD` (mật khẩu khởi tạo).
- `VOC_SESSION_TTL_HOURS=8` (thời hạn phiên).
- `VOC_WEBHOOK_TOKEN=<secret>` (bảo vệ `POST /api/webhook` bằng header `X-Webhook-Token`).
- **Lưu trữ:** Gói Render Free (`render.yaml`) dùng ổ đĩa tạm; môi trường thật cần Persistent Disk hoặc máy chủ có ổ lưu trữ cố định + lịch backup định kỳ.

Xem `CONTRIBUTING.md` cho quy ước nhánh, commit và review.
