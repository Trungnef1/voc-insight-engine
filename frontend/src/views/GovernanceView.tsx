import React, { useCallback, useEffect, useState } from "react";
import { Download, Loader2, ShieldCheck, UserPlus, UserX, UserCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiRequest, downloadAuthenticatedFile } from "@/lib/api";
import { VI_WORKSPACE } from "@/locales/vi-VN-workspace";
import type { RoleType } from "@/types/voc";

interface GovernanceViewProps {
  data: any;
  role?: RoleType;
  onToast?: (msg: string) => void;
}

interface ManagedUser {
  username: string;
  full_name: string;
  email: string;
  role: RoleType;
  is_active: boolean;
  created_at: string;
}

export function GovernanceView({ data, role = "viewer", onToast }: GovernanceViewProps) {
  const isAdmin = role === "admin";
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [loadingUsers, setLoadingUsers] = useState(false);
  const [savingUser, setSavingUser] = useState(false);
  const [newUsername, setNewUsername] = useState("");
  const [newFullName, setNewFullName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newRole, setNewRole] = useState<RoleType>("reviewer");
  const [newPassword, setNewPassword] = useState("");

  const loadUsers = useCallback(async () => {
    if (!isAdmin) return;
    setLoadingUsers(true);
    try {
      const res = await apiRequest<{ users: ManagedUser[] }>("/api/admin/users", role);
      setUsers(res.users || []);
    } catch {
      // ignore if unauthorized
    } finally {
      setLoadingUsers(false);
    }
  }, [isAdmin, role]);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newUsername.trim() || !newPassword.trim()) {
      onToast?.("Vui lòng nhập tên đăng nhập và mật khẩu (>= 6 ký tự).");
      return;
    }
    setSavingUser(true);
    try {
      await apiRequest("/api/admin/users", role, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: newUsername.trim(),
          full_name: newFullName.trim() || newUsername.trim(),
          email: newEmail.trim(),
          role: newRole,
          password: newPassword,
        }),
      });
      setNewUsername("");
      setNewFullName("");
      setNewEmail("");
      setNewPassword("");
      onToast?.("Đã tạo tài khoản nhân sự mới (PBKDF2-HMAC-SHA256).");
      await loadUsers();
    } catch (err: any) {
      onToast?.(`Lỗi tạo tài khoản: ${err?.message || "Không thành công"}`);
    } finally {
      setSavingUser(false);
    }
  };

  const handleToggleUser = async (u: ManagedUser) => {
    const nextActive = !u.is_active;
    if (
      !nextActive &&
      !window.confirm(
        `Khóa tài khoản "${u.username}" và thu hồi toàn bộ phiên đăng nhập hiện tại ngay lập tức (SEC 02)?`
      )
    ) {
      return;
    }
    try {
      await apiRequest(`/api/admin/users/${encodeURIComponent(u.username)}`, role, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: nextActive }),
      });
      onToast?.(
        nextActive
          ? `Đã mở khóa tài khoản ${u.username}.`
          : `Đã khóa tài khoản ${u.username} và thu hồi phiên tức thì (SEC 02).`
      );
      await loadUsers();
    } catch (err: any) {
      onToast?.(`Lỗi cập nhật tài khoản: ${err?.message || "Không thành công"}`);
    }
  };

  const tokenUsage = data?.token_usage || {};

  return (
    <div className="animate-view-in space-y-4">
      {/* Enterprise Controls & Portable Exit Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200/80 bg-emerald-50/50 px-4 py-3 text-xs dark:border-emerald-500/30 dark:bg-emerald-950/20">
        <div className="flex flex-wrap items-center gap-3 text-slate-700 dark:text-zinc-200">
          <span className="inline-flex items-center gap-1.5 font-semibold text-emerald-800 dark:text-emerald-300">
            <ShieldCheck className="h-4 w-4" /> Tuân thủ doanh nghiệp (SEC 01–07 · NFR 05 · DEL 06)
          </span>
          <span>Ẩn nhóm &lt; <strong>{data?.disclosure_min_customers ?? 5}</strong> khách</span>
          <span>· Sổ xóa (Deletion Ledger): <strong>{data?.deletion_ledger_count ?? 0}</strong></span>
          <span>
            · Token đã ghi nhận: <strong>{tokenUsage.total_input_tokens ?? 0}</strong> in /{" "}
            <strong>{tokenUsage.total_output_tokens ?? 0}</strong> out
          </span>
        </div>
        {isAdmin && (
          <Button
            size="sm"
            onClick={() => {
              downloadAuthenticatedFile(
                "/api/governance/portable-exit",
                role,
                "songnhat_voc_portable_exit.json"
              ).catch((e) => onToast?.(`Lỗi xuất Portable Exit: ${e.message}`));
            }}
            className="rounded-lg border-emerald-600 bg-emerald-600 font-sans text-xs font-medium normal-case tracking-normal text-white shadow-none hover:bg-emerald-700"
          >
            <Download className="h-3.5 w-3.5" /> Xuất gói thoát dữ liệu (Portable Exit)
          </Button>
        )}
      </div>

      {/* Admin Named User Management (SEC 01 / SEC 02) */}
      {isAdmin && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Quản lý tài khoản nhân sự định danh (SEC 01 / SEC 02)</CardTitle>
              <CardDescription>
                Hỗ trợ phân quyền 3 vai trò (admin / reviewer / viewer), băm mật khẩu PBKDF2-HMAC-SHA256 và thu hồi phiên tức thì khi khóa tài khoản.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleCreateUser} className="grid grid-cols-1 gap-2.5 sm:grid-cols-6">
              <input
                type="text"
                placeholder="Username (vd: lan.nguyen)"
                value={newUsername}
                onChange={(e) => setNewUsername(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-zinc-700 dark:bg-zinc-900"
              />
              <input
                type="text"
                placeholder="Họ và tên"
                value={newFullName}
                onChange={(e) => setNewFullName(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-zinc-700 dark:bg-zinc-900"
              />
              <input
                type="email"
                placeholder="Email công ty"
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-zinc-700 dark:bg-zinc-900"
              />
              <select
                value={newRole}
                onChange={(e) => setNewRole(e.target.value as RoleType)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-zinc-700 dark:bg-zinc-900"
              >
                <option value="viewer">Người xem (viewer)</option>
                <option value="reviewer">Kiểm duyệt viên (reviewer)</option>
                <option value="admin">Quản trị viên (admin)</option>
              </select>
              <input
                type="password"
                placeholder="Mật khẩu (>= 6 ký tự)"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-zinc-700 dark:bg-zinc-900"
              />
              <Button
                type="submit"
                size="sm"
                disabled={savingUser}
                className="rounded-lg border-emerald-600 bg-emerald-600 font-sans text-xs font-medium normal-case tracking-normal text-white shadow-none hover:bg-emerald-700"
              >
                {savingUser ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <UserPlus className="h-3.5 w-3.5" />}
                Tạo tài khoản
              </Button>
            </form>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-left text-[11px] uppercase text-slate-500 dark:border-slate-800 dark:bg-slate-800/60 dark:text-slate-400">
                    <th className="p-2">Tài khoản</th>
                    <th className="p-2">Họ tên</th>
                    <th className="p-2">Email</th>
                    <th className="p-2">Vai trò</th>
                    <th className="p-2">Trạng thái</th>
                    <th className="p-2 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {loadingUsers && users.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="p-3 text-center text-slate-400">
                        Đang tải danh sách nhân sự...
                      </td>
                    </tr>
                  ) : (
                    users.map((u) => (
                      <tr key={u.username} className="border-b border-slate-100 dark:border-slate-800/70">
                        <td className="p-2 font-mono font-semibold">{u.username}</td>
                        <td className="p-2">{u.full_name}</td>
                        <td className="p-2 text-slate-500 dark:text-slate-400">{u.email || "—"}</td>
                        <td className="p-2">
                          <Badge variant={u.role === "admin" ? "default" : "neutral"}>{u.role}</Badge>
                        </td>
                        <td className="p-2">
                          <Badge variant={u.is_active ? "positive" : "negative"}>
                            {u.is_active ? "Đang hoạt động" : "Đã khóa"}
                          </Badge>
                        </td>
                        <td className="p-2 text-right">
                          <button
                            type="button"
                            onClick={() => handleToggleUser(u)}
                            className={`inline-flex cursor-pointer items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                              u.is_active
                                ? "border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100 dark:border-rose-500/30 dark:bg-rose-950/40 dark:text-rose-300"
                                : "border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100 dark:border-emerald-500/30 dark:bg-emerald-950/40 dark:text-emerald-300"
                            }`}
                          >
                            {u.is_active ? <UserX className="h-3 w-3" /> : <UserCheck className="h-3 w-3" />}
                            {u.is_active ? "Khóa & Thu hồi" : "Mở khóa"}
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Ranh giới loại trừ tuyệt đối (EX-01 → EX-06)</CardTitle>
              <CardDescription>Khóa cứng ở tầng kiến trúc theo RFP SongNhat AI-12</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {(data.exclusions || []).map((ex: any) => (
              <div key={ex.code} className="flex items-center justify-between border-b border-slate-100 py-2 text-xs dark:border-slate-800">
                <span><strong>{ex.code}</strong> — {ex.title}</span>
                <Badge variant="positive">{VI_WORKSPACE.governance.enforced}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>{VI_WORKSPACE.governance.taxonomyTitle}</CardTitle>
              <CardDescription>Danh mục chủ đề đã ký duyệt (configs/taxonomy_v0.1.csv)</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-left text-[11px] uppercase text-slate-500 dark:border-slate-800 dark:bg-slate-800/60 dark:text-slate-400">
                  <th className="p-2">Mã</th><th className="p-2">{VI_WORKSPACE.governance.colThemeName}</th><th className="p-2">{VI_WORKSPACE.governance.colMandatory}</th><th className="p-2">{VI_WORKSPACE.governance.colExclusions}</th>
                </tr>
              </thead>
              <tbody>
                {(data.taxonomy || []).map((t: any) => (
                  <tr key={t.theme_id} className="border-b border-slate-100 dark:border-slate-800/70">
                    <td className="p-2 font-semibold">{t.theme_id}</td>
                    <td className="p-2">{t.theme_name}</td>
                    <td className="p-2"><Badge variant={t.mandatory === "yes" ? "default" : "neutral"}>{t.mandatory === "yes" ? VI_WORKSPACE.governance.yes : VI_WORKSPACE.governance.no}</Badge></td>
                    <td className="p-2 text-slate-500 dark:text-slate-400">{t.exclusions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      </div>

      {/* Security Audit Log (SEC 07) */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Nhật ký bảo mật &amp; thao tác đặc quyền (SEC 07)</CardTitle>
            <CardDescription>Ghi nhận đăng nhập, thu hồi quyền, xuất báo cáo, xóa dữ liệu và quản trị tài khoản</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-left text-[11px] uppercase text-slate-500 dark:border-slate-800 dark:bg-slate-800/60 dark:text-slate-400">
                  <th className="p-2">Thời gian</th>
                  <th className="p-2">Tác nhân</th>
                  <th className="p-2">Hành động</th>
                  <th className="p-2">Đối tượng</th>
                  <th className="p-2">Chi tiết</th>
                </tr>
              </thead>
              <tbody>
                {(data.security_audit || []).length === 0 ? (
                  <tr>
                    <td colSpan={5} className="p-3 text-center text-slate-400">Chưa có sự kiện bảo mật nào.</td>
                  </tr>
                ) : (
                  (data.security_audit || []).map((ev: any, idx: number) => (
                    <tr key={idx} className="border-b border-slate-100 dark:border-slate-800/70">
                      <td className="p-2 tabular-nums text-slate-500">{String(ev.created_at || "").slice(0, 19)}</td>
                      <td className="p-2 font-semibold">{ev.actor}</td>
                      <td className="p-2 font-mono">{ev.action}</td>
                      <td className="p-2">{ev.target}</td>
                      <td className="p-2 text-slate-500 dark:text-slate-400">{ev.detail}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>{VI_WORKSPACE.governance.auditTitle}</CardTitle>
            <CardDescription>Lưu vết bất biến quyết định của nhân viên kiểm duyệt (INS-08)</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-left text-[11px] uppercase text-slate-500 dark:border-slate-800 dark:bg-slate-800/60 dark:text-slate-400">
                  <th className="p-2">{VI_WORKSPACE.governance.colTime}</th><th className="p-2">{VI_WORKSPACE.governance.colRecord}</th><th className="p-2">{VI_WORKSPACE.governance.colReviewer}</th><th className="p-2">{VI_WORKSPACE.governance.colReason}</th>
                </tr>
              </thead>
              <tbody>
                {(data.audit_trail || []).map((a: any, i: number) => (
                  <tr key={i} className="border-b border-slate-100 dark:border-slate-800/70">
                    <td className="p-2">{a.corrected_at}</td>
                    <td className="p-2 font-semibold">{a.record_id}</td>
                    <td className="p-2">{a.reviewer}</td>
                    <td className="p-2">{a.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
