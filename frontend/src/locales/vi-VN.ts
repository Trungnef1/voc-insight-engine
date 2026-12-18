import type { RoleType, ViewType } from "@/types/voc";

export const VI_VN = {
  brand: {
    name: "SongNhat VoC",
    subtitle: "Hệ thống AI-12",
    telemetryPrefix: "GIÁM SÁT VOC",
  },
  nav: {
    overview: "Tổng quan",
    explorer: "Phản hồi khách hàng",
    themes: "Chủ đề và cảm xúc",
    review: "Kiểm duyệt kết quả AI",
    priority: "Phản ánh cần ưu tiên",
    intake: "Nhập liệu và xử lý lỗi",
    reports: "Báo cáo và xuất dữ liệu",
    governance: "Quản trị và kiểm toán",
    copilot: "Trợ lý phân tích AI",
  } satisfies Record<ViewType, string>,
  roles: {
    label: "Vai trò truy cập (RBAC)",
    admin: "Quản trị / Trưởng nhóm VoC",
    reviewer: "Chuyên viên kiểm duyệt",
    viewer: "Người xem giới hạn",
  },
  topbar: {
    liveBadge: "TRỰC TIẾP",
    batchPrefix: "Lô dữ liệu",
    refresh: "Làm mới",
    executiveReport: "Báo cáo điều hành",
    exportJson: "Xuất JSON",
    openExplorer: "Mở danh sách phản hồi",
    toggleTheme: "Chuyển giao diện Sáng / Tối",
    openMenu: "Mở menu điều hướng",
  },
  sidebar: {
    backToSite: "← Trang giới thiệu",
    signOut: "Đăng xuất",
    closeSidebar: "Đóng thanh điều hướng",
  },
  filters: {
    title: "Bộ lọc dữ liệu",
    allBatches: "Tất cả lô dữ liệu",
    allSites: "Tất cả địa điểm",
    allChannels: "Tất cả kênh",
    allProducts: "Tất cả sản phẩm",
    allThemes: "Tất cả chủ đề",
    allSentiments: "Tất cả cảm xúc",
    searchPlaceholder: "Tìm từ khóa, mã bản ghi, mã vụ việc...",
    apply: "Áp dụng",
    reset: "Đặt lại",
  },
  sentiments: {
    positive: "Tích cực",
    negative: "Tiêu cực",
    mixed: "Hỗn hợp",
    neutral: "Trung tính",
  } as Record<string, string>,
  stages: {
    draft: "Nháp (AI)",
    under_review: "Đang kiểm duyệt",
    approved: "Đã phê duyệt",
    reviewed: "Đã kiểm duyệt",
    rejected: "Đã từ chối",
    superseded: "Bản thay thế",
  } as Record<string, string>,
  common: {
    loading: "Đang tải dữ liệu...",
    loadError: "Lỗi tải dữ liệu",
    noData: "Không có dữ liệu phù hợp với bộ lọc hiện tại.",
    detail: "Chi tiết",
    close: "Đóng",
    copySuccess: "Đã sao chép",
    prevPage: "← Trang trước",
    nextPage: "Trang sau →",
    pageOf: (page: number, totalPages: number) => `Trang ${page} / ${totalPages}`,
    itemsUnit: "mục",
    casesUnit: "vụ việc",
    accountsUnit: "khách hàng",
  },
} as const;

export function formatNumberVi(n: number | string | null | undefined): string {
  if (n === null || n === undefined || n === "") return "—";
  const num = typeof n === "number" ? n : Number(n);
  if (Number.isNaN(num)) return String(n);
  return num.toLocaleString("vi-VN");
}

export function sentimentLabelVi(s: string): string {
  return VI_VN.sentiments[s] || s;
}

export function stageLabelVi(s: string): string {
  return VI_VN.stages[s] || s;
}
