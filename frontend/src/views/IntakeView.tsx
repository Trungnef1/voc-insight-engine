import React, { useRef, useState } from "react";
import { motion } from "motion/react";
import {
  AlertCircle,
  CheckCircle2,
  FileSpreadsheet,
  FileWarning,
  Info,
  Loader2,
  ShieldAlert,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiRequest } from "@/lib/api";
import { formatNumberVi } from "@/locales/vi-VN";
import { VI_WORKSPACE } from "@/locales/vi-VN-workspace";
import type { RoleType } from "@/types/voc";

interface IntakeViewProps {
  role: RoleType;
  data: any;
  onReload?: () => void;
  onToast: (msg: string) => void;
}

const cardShell =
  "rounded-xl border border-slate-200/80 bg-white transition-colors dark:border-zinc-800/80 dark:bg-[#181B22]";

const saasBtn =
  "rounded-lg font-sans text-xs font-medium normal-case tracking-normal shadow-none";

const pillBadge =
  "rounded-full px-2.5 py-0.5 font-sans text-[11px] font-medium normal-case tracking-normal";

const SCHEMA_GUIDES: Record<string, { label: string; columns: string }> = {
  service_case_feedback: {
    label: "Phản hồi vụ việc dịch vụ (service_case_feedback)",
    columns: "record_id, case_id, customer_id, channel, site, product_id, event_time, text",
  },
  curated_correspondence: {
    label: "Trao đổi B2B chọn lọc (curated_correspondence)",
    columns: "record_id, case_id, customer_id, channel, site, product_id, event_time, text",
  },
  survey_response: {
    label: "Phản hồi khảo sát khách hàng (survey_response)",
    columns: "record_id, customer_id, channel, site, product_id, event_time, nps_score, text",
  },
};

export function IntakeView({ role, data, onReload, onToast }: IntakeViewProps) {
  const [schema, setSchema] = useState("service_case_feedback");
  const [file, setFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [submitting, setSubmitting] = useState<"validate" | "ingest" | "clear" | null>(null);
  const [lastResult, setLastResult] = useState<any>(null);
  const [lastError, setLastError] = useState("");
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const isReadOnly = role === "viewer";
  const reconciliation: any[] = data?.coverage?.reconciliation || [];
  const quarantineRows: any[] = data?.quarantine_rows || [];
  const quarantineCount = Number(data?.quarantine_count ?? quarantineRows.length ?? 0);

  const totalExpected = reconciliation.reduce((acc, r) => acc + Number(r.rows_expected || 0), 0);
  const totalAccepted = reconciliation.reduce((acc, r) => acc + Number(r.rows_accepted || 0), 0);

  const runAction = async (mode: "validate" | "ingest", endpoint: string, okMsg: string) => {
    if (isReadOnly) {
      onToast("Vai trò người xem không có quyền kiểm định hoặc nạp dữ liệu.");
      return;
    }
    if (!file) {
      onToast("Vui lòng chọn tệp CSV trước khi thực hiện.");
      return;
    }
    setSubmitting(mode);
    setLastError("");
    const fd = new FormData();
    fd.append("schema", schema);
    fd.append("file", file);
    try {
      const res = await apiRequest(endpoint, role, { method: "POST", body: fd });
      setLastResult(res);
      onToast(okMsg);
      if (mode === "ingest") onReload?.();
    } catch (e: any) {
      const msg = e?.message || "Không thể xử lý tệp CSV";
      setLastError(msg);
      onToast(`Lỗi: ${msg}`);
    } finally {
      setSubmitting(null);
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    const dropped = e.dataTransfer.files?.[0];
    if (dropped && dropped.name.toLowerCase().endsWith(".csv")) {
      setFile(dropped);
    } else if (dropped) {
      onToast("Vui lòng chọn tệp đúng định dạng .csv.");
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
      className="space-y-5"
    >
      {/* 3 KPI Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className={`${cardShell} p-4`}>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-600 dark:text-zinc-300">
              Tổng dòng dự kiến
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-100 text-slate-600 dark:bg-zinc-800 dark:text-zinc-300">
              <FileSpreadsheet className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 font-display text-2xl font-bold tabular-nums text-slate-900 dark:text-zinc-50">
            {formatNumberVi(totalExpected)}
          </div>
          <div className="mt-1 text-[11.5px] text-slate-500 dark:text-zinc-400">
            Lô hiện tại: {data?.coverage?.batch_id || "Dữ liệu trực tuyến"}
          </div>
        </div>

        <div className={`${cardShell} p-4`}>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-600 dark:text-zinc-300">
              Bản ghi hợp lệ
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-400">
              <CheckCircle2 className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 font-display text-2xl font-bold tabular-nums text-emerald-700 dark:text-emerald-400">
            {formatNumberVi(totalAccepted)}
          </div>
          <div className="mt-1 text-[11.5px] text-emerald-700 dark:text-emerald-400">
            {totalExpected > 0
              ? `Đạt ${((totalAccepted / totalExpected) * 100).toFixed(1)}% tổng dòng`
              : "Sẵn sàng tiếp nhận"}
          </div>
        </div>

        <div className={`${cardShell} border-rose-200/80 p-4 dark:border-rose-500/30`}>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-600 dark:text-zinc-300">
              Bản ghi cách ly lỗi
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-rose-50 text-rose-600 dark:bg-rose-500/15 dark:text-rose-400">
              <FileWarning className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 font-display text-2xl font-bold tabular-nums text-rose-700 dark:text-rose-400">
            {formatNumberVi(quarantineCount)}
          </div>
          <div className="mt-1 text-[11.5px] text-rose-700 dark:text-rose-400">
            Giữ nguyên văn bản lỗi để kiểm tra
          </div>
        </div>
      </div>

      {/* Main 2-Column Grid: CSV Import + Reconciliation */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* CSV Validator & Ingest */}
        <section className={`${cardShell} lg:col-span-7`}>
          <div className="border-b border-slate-100 px-5 py-4 dark:border-zinc-800/80">
            <h2 className="font-display text-sm font-bold text-slate-900 dark:text-zinc-50">
              Kiểm định &amp; Nhập lô dữ liệu CSV
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
              Chọn đúng nguồn dữ liệu, kiểm tra cấu trúc cột trước khi đưa vào quy trình phân tích.
            </p>
          </div>

          <div className="space-y-4 p-5">
            {isReadOnly && (
              <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50/80 px-3.5 py-2.5 text-xs text-amber-800 dark:border-amber-800/60 dark:bg-amber-950/30 dark:text-amber-300">
                <ShieldAlert className="h-4 w-4 shrink-0" />
                <span>Vai trò người xem hiện ở chế độ chỉ đọc. Chuyển sang Quản trị viên hoặc Chuyên viên để nhập liệu.</span>
              </div>
            )}

            <div>
              <label
                htmlFor="intake-schema-select"
                className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-zinc-300"
              >
                Loại nguồn dữ liệu
              </label>
              <select
                id="intake-schema-select"
                value={schema}
                onChange={(e) => setSchema(e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-slate-50/80 px-3 py-2 text-xs font-medium text-slate-800 outline-none transition focus:border-emerald-600 focus:bg-white focus:ring-2 focus:ring-emerald-500/20 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100 dark:focus:border-emerald-400 dark:focus:bg-zinc-900"
              >
                {Object.entries(SCHEMA_GUIDES).map(([val, info]) => (
                  <option key={val} value={val}>
                    {info.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Format guide */}
            <div className="rounded-xl border border-slate-200/80 bg-slate-50/75 p-3.5 text-xs dark:border-zinc-800 dark:bg-zinc-900/50">
              <div className="flex items-center gap-1.5 font-semibold text-slate-700 dark:text-zinc-200">
                <Info className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                Hướng dẫn định dạng CSV
              </div>
              <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[11.5px] text-slate-600 dark:text-zinc-400">
                <li>Mã hóa UTF-8, dòng đầu tiên chứa tiêu đề cột chuẩn:</li>
                <li className="font-mono text-[11px] text-slate-700 dark:text-zinc-300">
                  {SCHEMA_GUIDES[schema]?.columns}
                </li>
                <li>Các dòng thiếu mã hoặc vượt ngưỡng độ dài sẽ được chuyển vào hàng đợi cách ly, không tự động cắt cụt.</li>
              </ul>
            </div>

            {/* Dropzone */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
              }}
              className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-5 text-center transition ${
                dragActive
                  ? "border-emerald-500 bg-emerald-50/60 dark:border-emerald-400 dark:bg-emerald-500/10"
                  : "border-slate-200 bg-slate-50/40 hover:border-emerald-500/50 hover:bg-emerald-50/20 dark:border-zinc-800 dark:bg-zinc-900/40 dark:hover:border-emerald-500/40"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="hidden"
              />
              <UploadCloud className="mb-2 h-7 w-7 text-emerald-600 dark:text-emerald-400" />
              {file ? (
                <div className="text-xs">
                  <span className="font-semibold text-slate-900 dark:text-zinc-100">{file.name}</span>{" "}
                  <span className="text-slate-500 dark:text-zinc-400">
                    ({(file.size / 1024).toFixed(1)} KB)
                  </span>
                  <div className="mt-0.5 text-[11px] text-emerald-700 dark:text-emerald-400">
                    Nhấp để đổi tệp CSV khác
                  </div>
                </div>
              ) : (
                <div className="text-xs text-slate-600 dark:text-zinc-400">
                  <span className="font-semibold text-emerald-700 dark:text-emerald-400">Chọn tệp CSV</span> hoặc
                  kéo thả vào đây
                </div>
              )}
            </div>

            {/* Action Buttons */}
            <div className="flex flex-wrap items-center gap-2.5">
              <Button
                size="sm"
                disabled={isReadOnly || submitting !== null}
                onClick={() => runAction("validate", "/api/intake/validate", "Kiểm định cấu trúc CSV hoàn tất.")}
                className={saasBtn}
              >
                {submitting === "validate" && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                {submitting === "validate" ? "Đang kiểm định..." : "Kiểm định CSV"}
              </Button>
              <Button
                variant="primary"
                size="sm"
                disabled={isReadOnly || submitting !== null}
                onClick={() =>
                  runAction("ingest", "/api/intake/ingest", "Đã nạp lô dữ liệu qua quy trình xử lý 5 lớp.")
                }
                className={`${saasBtn} border-emerald-600 bg-emerald-600 font-semibold text-white hover:bg-emerald-700 dark:border-emerald-500 dark:bg-emerald-500 dark:text-zinc-950 dark:hover:bg-emerald-400`}
              >
                {submitting === "ingest" && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                {submitting === "ingest" ? "Đang nạp dữ liệu..." : "Nạp & Xử lý dữ liệu"}
              </Button>
              {role === "admin" && (
                <Button
                  size="sm"
                  disabled={submitting !== null}
                  onClick={async () => {
                    if (
                      !window.confirm(
                        "Xác nhận xóa toàn bộ dữ liệu phản hồi, nhãn và hàng đợi Quarantine hiện tại?\nThao tác sẽ ghi nhận vào sổ deletion_ledger (SEC 06) và chuyển các báo cáo cũ sang superseded (DAT 08)."
                      )
                    ) {
                      return;
                    }
                    setSubmitting("clear");
                    setLastError("");
                    try {
                      const res = await apiRequest<{ cleared_items: number; superseded_reports: number }>(
                        "/api/intake/clear",
                        role,
                        { method: "POST" }
                      );
                      setLastResult(null);
                      onToast(
                        `Đã xóa sạch ${res.cleared_items} bản ghi cũ (vô hiệu hóa ${res.superseded_reports} báo cáo).`
                      );
                      onReload?.();
                    } catch (e: any) {
                      const msg = e?.message || "Không thể xóa dữ liệu cũ";
                      setLastError(msg);
                      onToast(`Lỗi: ${msg}`);
                    } finally {
                      setSubmitting(null);
                    }
                  }}
                  className={`${saasBtn} border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100 dark:border-rose-500/30 dark:bg-rose-950/40 dark:text-rose-300 dark:hover:bg-rose-950/70`}
                >
                  {submitting === "clear" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Trash2 className="h-3.5 w-3.5" />
                  )}
                  {submitting === "clear" ? "Đang xóa dữ liệu..." : "Xóa toàn bộ dữ liệu cũ"}
                </Button>
              )}
            </div>

            {lastError && (
              <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50/80 p-3 text-xs text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{lastError}</span>
              </div>
            )}

            {lastResult && (
              <div className="space-y-3 rounded-xl border border-emerald-200/80 bg-emerald-50/40 p-4 text-xs dark:border-emerald-500/30 dark:bg-emerald-950/20">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-emerald-800 dark:text-emerald-300">
                    Kết quả kiểm định &amp; xử lý
                  </span>
                  <span className="text-[11px] text-slate-500 dark:text-zinc-400">
                    {lastResult.report?.schema || lastResult.schema || schema}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                  <div className="rounded-lg bg-white p-2.5 dark:bg-[#181B22]">
                    <div className="text-[11px] text-slate-500 dark:text-zinc-400">Đã nhận</div>
                    <div className="mt-0.5 text-base font-semibold tabular-nums text-slate-900 dark:text-zinc-100">
                      {formatNumberVi(lastResult.report?.received ?? 0)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5 dark:bg-[#181B22]">
                    <div className="text-[11px] text-slate-500 dark:text-zinc-400">Hợp lệ</div>
                    <div className="mt-0.5 text-base font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
                      {formatNumberVi(lastResult.report?.accepted ?? 0)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5 dark:bg-[#181B22]">
                    <div className="text-[11px] text-slate-500 dark:text-zinc-400">Trùng lặp</div>
                    <div className="mt-0.5 text-base font-semibold tabular-nums text-amber-700 dark:text-amber-300">
                      {formatNumberVi(lastResult.report?.duplicate_retries ?? 0)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5 dark:bg-[#181B22]">
                    <div className="text-[11px] text-slate-500 dark:text-zinc-400">Cách ly lỗi</div>
                    <div className="mt-0.5 text-base font-semibold tabular-nums text-rose-700 dark:text-rose-400">
                      {formatNumberVi(lastResult.report?.quarantined ?? 0)}
                    </div>
                  </div>
                </div>
                {lastResult.report?.reasons && Object.keys(lastResult.report.reasons).length > 0 && (
                  <div className="rounded-lg bg-white/90 p-2.5 text-[11px] text-slate-600 dark:bg-[#181B22] dark:text-zinc-300">
                    <span className="font-semibold">Lý do cách ly: </span>
                    {Object.entries(lastResult.report.reasons)
                      .map(([k, v]) => `${k} (${v})`)
                      .join(", ")}
                  </div>
                )}
              </div>
            )}
          </div>
        </section>

        {/* Batch Reconciliation Table */}
        <section className={`${cardShell} lg:col-span-5`}>
          <div className="border-b border-slate-100 px-5 py-4 dark:border-zinc-800/80">
            <h2 className="font-display text-sm font-bold text-slate-900 dark:text-zinc-50">
              Đối soát lô dữ liệu nhập
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
              Thống kê số dòng dự kiến, hợp lệ và cách ly theo từng tệp nguồn.
            </p>
          </div>
          <div className="overflow-x-auto p-4">
            {reconciliation.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-400">
                Chưa có dữ liệu đối soát cho lô hiện tại.
              </div>
            ) : (
              <table className="w-full border-collapse text-xs">
                <thead>
                  <tr className="border-b border-slate-200/80 bg-slate-50/80 text-left text-[11px] font-semibold text-slate-500 dark:border-zinc-800 dark:bg-zinc-900/50 dark:text-zinc-400">
                    <th className="p-2.5">{VI_WORKSPACE.intake.colSource}</th>
                    <th className="p-2.5 text-right">{VI_WORKSPACE.intake.colExpected}</th>
                    <th className="p-2.5 text-right">{VI_WORKSPACE.intake.colAccepted}</th>
                    <th className="p-2.5 text-right">{VI_WORKSPACE.intake.colQuarantined}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-zinc-800/70">
                  {reconciliation.map((r: any) => (
                    <tr key={r.source_file}>
                      <td className="p-2.5 font-medium text-slate-800 dark:text-zinc-200">{r.source_file}</td>
                      <td className="p-2.5 text-right tabular-nums text-slate-600 dark:text-zinc-300">
                        {formatNumberVi(Number(r.rows_expected || 0))}
                      </td>
                      <td className="p-2.5 text-right font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
                        {formatNumberVi(Number(r.rows_accepted || 0))}
                      </td>
                      <td className="p-2.5 text-right font-semibold tabular-nums text-rose-600 dark:text-rose-400">
                        {formatNumberVi(Number(r.rows_quarantined || 0))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>
      </div>

      {/* Quarantine Queue */}
      <section className={cardShell}>
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-4 dark:border-zinc-800/80">
          <div>
            <h2 className="font-display text-sm font-bold text-slate-900 dark:text-zinc-50">
              Hàng đợi dữ liệu cách ly lỗi ({formatNumberVi(quarantineCount)} dòng)
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
              Các bản ghi không đạt điều kiện schema hoặc vượt ngưỡng ký tự được lưu lại để đối chiếu.
            </p>
          </div>
        </div>

        {quarantineRows.length === 0 ? (
          <div className="py-10 text-center text-xs text-slate-500 dark:text-zinc-400">
            {VI_WORKSPACE.intake.emptyQuarantine}
          </div>
        ) : (
          <>
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full border-collapse text-xs">
                <thead>
                  <tr className="border-b border-slate-200/80 bg-slate-50/80 text-left text-[11px] font-semibold text-slate-500 dark:border-zinc-800 dark:bg-zinc-900/50 dark:text-zinc-400">
                    <th className="px-4 py-3">{VI_WORKSPACE.intake.colSource}</th>
                    <th className="px-4 py-3">{VI_WORKSPACE.intake.colRecordId}</th>
                    <th className="px-4 py-3">{VI_WORKSPACE.intake.colReason}</th>
                    <th className="px-4 py-3">{VI_WORKSPACE.intake.colRawPreview}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-zinc-800/70">
                  {quarantineRows.map((q: any, idx: number) => (
                    <tr key={idx} className="hover:bg-slate-50/60 dark:hover:bg-zinc-900/40">
                      <td className="px-4 py-3 text-slate-700 dark:text-zinc-300">{q._source_file || "—"}</td>
                      <td className="px-4 py-3 font-semibold text-slate-900 dark:text-zinc-100">
                        {q.record_id || "Thiếu mã"}
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant="negative" className={pillBadge}>
                          {q.quarantine_reason || q.reason || "Không hợp lệ"}
                        </Badge>
                      </td>
                      <td className="max-w-md px-4 py-3 text-slate-600 dark:text-zinc-300">
                        {String(q.text || "").slice(0, 140)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="divide-y divide-slate-100 md:hidden dark:divide-zinc-800/80">
              {quarantineRows.map((q: any, idx: number) => (
                <div key={idx} className="space-y-1.5 p-4 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900 dark:text-zinc-100">
                      {q.record_id || "Thiếu mã"}
                    </span>
                    <Badge variant="negative" className={pillBadge}>
                      {q.quarantine_reason || q.reason || "Không hợp lệ"}
                    </Badge>
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-zinc-400">{q._source_file || "—"}</div>
                  <p className="text-slate-600 dark:text-zinc-300">{String(q.text || "").slice(0, 140)}</p>
                </div>
              ))}
            </div>
          </>
        )}
      </section>
    </motion.div>
  );
}
