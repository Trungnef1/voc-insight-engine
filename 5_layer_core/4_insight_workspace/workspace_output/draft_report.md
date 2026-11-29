# Báo cáo Nháp Voice of Customer (RPT_20261128_231901)

- **Trạng thái:** `draft`
- **Snapshot ID:** `SNAP_20261128_231901`
- **Phạm vi kênh:** `ALL`

## 1. Sự thật Quan sát được (Observed Facts)
- Tổng số mục hợp lệ (`item_count`): **891**
- Số vụ việc định danh (`known_case_count`): **297**
- Số khách hàng định danh (`known_customer_count`): **35**
- Mục không rõ ngày (`unknown_event_time_items`, loại khỏi xu hướng kỳ): **43**
- Mục cần kiểm duyệt (`needs_review_items`): **535**
- Mục gắn cờ ưu tiên (`priority_flagged_items`): **96**
- Tỷ lệ đã được con người duyệt (`reviewed_coverage_pct`): **0.0%**

### Chỉ số Khảo sát NPS (Tính trên `survey` hợp lệ)
- Số phản hồi hợp lệ: **276** (Promoters: 104, Passives: 52, Detractors: 120)
- **NPS:** **-5.8**

## 2. Chủ đề Nổi bật & Bằng chứng Trích dẫn (Customer Allegations & Evidence)
### CLAIM_001: Chủ đề 'Chất lượng & Vận hành thiết bị' ghi nhận 537 mục (60.27% tổng mục hợp lệ, 236 vụ việc). Phân bố cảm xúc: {'negative': 115, 'neutral': 179, 'positive': 190, 'mixed': 53}.
- `[REC_CORR_00005 | email | customer_report | negative]` "ánh về lô BALDOR-NEMA bị rung lắc khi chạy tải cao. Mong đội bảo hàn"
- `[REC_CORR_00028 | email | customer_report | negative]` " ánh về lô ABB-ACS580 bị rung lắc khi chạy tải cao. Mong đội bảo hàn"
- `[REC_CORR_00012 | email | customer_report | positive]` " dây chuyền đã hoạt động ổn định và hiệu quả hơn."

### CLAIM_002: Chủ đề 'Hỗ trợ kỹ thuật & Bảo hành' ghi nhận 530 mục (59.48% tổng mục hợp lệ, 235 vụ việc). Phân bố cảm xúc: {'neutral': 431, 'positive': 42, 'mixed': 16, 'negative': 41}.
- `[REC_SC_00003 | ticket | customer_report | negative]` "ớng dẫn cài đặt thông số kỹ thuật vẫn còn thiếu phần tiếng Việt, cần"
- `[REC_SC_00013 | service_sheet | customer_report | negative]` "ớng dẫn cài đặt thông số kỹ thuật còn thiếu phần tiếng Việt, gây khó"
- `[REC_CORR_00118 | email | customer_report | positive]` " phận kinh doanh để được hỗ trợ nhanh chóng, hoặc liên hệ qua emai"

### CLAIM_003: Chủ đề 'Tiến độ giao hàng & Cung ứng' ghi nhận 392 mục (44.0% tổng mục hợp lệ, 200 vụ việc). Phân bố cảm xúc: {'neutral': 200, 'negative': 127, 'positive': 64, 'mixed': 1}.
- `[REC_CORR_00010 | email | customer_report | negative]` " DODGE-MAXUM-XTR bao giờ xuất kho vậy em? Gọi hotline không thấy ai "
- `[REC_CORR_00041 | email | customer_report | negative]` " DODGE-MAXUM-XTR bao giờ xuất kho vậy em? Gọi hotline không thấy ai "
- `[REC_CORR_00016 | email | customer_report | positive]` "anual của ABB-M2BAX. Đội giao nhận phối hợp rất tốt tại cổng nhà máy "

### CLAIM_004: Chủ đề 'Thái độ & Quy trình CSKH' ghi nhận 319 mục (35.8% tổng mục hợp lệ, 160 vụ việc). Phân bố cảm xúc: {'negative': 83, 'positive': 83, 'neutral': 128, 'mixed': 25}.
- `[REC_CORR_00004 | email | customer_report | negative]` "àng. Tuy nhiên thời gian phản hồi email hơi lâu.
Trân trọng,
[REDACT"
- `[REC_CORR_00010 | email | customer_report | negative]` "giờ xuất kho vậy em? Gọi hotline không thấy ai nghe máy."
- `[REC_CORR_00008 | email | customer_report | positive]` "ật tình trạng nhanh hơn, hotline hiện tại có thể đang bận."

### CLAIM_005: Chủ đề 'Báo giá & Thanh toán' ghi nhận 312 mục (35.02% tổng mục hợp lệ, 157 vụ việc). Phân bố cảm xúc: {'neutral': 119, 'positive': 135, 'negative': 45, 'mixed': 13}.
- `[REC_CORR_00145 | email | customer_report | negative]` "N-0145] Em xin lỗi về sự gián đoạn này, nhưng hotline hiện đang"
- `[REC_CORR_00272 | email | customer_report | negative]` "N-0272] Em xin lỗi về sự gián đoạn này, có thể nhân viên đang b"
- `[REC_CORR_00004 | email | customer_report | positive]` "doanh SongNhat,
Bảng báo giá DODGE-MAXUM-XTR rất rõ ràng, chi t"

## 3. Danh sách Cảnh báo Ưu tiên (Priority Watchlist - Cần Staff Kiểm duyệt)
- `[REC_SC_00008 | service_sheet | customer_report]` " nhiệt độ tăng cao và có mùi khét nhẹ từ hộp đấu dây, thuộc phạm vi "
- `[REC_SC_00009 | ticket | customer_report]` "hát ra tiếng nổ nhẹ cùng mùi khét từ hộp đấu dây."
- `[REC_SC_00011 | service_sheet | customer_report]` " ca chiều #11, gặp sự cố rò rỉ dầu ở phớt trục, buộc phải dừng dâ"
- `[REC_SC_00014 | ticket | customer_report]` "Đơn vị Bảo trì A, ca chiều #14, đã bá"
- `[REC_SC_00017 | portal | customer_report]` "p do thiết bị ABB-ACH580 rò rỉ dầu ở phớt trục; kiểm tra ngay lập"

## 4. Giả thuyết Phân tích (Labeled Hypotheses)
- **HYP_001 (HYPOTHESIS (Cần kiểm chứng vận hành)):** Tỷ lệ phản ánh tiêu cực ở nhóm chất lượng thiết bị và hỗ trợ kỹ thuật có thể liên quan đến quy trình kiểm tra sau bảo trì; cần đối soát hồ sơ kỹ thuật nội bộ.
