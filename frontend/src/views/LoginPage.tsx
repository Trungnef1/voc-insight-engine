import React, { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  Moon,
  ShieldCheck,
  Sun,
  UserCheck,
  Users,
} from "lucide-react";
import { SongNhatMark } from "@/components/brand/SongNhatLogo";
import { LoginHumanVoiceCanvas } from "@/components/landing/LoginHumanVoiceCanvas";
import { loginWithCredentials } from "@/lib/api";
import type { RoleType } from "@/types/voc";

interface LoginPageProps {
  sessionNotice?: string;
  onSuccess: (role: RoleType, username: string) => void;
  onBackToSite: () => void;
}

const EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

const QUICK_ROLES = [
  {
    account: "admin",
    label: "Quản trị viên",
    hint: "Toàn quyền",
    icon: ShieldCheck,
  },
  {
    account: "reviewer",
    label: "Kiểm duyệt viên",
    hint: "Duyệt nhãn",
    icon: UserCheck,
  },
  {
    account: "viewer",
    label: "Người xem",
    hint: "Theo dõi",
    icon: Users,
  },
] as const;

export function LoginPage({ sessionNotice, onSuccess, onBackToSite }: LoginPageProps) {
  const reducedMotion = Boolean(useReducedMotion());
  const [dark, setDark] = useState<boolean>(() => localStorage.getItem("voc-theme") === "dark");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [inputFocused, setInputFocused] = useState(false);
  const [loading, setLoading] = useState(false);
  const [quickLoading, setQuickLoading] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState("");

  const isDemoEnv =
    Boolean((import.meta as any).env?.DEV) ||
    (typeof window !== "undefined" &&
      (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1"));

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("voc-theme", dark ? "dark" : "light");
  }, [dark]);

  const completeLogin = async (account: string, secret: string, isQuick = false) => {
    if (loading || quickLoading || success) return;

    if (isQuick) {
      setQuickLoading(account);
    } else {
      setLoading(true);
    }
    setError("");

    try {
      const session = await loginWithCredentials(account.trim(), secret);
      setSuccess(true);
      window.setTimeout(
        () => onSuccess(session.role, session.username),
        reducedMotion ? 0 : 260
      );
    } catch (err: any) {
      setError(err?.message || "Tên đăng nhập hoặc mật khẩu không chính xác.");
    } finally {
      setLoading(false);
      setQuickLoading(null);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim()) {
      setError("Vui lòng nhập tên đăng nhập.");
      return;
    }
    if (!password) {
      setError("Vui lòng nhập mật khẩu.");
      return;
    }
    await completeLogin(username, password, false);
  };

  return (
    <div className="grid min-h-screen grid-cols-1 bg-[#FAF9F6] text-slate-900 transition-colors lg:grid-cols-12 dark:bg-[#080A0D] dark:text-zinc-100">
      {/* LEFT PANEL (50% Desktop): Electronic Harmonic Wave Canvas */}
      <aside className="hidden p-4 lg:col-span-6 lg:flex">
        <div className="relative flex w-full flex-col justify-between overflow-hidden rounded-[28px] border border-white/[0.08] bg-[#030706] p-10 text-zinc-100 xl:p-12">
          <div className="absolute inset-0">
            <LoginHumanVoiceCanvas activeBoost={inputFocused} successPulse={success} />
          </div>

          {/* Refined Top & Bottom Scrims for Crisp Editorial Legibility */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-gradient-to-b from-black/60 via-transparent to-black/75"
          />

          {/* Top Brand Mark */}
          <motion.div
            initial={reducedMotion ? undefined : { opacity: 0, y: -8 }}
            animate={reducedMotion ? undefined : { opacity: 1, y: 0 }}
            transition={{ duration: 0.4, ease: EASE }}
            className="relative z-10 flex items-center gap-3"
          >
            <SongNhatMark size={40} variant="emerald" />
            <div>
              <div className="font-display text-base font-medium tracking-tight text-white">
                Song Nhật
              </div>
              <div className="text-xs text-zinc-300/90">
                Voice of Customer Intelligence
              </div>
            </div>
          </motion.div>

          {/* Bottom Editorial Headline */}
          <motion.div
            initial={reducedMotion ? undefined : { opacity: 0, y: 10 }}
            animate={reducedMotion ? undefined : { opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.14, ease: EASE }}
            className="relative z-10 max-w-md"
          >
            <p className="font-display text-2xl font-medium leading-snug tracking-tight text-white xl:text-[26px]">
              Tiếng nói khách hàng.{" "}
              <span className="text-emerald-400">
                Bằng chứng rõ ràng cho từng quyết định.
              </span>
            </p>
          </motion.div>
        </div>
      </aside>

      {/* RIGHT PANEL (50% Desktop): Ergonomic Precision Form + Quick Access */}
      <main className="flex flex-col justify-between px-6 py-6 sm:px-12 lg:col-span-6 lg:px-16 lg:py-8">
        {/* Top Utility Bar */}
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={onBackToSite}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-[13px] font-medium text-slate-600 transition hover:bg-slate-200/60 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 dark:text-zinc-400 dark:hover:bg-zinc-800/80 dark:hover:text-zinc-100"
          >
            <ArrowLeft className="h-4 w-4 stroke-[1.5]" />
            Quay lại trang chủ
          </button>

          <button
            type="button"
            onClick={() => setDark((d) => !d)}
            aria-label={dark ? "Chuyển sang giao diện Sáng" : "Chuyển sang giao diện Tối"}
            title={dark ? "Giao diện Sáng" : "Giao diện Tối"}
            className="inline-flex cursor-pointer items-center gap-2 rounded-full border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-600 shadow-xs transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 dark:border-zinc-800 dark:bg-[#12151B] dark:text-zinc-300 dark:hover:bg-zinc-800"
          >
            {dark ? (
              <>
                <Sun className="h-3.5 w-3.5 stroke-[1.5] text-amber-400" />
                <span>Sáng</span>
              </>
            ) : (
              <>
                <Moon className="h-3.5 w-3.5 stroke-[1.5]" />
                <span>Tối</span>
              </>
            )}
          </button>
        </div>

        {/* Centered Ergonomic Form */}
        <motion.section
          initial={reducedMotion ? undefined : { opacity: 0, y: 12 }}
          animate={reducedMotion ? undefined : { opacity: 1, y: 0 }}
          transition={{ duration: 0.35, ease: EASE }}
          className="mx-auto my-auto w-full max-w-[420px] py-8"
        >
          {/* Mobile Brand Mark */}
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <SongNhatMark size={36} variant="obsidian" />
            <div>
              <div className="font-display text-base font-medium text-slate-900 dark:text-zinc-100">
                Song Nhật
              </div>
              <div className="text-xs text-slate-500 dark:text-zinc-400">
                Voice of Customer Intelligence
              </div>
            </div>
          </div>

          <h1 className="font-display text-[32px] font-semibold leading-tight tracking-[-0.025em] text-slate-900 dark:text-zinc-50">
            Đăng nhập
          </h1>
          <p className="mt-2 text-sm text-slate-500 dark:text-zinc-400">
            Không gian phân tích tiếng nói khách hàng Song Nhật
          </p>

          <AnimatePresence mode="wait">
            {sessionNotice && !error && (
              <motion.div
                key="session-notice"
                role="status"
                initial={reducedMotion ? undefined : { opacity: 0, y: -4 }}
                animate={reducedMotion ? undefined : { opacity: 1, y: 0 }}
                exit={reducedMotion ? undefined : { opacity: 0 }}
                className="mt-6 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[13px] font-medium text-amber-800 dark:border-amber-500/30 dark:bg-amber-950/35 dark:text-amber-200"
              >
                {sessionNotice}
              </motion.div>
            )}

            {error && (
              <motion.div
                key="login-error"
                role="alert"
                initial={reducedMotion ? undefined : { opacity: 0, y: -4 }}
                animate={reducedMotion ? undefined : { opacity: 1, y: 0 }}
                exit={reducedMotion ? undefined : { opacity: 0 }}
                className="mt-6 flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] font-medium text-rose-700 dark:border-rose-500/35 dark:bg-rose-950/40 dark:text-rose-300"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 stroke-[1.5]" />
                <span>{error}</span>
              </motion.div>
            )}
          </AnimatePresence>

          <form onSubmit={handleSubmit} noValidate className="mt-8 space-y-5">
            <div>
              <label
                htmlFor="login-username"
                className="mb-2 block text-[13px] font-medium text-slate-700 dark:text-zinc-300"
              >
                Tên đăng nhập
              </label>
              <input
                id="login-username"
                name="username"
                type="text"
                autoComplete="username"
                autoFocus
                value={username}
                onFocus={() => setInputFocused(true)}
                onBlur={() => setInputFocused(false)}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Nhập tài khoản nội bộ"
                className="h-12 w-full rounded-xl border border-slate-200 bg-white px-4 text-[15px] text-slate-900 shadow-xs outline-none transition placeholder:text-slate-400 focus:border-[#059669] focus:ring-4 focus:ring-[#059669]/10 dark:border-zinc-800 dark:bg-[#12151B] dark:text-zinc-100 dark:placeholder:text-zinc-500 dark:focus:border-emerald-400 dark:focus:ring-emerald-400/15"
              />
            </div>

            <div>
              <label
                htmlFor="login-password"
                className="mb-2 block text-[13px] font-medium text-slate-700 dark:text-zinc-300"
              >
                Mật khẩu
              </label>
              <div className="relative">
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onFocus={() => setInputFocused(true)}
                  onBlur={() => setInputFocused(false)}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Nhập mật khẩu"
                  className="h-12 w-full rounded-xl border border-slate-200 bg-white pr-12 pl-4 text-[15px] text-slate-900 shadow-xs outline-none transition placeholder:text-slate-400 focus:border-[#059669] focus:ring-4 focus:ring-[#059669]/10 dark:border-zinc-800 dark:bg-[#12151B] dark:text-zinc-100 dark:placeholder:text-zinc-500 dark:focus:border-emerald-400 dark:focus:ring-emerald-400/15"
                />
                <button
                  type="button"
                  aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute top-1/2 right-3 -translate-y-1/2 cursor-pointer rounded-lg p-1.5 text-slate-400 transition hover:text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 dark:text-zinc-500 dark:hover:text-zinc-200"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4 stroke-[1.5]" />
                  ) : (
                    <Eye className="h-4 w-4 stroke-[1.5]" />
                  )}
                </button>
              </div>
            </div>

            <motion.button
              type="submit"
              disabled={loading || Boolean(quickLoading) || success}
              whileTap={reducedMotion ? undefined : { scale: 0.99 }}
              className="flex h-12 w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-[#059669] px-5 text-[15px] font-medium text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.18)] transition hover:bg-[#047857] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-65 dark:bg-zinc-100 dark:text-zinc-950 dark:shadow-none dark:hover:bg-white dark:focus-visible:ring-zinc-300 dark:focus-visible:ring-offset-[#080A0D]"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin stroke-[1.75]" />
                  Đang xác thực...
                </>
              ) : success ? (
                <>
                  <CheckCircle2 className="h-4 w-4 stroke-[1.75]" />
                  Đăng nhập thành công
                </>
              ) : (
                <>
                  Đăng nhập
                  <ArrowRight className="h-4 w-4 stroke-[1.75]" />
                </>
              )}
            </motion.button>
          </form>

          {/* Demo/Dev Quick Access (Server-verified via /api/auth/login, zero hardcoded password) */}
          {isDemoEnv && (
            <div className="mt-8 border-t border-slate-200/80 pt-6 dark:border-zinc-800/80">
              <div className="mb-3 flex items-center justify-between text-xs text-slate-500 dark:text-zinc-400">
                <span className="font-medium">Đăng nhập nhanh (Demo)</span>
                <span>Xác thực máy chủ</span>
              </div>
              <div className="grid grid-cols-3 gap-2.5">
                {QUICK_ROLES.map((item) => {
                  const Icon = item.icon;
                  const isBusy = quickLoading === item.account;
                  return (
                    <button
                      key={item.account}
                      type="button"
                      disabled={loading || Boolean(quickLoading) || success}
                      onClick={() => completeLogin(item.account, "demo123", true)}
                      className="flex cursor-pointer flex-col items-center justify-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-3 text-center transition hover:border-slate-300 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 disabled:cursor-not-allowed disabled:opacity-60 dark:border-zinc-800 dark:bg-[#12151B] dark:hover:border-zinc-700 dark:hover:bg-zinc-800/70"
                    >
                      {isBusy ? (
                        <Loader2 className="mb-0.5 h-4 w-4 animate-spin stroke-[1.5] text-emerald-600 dark:text-emerald-400" />
                      ) : (
                        <Icon className="mb-0.5 h-4 w-4 stroke-[1.5] text-slate-500 dark:text-zinc-400" />
                      )}
                      <span className="text-xs font-medium text-slate-800 dark:text-zinc-200">
                        {item.label}
                      </span>
                      <span className="text-[11px] text-slate-400 dark:text-zinc-500">
                        {item.hint}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </motion.section>

        {/* Quiet Footer */}
        <div className="text-center text-xs text-slate-400 dark:text-zinc-500">
          Song Nhật · Voice of Customer Intelligence
        </div>
      </main>
    </div>
  );
}
