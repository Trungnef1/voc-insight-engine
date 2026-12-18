import { useState } from "react";
import { ChevronDown, ChevronUp, RotateCcw, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { VI_WORKSPACE } from "@/locales/vi-VN-workspace";
import type { OverviewData } from "@/types/voc";

export interface FilterState {
  period: string;
  site: string;
  channel: string;
  product_id: string;
  theme_id: string;
  sentiment: string;
  q: string;
  page: number;
}

interface FilterBarProps {
  filters: FilterState;
  overview: OverviewData | null;
  onChange: (patch: Partial<FilterState>) => void;
  onRefresh: () => void;
  onReset: () => void;
}

export function FilterBar({ filters, overview, onChange, onRefresh, onReset }: FilterBarProps) {
  const [expanded, setExpanded] = useState(false);

  const selectCls =
    "rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-1.5 text-xs font-medium text-slate-800 outline-none transition hover:border-slate-300 focus:border-emerald-600 focus:bg-white focus:ring-2 focus:ring-emerald-500/20 dark:border-zinc-700/80 dark:bg-[#1B1F27] dark:text-zinc-100 dark:hover:border-zinc-600 dark:focus:border-emerald-400 dark:focus:bg-[#1B1F27]";

  const activeCount = [
    filters.period !== "all",
    filters.site !== "all",
    filters.channel !== "all",
    filters.product_id !== "all",
    filters.theme_id !== "all",
    filters.sentiment !== "all",
  ].filter(Boolean).length;

  return (
    <section
      aria-label={VI_WORKSPACE.filters.title}
      className="mb-5 rounded-xl border border-slate-200/80 bg-white px-4 py-3 dark:border-zinc-800/80 dark:bg-[#181B22]"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="flex items-center gap-1.5 text-xs font-semibold text-emerald-700 dark:text-emerald-400">
            <SlidersHorizontal className="h-3.5 w-3.5" />
            {VI_WORKSPACE.filters.title}
          </span>

          {activeCount > 0 && (
            <span className="inline-flex items-center rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300">
              Đang lọc ({activeCount})
            </span>
          )}

          <select
            aria-label={VI_WORKSPACE.filters.periodAria}
            value={filters.period}
            onChange={(e) => onChange({ period: e.target.value, page: 1 })}
            className={selectCls}
          >
            <option value="all">{VI_WORKSPACE.filters.allBatches}</option>
            <option value="2026-11">Tháng 11/2026</option>
          </select>
          <select
            aria-label={VI_WORKSPACE.filters.siteAria}
            value={filters.site}
            onChange={(e) => onChange({ site: e.target.value, page: 1 })}
            className={selectCls}
          >
            <option value="all">{VI_WORKSPACE.filters.allSites}</option>
            {(overview?.filter_options.sites || []).map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <select
            aria-label={VI_WORKSPACE.filters.channelAria}
            value={filters.channel}
            onChange={(e) => onChange({ channel: e.target.value, page: 1 })}
            className={selectCls}
          >
            <option value="all">{VI_WORKSPACE.filters.allChannels}</option>
            {(overview?.filter_options.channels || []).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-100 dark:text-zinc-300 dark:hover:bg-zinc-800"
          >
            Mở rộng
            {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="primary"
            onClick={onRefresh}
            className="rounded-lg border-emerald-600 bg-emerald-600 font-sans text-xs font-semibold normal-case tracking-normal text-white shadow-none hover:bg-emerald-700 dark:border-emerald-500 dark:bg-emerald-500 dark:text-zinc-950"
          >
            Áp dụng
          </Button>
          <Button
            onClick={onReset}
            disabled={activeCount === 0}
            className="rounded-lg font-sans text-xs font-medium normal-case tracking-normal shadow-none"
          >
            <RotateCcw className="h-3.5 w-3.5" /> {VI_WORKSPACE.filters.reset}
          </Button>
        </div>
      </div>

      {expanded && (
        <div className="mt-3 flex flex-wrap items-center gap-2.5 border-t border-slate-100 pt-3 dark:border-zinc-800/80">
          <select
            aria-label={VI_WORKSPACE.filters.productAria}
            value={filters.product_id}
            onChange={(e) => onChange({ product_id: e.target.value, page: 1 })}
            className={selectCls}
          >
            <option value="all">{VI_WORKSPACE.filters.allProducts}</option>
            {(overview?.filter_options.products || []).map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
          <select
            aria-label="Lọc theo chủ đề"
            value={filters.theme_id}
            onChange={(e) => onChange({ theme_id: e.target.value, page: 1 })}
            className={selectCls}
          >
            <option value="all">Tất cả chủ đề</option>
            {(overview?.theme_metrics || []).map((t) => (
              <option key={t.theme_id} value={t.theme_id}>
                {t.theme_label}
              </option>
            ))}
          </select>
          <select
            aria-label="Lọc theo cảm xúc"
            value={filters.sentiment}
            onChange={(e) => onChange({ sentiment: e.target.value, page: 1 })}
            className={selectCls}
          >
            <option value="all">Tất cả cảm xúc</option>
            <option value="positive">Tích cực</option>
            <option value="neutral">Trung tính</option>
            <option value="negative">Tiêu cực</option>
            <option value="mixed">Hỗn hợp</option>
          </select>
        </div>
      )}
    </section>
  );
}
