import type { RoleType, ViewType } from "@/types/voc";
import { VI_VN } from "@/locales/vi-VN";

export const THEME_LABELS: Record<string, string> = {
  product_quality: "Chất lượng & Vận hành thiết bị",
  technical_support: "Hỗ trợ kỹ thuật & Bảo hành",
  delivery_leadtime: "Tiến độ giao hàng & Cung ứng",
  customer_service: "Thái độ & Quy trình CSKH",
  pricing_quotation: "Báo giá & Thanh toán",
  safety_incident: "An toàn & Sự cố nghiêm trọng",
};

export const VIEW_TITLES: Record<ViewType, string> = {
  ...VI_VN.nav,
};

export function formatKw(kw: string[] | string | undefined): string {
  if (Array.isArray(kw)) return kw.join(", ");
  return String(kw || "");
}

export function sentVariant(s: string): "positive" | "negative" | "mixed" | "neutral" {
  if (s === "positive" || s === "negative" || s === "mixed") return s;
  return "neutral";
}

const tokenCache: Partial<Record<RoleType, string>> = {};
const tokenPending: Partial<Record<RoleType, Promise<string | null>>> = {};
const SESSION_KEY = "songnhat_voc_session";

export interface VocSession {
  role: RoleType;
  username: string;
  token?: string;
}

export function getSessionAuth(): VocSession | null {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as VocSession;
    return parsed && parsed.role ? parsed : null;
  } catch {
    return null;
  }
}

export function setSessionAuth(session: VocSession): void {
  try {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } catch {
    // ignore storage errors
  }
}

export function clearSessionAuth(): void {
  try {
    sessionStorage.removeItem(SESSION_KEY);
  } catch {
    // ignore
  }
}

export async function logoutWithRevocation(role: RoleType): Promise<void> {
  const token = await ensureAuthToken(role);
  if (token) {
    try {
      await fetch("/api/auth/logout", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
    } catch {
      // still clear local session on network error
    }
  }
  delete tokenCache[role];
  clearSessionAuth();
}

export async function downloadAuthenticatedFile(
  url: string,
  role: RoleType,
  fallbackFilename: string
): Promise<void> {
  const token = await ensureAuthToken(role);
  const headers: Record<string, string> = { "X-Voc-Role": role };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(url, { headers });
  if (res.status === 401) {
    clearSessionAuth();
    window.dispatchEvent(new CustomEvent("voc:session-expired"));
    throw new Error("Phiên làm việc đã hết hạn hoặc bị thu hồi (SEC 02).");
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { error?: string }).error || `HTTP ${res.status}`);
  }
  const blob = await res.blob();
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objUrl;
  a.download = fallbackFilename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(objUrl), 5000);
}

export async function loginWithCredentials(username: string, password: string): Promise<VocSession> {
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username: username.trim(), password }),
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 404 || res.status === 502 || res.status === 503) {
    throw new Error("Dịch vụ xác thực (/api/auth/login) chưa sẵn sàng trên máy chủ hiện tại.");
  }
  if (!res.ok) {
    throw new Error((data as { error?: string }).error || "Tên đăng nhập hoặc mật khẩu không hợp lệ.");
  }
  if (typeof data.token !== "string" || !data.token || typeof data.role !== "string") {
    throw new Error("Phản hồi xác thực từ máy chủ không hợp lệ.");
  }
  const session: VocSession = {
    role: data.role as RoleType,
    username: String(data.username || username.trim()),
    token: data.token,
  };
  tokenCache[session.role] = session.token;
  setSessionAuth(session);
  return session;
}

export async function ensureAuthToken(role: RoleType): Promise<string | null> {
  const sess = getSessionAuth();
  if (sess?.token && sess.role === role) return sess.token;
  if (tokenCache[role]) return tokenCache[role]!;
  return null;
}

export async function apiRequest<T = any>(
  url: string,
  role: RoleType,
  opts: RequestInit = {}
): Promise<T> {
  const token = await ensureAuthToken(role);
  const headers: Record<string, string> = {
    ...(opts.headers as Record<string, string> | undefined),
    "X-Voc-Role": role,
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(url, { ...opts, headers });
  if (res.status === 401) {
    clearSessionAuth();
    window.dispatchEvent(new CustomEvent("voc:session-expired"));
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error((data as { error?: string }).error || `HTTP ${res.status}`);
  }
  return data as T;
}
