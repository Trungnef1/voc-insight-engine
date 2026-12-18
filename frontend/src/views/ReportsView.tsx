import React, { useMemo, useState } from "react";
import { motion } from "motion/react";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  ClipboardList,
  Download,
  Eye,
  FileCheck2,
  FileText,
  Layers,
  Loader2,
  MessageSquareText,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EChartBox, type ChartSpec } from "@/components/EChartBox";
import { apiRequest, downloadAuthenticatedFile, sentVariant, THEME_LABELS } from "@/lib/api";
import { formatNumberVi, sentimentLabelVi, stageLabelVi } from "@/locales/vi-VN";
import { VI_WORKSPACE } from "@/locales/vi-VN-workspace";
import type { RoleType } from "@/types/voc";

interface ReportsViewProps {
  role: RoleType;
  reportsData: any;
  actionsList: any[];
  loading?: boolean;
  error?: string;
  onInspectRecord?: (recordId: string) => void;
  onReload: () => void;
  onToast: (msg: string) => void;
}

const cardShell =
  "rounded-xl border border-slate-200/80 bg-white transition-colors dark:border-zinc-800/80 dark:bg-[#181B22]";

const saasBtn =
  "rounded-lg font-sans text-xs font-medium normal-case tracking-normal shadow-none";

const pillBadge =
  "rounded-full px-2.5 py-0.5 font-sans text-[11px] font-medium normal-case tracking-normal";

function formatDateTimeVi(raw: string): string {
  const s = String(raw || "");
  const d = s.slice(0, 10).split("-");
  if (d.length === 3) {
    const t = s.slice(11, 16);
    return t ? `${d[2]}/${d[1]}/${d[0]} · ${t}` : `${d[2]}/${d[1]}/${d[0]}`;
  }
  return s || "—";
}

function actionStatusVi(status: string): { label: string; variant: "positive" | "mixed" | "neutral" } {
  if (status === "implemented") return { label: "Đã hoàn thành", variant: "positive" };
  if (status === "accepted") return { label: "Đã tiếp nhận", variant: "mixed" };
  if (status === "proposed") return { label: "Đề xuất mới", variant: "neutral" };
  return { label: status, variant: "neutral" };
}

export function ReportsView({
  role,
  reportsData,
  actionsList,
  loading = false,
  error = "",
  onInspectRecord,
  onReload,
  onToast,
}: ReportsViewProps) {
  const [statusFilter, setStatusFilter] = useState<"all" | "approved" | "draft" | "superseded">("all");
  const [reportQuery, setReportQuery] = useState("");
  const [claimQuery, setClaimQuery] = useState("");
  const [actionFilter, setActionFilter] = useState<"all" | "proposed" | "accepted" | "implemented">("all");

  const [generating, setGenerating] = useState(false);
  const [approvingId, setApprovingId] = useState<string | null>(null);
  const [addingAction, setAddingAction] = useState(false);
  const [updatingActionId, setUpdatingActionId] = useState<string | null>(null);

  const [actTheme, setActTheme] = useState("product_quality");
  const [actProposal, setActProposal] = useState("");
  const [actOwner, setActOwner] = useState("Service_Lead");
  const [actEvId, setActEvId] = useState("REC_CORR_00005");

  const isReadOnly = role === "viewer";

  const bundle = reportsData?.latest_bundle || null;
  const bundleUnits = bundle?.units || {};
  const bundleNps = bundle?.survey_nps || {};
  const bundleClaims: any[] = bundle?.claims || [];
  const allReports: any[] = reportsData?.reports || [];

  const approvedCount = allReports.filter((r) => r.status === "approved").length;
  const draftCount = allReports.filter((r) => r.status === "draft").length;
  const supersededCount = allReports.filter((r) => r.status === "superseded").length;

  const filteredClaims = useMemo(() => {
    const q = claimQuery.trim().toLowerCase();
    if (!q) return bundleClaims;
    return bundleClaims.filter(
      (c) =>
        String(c.statement || "").toLowerCase().includes(q) ||
        String(c.claim_id || "").toLowerCase().includes(q)
    );
  }, [bundleClaims, claimQuery]);

  const filteredReports = useMemo(() => {
    const q = reportQuery.trim().toLowerCase();
    return allReports.filter((r) => {
      if (statusFilter !== "all" && r.status !== statusFilter) return false;
      if (!q) return true;
      return (
        String(r.report_id || "").toLowerCase().includes(q) ||
        String(r.named_owner || "").toLowerCase().includes(q) ||
        String(r.snapshot_id || "").toLowerCase().includes(q)
      );
    });
  }, [allReports, statusFilter, reportQuery]);

  const filteredActions = useMemo(() => {
    if (actionFilter === "all") return actionsList;
    return actionsList.filter((a) => a.status === actionFilter);
  }, [actionsList, actionFilter]);

  const npsChartSpec: ChartSpec | null = bundleNps?.available
    ? {
        type: "pie",
        title: "Phân bổ khảo sát NPS",
        labels: ["Ủng hộ", "Trung lập", "Không hài lòng"],
        series: [
          {
            name: "Lượt đánh giá",
            data: [
              Number(bundleNps.promoters || 0),
              Number(bundleNps.passives || 0),
              Number(bundleNps.detractors || 0),
            ],
          },
        ],
      }
    : null;

  const governanceChartSpec: ChartSpec = {
    type: "bar",
    title: "Tổng hợp báo cáo & hành động",
    labels: ["Báo cáo duyệt", "Báo cáo nháp", "Báo cáo thay thế", "Hành động xong", "Hành động mở"],
    series: [
      {
        name: "Số lượng",
        color: "#10B981",
        data: [
          approvedCount,
          draftCount,
          supersededCount,
          actionsList.filter((a) => a.status === "implemented").length,
          actionsList.filter((a) => a.status !== "implemented").length,
        ],
      },
    ],
  };

  const npsScoreColor = !bundleNps?.available
    ? "text-slate-900 dark:text-zinc-50"
    : Number(bundleNps.nps_score) >= 30
    ? "text-emerald-700 dark:text-emerald-400"
    : Number(bundleNps.nps_score) >= 0
    ? "text-amber-700 dark:text-amber-300"
    : "text-rose-700 dark:text-rose-400";

  const ctrlCls =
    "rounded-lg border border-slate-200 bg-slate-50/80 px-3 py-1.5 text-xs font-medium text-slate-800 outline-none transition focus:border-emerald-600 focus:bg-white focus:ring-2 focus:ring-emerald-500/20 dark:border-zinc-700/90 dark:bg-zinc-900 dark:text-zinc-100 dark:focus:border-emerald-400 dark:focus:bg-zinc-900";

  if (loading && !reportsData) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-24 animate-pulse rounded-xl bg-slate-200/70 dark:bg-zinc-800" />
          ))}
        </div>
        <div className="h-64 animate-pulse rounded-xl bg-slate-200/70 dark:bg-zinc-800" />
      </div>
    );
  }

  if (error && !reportsData) {
    return (
      <div className={`${cardShell} flex flex-wrap items-center justify-between gap-3 border-rose-200 bg-rose-50/80 p-5 text-xs text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300`}>
        <span>Không thể tải dữ liệu báo cáo: {error}</span>
        <Button size="sm" onClick={onReload} className={saasBtn}>
          <RefreshCw className="h-3.5 w-3.5" /> Thử lại
        </Button>
      </div>
    );
  }

  const handleGenerateReport = async () => {
    if (isReadOnly) return;
    setGenerating(true);
    try {
      await apiRequest("/api/reports/generate", role, { method: "POST" });
      onToast(VI_WORKSPACE.app.createdDraftReport);
      onReload();
    } catch (e: any) {
      onToast(`Lỗi: ${e.message}`);
    } finally {
      setGenerating(false);
    }
  };

  const handleApproveReport = async (reportId: string) => {
    if (isReadOnly) return;
    setApprovingId(reportId);
    try {
      await apiRequest(`/api/reports/${reportId}/transition`, role, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: "approved", named_owner: "VoC_Lead_SongNhat", reason: "Approved" }),
      });
      onToast(VI_WORKSPACE.app.approvedReport(reportId));
      onReload();
    } catch (e: any) {
      onToast(`Lỗi: ${e.message}`);
    } finally {
      setApprovingId(null);
    }
  };

  const handleAddAction = async () => {
    if (isReadOnly) return;
    if (!actProposal.trim()) {
      onToast("Vui lòng nhập nội dung đề xuất hành động.");
      return;
    }
    setAddingAction(true);
    try {
      await apiRequest("/api/actions", role, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          theme_id: actTheme,
          proposal: actProposal.trim(),
          owner: actOwner.trim() || "Service_Lead",
          evidence_record_id: actEvId.trim(),
        }),
      });
      setActProposal("");
      onToast(VI_WORKSPACE.app.addedAction);
      onReload();
    } catch (e: any) {
      onToast(`Lỗi: ${e.message}`);
    } finally {
      setAddingAction(false);
    }
  };

  const handleUpdateAction = async (actionId: string, decision: "accepted" | "implemented") => {
    if (isReadOnly) return;
    setUpdatingActionId(actionId);
    try {
      await apiRequest(`/api/actions/${actionId}`, role, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision }),
      });
      onToast(VI_WORKSPACE.app.updatedAction);
      onReload();
    } catch (e: any) {
      onToast(`Lỗi: ${e.message}`);
    } finally {
      setUpdatingActionId(null);
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
      className="space-y-5"
    >
      {/* Executive Header & Export Bar */}
      <div className={`${cardShell} flex flex-col justify-between gap-4 bg-gradient-to-r from-emerald-50/75 via-white to-white p-5 lg:flex-row lg:items-center dark:from-emerald-950/30 dark:via-[#0E1117] dark:to-[#0E1117]`}>
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-display text-base font-bold text-slate-900 dark:text-zinc-50">
              Tóm tắt điều hành &amp; Xuất báo cáo
            </h2>
            {bundle?.report_id && (
              <Badge
                variant={bundle.status === "approved" ? "positive" : "mixed"}
                className={pillBadge}
              >
                {bundle.report_id} · {stageLabelVi(bundle.status)}
              </Badge>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-600 dark:text-zinc-400">
            Mỗi nhận định trong báo cáo đều gắn liên kết đến văn bản gốc đã che thông tin cá nhân.
            {bundle?.snapshot_id ? ` Phiên bản dữ liệu: ${bundle.snapshot_id}.` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-emerald-500/40 hover:bg-emerald-50/40 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200"
            onClick={() => {
              downloadAuthenticatedFile("/api/reports/export?format=pdf", role, "songnhat_voc_report.pdf").catch((e) =>
                onToast(`Lỗi xuất PDF: ${e.message}`)
              );
            }}
          >
            <Download className="h-3.5 w-3.5" /> PDF
          </button>
          <button
            type="button"
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-emerald-500/40 hover:bg-emerald-50/40 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200"
            onClick={() => {
              downloadAuthenticatedFile("/api/reports/export?format=md", role, "songnhat_voc_report.md").catch((e) =>
                onToast(`Lỗi xuất Markdown: ${e.message}`)
              );
            }}
          >
            <Download className="h-3.5 w-3.5" /> Markdown
          </button>
          <button
            type="button"
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-emerald-500/40 hover:bg-emerald-50/40 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200"
            onClick={() => {
              downloadAuthenticatedFile("/api/reports/export?format=csv", role, "songnhat_voc_claims.csv").catch((e) =>
                onToast(`Lỗi xuất CSV: ${e.message}`)
              );
            }}
          >
            <Download className="h-3.5 w-3.5" /> CSV
          </button>
          <button
            type="button"
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-emerald-500/40 hover:bg-emerald-50/40 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200"
            onClick={() => {
              downloadAuthenticatedFile("/api/reports/export?format=json", role, "songnhat_voc_report.json").catch((e) =>
                onToast(`Lỗi xuất JSON: ${e.message}`)
              );
            }}
          >
            <Download className="h-3.5 w-3.5" /> JSON
          </button>
          <Button
            variant="primary"
            size="sm"
            disabled={isReadOnly || generating}
            onClick={handleGenerateReport}
            className={`${saasBtn} border-emerald-600 bg-emerald-600 font-semibold text-white hover:bg-emerald-700 dark:border-emerald-500 dark:bg-emerald-500 dark:text-zinc-950`}
          >
            {generating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            {generating ? "Đang tổng hợp..." : "Tạo báo cáo mới"}
          </Button>
        </div>
      </div>

      {isReadOnly && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50/80 px-4 py-2.5 text-xs text-amber-800 dark:border-amber-800/60 dark:bg-amber-950/30 dark:text-amber-300">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>Vai trò người xem chỉ được phép xem và xuất báo cáo, không thể tạo mới, phê duyệt hoặc thêm hành động.</span>
        </div>
      )}

      {/* 4 Executive KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className={`${cardShell} p-4`}>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-600 dark:text-zinc-300">Phản hồi trong báo cáo</span>
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-400">
              <MessageSquareText className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 font-display text-2xl font-bold tabular-nums text-slate-900 dark:text-zinc-50">
            {formatNumberVi(Number(bundleUnits.item_count || 0))}
          </div>
          <div className="mt-1 text-[11.5px] font-medium text-emerald-700 dark:text-emerald-400">
            Đã kiểm duyệt: {Number(bundleUnits.reviewed_coverage_pct || 0)}%
          </div>
        </div>

        <div className={`${cardShell} p-4`}>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-600 dark:text-zinc-300">Vụ việc &amp; Khách hàng</span>
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-50 text-sky-600 dark:bg-sky-500/15 dark:text-sky-400">
              <Layers className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 font-display text-2xl font-bold tabular-nums text-slate-900 dark:text-zinc-50">
            {formatNumberVi(Number(bundleUnits.known_case_count || 0))}
          </div>
          <div className="mt-1 text-[11.5px] text-slate-500 dark:text-zinc-400">
            {formatNumberVi(Number(bundleUnits.known_customer_count || 0))} khách hàng định danh
          </div>
        </div>

        <div className={`${cardShell} border-rose-200/80 p-4 dark:border-rose-500/30`}>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-600 dark:text-zinc-300">Phản ánh ưu tiên</span>
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-rose-50 text-rose-600 dark:bg-rose-500/15 dark:text-rose-400">
              <AlertTriangle className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 font-display text-2xl font-bold tabular-nums text-rose-700 dark:text-rose-400">
            {formatNumberVi(Number(bundleUnits.priority_flagged_items || 0))}
          </div>
          <div className="mt-1 text-[11.5px] text-rose-700 dark:text-rose-400">
            Chờ kiểm duyệt: {formatNumberVi(Number(bundleUnits.needs_review_items || 0))}
          </div>
        </div>

        <div className={`${cardShell} p-4`}>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-600 dark:text-zinc-300">Chỉ số NPS khảo sát</span>
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-50 text-amber-600 dark:bg-amber-500/15 dark:text-amber-400">
              <TrendingUp className="h-4 w-4" />
            </span>
          </div>
          <div className={`mt-2 font-display text-2xl font-bold tabular-nums ${npsScoreColor}`}>
            {bundleNps?.available ? bundleNps.nps_score : "Chưa có"}
          </div>
          <div className="mt-1 text-[11.5px] text-slate-500 dark:text-zinc-400">
            {formatNumberVi(Number(bundleNps?.valid_responses || 0))} lượt đánh giá khảo sát
          </div>
        </div>
      </div>

      {/* 2 ECharts Panels */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <section className={`${cardShell} lg:col-span-5`}>
          <div className="border-b border-slate-100 px-5 py-4 dark:border-zinc-800/80">
            <h3 className="flex items-center gap-2 font-display text-sm font-bold text-slate-900 dark:text-zinc-50">
              <TrendingUp className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              Phân bổ điểm NPS khảo sát
            </h3>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
              Tính trực tiếp từ trường điểm đánh giá gốc của khách hàng.
            </p>
          </div>
          <div className="p-4">
            {npsChartSpec ? (
              <EChartBox spec={npsChartSpec} height={220} />
            ) : (
              <div className="py-16 text-center text-xs text-slate-400">
                Chưa có dữ liệu khảo sát NPS trong lô báo cáo này.
              </div>
            )}
          </div>
        </section>

        <section className={`${cardShell} lg:col-span-7`}>
          <div className="border-b border-slate-100 px-5 py-4 dark:border-zinc-800/80">
            <h3 className="flex items-center gap-2 font-display text-sm font-bold text-slate-900 dark:text-zinc-50">
              <BarChart3 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              Tình trạng sổ báo cáo &amp; Hành động cải tiến
            </h3>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
              Tổng hợp trực tiếp từ {formatNumberVi(allReports.length)} báo cáo và {formatNumberVi(actionsList.length)} hành động nội bộ.
            </p>
          </div>
          <div className="p-4">
            <EChartBox spec={governanceChartSpec} height={220} />
          </div>
        </section>
      </div>

      {/* Claims & Source-Cited Evidence */}
      <section className={cardShell}>
        <div className="flex flex-col justify-between gap-3 border-b border-slate-100 p-5 sm:flex-row sm:items-center dark:border-zinc-800/80">
          <div>
            <h3 className="font-display text-sm font-bold text-slate-900 dark:text-zinc-50">
              Nhận định tổng hợp &amp; Bằng chứng nguồn ({formatNumberVi(filteredClaims.length)})
            </h3>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
              Mỗi nhận định đi kèm các trích đoạn thực tế; nhấp &ldquo;Xem gốc&rdquo; để mở chi tiết văn bản.
            </p>
          </div>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              aria-label="Tìm nhận định trong báo cáo"
              value={claimQuery}
              onChange={(e) => setClaimQuery(e.target.value)}
              placeholder="Lọc theo chủ đề hoặc mã nhận định..."
              className={`${ctrlCls} w-full pl-8 sm:w-64`}
            />
          </div>
        </div>

        {filteredClaims.length === 0 ? (
          <div className="py-10 text-center text-xs text-slate-400">
            Không có nhận định nào phù hợp với từ khóa tìm kiếm.
          </div>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-zinc-800/80">
            {filteredClaims.map((c: any) => (
              <div key={c.claim_id} className="space-y-3 p-5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <span className="inline-block rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
                      {c.claim_id}
                    </span>
                    <p className="text-xs font-medium leading-relaxed text-slate-800 dark:text-zinc-100">
                      {c.statement}
                    </p>
                  </div>
                </div>

                {(c.evidence_links || []).length > 0 && (
                  <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2 lg:grid-cols-3">
                    {(c.evidence_links || []).slice(0, 6).map((ev: any, idx: number) => (
                      <div
                        key={`${ev.record_id}-${idx}`}
                        className="flex flex-col justify-between gap-2 rounded-xl border border-slate-200/80 bg-slate-50/60 p-3 text-xs dark:border-zinc-800 dark:bg-zinc-900/50"
                      >
                        <div>
                          <div className="flex flex-wrap items-center justify-between gap-1.5">
                            <span className="font-semibold text-emerald-700 dark:text-emerald-400">
                              {ev.record_id}
                            </span>
                            {ev.sentiment && (
                              <Badge variant={sentVariant(ev.sentiment)} className={pillBadge}>
                                {sentimentLabelVi(ev.sentiment)}
                              </Badge>
                            )}
                          </div>
                          <div className="mt-0.5 text-[11px] text-slate-500 dark:text-zinc-400">
                            {ev.channel || "—"} {ev.case_id ? `· ${ev.case_id}` : ""}
                          </div>
                          <p className="mt-1.5 line-clamp-2 text-[11.5px] leading-relaxed text-slate-600 dark:text-zinc-300">
                            &ldquo;{ev.evidence_span}&rdquo;
                          </p>
                        </div>
                        {onInspectRecord && ev.record_id && (
                          <Button
                            size="sm"
                            onClick={() => onInspectRecord(ev.record_id)}
                            className={`w-fit ${saasBtn}`}
                          >
                            <Eye className="h-3 w-3" /> Xem gốc
                          </Button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Report Registry */}
      <section className={cardShell}>
        <div className="flex flex-col justify-between gap-3 border-b border-slate-100 p-5 lg:flex-row lg:items-center dark:border-zinc-800/80">
          <div>
            <h3 className="font-display text-sm font-bold text-slate-900 dark:text-zinc-50">
              {VI_WORKSPACE.reports.registryTitle}
            </h3>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
              Phê duyệt yêu cầu người phụ trách định danh; bản báo cáo cũ tự động chuyển trạng thái thay thế khi nhãn thay đổi.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              aria-label="Tìm mã báo cáo"
              value={reportQuery}
              onChange={(e) => setReportQuery(e.target.value)}
              placeholder="Tìm mã báo cáo, người duyệt..."
              className={`${ctrlCls} w-44`}
            />
            <select
              aria-label="Lọc trạng thái báo cáo"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as any)}
              className={ctrlCls}
            >
              <option value="all">Tất cả trạng thái</option>
              <option value="approved">Đã phê duyệt</option>
              <option value="draft">Bản nháp</option>
              <option value="superseded">Bản thay thế</option>
            </select>
          </div>
        </div>

        {filteredReports.length === 0 ? (
          <div className="py-10 text-center text-xs text-slate-400">{VI_WORKSPACE.reports.emptyReports}</div>
        ) : (
          <>
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full border-collapse text-xs">
                <thead>
                  <tr className="border-b border-slate-200/80 bg-slate-50/80 text-left text-[11px] font-semibold text-slate-500 dark:border-zinc-800 dark:bg-zinc-900/50 dark:text-zinc-400">
                    <th className="px-4 py-3">{VI_WORKSPACE.reports.colReportId}</th>
                    <th className="px-4 py-3">{VI_WORKSPACE.reports.colSnapshot}</th>
                    <th className="px-4 py-3">{VI_WORKSPACE.reports.colStatus}</th>
                    <th className="px-4 py-3">{VI_WORKSPACE.reports.colOwner}</th>
                    <th className="px-4 py-3">Cập nhật</th>
                    <th className="px-4 py-3 text-right">{VI_WORKSPACE.reports.colAction}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-zinc-800/70">
                  {filteredReports.map((r: any) => {
                    const isApproved = r.status === "approved";
                    return (
                      <tr key={r.report_id} className="hover:bg-slate-50/60 dark:hover:bg-zinc-900/40">
                        <td className="px-4 py-3 font-semibold text-slate-900 dark:text-zinc-100">{r.report_id}</td>
                        <td className="px-4 py-3 text-slate-600 dark:text-zinc-300">{r.snapshot_id}</td>
                        <td className="px-4 py-3">
                          <Badge
                            variant={isApproved ? "positive" : r.status === "superseded" ? "neutral" : "mixed"}
                            className={pillBadge}
                          >
                            {stageLabelVi(r.status)}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 text-slate-700 dark:text-zinc-300">{r.named_owner || "—"}</td>
                        <td className="px-4 py-3 tabular-nums text-slate-500 dark:text-zinc-400">
                          {formatDateTimeVi(r.updated_at)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Button
                            variant="ok"
                            size="sm"
                            disabled={isReadOnly || isApproved || approvingId === r.report_id}
                            onClick={() => handleApproveReport(r.report_id)}
                            className={saasBtn}
                          >
                            {approvingId === r.report_id ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <FileCheck2 className="h-3.5 w-3.5" />
                            )}
                            {isApproved ? "Đã duyệt" : VI_WORKSPACE.reports.approveBtn}
                          </Button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="divide-y divide-slate-100 md:hidden dark:divide-zinc-800/80">
              {filteredReports.map((r: any) => {
                const isApproved = r.status === "approved";
                return (
                  <div key={r.report_id} className="space-y-2 p-4 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900 dark:text-zinc-100">{r.report_id}</span>
                      <Badge
                        variant={isApproved ? "positive" : r.status === "superseded" ? "neutral" : "mixed"}
                        className={pillBadge}
                      >
                        {stageLabelVi(r.status)}
                      </Badge>
                    </div>
                    <div className="text-[11px] text-slate-500 dark:text-zinc-400">
                      {r.snapshot_id} · {r.named_owner || "Chưa gán"} · {formatDateTimeVi(r.updated_at)}
                    </div>
                    <Button
                      variant="ok"
                      size="sm"
                      disabled={isReadOnly || isApproved || approvingId === r.report_id}
                      onClick={() => handleApproveReport(r.report_id)}
                      className={`w-full ${saasBtn}`}
                    >
                      {isApproved ? "Đã duyệt" : VI_WORKSPACE.reports.approveBtn}
                    </Button>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </section>

      {/* Internal Action Register */}
      <section className={cardShell}>
        <div className="flex flex-col justify-between gap-3 border-b border-slate-100 p-5 sm:flex-row sm:items-center dark:border-zinc-800/80">
          <div>
            <h3 className="flex items-center gap-2 font-display text-sm font-bold text-slate-900 dark:text-zinc-50">
              <ClipboardList className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              {VI_WORKSPACE.reports.actionsTitle}
            </h3>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
              Đề xuất cải tiến nội bộ gắn bằng chứng nguồn — không ghi ngược vào hệ thống CRM.
            </p>
          </div>
          <select
            aria-label="Lọc trạng thái hành động"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value as any)}
            className={ctrlCls}
          >
            <option value="all">Tất cả hành động</option>
            <option value="proposed">Đề xuất mới</option>
            <option value="accepted">Đã tiếp nhận</option>
            <option value="implemented">Đã hoàn thành</option>
          </select>
        </div>

        <div className="space-y-4 p-5">
          <div className="grid grid-cols-1 gap-2.5 lg:grid-cols-12">
            <select
              aria-label="Chủ đề hành động"
              value={actTheme}
              onChange={(e) => setActTheme(e.target.value)}
              className={`${ctrlCls} lg:col-span-3`}
            >
              {Object.entries(THEME_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <input
              value={actProposal}
              onChange={(e) => setActProposal(e.target.value)}
              placeholder="Mô tả đề xuất hành động nội bộ..."
              className={`${ctrlCls} lg:col-span-4`}
            />
            <input
              value={actOwner}
              onChange={(e) => setActOwner(e.target.value)}
              placeholder="Bộ phận phụ trách"
              className={`${ctrlCls} lg:col-span-2`}
            />
            <input
              value={actEvId}
              onChange={(e) => setActEvId(e.target.value)}
              placeholder="Mã bằng chứng"
              className={`${ctrlCls} lg:col-span-2`}
            />
            <Button
              variant="primary"
              size="sm"
              disabled={isReadOnly || addingAction}
              onClick={handleAddAction}
              className={`${saasBtn} border-emerald-600 bg-emerald-600 font-semibold text-white hover:bg-emerald-700 lg:col-span-1 dark:border-emerald-500 dark:bg-emerald-500 dark:text-zinc-950`}
            >
              {addingAction ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Thêm"}
            </Button>
          </div>

          {filteredActions.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400">{VI_WORKSPACE.reports.emptyActions}</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-xs">
                <thead>
                  <tr className="border-b border-slate-200/80 bg-slate-50/80 text-left text-[11px] font-semibold text-slate-500 dark:border-zinc-800 dark:bg-zinc-900/50 dark:text-zinc-400">
                    <th className="px-4 py-3">Mã</th>
                    <th className="px-4 py-3">Đề xuất hành động</th>
                    <th className="px-4 py-3">Phụ trách</th>
                    <th className="px-4 py-3">Trạng thái</th>
                    <th className="px-4 py-3 text-right">Cập nhật</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-zinc-800/70">
                  {filteredActions.map((a) => {
                    const st = actionStatusVi(a.status);
                    const busy = updatingActionId === a.action_id;
                    return (
                      <tr key={a.action_id} className="hover:bg-slate-50/60 dark:hover:bg-zinc-900/40">
                        <td className="px-4 py-3 font-semibold text-slate-900 dark:text-zinc-100">{a.action_id}</td>
                        <td className="px-4 py-3 text-slate-700 dark:text-zinc-300">{a.title || a.proposal}</td>
                        <td className="px-4 py-3 text-slate-600 dark:text-zinc-300">{a.owner}</td>
                        <td className="px-4 py-3">
                          <Badge variant={st.variant} className={pillBadge}>
                            {st.label}
                          </Badge>
                        </td>
                        <td className="space-x-1.5 px-4 py-3 text-right whitespace-nowrap">
                          <Button
                            size="sm"
                            disabled={isReadOnly || busy || a.status === "accepted" || a.status === "implemented"}
                            onClick={() => handleUpdateAction(a.action_id, "accepted")}
                            className={saasBtn}
                          >
                            Tiếp nhận
                          </Button>
                          <Button
                            variant="ok"
                            size="sm"
                            disabled={isReadOnly || busy || a.status === "implemented"}
                            onClick={() => handleUpdateAction(a.action_id, "implemented")}
                            className={saasBtn}
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Hoàn thành
                          </Button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </motion.div>
  );
}
