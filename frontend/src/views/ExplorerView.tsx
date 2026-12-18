import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Eye,
  RefreshCw,
  Search,
  SearchX,
  Sparkles,
  X,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { FilterState } from "@/components/layout/FilterBar";
import { formatKw, sentVariant, THEME_LABELS } from "@/lib/api";
import { formatNumberVi, sentimentLabelVi } from "@/locales/vi-VN";
import { VI_WORKSPACE } from "@/locales/vi-VN-workspace";
import type { FeedbackItem, RoleType } from "@/types/voc";

interface ExplorerViewProps {
  priorityOnly: boolean;
  role: RoleType;
  filters: FilterState;
  data: { total: number; items: FeedbackItem[] };
  loading?: boolean;
  error?: string;
  onChangeFilter: (patch: Partial<FilterState>) => void;
  onSearch: () => void;
  onInspect: (recordId: string) => void;
  onEnqueueReview?: (recordId: string) => Promise<void> | void;
  onGoReview?: () => void;
}

const cardShell =
  "rounded-xl border border-slate-200/80 bg-white transition-colors dark:border-zinc-800/80 dark:bg-[#181B22]";

const pillBadge =
  "rounded-full px-2.5 py-0.5 font-sans text-[11px] font-medium normal-case tracking-normal";

function formatDateVi(raw: string): string {
  const s = String(raw || "").slice(0, 10);
  const parts = s.split("-");
  if (parts.length === 3) return `${parts[2]}/${parts[1]}/${parts[0]}`;
  return s || "Chưa rõ ngày";
}

function renderVerificationBadge(it: FeedbackItem) {
  if (it.label_stage === "reviewed" || it.label_stage === "approved") {
    return (
      <Badge variant="positive" className={`${pillBadge} gap-1`}>
        <CheckCircle2 className="h-3 w-3" />
        {VI_WORKSPACE.explorer.verifiedLabel}
      </Badge>
    );
  }
  if (it.label_stage === "rejected") {
    return (
      <Badge variant="negative" className={`${pillBadge} gap-1`}>
        <XCircle className="h-3 w-3" />
        Đã từ chối
      </Badge>
    );
  }
  return (
    <Badge variant="neutral" className={`${pillBadge} gap-1`}>
      <Sparkles className="h-3 w-3" />
      {VI_WORKSPACE.explorer.aiLabel}
    </Badge>
  );
}

export function ExplorerView({
  priorityOnly,
  role,
  filters,
  data,
  loading = false,
  error = "",
  onChangeFilter,
  onSearch,
  onInspect,
  onEnqueueReview,
  onGoReview,
}: ExplorerViewProps) {
  const items = data.items || [];
  const [selectedId, setSelectedId] = useState<string>("");
  const [enqueuingId, setEnqueuingId] = useState<string | null>(null);

  useEffect(() => {
    if (items.length > 0 && !items.some((i) => i.record_id === selectedId)) {
      setSelectedId(items[0].record_id);
    }
  }, [items, selectedId]);

  const selected = useMemo(
    () => items.find((i) => i.record_id === selectedId) || items[0] || null,
    [items, selectedId]
  );

  const pageSize = 20;
  const totalPages = Math.max(1, Math.ceil((data.total || 0) / pageSize));
  const selectCls =
    "rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-1.5 text-xs font-medium text-slate-800 outline-none transition focus:border-emerald-600 focus:bg-white focus:ring-2 focus:ring-emerald-500/20 dark:border-zinc-700/80 dark:bg-[#1B1F27] dark:text-zinc-100 dark:focus:border-emerald-400 dark:focus:bg-[#1B1F27]";

  return (
    <div className="space-y-4 animate-view-in">
      {/* Top Search & Quick Filter Bar */}
      <div className={`${cardShell} p-4`}>
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-zinc-100">
              {priorityOnly ? VI_WORKSPACE.explorer.priorityTitle : VI_WORKSPACE.explorer.title}
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
              Tìm thấy <strong className="text-slate-800 dark:text-zinc-200">{formatNumberVi(data.total || 0)}</strong> phản hồi hợp lệ · Vai trò: {VI_WORKSPACE.roles[role]}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative min-w-[220px] flex-1 sm:w-64">
              <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={filters.q}
                onChange={(e) => onChangeFilter({ q: e.target.value, page: 1 })}
                onKeyDown={(e) => {
                  if (e.key === "Enter") onSearch();
                }}
                placeholder="Tìm mã bản ghi, nội dung..."
                className="w-full rounded-lg border border-slate-200 bg-slate-50/70 py-1.5 pr-8 pl-8 text-xs text-slate-800 outline-none transition focus:border-emerald-600 focus:bg-white focus:ring-2 focus:ring-emerald-500/20 dark:border-zinc-700/80 dark:bg-[#1B1F27] dark:text-zinc-100 dark:focus:border-emerald-400 dark:focus:bg-[#1B1F27]"
              />
              {filters.q && (
                <button
                  type="button"
                  aria-label="Xóa từ khóa"
                  onClick={() => onChangeFilter({ q: "", page: 1 })}
                  className="absolute top-1/2 right-2.5 -translate-y-1/2 text-slate-400 hover:text-slate-700 dark:hover:text-zinc-200"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>

            <select
              aria-label="Lọc chủ đề"
              value={filters.theme_id}
              onChange={(e) => onChangeFilter({ theme_id: e.target.value, page: 1 })}
              className={selectCls}
            >
              <option value="all">Tất cả chủ đề</option>
              {Object.entries(THEME_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>

            <select
              aria-label="Lọc cảm xúc"
              value={filters.sentiment}
              onChange={(e) => onChangeFilter({ sentiment: e.target.value, page: 1 })}
              className={selectCls}
            >
              <option value="all">Tất cả cảm xúc</option>
              <option value="positive">Tích cực</option>
              <option value="neutral">Trung tính</option>
              <option value="mixed">Hỗn hợp</option>
              <option value="negative">Tiêu cực</option>
            </select>

            <Button
              variant="primary"
              onClick={onSearch}
              className="rounded-lg border-emerald-600 bg-emerald-600 font-sans text-xs font-semibold normal-case tracking-normal text-white shadow-none hover:bg-emerald-700 dark:border-emerald-500 dark:bg-emerald-500 dark:text-zinc-950"
            >
              Tìm kiếm
            </Button>
          </div>
        </div>
      </div>

      {/* Loading / Error / Empty */}
      {loading && items.length === 0 && (
        <div className={`${cardShell} flex items-center justify-center gap-2 p-12 text-sm text-slate-500 dark:text-zinc-400`}>
          <RefreshCw className="h-4 w-4 animate-spin" />
          Đang tải danh sách phản hồi...
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}

      {!loading && items.length === 0 && !error && (
        <div className={`${cardShell} flex flex-col items-center justify-center p-12 text-center`}>
          <SearchX className="h-8 w-8 text-slate-400" />
          <div className="mt-3 text-sm font-semibold text-slate-800 dark:text-zinc-200">
            Không có phản hồi phù hợp với bộ lọc hiện tại
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
            Thử thay đổi từ khóa hoặc đặt lại bộ lọc để xem thêm dữ liệu.
          </p>
        </div>
      )}

      {/* Master-Detail Split Layout */}
      {items.length > 0 && (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-12 xl:items-start">
          {/* Master Table (Left 7 cols) */}
          <div className={`${cardShell} overflow-hidden xl:col-span-7`}>
            <div className="max-h-[640px] overflow-x-auto overflow-y-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="sticky top-0 z-10 border-b border-slate-200 bg-slate-50/95 text-[11px] font-semibold text-slate-500 backdrop-blur-xs dark:border-zinc-800 dark:bg-[#1E222B]/95 dark:text-zinc-400">
                  <tr>
                    <th className="px-4 py-3">Mã &amp; Kênh</th>
                    <th className="px-4 py-3">Chủ đề chính</th>
                    <th className="px-4 py-3">Trích đoạn</th>
                    <th className="px-4 py-3 text-right">Trạng thái</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-zinc-800/70">
                  {items.map((it) => {
                    const isSelected = selected?.record_id === it.record_id;
                    const primaryAspect = it.aspects?.[0];
                    const rowCls = isSelected
                      ? "border-l-[3px] border-l-emerald-600 bg-emerald-50/95 shadow-[inset_0_1px_0_rgba(16,185,129,0.16),inset_0_-1px_0_rgba(16,185,129,0.16)] dark:border-l-emerald-400 dark:bg-emerald-500/18 dark:shadow-[inset_0_1px_0_rgba(52,211,153,0.22),inset_0_-1px_0_rgba(52,211,153,0.22)]"
                      : it.priority_flag
                        ? "border-l-[3px] border-l-rose-400/80 hover:border-l-rose-500 hover:bg-rose-50/70 dark:border-l-rose-500/70 dark:hover:border-l-rose-400 dark:hover:bg-rose-500/12"
                        : "border-l-[3px] border-l-transparent hover:border-l-emerald-400/80 hover:bg-slate-100/90 dark:hover:border-l-emerald-500/70 dark:hover:bg-zinc-800/75";
                    return (
                      <tr
                        key={it.record_id}
                        onClick={() => setSelectedId(it.record_id)}
                        className={`group cursor-pointer transition-all duration-150 active:bg-emerald-100/70 dark:active:bg-emerald-500/25 ${rowCls}`}
                      >
                        <td className="px-4 py-3 align-top">
                          <div
                            className={`font-semibold transition-colors ${
                              isSelected
                                ? "text-emerald-800 dark:text-emerald-300"
                                : "text-slate-900 group-hover:text-emerald-700 dark:text-zinc-100 dark:group-hover:text-emerald-300"
                            }`}
                          >
                            {it.record_id}
                          </div>
                          <div className="mt-0.5 text-[11px] text-slate-500 dark:text-zinc-400">
                            {it.channel} · {formatDateVi(it.event_time)}
                          </div>
                        </td>
                        <td className="px-4 py-3 align-top">
                          <div className="font-medium text-slate-800 dark:text-zinc-200">
                            {primaryAspect?.theme_label || "Chưa phân loại"}
                          </div>
                          {primaryAspect && (
                            <div className="mt-1 flex items-center gap-1.5">
                              <Badge variant={sentVariant(primaryAspect.sentiment)} className={pillBadge}>
                                {sentimentLabelVi(primaryAspect.sentiment)}
                              </Badge>
                              {it.priority_flag && (
                                <span className="inline-flex items-center gap-0.5 text-[11px] font-medium text-rose-600 dark:text-rose-400">
                                  <AlertTriangle className="h-3 w-3" /> Ưu tiên
                                </span>
                              )}
                            </div>
                          )}
                        </td>
                        <td className="max-w-[220px] px-4 py-3 align-top">
                          <p className="line-clamp-2 text-slate-600 dark:text-zinc-300">
                            {primaryAspect?.evidence_span || it.text_preview}
                          </p>
                        </td>
                        <td className="px-4 py-3 text-right align-top">
                          {renderVerificationBadge(it)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Pagination Footer */}
            <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs text-slate-500 dark:border-zinc-800 dark:text-zinc-400">
              <span>
                Trang <strong className="text-slate-800 dark:text-zinc-200">{filters.page}</strong> / {totalPages}
              </span>
              <div className="flex items-center gap-1.5">
                <Button
                  size="sm"
                  disabled={filters.page <= 1}
                  onClick={() => onChangeFilter({ page: Math.max(1, filters.page - 1) })}
                  className="rounded-lg font-sans text-xs normal-case shadow-none"
                >
                  <ChevronLeft className="h-3.5 w-3.5" /> Trước
                </Button>
                <Button
                  size="sm"
                  disabled={filters.page >= totalPages}
                  onClick={() => onChangeFilter({ page: Math.min(totalPages, filters.page + 1) })}
                  className="rounded-lg font-sans text-xs normal-case shadow-none"
                >
                  Sau <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          </div>

          {/* Detail Panel (Right 5 cols, Sticky on Desktop) */}
          {selected && (
            <aside
              key={selected.record_id}
              className={`${cardShell} animate-view-in space-y-4 border-emerald-200/80 p-5 shadow-xs xl:sticky xl:top-20 xl:col-span-5 dark:border-emerald-500/25`}
            >
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3 dark:border-zinc-800">
                <div>
                  <div className="text-base font-semibold text-slate-900 dark:text-zinc-100">
                    {selected.record_id}
                  </div>
                  <div className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
                    Vụ việc: {selected.case_id} · Sản phẩm: {selected.product_id || "—"} · {selected.site}
                  </div>
                </div>
                {renderVerificationBadge(selected)}
              </div>

              {selected.priority_flag && (
                <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700 dark:border-rose-500/30 dark:bg-rose-950/40 dark:text-rose-300">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>Cảnh báo ưu tiên: {formatKw(selected.priority_keywords)}</span>
                </div>
              )}

              <div>
                <div className="mb-1.5 text-xs font-semibold text-slate-500 dark:text-zinc-400">
                  Văn bản phản hồi (đã che thông tin cá nhân)
                </div>
                <p className="rounded-xl border border-slate-100 bg-slate-50/70 p-3.5 text-[14px] leading-relaxed text-slate-800 dark:border-zinc-800 dark:bg-[#13161D] dark:text-zinc-200">
                  {selected.text_preview || selected.aspects?.[0]?.evidence_span}
                </p>
              </div>

              <div>
                <div className="mb-2 text-xs font-semibold text-slate-500 dark:text-zinc-400">
                  Khía cạnh &amp; Độ tin cậy ({selected.aspects?.length || 0})
                </div>
                <div className="space-y-2">
                  {(selected.aspects || []).map((a, idx) => (
                    <div
                      key={idx}
                      className="rounded-lg border border-slate-100 bg-slate-50/50 p-3 text-xs dark:border-zinc-800 dark:bg-[#13161D]"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-800 dark:text-zinc-200">
                          {a.theme_label}
                        </span>
                        <div className="flex items-center gap-2">
                          <span className="text-[11px] text-slate-500 dark:text-zinc-400">
                            {Math.round((a.confidence || 0) * 100)}% tin cậy
                          </span>
                          <Badge variant={sentVariant(a.sentiment)} className={pillBadge}>
                            {sentimentLabelVi(a.sentiment)}
                          </Badge>
                        </div>
                      </div>
                      {a.evidence_span && (
                        <p className="mt-1.5 text-slate-600 dark:text-zinc-400">
                          &ldquo;{a.evidence_span}&rdquo;
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                <Button
                  variant="primary"
                  onClick={() => onInspect(selected.record_id)}
                  className="w-full rounded-lg border-emerald-600 bg-emerald-600 font-sans text-xs font-semibold normal-case tracking-normal text-white shadow-none hover:bg-emerald-700 dark:border-emerald-500 dark:bg-emerald-500 dark:text-zinc-950"
                >
                  <Eye className="h-3.5 w-3.5" />
                  Mở toàn bộ bằng chứng nguồn
                </Button>

                {role !== "viewer" && !selected.needs_review && onEnqueueReview && (
                  <Button
                    disabled={enqueuingId === selected.record_id}
                    onClick={async () => {
                      setEnqueuingId(selected.record_id);
                      try {
                        await onEnqueueReview(selected.record_id);
                      } finally {
                        setEnqueuingId(null);
                      }
                    }}
                    className="w-full rounded-lg border-amber-300 bg-amber-50/80 font-sans text-xs font-semibold normal-case tracking-normal text-amber-800 shadow-none hover:bg-amber-100 dark:border-amber-500/40 dark:bg-amber-500/12 dark:text-amber-300 dark:hover:bg-amber-500/20"
                  >
                    <Clock className="h-3.5 w-3.5" />
                    {enqueuingId === selected.record_id
                      ? "Đang đưa vào hàng đợi..."
                      : "Đưa vào hàng đợi kiểm duyệt (INS-08)"}
                  </Button>
                )}

                {role !== "viewer" && selected.needs_review && onGoReview && (
                  <Button
                    onClick={onGoReview}
                    className="w-full justify-between rounded-lg border-amber-200 bg-amber-50/50 font-sans text-xs font-medium normal-case tracking-normal text-amber-800 shadow-none hover:bg-amber-100/70 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300 dark:hover:bg-amber-500/20"
                  >
                    <span className="inline-flex items-center gap-1.5">
                      <Clock className="h-3.5 w-3.5" />
                      Đang nằm trong hàng đợi kiểm duyệt
                    </span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                )}
              </div>
            </aside>
          )}
        </div>
      )}
    </div>
  );
}
