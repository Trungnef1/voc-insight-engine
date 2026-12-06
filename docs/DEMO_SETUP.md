# Hướng dẫn Setup & Chạy Demo (`src/voc` + Google Colab Pro + `NGROK_AUTHTOKEN`)

## 1. Yêu cầu môi trường
- **Python 3.11+** (lõi `src/voc` chỉ dùng thư viện chuẩn — **không cần `pip install`**, không cần Docker hay Rust).
- *(Tùy chọn)* Tài khoản **Google Colab** (khuyên dùng Colab Pro GPU **L4** hoặc **T4**; có thể chạy độc lập bằng bộ luật + phủ định tiếng Việt không cần Colab).
- *(Tùy chọn)* Tài khoản **ngrok** (https://dashboard.ngrok.com) để lấy `NGROK_AUTHTOKEN` (nếu bỏ qua, notebook tự fallback sang `cloudflared`).

---

## 2. Chạy ứng dụng Web Local (`src/voc`) chỉ với 2 bước

### Windows (PowerShell)
```powershell
git clone https://github.com/Trungnef1/voc-insight-engine.git
cd voc-insight-engine

$env:PYTHONPATH="src"
python -m voc.web.app --host 127.0.0.1 --port 8000
```

### macOS / Linux
```bash
git clone https://github.com/Trungnef1/voc-insight-engine.git
cd voc-insight-engine

PYTHONPATH=src python3 -m voc.web.app --host 127.0.0.1 --port 8000
```

Lần chạy đầu tiên, hệ thống **tự động khởi tạo** cơ sở dữ liệu `data/runtime/voc_workspace.db` cùng **3 tài khoản Demo** (mật khẩu băm `PBKDF2-SHA256`, xác thực phiên `HttpOnly` Cookie / `Bearer` token phía server theo `SEC 01 / SEC 02`):

| Tài khoản | Mật khẩu mặc định | Vai trò & Quyền hạn |
| :--- | :--- | :--- |
| `admin` | `admin123` | Toàn quyền: xem bản ghi hạn chế, duyệt/từ chối báo cáo, cấu hình AI/Lexicon, thu hồi phiên (`SEC 02`), xóa tombstone, reset, backup/exit |
| `reviewer` | `reviewer123` | Xem bản ghi hạn chế & trích dẫn gốc, sửa nhãn, gom nhóm (`DAT 05`), duyệt báo cáo & hành động |
| `analyst` | `analyst123` | Chỉ xem dữ liệu nội bộ (`restricted` bị ẩn hoàn toàn phía server), luôn bị cưỡng chế che giấu nhóm nhỏ `SEC 04` & paraphrase ẩn danh |

Mở trình duyệt:
- Cổng chọn khu vực: `http://127.0.0.1:8000/`
- Không gian Nhân viên: `http://127.0.0.1:8000/employee` *(bấm 1 click chọn tài khoản Demo ngay trên hộp thoại đăng nhập)*
- Cổng Khách hàng: `http://127.0.0.1:8000/customer` *(gửi phản hồi công khai không cần đăng nhập nhân viên)*

---

## 3. Chạy Demo từng bước trên Web Local

1. **Đăng nhập & Nạp dữ liệu mẫu (`01_INTAKE`)**:
   - Mở `http://127.0.0.1:8000/employee`, bấm chọn nhanh tài khoản **`admin`** trên hộp thoại đăng nhập.
   - Bấm **Nạp 3 file CSV mẫu** để kiểm tra đối soát manifest, idempotency xuyên batch (bấm lại lần 2 sẽ tính vào `duplicate_retries`, không chèn trùng DB), hàng cách ly và quét ưu tiên trên văn bản quá dài.
2. **Mô phỏng Khách hàng gửi phản hồi (`/customer`)**:
   - Mở `http://127.0.0.1:8000/customer`, gửi 1 phản ánh hoặc khảo sát NPS (server tự ép `author_role = customer`, `access_label = internal`).
3. **Phân loại & Cảm xúc khía cạnh (`02_CLASSIFY` — `AT 01 / AT 02`)**:
   - Mở `http://127.0.0.1:8000/employee/classification`, lọc theo 6 chủ đề chuẩn (`configs/taxonomy_v0.1.csv`), `Chưa gán chủ đề` (`abstention`), hoặc `Chưa chốt` (`unresolved`); thử sửa nhãn kèm lý do (`INS 08` — tự động chuyển các báo cáo cũ sang `superseded`).
4. **Đo lường, Biểu đồ 4 màu & Bảo vệ nhóm nhỏ (`03_MEASURE` — `SEC 04 / ANL 06 / ANL 07 / DAT 05`)**:
   - Mở `http://127.0.0.1:8000/employee/measurement`:
     - Xem biểu đồ thanh xếp chồng **Theme Distribution & Sentiment Breakdown** (Positive / Neutral / Mixed / Negative), **Channel Mix**, **Survey NPS Breakdown**, **CSAT**, **Xu hướng cùng kỳ + Series Break**, và **Gợi ý gom nhóm chuyển tiếp/lặp lại**.
     - Thử chuyển sang tài khoản **`analyst`** (nút **Đổi TK** ở góc phải): toàn bộ phân khúc `< 5` khách định danh và ô bù trừ bị **khóa và strip thành `null` ngay từ JSON phía server** (`LOCKED SEC 04`).
     - Với tài khoản **`admin`/`reviewer`**, bỏ tick *Bật chế độ Báo cáo chia sẻ* để xem biểu đồ nội bộ đầy đủ.
5. **Báo cáo 3 khối chuẩn RFP & Duyệt hành động (`04_REPORTS` & `05_REVIEW`)**:
   - Tại `/employee/reports`, tạo báo cáo để xem 3 khối tách biệt (*Observed Facts / Customer Allegations + Counter-examples / Analyst Hypotheses*), chuyển trạng thái theo máy trạng thái chuẩn `draft → under_review → approved/rejected`, và xuất Markdown / CSV / In PDF.
   - Tại `/employee/review`, duyệt bản ghi ưu tiên và ghi nhận hành động nội bộ kèm bằng chứng kết quả (`INS 06 / INS 07`).
6. **Đối chiếu tiến độ RFP (`07_RFP_MAP`)**:
   - Mở `http://127.0.0.1:8000/employee/compliance` để xem bảng đối chiếu trực tiếp 46 yêu cầu lõi + mở xem tài liệu RFP tại `/rfp`.

---

## 4. *(Tùy chọn)* Bật AI tiếng Việt (Google Gemini API 24/7 hoặc Google Colab Pro)

### Cách A — Dùng thẳng Google Gemini API (khuyên dùng, chạy 24/7 không cần mở Colab)
1. Lấy API Key miễn phí tại https://aistudio.google.com/apikey.
2. Đăng nhập `admin`/`reviewer` → mở `http://127.0.0.1:8000/employee/lexicon` (`06_LEXICON`).
3. Chọn **Nhà cung cấp AI: Google Gemini API**, giữ model `gemini-3.5-flash-lite`, dán **Gemini API Key**, tích **Bật phân tích kết hợp AI** → bấm **Lưu cấu hình AI** → **Kiểm tra kết nối**.
4. Khi deploy lên **Render.com** (`render.yaml`), chỉ cần thêm 2 biến môi trường trong mục **Environment**: `GEMINI_API_KEY=<key>` và `VOC_AI_ENABLED=true`.

### Cách B — Bật AI Server trên Google Colab Pro (`NGROK_AUTHTOKEN`)

1. Upload và mở file `notebooks/02_colab_pro_ai_server.ipynb` trên Google Colab.
2. Chọn **Runtime -> Change runtime type -> L4 GPU** (hoặc **T4 GPU**).
3. Mở biểu tượng chìa khóa **Secrets** ở thanh bên trái Colab, thêm:
   - Name: `NGROK_AUTHTOKEN`
   - Value: token lấy từ trang quản trị ngrok của bạn
   - Bật quyền **Notebook access**.
4. Chạy lần lượt **Bước 1 -> Bước 5** để lấy `COLAB_URL` và `API_TOKEN`.
5. Đăng nhập `admin`/`reviewer` → mở `http://127.0.0.1:8000/employee/lexicon` (`06_LEXICON`), dán `COLAB_URL` + `API_TOKEN`, tích **Bật phân tích kết hợp Colab Pro AI**, bấm **Lưu cấu hình AI** → **Kiểm tra kết nối**.
6. Nhập thử 1 câu tiếng Việt vào mục **Kiểm thử nhanh** (VD: *"Báo giá rõ ràng nhưng giao hàng trễ, gọi 0912345678 không ai nghe."*). Hệ thống tự che PII (`[PHONE]`, `[EMAIL]`, `[ID_NUM]`), phát hiện/đóng khung Prompt Injection (`<FEEDBACK_DATA>`) và tạm giữ gọi AI nếu vượt 4.000 token (`DAT 03`).

---

## 5. Bộ Kiểm Thử, Đánh Giá Độc Lập, Vận Hành & Benchmark Tải (CLI)

### Chạy toàn bộ bộ Unit & Integration Tests (47 tests)
```powershell
$env:PYTHONPATH="src"
python -m unittest discover -s tests -v
```

### Đánh giá độc lập `AT 03` (60 ca an toàn) & Holdout `AT 01 / AT 02`
```powershell
$env:PYTHONPATH="src"
python -m voc.cli eval-at03
python -m voc.cli evaluate --gold <duong_dan_holdout.jsonl>
```

### Vận hành vòng đời: Retention (`SEC 06`), Backup/Restore (`NFR 07`) & Thoát hệ thống (`DEL 06`)
```powershell
$env:PYTHONPATH="src"
python -m voc.cli retention --raw-days 90 --corpus-days 365 --dry-run
python -m voc.cli backup --out data/runtime/backups
python -m voc.cli restore --backup <file_backup.db> --target <file_dich.db> --ledger <deletion_ledger.json>
python -m voc.cli export-exit --out data/runtime/exit_bundle
```

### Benchmark tải `NFR 01–03` (10.000 / 1.000 / 50.000 bản ghi, 5 phiên đồng thời)
```powershell
$env:PYTHONPATH="src"
python scripts/benchmark_nfr.py --quick
# Hoặc chạy đủ cấu hình trần RFP (10k initial, 1k daily, 50k retained, 5 sessions, 200 interactions):
python scripts/benchmark_nfr.py --initial 10000 --daily 1000 --workspace 50000 --sessions 5 --interactions 200
```

---

## 6. Lưu ý cấu hình khi triển khai Production

Trước khi đưa lên môi trường thật (hoặc Render/VPS), cần cấu hình các biến môi trường sau:
- `VOC_DEMO_ACCOUNTS_ENABLED=false` — tắt hoàn toàn nút điền nhanh tài khoản Demo trên hộp thoại đăng nhập.
- `VOC_ADMIN_PASSWORD`, `VOC_REVIEWER_PASSWORD`, `VOC_ANALYST_PASSWORD` — đổi mật khẩu mạnh ngay khi khởi tạo lần đầu.
- `VOC_SESSION_TTL_HOURS=8` — thời hạn phiên đăng nhập (giờ).
- `VOC_WEBHOOK_TOKEN=<secret>` — bắt buộc header `X-Webhook-Token` cho `POST /api/webhook`.
- **Lưu trữ bền vững:** Nếu deploy qua `render.yaml` trên gói **Render Free**, ổ đĩa là tạm thời (ephemeral) nên file SQLite `data/runtime/voc_workspace.db` sẽ bị xóa khi server khởi động lại. Môi trường Production cần gắn Persistent Disk hoặc chạy trên máy chủ có ổ lưu trữ cố định kèm lịch chạy `voc.cli backup` hàng ngày.
