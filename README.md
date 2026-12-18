<p align="center">
  <img src="docs/assets/songnhat-banner.png" alt="SongNhat Voice of Customer Intelligence Platform" width="100%" />
</p>

<p align="center">
  <strong>Nền tảng Phân tích Tiếng nói Khách hàng (VoC) Doanh nghiệp — Đề tài AI-12 theo RFP Song Nhật</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Frontend-React%2019%20%2B%20Vite%206%20%2B%20Tailwind%204-10B981?style=flat-square" alt="Frontend" />
  <img src="https://img.shields.io/badge/Charts-Apache%20ECharts%206-0EA5E9?style=flat-square" alt="ECharts" />
  <img src="https://img.shields.io/badge/Backend-Rust%20Axum%20%2B%20SQLx-F97316?style=flat-square" alt="Rust Backend" />
  <img src="https://img.shields.io/badge/Database-PostgreSQL%2016-336791?style=flat-square" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/AI%20Core-Python%205--Layer%20ABSA-8B5CF6?style=flat-square" alt="Python AI Core" />
</p>

---

## Tổng quan sản phẩm

**Song Nhật VoC Intelligence Engine** là hệ thống phân tích phản hồi khách hàng tiếng Việt đa kênh dành cho doanh nghiệp B2B/B2C. Hệ thống tiếp nhận dữ liệu phản hồi có kiểm soát, tách câu và che thông tin cá nhân (PII), phân loại **chủ đề & cảm xúc theo khía cạnh (ABSA)**, tính toán số liệu xác định trên PostgreSQL và trình bày báo cáo có **trích dẫn ngược đến từng đoạn văn bản gốc** để nhân viên doanh nghiệp kiểm duyệt.

> **Lưu ý dữ liệu:** Toàn bộ dữ liệu mẫu trong repository là **dữ liệu tổng hợp (giả lập)** phục vụ phát triển và kiểm thử, không phải dữ liệu vận hành thực tế của Song Nhật.

### 7 nguyên tắc cốt lõi (tuân thủ RFP Song Nhật AI-12)

1. **Truy vết nguồn gốc:** Mọi nhận định và số liệu tổng hợp đều truy được về văn bản gốc kèm vị trí trích đoạn (`evidence_span`).
2. **Đếm xác định bằng mã nguồn:** Số liệu thống kê do SQL/code tính toán trực tiếp; mô hình ngôn ngữ không tự sinh số liệu.
3. **Tách bạch đơn vị đếm:** Phân biệt rõ **Số phản hồi hợp lệ**, **Số vụ việc riêng biệt**, **Khách hàng định danh** và **Số nhãn cảm xúc theo khía cạnh**.
4. **Không quy đổi cảm xúc thành NPS/CSAT:** Chỉ số NPS chỉ tính từ trường điểm đánh giá khảo sát gốc.
5. **Tách biệt phản ánh và kết luận:** Phản ánh của khách hàng là tín hiệu cần xác minh, không tự động kết luận nguyên nhân hay lỗi.
6. **Cảnh báo ưu tiên theo luật:** Bộ quét từ khóa rủi ro/an toàn chạy độc lập, không bị tắt ngay cả khi mô hình phân loại có độ tự tin thấp.
7. **Con người kiểm duyệt (Human-in-the-Loop):** Nhân viên là người phê duyệt cuối cùng; hệ thống không tự động gửi thông báo cho khách hàng hay ghi đè dữ liệu vào CRM.

---

## Giao diện thực tế (Visual Showcase)

### 1. Trang giới thiệu Scrollytelling 3D & Trải nghiệm đăng nhập (Cập nhật mới)

| Trang chủ Scrollytelling 3D (`VocParticleField` 6 chương) | Trang đăng nhập Sáng/Tối (`LoginHumanVoiceCanvas` + Monogram `SN`) |
| :---: | :---: |
| ![Landing Page Scrollytelling 3D](docs/assets/01-landing-hero.png) | ![Login Page V5](docs/assets/02-login-human-voice.png) |

### 2. Hệ thống nhận diện `SN` & Kiến trúc 5 tầng 3D tương tác

| Architectural `SN` Monogram (`SongNhatLogo.tsx`) | Kiến trúc 5 tầng đồng bộ hạt 3D (`IsometricArchitectureVisual`) |
| :---: | :---: |
| ![Song Nhật SN Monogram](docs/assets/00-songnhat-logo-system.png) | ![5-Layer Scrollytelling](docs/assets/06-landing-5-layer-scrollytelling.png) |

### 3. Intelligence Workspace — Tổng quan (Light & Dark Mode + ECharts)

| Tổng quan Workspace (Light Mode) | Tổng quan Workspace (Dark Mode) |
| :---: | :---: |
| ![Overview Light Mode](docs/assets/03-workspace-overview-light.png) | ![Overview Dark Mode](docs/assets/04-workspace-overview-dark.png) |

### 4. Tra cứu phản hồi & Bằng chứng trích nguồn

<p align="center">
  <img src="docs/assets/05-feedback-explorer.png" alt="Tra cứu phản hồi khách hàng Song Nhật" width="92%" />
</p>

---

## Công nghệ sử dụng (Tech Stack)

| Tầng hệ thống | Công nghệ & Thư viện | Vai trò chính |
|---|---|---|
| **Frontend UI** | `React 19`, `TypeScript 5.7`, `Vite 6`, `Tailwind CSS 4` | Giao diện Public Website, Login và Intelligence Workspace chuẩn doanh nghiệp (Việt hóa 100%, Light/Dark Mode). |
| **Biểu đồ & Chuyển động** | `Apache ECharts 6`, `Motion`, `Lenis`, `HTML5 Canvas 3D`, `Lucide React` | Trực quan hóa dữ liệu tương tác, hệ hạt 3D `VocParticleField` biến hình đồng bộ 6 chương theo cuộn trang, sóng điện tử `LoginHumanVoiceCanvas` và kiến trúc 5 tầng Isometric. |
| **Backend API** | `Rust`, `Axum 0.7`, `Tokio`, `SQLx 0.8`, `HMAC-SHA256` | API Gateway hiệu năng cao, xác thực phiên làm việc, phân quyền RBAC 3 vai trò (`admin`, `reviewer`, `viewer`) và phục vụ static build. |
| **Cơ sở dữ liệu** | `PostgreSQL 16` | Lưu trữ phản hồi đã che PII, nhãn khía cạnh ABSA, hàng đợi kiểm duyệt, nhật ký kiểm toán và dữ liệu tổng hợp xác định. |
| **AI Core & NLP** | `Python 3.12`, `Flask` (`voc_ai_bridge`), `5_layer_core` | Pipeline xử lý 5 lớp, phân loại chủ đề & cảm xúc tiếng Việt (Hybrid Lexicon / PhoBERT / Ollama tùy chọn) và trợ lý truy vấn có trích nguồn. |
| **Hạ tầng triển khai** | `Docker`, `Docker Compose` | Đóng gói đồng bộ 3 dịch vụ: `db`, `ai-engine`, `backend`. |

---

## Sơ đồ kiến trúc hệ thống

### 1. Kiến trúc Full-Stack (Docker Compose)

```mermaid
flowchart LR
    User["Người dùng / Trình duyệt"] -->|"HTTP :8080"| Rust["Rust Axum Backend\n(Auth HMAC + RBAC + REST API)"]
    Rust -->|"Static Assets"| SPA["React 19 + ECharts\n(Public Site & Workspace)"]
    Rust -->|"SQLx"| PG[("PostgreSQL 16\nDữ liệu VoC & Audit Trail")]
    Rust -->|"HTTP :8001"| AI["Python AI Bridge\n(Flask + 5-Layer Core)"]
    AI -->|"Tùy chọn Local LLM"| Ollama["Ollama / PhoBERT Checkpoint"]
```

### 2. Kiến trúc xử lý dữ liệu 5 lớp (`5_layer_core`)

```mermaid
flowchart TD
    L0["0_ready_for_intake\nDữ liệu khảo sát, CSKH, trao đổi B2B"] --> L1["1_controlled_intake\nKiểm tra schema, tách câu, che PII, cách ly lỗi (Quarantine)"]
    L1 --> L2["2_nlp_classification\nPhân loại 6 chủ đề, cảm xúc khía cạnh (ABSA) & cờ ưu tiên"]
    L2 --> L3["3_measurement_service\nĐếm xác định tách đơn vị (phản hồi / vụ việc / khách hàng) & NPS"]
    L3 --> L4["4_insight_workspace\nTổng hợp báo cáo, trích dẫn ngược đến đoạn văn bản gốc"]
    L4 --> L5["5_human_review_governance\nNhân viên kiểm duyệt (Approve / Edit / Reject) & Audit Trail"]
```

---

## Tính năng chính trong Workspace

1. **Tổng quan (`overview`)**: Theo dõi 6 chỉ số tách bạch đơn vị (Số phản hồi hợp lệ, Số vụ việc riêng biệt, Khách hàng định danh, Số nhãn cảm xúc, Chờ nhân viên kiểm duyệt, Phản ánh cần ưu tiên), 4 biểu đồ ECharts tương tác, chủ đề nổi bật và NPS khảo sát gốc.
2. **Phản hồi khách hàng (`explorer`)**: Tìm kiếm theo từ khóa/mã bản ghi/chủ đề/cảm xúc và mở ngăn kéo chi tiết xem văn bản gốc đã che PII kèm vị trí trích đoạn bằng chứng.
3. **Chủ đề và cảm xúc (`themes`)**: Bảng phân tích chi tiết theo từng chủ đề, trạng thái các nhà cung cấp AI nội bộ/mở rộng và hộp kiểm thử trực tiếp câu phản hồi tiếng Việt.
4. **Kiểm duyệt kết quả AI (`review`)**: Hàng đợi kiểm duyệt dành cho nhân viên (`Phê duyệt`, `Sửa nhãn`, `Từ chối`) kèm lý do bắt buộc khi chỉnh sửa.
5. **Phản ánh cần ưu tiên (`priority`)**: Lọc riêng các phản hồi kích hoạt từ khóa rủi ro/an toàn/khiếu nại nghiêm trọng.
6. **Nhập liệu và xử lý lỗi (`intake`)**: Đối soát lô dữ liệu, kiểm định & nạp file CSV theo schema và theo dõi hàng đợi bản ghi lỗi.
7. **Báo cáo và xuất dữ liệu (`reports`)**: Quản lý bản nháp/phê duyệt báo cáo, xuất JSON/Markdown/CSV và sổ theo dõi hành động nội bộ.
8. **Quản trị và kiểm toán (`governance`)**: Danh mục quy tắc loại trừ, bộ phân loại chủ đề `taxonomy_v0.1` và nhật ký kiểm toán bất biến.
9. **Trợ lý phân tích AI (`copilot`)**: Hỏi đáp tiếng Việt nhiều lượt có trích dẫn nguồn, bảng phân tích sản phẩm & cảnh báo, và hồ sơ khách hàng 360°.

---

## Cấu trúc thư mục

```text
voc-insight-engine/
├── frontend/                   # React 19 + TypeScript + Tailwind 4 + ECharts + 3D Particle Canvas
│   ├── public/
│   │   ├── songnhat-logo.svg   # Vector Architectural SN Monogram & Favicon
│   │   └── showcase/           # Ảnh chụp màn hình Console thực tế cho Landing Showcase
│   ├── src/
│   │   ├── components/
│   │   │   ├── brand/          # SongNhatLogo.tsx (SN Monogram: obsidian / emerald / minimal)
│   │   │   ├── landing/        # VocParticleField, IsometricArchitectureVisual, LoginHumanVoiceCanvas, PublicNav
│   │   │   └── layout/         # Sidebar, Topbar, FilterBar
│   │   ├── locales/            # Bộ từ điển chuẩn hóa vi-VN (vi-VN.ts, vi-VN-workspace.ts)
│   │   └── views/              # Các trang Public (Landing Scrollytelling, Login V5) & 9 màn hình Workspace
├── rust_dashboard/             # Rust Axum Backend (auth HMAC-SHA256, RBAC, routes, models)
├── src/
│   ├── voc/                    # Validator schema, bộ đếm xác định & CLI Python
│   ├── voc_ai_bridge/          # Flask AI Bridge phục vụ endpoint phân tích cho Rust Backend
│   └── voc_app/                # Hybrid classifier, AI providers, Copilot & dịch vụ ứng dụng
├── 5_layer_core/               # Pipeline chuẩn 5 lớp từ Controlled Intake đến Governance
├── db/migrations/              # Khởi tạo schema PostgreSQL 16 (001_init.sql, 002_embeddings.sql)
├── configs/                    # Taxonomy v0.1, bộ từ khóa ưu tiên
├── docs/                       # Tài liệu kiến trúc, ma trận tuân thủ & tài nguyên hình ảnh (docs/assets/)
├── tests/                      # Unit test & regression test cho lõi Python
├── docker-compose.yml          # Cấu hình chạy trọn bộ db + ai-engine + backend
├── Dockerfile.python           # Image cho Python AI Bridge
└── Dockerfile.rust             # Multi-stage build Frontend (Node 22) + Backend (Rust 1.88)
```

---

## Hướng dẫn chạy bằng Docker

### Yêu cầu
- **Docker** và **Docker Compose** đã được cài đặt và đang chạy.

### Khởi chạy hệ thống

```bash
# 1. Tạo file cấu hình môi trường từ mẫu (tùy chọn chỉnh sửa nếu cần)
cp .env.example .env

# 2. Build và khởi động toàn bộ 3 service (PostgreSQL 16, Python AI Engine, Rust Backend + Frontend)
docker compose up -d --build
```

Lần khởi động đầu, `ai-engine` tự nạp 891 bản ghi pilot từ `5_layer_core` vào PostgreSQL nếu bảng `items` còn trống (đặt `VOC_SEED_DEMO=0` trong `.env` để tắt khi dùng dữ liệu thật). Muốn nạp lại thủ công: `docker compose exec ai-engine python scripts/sync_5layer_to_pg.py`.

Sau khi các container ở trạng thái `healthy` / `running`:
- **Ứng dụng Web (Public + Login + Workspace):** `http://127.0.0.1:8080/`
- **Python AI Engine:** `http://127.0.0.1:8001/` (chỉ mở trên máy local — service nội bộ, không có xác thực riêng)
- **PostgreSQL 16:** `127.0.0.1:5432` (user/pass/db mặc định: `voc` / `voc` / `voc_insight`)

### Tài khoản demo xác thực (`/api/auth/login`)
Hệ thống sử dụng xác thực qua API với 3 vai trò RBAC (`admin`, `reviewer`, `viewer`) và mật khẩu không rỗng ở môi trường demo (ví dụ `demo123`):
- **Quản trị viên (`admin`)**: Toàn quyền tra cứu, kiểm duyệt, nhập liệu, tạo/duyệt báo cáo.
- **Chuyên viên kiểm duyệt (`reviewer`)**: Tra cứu và kiểm duyệt kết quả AI.
- **Người xem (`viewer`)**: Xem tổng quan và báo cáo ở chế độ chỉ đọc.

### Chạy kiểm thử lõi Python (tùy chọn)

```bash
make test
make validate-sample
```

---

## Lộ trình phát triển & Đóng góp của nhóm (AI-12)

### Lộ trình 16 tuần

| Giai đoạn | Mục tiêu chính |
|---|---|
| **Tuần 1–2** | Discovery, G0 + G1 (schema, taxonomy v0.1, chính sách đếm xác định) |
| **Tuần 3–4** | Controlled Intake, baseline phân loại, truy vấn đếm xác định |
| **Tuần 5–6** | Aspect Sentiment (ABSA), cờ ưu tiên, Intelligence Workspace v1 |
| **Tuần 7–8** | Báo cáo trích dẫn nguồn, xác thực & RBAC, cổng kiểm soát G2 |
| **Tuần 9–12** | Vận hành quan sát 20 ngày làm việc, đánh giá độc lập, kiểm thử tải & bảo mật |
| **Tuần 13–14** | Hoàn thiện & xử lý lỗi, hồ sơ G3 |
| **Tuần 15–16** | Bàn giao, trình diễn tổng thể, G4 |

### Phân chia module trong nhóm

| Thành viên / Vai trò | Module phụ trách |
|---|---|
| **Backend + AI/NLP M1** | `src/voc/`, `5_layer_core/1_controlled_intake/`, `5_layer_core/3_measurement_service/` |
| **AI/NLP Eng M2 & M3** | `5_layer_core/2_nlp_classification/`, `5_layer_core/4_insight_workspace/`, `src/voc_app/ai_providers.py` |
| **Backend Eng (BE1 & BE2)** | `rust_dashboard/`, `src/voc_app/service.py`, `src/voc_ai_bridge/` |
| **Frontend & UI/UX Eng** | `frontend/` (Landing Page V4, Public Pages, Login Split-screen, Intelligence Workspace Remaster & Việt hóa) |
| **QA & Review Ops** | `5_layer_core/5_human_review_governance/`, `tests/`, kiểm thử giao diện Playwright & ma trận tuân thủ |

> Xem [CONTRIBUTING.md](CONTRIBUTING.md) để biết quy ước đặt tên nhánh, commit và quy trình review code của nhóm.
