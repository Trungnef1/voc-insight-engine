# Hướng dẫn Setup & Chạy Demo (`src/voc` + Google Colab Pro + `NGROK_AUTHTOKEN`)

## 1. Yêu cầu môi trường
- Python **3.11+** (lõi `src/voc` chỉ dùng thư viện chuẩn, không cần cài package ngoài).
- Tài khoản **Google Colab** (khuyên dùng Colab Pro GPU **L4** hoặc **T4**; có thể chạy thuần từ khóa không cần Colab).
- Tài khoản **ngrok** (miễn phí tại https://dashboard.ngrok.com) để lấy `NGROK_AUTHTOKEN` (nếu bỏ qua, notebook tự fallback sang `cloudflared`).

---

## 2. Chạy ứng dụng Web Local (`src/voc`)

### Windows (PowerShell)
```powershell
git clone <URL_REPO>
cd __SongNhat
git checkout <TEN_NHANH>

$env:PYTHONPATH="src"
python -m voc.web.app --host 127.0.0.1 --port 8000
```

### macOS / Linux
```bash
PYTHONPATH=src python3 -m voc.web.app --host 127.0.0.1 --port 8000
```

Mở trình duyệt:
- Cổng chọn khu vực: `http://127.0.0.1:8000/`
- Không gian Nhân viên: `http://127.0.0.1:8000/employee`
- Cổng Khách hàng: `http://127.0.0.1:8000/customer`

*(Hoặc deploy trực tiếp lên **Render** bằng file `render.yaml` có sẵn ở thư mục gốc.)*

---

## 3. Bật AI Server trên Google Colab Pro (`NGROK_AUTHTOKEN`)

1. Upload và mở file `notebooks/02_colab_pro_ai_server.ipynb` trên Google Colab.
2. Chọn **Runtime -> Change runtime type -> L4 GPU** (hoặc **T4 GPU**).
3. Mở biểu tượng chìa khóa **Secrets** ở thanh bên trái Colab, thêm:
   - Name: `NGROK_AUTHTOKEN`
   - Value: token lấy từ trang quản trị ngrok của bạn
   - Bật quyền **Notebook access**.
4. Chạy lần lượt **Bước 1 -> Bước 5**. Tại **Bước 5**, notebook sẽ in ra:
   - `COLAB_URL` (dạng `https://xxxx.ngrok-free.dev`)
   - `API_TOKEN`
5. *(Tùy chọn)* Chạy **Bước 6** trên Colab để xác nhận `/health` và `/analyze` hoạt động.

---

## 4. Kết nối & Chạy Demo từng bước

1. **Kết nối AI**:
   - Mở `http://127.0.0.1:8000/employee/lexicon` (`06_LEXICON`, giữ `ROLE = admin`).
   - Dán `COLAB_URL` và `API_TOKEN` vào mục **Kết nối AI từ Google Colab Pro**, tích **Bật phân tích kết hợp Colab Pro AI**, bấm **Lưu cấu hình AI** -> **Kiểm tra kết nối**.
   - Nhập thử 1 câu tiếng Việt vào mục **Kiểm thử nhanh câu phản hồi** (VD: *"Báo giá rõ ràng nhưng giao hàng trễ, gọi 0912345678 không ai nghe."*). Hệ thống tự che SĐT thành `[PHONE]` (SEC 03) trước khi gửi lên Colab.
2. **Mô phỏng Khách hàng gửi phản hồi**:
   - Mở `http://127.0.0.1:8000/customer`, gửi 1 phản ánh hoặc khảo sát NPS.
3. **Nạp dữ liệu mẫu & Kiểm tra Hàng cách ly**:
   - Mở `http://127.0.0.1:8000/employee` (`01_INTAKE`), bấm **Nạp 3 file CSV mẫu**.
4. **Phân loại & Cảm xúc khía cạnh (AT 01 / AT 02)**:
   - Mở `http://127.0.0.1:8000/employee/classification`, lọc theo chủ đề / `Chưa gán chủ đề` / `Chưa chốt`, xem Macro F1 và chỉnh nhãn kèm lý do.
5. **Đo lường & Bảo vệ nhóm nhỏ (SEC 04)**:
   - Mở `http://127.0.0.1:8000/employee/measurement`, bật/tắt chế độ báo cáo chia sẻ để xem 5 lớp kiểm soát `k >= 5`.
6. **Báo cáo & Duyệt hành động**:
   - Tạo & xuất báo cáo Markdown/CSV/PDF ở `/employee/reports`; duyệt bản ghi & chốt hành động ở `/employee/review`.
7. **Đối chiếu tiến độ RFP**:
   - Mở `/employee/compliance` (`07_RFP_MAP`) để theo dõi trạng thái từng mã `DAT / ANL / INS / SEC / AT / DEL`.

---

## 5. Chạy bộ Unit Test
```powershell
$env:PYTHONPATH="src"
python -m unittest discover -s tests -v
```
