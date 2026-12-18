import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Bot,
  CalendarClock,
  CheckCircle2,
  Clock,
  FileBarChart2,
  FolderOpen,
  Layers,
  Lock,
  MessageSquareText,
  ShieldCheck,
  Sparkles,
  Tags,
  TrendingUp,
  Upload,
  Users,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  OverviewChannelBarChart,
  OverviewSentimentDonut,
  OverviewStackedSentimentChart,
  OverviewTrendChart,
} from "@/components/OverviewECharts";
import { formatNumberVi } from "@/locales/vi-VN";
import { VI_WORKSPACE } from "@/locales/vi-VN-workspace";
import type { OverviewData, RoleType } from "@/types/voc";

interface OverviewViewProps {
  overview: OverviewData;
  role?: RoleType;
  dark: boolean;
  onSelectTheme: (themeId: string) => void;
  onGoExplorer: () => void;
  onGoReview?: () => void;
  onGoPriority?: () => void;
  onGoIntake?: () => void;
  onGoReports?: () => void;
  onGoGovernance?: () => void;
  onGoCopilot?: () => void;
}

const cardShell =
  "ws-card rounded-xl border border-slate-200/80 bg-white transition-colors dark:border-zinc-800/80 dark:bg-[#181B22]";

type MeasurementTab = "dated_activity" | "new_cohorts" | "open_issues";

export function OverviewView({
  overview,
  role = "admin",
  dark,
  onSelectTheme,
  onGoExplorer,
  onGoReview,
  onGoPriority,
  onGoIntake,
  onGoReports,
  onGoGovernance,
  onGoCopilot,
}: OverviewViewProps) {
  const [measureTab, setMeasureTab] = useState<MeasurementTab>("dated_activity");

  const nps = overview.survey_nps;
  const totalNps = Math.max(1, nps.valid_responses || 0);
  const sentimentMap = overview.sentiment_overview || {};
  const totalSentimentLabels =
    (sentimentMap.positive || 0) +
    (sentimentMap.neutral || 0) +
    (sentimentMap.mixed || 0) +
    (sentimentMap.negative || 0);
  const positiveSharePct =
    totalSentimentLabels > 0
      ? Number((((sentimentMap.positive || 0) / totalSentimentLabels) * 100).toFixed(1))
      : 0;
  const negativeSharePct =
    totalSentimentLabels > 0
      ? Number((((sentimentMap.negative || 0) / totalSentimentLabels) * 100).toFixed(1))
      : 0;

  const reviewCoveragePct = Math.min(
    100,
    Math.max(0, Number(overview.units.reviewed_coverage_pct || 0))
  );

  const periodCmp = overview.period_comparison;
  const measurement = overview.measurement_views;
  const disclosure = overview.disclosure_control;
  const evalMetrics = overview.evaluation || {};

  const npsColorClass =
    !nps.available || nps.nps_score === null || nps.nps_score === undefined
      ? "text-slate-900 dark:text-zinc-50"
      : nps.nps_score >= 30
        ? "text-emerald-700 dark:text-emerald-400"
        : nps.nps_score >= 0
          ? "text-amber-700 dark:text-amber-300"
          : "text-rose-700 dark:text-rose-400";

  const statCards = [
    {
      id: "feedback",
      title: VI_WORKSPACE.overview.unitFeedbackTitle,
      value: formatNumberVi(overview.units.item_count),
      unit: "phản hồi",
      sub: `${overview.units.reviewed_coverage_pct}% đã kiểm duyệt`,
      progressPct: reviewCoveragePct,
      icon: <MessageSquareText className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />,
      iconBg: "bg-emerald-500/10",
    },
    {
      id: "cases",
      title: VI_WORKSPACE.overview.unitCasesTitle,
      value: formatNumberVi(overview.units.known_case_count),
      unit: "vụ việc",
      sub: `${formatNumberVi(measurement?.open_issues?.open_case_count ?? 0)} vụ việc đang mở`,
      icon: <Layers className="h-4 w-4 text-sky-600 dark:text-sky-400" />,
      iconBg: "bg-sky-500/10",
    },
    {
      id: "customers",
      title: VI_WORKSPACE.overview.unitCustomersTitle,
      value: formatNumberVi(overview.units.known_customer_count),
      unit: "khách hàng",
      sub: VI_WORKSPACE.overview.unitCustomersDesc,
      icon: <Users className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />,
      iconBg: "bg-indigo-500/10",
    },
    {
      id: "labels",
      title: "Nhãn cảm xúc (ABSA)",
      value: formatNumberVi(totalSentimentLabels),
      unit: "nhãn",
      sub: `Tích cực ${positiveSharePct}% · Tiêu cực ${negativeSharePct}%`,
      icon: <Tags className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />,
      iconBg: "bg-emerald-500/10",
    },
  ];

  const topThemes = (overview.theme_metrics || []).slice(0, 6);
  const cohorts = measurement?.new_case_cohorts || [];
  const openIssues = measurement?.open_issues;
  const maxCohort = Math.max(1, ...cohorts.map((c) => c.new_cases));

  const quickActions = [
    ...(role === "admin" && onGoIntake
      ? [
          {
            id: "intake",
            label: "Nhập CSV mới",
            sub: "Nạp & kiểm định lô",
            icon: <Upload className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />,
            onClick: onGoIntake,
          },
        ]
      : []),
    ...(role !== "viewer" && onGoReview
      ? [
          {
            id: "review",
            label: "Kiểm duyệt AI",
            sub: `${formatNumberVi(overview.units.needs_review_items)} mục chờ`,
            icon: <Clock className="h-4 w-4 text-amber-600 dark:text-amber-400" />,
            onClick: onGoReview,
          },
        ]
      : []),
    ...(onGoPriority
      ? [
          {
            id: "priority",
            label: "Phản ánh ưu tiên",
            sub: `${formatNumberVi(overview.units.priority_flagged_items)} cảnh báo`,
            icon: <AlertTriangle className="h-4 w-4 text-rose-600 dark:text-rose-400" />,
            onClick: onGoPriority,
          },
        ]
      : []),
    ...(onGoReports
      ? [
          {
            id: "reports",
            label: "Báo cáo & Xuất",
            sub: "PDF / CSV / MD",
            icon: <FileBarChart2 className="h-4 w-4 text-sky-600 dark:text-sky-400" />,
            onClick: onGoReports,
          },
        ]
      : []),
    ...(onGoCopilot
      ? [
          {
            id: "copilot",
            label: "Trợ lý AI",
            sub: "Chat phân tích dữ liệu",
            icon: <Bot className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />,
            onClick: onGoCopilot,
          },
        ]
      : []),
    ...(role === "admin" && onGoGovernance
      ? [
          {
            id: "governance",
            label: "Quản trị & Tài khoản",
            sub: "RBAC · Audit · Exit",
            icon: <Lock className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />,
            onClick: onGoGovernance,
          },
        ]
      : []),
  ];

  return (
    <div className="ws-stack space-y-5 animate-view-in">
      {/* 0. Admin Control Header & Quick Actions */}
      <section aria-label="Bảng điều khiển nhanh quản trị viên" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 text-xs font-medium text-slate-500 dark:text-zinc-400">
            <ShieldCheck className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            <span>Số liệu xác định từ PostgreSQL · Đã che thông tin cá nhân (SEC 03)</span>
            {overview.batch_meta?.taxonomy_version && (
              <span className="hidden rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-600 sm:inline-block dark:bg-zinc-800/90 dark:text-zinc-300">
                Taxonomy {overview.batch_meta.taxonomy_version}
              </span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-zinc-400">
            {evalMetrics.at03_safety_recall !== undefined && (
              <Badge
                variant="positive"
                className="rounded-full px-2.5 py-0.5 font-sans text-[11px] font-medium normal-case tracking-normal"
              >
                AT-03 Safety Recall: {(Number(evalMetrics.at03_safety_recall) * 100).toFixed(0)}%
              </Badge>
            )}
            {disclosure && (
              <span className="rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-[11px] font-medium text-slate-600 dark:border-zinc-800 dark:bg-[#181B22] dark:text-zinc-300">
                SEC-04 ngưỡng &ge; {disclosure.min_distinct_customers} KH
              </span>
            )}
          </div>
        </div>

        {quickActions.length > 0 && (
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-6">
            {quickActions.map((act) => (
              <button
                key={act.id}
                type="button"
                onClick={act.onClick}
                className="group flex cursor-pointer items-center gap-3 rounded-xl border border-slate-200/80 bg-white px-3.5 py-2.5 text-left transition-all duration-150 hover:-translate-y-0.5 hover:border-emerald-500/70 hover:bg-emerald-50/60 hover:shadow-sm dark:border-zinc-800/80 dark:bg-[#181B22] dark:hover:border-emerald-400/60 dark:hover:bg-emerald-500/14 dark:hover:shadow-black/30"
              >
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100/90 transition group-hover:scale-105 dark:bg-zinc-800/80">
                  {act.icon}
                </span>
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-slate-900 dark:text-zinc-100">
                    {act.label}
                  </div>
                  <div className="truncate text-[11px] text-slate-500 dark:text-zinc-400">
                    {act.sub}
                  </div>
                </div>
              </button>
            ))}
          </div>
        )}
      </section>

      {/* 1. Statistical KPIs (4 Clean Cards) */}
      <section aria-label="Chỉ số thống kê tổng quan">
        <div className="ws-grid grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {statCards.map((kpi) => (
            <div key={kpi.id} className={`${cardShell} p-5`}>
              <div className="flex items-center justify-between gap-2">
                <span className="text-[13px] font-medium text-slate-600 dark:text-zinc-400">
                  {kpi.title}
                </span>
                <span className={`flex h-8 w-8 items-center justify-center rounded-lg ${kpi.iconBg}`}>
                  {kpi.icon}
                </span>
              </div>
              <div className="mt-3 flex items-baseline gap-2">
                <span className="font-display text-[32px] font-semibold leading-none tracking-tight tabular-nums text-slate-900 dark:text-zinc-50">
                  {kpi.value}
                </span>
                <span className="text-xs text-slate-500 dark:text-zinc-400">{kpi.unit}</span>
              </div>
              <div className="mt-2.5 text-xs text-slate-500 dark:text-zinc-400">{kpi.sub}</div>
              {kpi.progressPct !== undefined && (
                <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-zinc-800">
                  <div
                    className="h-full rounded-full bg-emerald-600 transition-all duration-300 dark:bg-emerald-400"
                    style={{ width: `${kpi.progressPct}%` }}
                  />
                </div>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* 2. Actionable Work Queue + Period Comparison (ANL 06) */}
      <section aria-label="Công việc cần xử lý và so sánh kỳ">
        <div className="ws-grid grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* Review Queue Action Card */}
          <div className={`${cardShell} flex flex-col justify-between gap-3 p-5 lg:col-span-4`}>
            <div>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-amber-500/10 text-amber-600 dark:text-amber-400">
                    <Clock className="h-4 w-4" />
                  </span>
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-zinc-100">
                    {VI_WORKSPACE.overview.unitReviewTitle}
                  </h2>
                </div>
                {overview.units.needs_review_items === 0 && (
                  <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                )}
              </div>
              <div className="mt-3 flex items-baseline gap-2">
                <span className="font-display text-3xl font-semibold tabular-nums text-slate-900 dark:text-zinc-50">
                  {formatNumberVi(overview.units.needs_review_items)}
                </span>
                <span className="text-xs text-slate-500 dark:text-zinc-400">
                  chờ duyệt · đã xong {formatNumberVi(overview.units.reviewed_items)}
                </span>
              </div>
            </div>
            <Button
              onClick={onGoReview || onGoExplorer}
              className="w-full justify-between rounded-lg font-sans text-xs font-semibold normal-case tracking-normal shadow-none"
            >
              Mở hàng đợi kiểm duyệt
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>

          {/* Priority Alert Action Card */}
          <div className={`${cardShell} flex flex-col justify-between gap-3 p-5 lg:col-span-4`}>
            <div>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-rose-500/10 text-rose-600 dark:text-rose-400">
                    <AlertTriangle className="h-4 w-4" />
                  </span>
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-zinc-100">
                    {VI_WORKSPACE.overview.unitPriorityTitle}
                  </h2>
                </div>
                {overview.units.priority_flagged_items > 0 && (
                  <span className="inline-flex h-2 w-2 rounded-full bg-rose-500" />
                )}
              </div>
              <div className="mt-3 flex items-baseline gap-2">
                <span className="font-display text-3xl font-semibold tabular-nums text-rose-700 dark:text-rose-400">
                  {formatNumberVi(overview.units.priority_flagged_items)}
                </span>
                <span className="text-xs text-slate-500 dark:text-zinc-400">
                  phản ánh có từ khóa rủi ro / an toàn
                </span>
              </div>
            </div>
            <Button
              onClick={onGoPriority || onGoExplorer}
              className="w-full justify-between rounded-lg font-sans text-xs font-semibold normal-case tracking-normal shadow-none"
            >
              Xem phản ánh ưu tiên
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>

          {/* Period Comparison Card (RFP ANL 06) */}
          <div className={`${cardShell} flex flex-col justify-between gap-3 p-5 lg:col-span-4`}>
            <div>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-sky-500/10 text-sky-600 dark:text-sky-400">
                    <CalendarClock className="h-4 w-4" />
                  </span>
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-zinc-100">
                    So sánh giữa các kỳ (ANL-06)
                  </h2>
                </div>
                {periodCmp?.series_break && (
                  <Badge variant="mixed" className="rounded-full text-[10px] font-semibold normal-case">
                    Đứt gãy chuỗi
                  </Badge>
                )}
              </div>

              {periodCmp?.comparable || periodCmp?.available ? (
                <div className="mt-3 space-y-1.5">
                  <div className="flex items-baseline gap-2">
                    <span className="font-display text-3xl font-semibold tabular-nums text-slate-900 dark:text-zinc-50">
                      {(() => {
                        const delta =
                          periodCmp.delta_items ??
                          (periodCmp.current_items ?? 0) - (periodCmp.previous_items ?? 0);
                        return `${delta > 0 ? "+" : ""}${formatNumberVi(delta)}`;
                      })()}
                    </span>
                    {periodCmp.delta_pct !== null && periodCmp.delta_pct !== undefined && (
                      <span
                        className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          periodCmp.delta_pct >= 0
                            ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400"
                            : "bg-rose-500/10 text-rose-700 dark:text-rose-400"
                        }`}
                      >
                        {periodCmp.delta_pct >= 0 ? (
                          <ArrowUpRight className="h-3 w-3" />
                        ) : (
                          <ArrowDownRight className="h-3 w-3" />
                        )}
                        {Math.abs(periodCmp.delta_pct)}%
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 dark:text-zinc-400">
                    Kỳ <strong className="text-slate-700 dark:text-zinc-200">{periodCmp.current_period}</strong> (
                    {formatNumberVi(periodCmp.current_items ?? 0)}) so với{" "}
                    <strong className="text-slate-700 dark:text-zinc-200">{periodCmp.previous_period}</strong> (
                    {formatNumberVi(periodCmp.previous_items ?? 0)})
                  </p>
                </div>
              ) : (
                <div className="mt-3 text-xs leading-relaxed text-slate-500 dark:text-zinc-400">
                  {periodCmp?.note || "Cần dữ liệu từ ít nhất 2 kỳ hợp lệ để tính biến động so sánh theo chuẩn ANL-06."}
                </div>
              )}
            </div>
            <div className="flex items-center justify-between border-t border-slate-100 pt-2.5 text-[11px] text-slate-500 dark:border-zinc-800 dark:text-zinc-400">
              <span>Chưa rõ ngày: {formatNumberVi(overview.units.unknown_event_time_items)}</span>
              <span>Model: {overview.batch_meta?.model_version?.slice(0, 22) || "v1"}</span>
            </div>
          </div>
        </div>
      </section>

      {/* 3. Three Measurement Views (RFP DAT 06) + Sentiment Donut */}
      <section aria-label="Biểu đồ xu hướng và 3 góc nhìn đo lường" className="ws-grid grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className={`${cardShell} p-5 lg:col-span-8`}>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-[15px] font-semibold text-slate-900 dark:text-zinc-100">
                Góc nhìn đo lường theo chuẩn RFP (DAT-06)
              </h2>
              <p className="text-xs text-slate-500 dark:text-zinc-400">
                Tách bạch rõ 3 góc nhìn: Hoạt động theo ngày · Vụ việc mới theo kỳ · Vấn đề đang mở
              </p>
            </div>
            <div className="inline-flex items-center gap-1 rounded-lg border border-slate-200/80 bg-slate-50 p-1 dark:border-zinc-800 dark:bg-zinc-900/80">
              {[
                { id: "dated_activity" as const, label: "Theo ngày", icon: <Activity className="h-3 w-3" /> },
                { id: "new_cohorts" as const, label: "Vụ việc mới", icon: <Layers className="h-3 w-3" /> },
                { id: "open_issues" as const, label: "Đang mở", icon: <FolderOpen className="h-3 w-3" /> },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setMeasureTab(t.id)}
                  className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition ${
                    measureTab === t.id
                      ? "bg-emerald-600 text-white dark:bg-emerald-500 dark:text-zinc-950"
                      : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-100"
                  }`}
                >
                  {t.icon}
                  {t.label}
                </button>
              ))}
            </div>
          </div>

          {measureTab === "dated_activity" && (
            <OverviewTrendChart series={overview.trend_series || []} dark={dark} />
          )}

          {measureTab === "new_cohorts" && (
            <div className="space-y-3 py-2">
              {cohorts.length === 0 ? (
                <div className="flex h-[240px] items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-500 dark:border-zinc-800 dark:text-zinc-400">
                  Chưa có dữ liệu nhóm vụ việc mới theo tháng.
                </div>
              ) : (
                <div className="space-y-2.5">
                  {cohorts.map((c) => {
                    const monthLabel = c.cohort_month || c.month || "unknown";
                    const pct = Math.round((c.new_cases / maxCohort) * 100);
                    return (
                      <div key={monthLabel} className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-mono font-medium text-slate-700 dark:text-zinc-200">
                            Kỳ {monthLabel}
                          </span>
                          <span className="font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
                            {formatNumberVi(c.new_cases)} vụ việc mới
                          </span>
                        </div>
                        <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-zinc-800">
                          <div
                            className="h-full rounded-full bg-emerald-500 transition-all"
                            style={{ width: `${Math.max(4, pct)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                  <div className="pt-2 text-[11px] text-slate-500 dark:text-zinc-400">
                    Vụ việc chưa xác định thời điểm phát sinh đầu tiên:{" "}
                    <strong>{formatNumberVi(measurement?.unknown_first_event_cases ?? 0)}</strong>
                  </div>
                </div>
              )}
            </div>
          )}

          {measureTab === "open_issues" && (
            <div className="grid grid-cols-1 gap-3 py-4 sm:grid-cols-3">
              <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-4 dark:border-zinc-800 dark:bg-zinc-900/50">
                <div className="text-xs font-medium text-slate-500 dark:text-zinc-400">Tổng vụ việc đang mở</div>
                <div className="mt-2 font-display text-3xl font-semibold tabular-nums text-slate-900 dark:text-zinc-50">
                  {formatNumberVi(openIssues?.open_case_count ?? 0)}
                </div>
                <div className="mt-1 text-[11px] text-slate-500 dark:text-zinc-400">
                  Gồm các vụ việc còn mục chờ duyệt hoặc có cờ ưu tiên
                </div>
              </div>
              <div className="rounded-xl border border-amber-200/80 bg-amber-50/60 p-4 dark:border-amber-900/50 dark:bg-amber-950/20">
                <div className="text-xs font-medium text-amber-800 dark:text-amber-300">Vụ việc chờ kiểm duyệt</div>
                <div className="mt-2 font-display text-3xl font-semibold tabular-nums text-amber-700 dark:text-amber-400">
                  {formatNumberVi(openIssues?.needs_review_case_count ?? 0)}
                </div>
                <button
                  type="button"
                  onClick={onGoReview || onGoExplorer}
                  className="mt-2 inline-flex cursor-pointer items-center gap-1 text-[11px] font-semibold text-amber-700 hover:underline dark:text-amber-300"
                >
                  Xử lý ngay <ArrowRight className="h-3 w-3" />
                </button>
              </div>
              <div className="rounded-xl border border-rose-200/80 bg-rose-50/60 p-4 dark:border-rose-900/50 dark:bg-rose-950/20">
                <div className="text-xs font-medium text-rose-800 dark:text-rose-300">Vụ việc cảnh báo ưu tiên</div>
                <div className="mt-2 font-display text-3xl font-semibold tabular-nums text-rose-700 dark:text-rose-400">
                  {formatNumberVi(openIssues?.priority_case_count ?? 0)}
                </div>
                <button
                  type="button"
                  onClick={onGoPriority || onGoExplorer}
                  className="mt-2 inline-flex cursor-pointer items-center gap-1 text-[11px] font-semibold text-rose-700 hover:underline dark:text-rose-300"
                >
                  Kiểm tra ngay <ArrowRight className="h-3 w-3" />
                </button>
              </div>
            </div>
          )}
        </div>

        <div className={`${cardShell} p-5 lg:col-span-4`}>
          <div className="mb-3">
            <h2 className="text-[15px] font-semibold text-slate-900 dark:text-zinc-100">
              Phân bổ nhãn cảm xúc
            </h2>
            <p className="text-xs text-slate-500 dark:text-zinc-400">
              Tính trên từng khía cạnh được gán nhãn (ABSA)
            </p>
          </div>
          <OverviewSentimentDonut data={sentimentMap} dark={dark} />
        </div>

        <div className={`${cardShell} p-5 lg:col-span-6`}>
          <div className="mb-3">
            <h2 className="text-[15px] font-semibold text-slate-900 dark:text-zinc-100">
              Cảm xúc theo chi nhánh
            </h2>
            <p className="text-xs text-slate-500 dark:text-zinc-400">
              So sánh mức độ tích cực và tiêu cực giữa các khu vực vận hành
            </p>
          </div>
          <OverviewStackedSentimentChart items={overview.regional_sentiment || []} dark={dark} />
        </div>

        <div className={`${cardShell} p-5 lg:col-span-6`}>
          <div className="mb-3">
            <h2 className="text-[15px] font-semibold text-slate-900 dark:text-zinc-100">
              Phân bổ theo kênh tiếp nhận
            </h2>
            <p className="text-xs text-slate-500 dark:text-zinc-400">
              Số lượng phản hồi hợp lệ ghi nhận từ từng kênh
            </p>
          </div>
          <OverviewChannelBarChart counts={overview.channel_counts || {}} dark={dark} />
        </div>
      </section>

      {/* 4. Top Themes Drill-down & Survey NPS */}
      <section className="ws-grid grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className={`${cardShell} p-5 lg:col-span-7`}>
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h2 className="text-[15px] font-semibold text-slate-900 dark:text-zinc-100">
                Chủ đề nổi bật
              </h2>
              <p className="text-xs text-slate-500 dark:text-zinc-400">
                Nhấp vào một chủ đề để lọc nhanh trong trang Phản hồi khách hàng
              </p>
            </div>
            <Button
              onClick={onGoExplorer}
              className="rounded-lg font-sans text-xs font-medium normal-case tracking-normal shadow-none"
            >
              Xem tất cả
            </Button>
          </div>

          <div className="space-y-2.5">
            {topThemes.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-xs text-slate-500 dark:border-zinc-800 dark:text-zinc-400">
                Chưa có chủ đề nào. Hãy nạp file CSV ở mục Nhập liệu để bắt đầu phân tích.
              </div>
            ) : (
              topThemes.map((t) => {
                const negCount = t.sentiment_breakdown?.negative || 0;
                const negPct =
                  t.item_count > 0 ? Math.round((negCount / Math.max(1, t.item_count)) * 100) : 0;
                return (
                  <button
                    key={t.theme_id}
                    type="button"
                    onClick={() => onSelectTheme(t.theme_id)}
                    className="group flex w-full cursor-pointer items-center justify-between gap-4 rounded-xl border border-slate-200/70 border-l-[3px] border-l-transparent bg-slate-50/60 px-4 py-3 text-left transition-all duration-150 hover:translate-x-0.5 hover:border-emerald-300 hover:border-l-emerald-500 hover:bg-emerald-50/70 hover:shadow-2xs dark:border-zinc-800/80 dark:border-l-transparent dark:bg-zinc-900/40 dark:hover:border-emerald-500/40 dark:hover:border-l-emerald-400 dark:hover:bg-emerald-500/14"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium text-slate-900 dark:text-zinc-100">
                        {t.theme_label}
                      </div>
                      <div className="mt-1 flex items-center gap-3 text-xs text-slate-500 dark:text-zinc-400">
                        <span>{formatNumberVi(t.item_count)} mục</span>
                        <span>·</span>
                        <span>{formatNumberVi(t.case_count)} vụ việc</span>
                      </div>
                    </div>
                    <div className="shrink-0 text-right">
                      <div className="text-xs font-semibold text-rose-600 dark:text-rose-400">
                        {negPct}% tiêu cực
                      </div>
                      <div className="text-[11px] text-slate-400 dark:text-zinc-500">
                        {t.item_share_pct}% tỷ trọng
                      </div>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>

        <div className={`${cardShell} flex flex-col justify-between p-5 lg:col-span-5`}>
          <div>
            <div className="flex items-center justify-between">
              <h2 className="text-[15px] font-semibold text-slate-900 dark:text-zinc-100">
                Chỉ số NPS khảo sát gốc
              </h2>
              <TrendingUp className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
              Tính độc lập từ trường điểm khảo sát, không quy đổi từ cảm xúc văn bản (ANL-05)
            </p>

            <div className="mt-6 flex items-baseline gap-3">
              <span className={`font-display text-4xl font-semibold tabular-nums ${npsColorClass}`}>
                {nps.available && nps.nps_score !== null && nps.nps_score !== undefined
                  ? nps.nps_score
                  : "—"}
              </span>
              <span className="text-xs text-slate-500 dark:text-zinc-400">
                trên {formatNumberVi(nps.valid_responses || 0)} lượt đánh giá hợp lệ
              </span>
            </div>
          </div>

          <div className="mt-6 space-y-2.5 border-t border-slate-100 pt-4 text-xs dark:border-zinc-800">
            {[
              { label: "Ủng hộ (9–10)", val: nps.promoters || 0, color: "bg-emerald-500" },
              { label: "Trung lập (7–8)", val: nps.passives || 0, color: "bg-slate-400" },
              { label: "Không hài lòng (0–6)", val: nps.detractors || 0, color: "bg-rose-500" },
            ].map((row) => {
              const pct = Math.round((row.val / totalNps) * 100);
              return (
                <div key={row.label} className="space-y-1">
                  <div className="flex justify-between text-slate-600 dark:text-zinc-300">
                    <span>{row.label}</span>
                    <span className="font-medium tabular-nums">
                      {formatNumberVi(row.val)} ({pct}%)
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-zinc-800">
                    <div className={`h-full rounded-full ${row.color}`} style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>

          {onGoCopilot && (
            <button
              type="button"
              onClick={onGoCopilot}
              className="mt-5 flex w-full cursor-pointer items-center justify-between rounded-xl border border-emerald-200/80 bg-emerald-50/70 px-3.5 py-2.5 text-left text-xs font-medium text-emerald-900 transition hover:bg-emerald-100/70 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200 dark:hover:bg-emerald-500/20"
            >
              <span className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                Hỏi Trợ lý AI phân tích sâu dữ liệu này
              </span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </section>
    </div>
  );
}
