import { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "motion/react";
import {
  AlertTriangle,
  BarChart3,
  Bot,
  Building2,
  Check,
  Copy,
  Cpu,
  Database,
  Edit3,
  Eye,
  MessageSquare,
  MessageSquarePlus,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Table2,
  Trash2,
  User,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EChartBox, type ChartSpec } from "@/components/EChartBox";
import { apiRequest, sentVariant } from "@/lib/api";
import { formatNumberVi, sentimentLabelVi } from "@/locales/vi-VN";
import { VI_WORKSPACE } from "@/locales/vi-VN-workspace";
import type { RoleType } from "@/types/voc";

interface Citation {
  record_id: string;
  customer_id?: string;
  product_id?: string;
  channel?: string;
  theme_label?: string;
  sentiment: string;
  priority_flag?: boolean;
  evidence_span?: string;
  excerpt?: string;
}

interface CopilotReply {
  answer: string;
  intent: string;
  llm_mode?: string;
  blocked_by_rfp?: boolean;
  exclusion_code?: string;
  needs_clarification?: boolean;
  suggestions?: string[];
  chart_spec?: ChartSpec | null;
  citations: Citation[];
  grounded_metrics?: Record<string, any>;
}

interface ChatTurn {
  id: string;
  question: string;
  createdAt: string;
  reply?: CopilotReply;
  error?: string;
}

interface ChatSession {
  id: string;
  title: string;
  createdAt: string;
  updatedAt: string;
  turns: ChatTurn[];
}

interface IntelligenceSummary {
  extension_label?: string;
  role?: string;
  unknown_customer_items?: number;
  smart_alerts?: Array<{
    severity: string;
    category: string;
    title: string;
    detail: string;
  }>;
  product_intelligence?: Array<{
    product_id: string;
    items: number;
    cases: number;
    priority_flags: number;
    positive: number;
    negative: number;
    neutral: number;
    mixed: number;
    top_theme: string;
  }>;
  customer_360?: Array<{
    customer_id: string;
    items: number;
    cases: number;
    priority_flags: number;
    negative_items: number;
    channels: string[];
    latest_time: string;
  }>;
}

const STORAGE_KEY = "voc_copilot_sessions_v2";

const STARTER_CARDS = [
  {
    category: "Tổng quan",
    title: "Tổng hợp tình hình VoC hiện tại",
    prompt: "Tổng hợp nhanh tình hình VoC và các vấn đề nổi bật hiện nay",
  },
  {
    category: "Biểu đồ",
    title: "Vẽ biểu đồ phân bố chủ đề",
    prompt: "Vẽ biểu đồ phân bố chủ đề phản hồi khách hàng",
  },
  {
    category: "Cảnh báo",
    title: "Liệt kê sự cố an toàn ưu tiên",
    prompt: "Liệt kê các sự cố an toàn hoặc cảnh báo ưu tiên cần xử lý ngay",
  },
  {
    category: "Sản phẩm",
    title: "So sánh chất lượng giữa các sản phẩm",
    prompt: "So sánh chất lượng phản hồi giữa các sản phẩm",
  },
  {
    category: "Khách hàng",
    title: "Khách hàng B2B có rủi ro cao nhất",
    prompt: "Lịch sử tương tác của khách hàng có mức độ rủi ro cao nhất",
  },
  {
    category: "Hành động",
    title: "Đề xuất hành động cải thiện nội bộ",
    prompt: "Đề xuất các hành động cải thiện nội bộ ưu tiên",
  },
];

const cardShell =
  "rounded-xl border border-slate-200/80 bg-white transition-colors dark:border-zinc-800/80 dark:bg-[#181B22]";

const saasBtn =
  "rounded-lg font-sans text-xs font-medium normal-case tracking-normal shadow-none";

const pillBadge =
  "rounded-full px-2.5 py-0.5 font-sans text-[11px] font-medium normal-case tracking-normal";

function loadSavedSessions(): ChatSession[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((s) => s && typeof s.id === "string" && Array.isArray(s.turns));
  } catch {
    return [];
  }
}

function saveSessions(sessions: ChatSession[]) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(sessions.slice(0, 40)));
  } catch {
    // ignore quota errors
  }
}

function formatTimeShort(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

function formatDateShort(iso: string): string {
  try {
    const d = new Date(iso);
    const now = new Date();
    const sameDay =
      d.getDate() === now.getDate() &&
      d.getMonth() === now.getMonth() &&
      d.getFullYear() === now.getFullYear();
    if (sameDay) {
      return d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
    }
    return d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" });
  } catch {
    return "";
  }
}

function llmModeLabel(mode?: string): string {
  if (!mode) return "PostgreSQL Grounded";
  if (mode.startsWith("ollama:")) return `Ollama (${mode.slice(7)})`;
  if (mode.startsWith("external_api:")) return `API (${mode.slice(13)})`;
  if (mode === "deterministic_guard") return "RFP Guard";
  return "Xác định (Offline)";
}

function intentLabelVi(intent: string): string {
  const map: Record<string, string> = {
    summary: "Tổng hợp điều hành",
    chart_themes: "Biểu đồ chủ đề",
    product_intelligence: "Phân tích sản phẩm",
    customer_360: "Khách hàng 360°",
    priority_alerts: "Cảnh báo ưu tiên",
    safety_query: "Cảnh báo an toàn & ưu tiên",
    product_query: "Phân tích sản phẩm",
    customer_query: "Khách hàng 360°",
    trend_query: "Xu hướng theo kỳ",
    theme_query: "Phân tích chủ đề",
    action_recommendations: "Đề xuất hành động",
    clarification: "Cần làm rõ",
    out_of_scope: "Ngoài phạm vi RFP",
  };
  return map[intent] || intent;
}

function renderInlineMarkdown(line: string) {
  const parts = String(line || "").split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={idx} className="font-semibold text-slate-900 dark:text-zinc-50">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={idx}
          className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[12px] font-medium text-emerald-700 dark:bg-zinc-800 dark:text-emerald-300"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

function renderRichAnswer(text: string) {
  const lines = String(text || "").split("\n");
  return (
    <div className="space-y-1.5 text-[13.5px] leading-relaxed text-slate-800 dark:text-zinc-200">
      {lines.map((rawLine, idx) => {
        const line = rawLine.trimEnd();
        if (!line.trim()) return <div key={idx} className="h-1.5" />;
        if (line.startsWith("### ")) {
          return (
            <h4 key={idx} className="pt-1 font-display text-sm font-semibold text-slate-900 dark:text-zinc-50">
              {renderInlineMarkdown(line.slice(4))}
            </h4>
          );
        }
        if (line.startsWith("## ")) {
          return (
            <h3 key={idx} className="pt-1 font-display text-[15px] font-bold text-slate-900 dark:text-zinc-50">
              {renderInlineMarkdown(line.slice(3))}
            </h3>
          );
        }
        if (/^[-*•]\s+/.test(line.trim())) {
          return (
            <div key={idx} className="flex items-start gap-2 pl-1">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-500" />
              <div className="min-w-0 flex-1">{renderInlineMarkdown(line.trim().replace(/^[-*•]\s+/, ""))}</div>
            </div>
          );
        }
        if (/^\d+\.\s+/.test(line.trim())) {
          const match = line.trim().match(/^(\d+\.)\s+(.*)$/);
          if (match) {
            return (
              <div key={idx} className="flex items-start gap-2 pl-1">
                <span className="shrink-0 font-mono text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                  {match[1]}
                </span>
                <div className="min-w-0 flex-1">{renderInlineMarkdown(match[2])}</div>
              </div>
            );
          }
        }
        return <p key={idx}>{renderInlineMarkdown(line)}</p>;
      })}
    </div>
  );
}

export function CopilotView({
  role,
  intelData,
  onInspectRecord,
  onToast,
}: {
  role: RoleType;
  intelData?: IntelligenceSummary | null;
  onInspectRecord: (recordId: string) => void | Promise<void>;
  onToast?: (msg: string) => void;
}) {
  const [subTab, setSubTab] = useState<"copilot" | "product" | "customer">("copilot");
  const [sessions, setSessions] = useState<ChatSession[]>(() => loadSavedSessions());
  const [activeSessionId, setActiveSessionId] = useState<string | null>(() => {
    const saved = loadSavedSessions();
    return saved.length > 0 ? saved[0].id : null;
  });
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [historySearch, setHistorySearch] = useState("");
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");

  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [pendingQuestion, setPendingQuestion] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [showTableMap, setShowTableMap] = useState<Record<string, boolean>>({});

  const [intel, setIntel] = useState<IntelligenceSummary | null>(intelData || null);
  const [loadingIntel, setLoadingIntel] = useState(false);
  const [intelError, setIntelError] = useState("");

  const endRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    saveSessions(sessions);
  }, [sessions]);

  useEffect(() => {
    if (intelData) setIntel(intelData);
  }, [intelData]);

  const loadIntel = async () => {
    setLoadingIntel(true);
    setIntelError("");
    try {
      const data = await apiRequest<IntelligenceSummary>("/api/intelligence/summary", role);
      setIntel(data);
    } catch (e: any) {
      const msg = e.message || "Không thể tải dữ liệu phân tích tổng hợp";
      setIntelError(msg);
    } finally {
      setLoadingIntel(false);
    }
  };

  useEffect(() => {
    loadIntel();
  }, [role]);

  const activeSession = useMemo(
    () => sessions.find((s) => s.id === activeSessionId) || null,
    [sessions, activeSessionId]
  );

  const turns = activeSession?.turns || [];

  const latestLlmMode = useMemo(() => {
    for (let i = turns.length - 1; i >= 0; i--) {
      if (turns[i].reply?.llm_mode) return turns[i].reply!.llm_mode;
    }
    return undefined;
  }, [turns]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns.length, asking, activeSessionId]);

  const adjustTextareaHeight = () => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 150)}px`;
  };

  useEffect(() => {
    adjustTextareaHeight();
  }, [question]);

  const startNewChat = () => {
    setActiveSessionId(null);
    setQuestion("");
    setPendingQuestion("");
    textareaRef.current?.focus();
  };

  const deleteSession = (id: string) => {
    setSessions((prev) => {
      const next = prev.filter((s) => s.id !== id);
      if (activeSessionId === id) {
        setActiveSessionId(next.length > 0 ? next[0].id : null);
      }
      return next;
    });
    onToast?.("Đã xóa cuộc trò chuyện.");
  };

  const clearAllSessions = () => {
    if (!window.confirm("Bạn có chắc muốn xóa toàn bộ lịch sử trò chuyện AI?")) return;
    setSessions([]);
    setActiveSessionId(null);
    onToast?.("Đã xóa toàn bộ lịch sử trò chuyện.");
  };

  const commitRename = (id: string) => {
    const trimmed = editingTitle.trim();
    if (trimmed) {
      setSessions((prev) => prev.map((s) => (s.id === id ? { ...s, title: trimmed } : s)));
    }
    setEditingSessionId(null);
    setEditingTitle("");
  };

  const askCopilot = async (q?: string, replaceTurnId?: string) => {
    const query = (q ?? question).trim();
    if (!query || asking) return;
    setAsking(true);
    setPendingQuestion(query);
    if (!q) setQuestion("");

    const nowIso = new Date().toISOString();
    const turnId = replaceTurnId || `turn-${Date.now()}`;

    let targetSessionId = activeSessionId;
    let baseTurns: ChatTurn[] = turns;

    if (replaceTurnId && activeSession) {
      const idx = activeSession.turns.findIndex((t) => t.id === replaceTurnId);
      baseTurns = idx >= 0 ? activeSession.turns.slice(0, idx) : activeSession.turns;
    }

    if (!targetSessionId) {
      const newId = `chat-${Date.now()}`;
      const newSession: ChatSession = {
        id: newId,
        title: query.length > 44 ? `${query.slice(0, 44)}…` : query,
        createdAt: nowIso,
        updatedAt: nowIso,
        turns: [],
      };
      setSessions((prev) => [newSession, ...prev]);
      setActiveSessionId(newId);
      targetSessionId = newId;
      baseTurns = [];
    }

    try {
      const historyPayload = baseTurns.slice(-6).flatMap((t) => [
        { role: "user", content: t.question },
        ...(t.reply ? [{ role: "assistant", content: t.reply.answer, intent: t.reply.intent }] : []),
      ]);

      const res = await apiRequest<CopilotReply>("/api/copilot/ask", role, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: query, history: historyPayload }),
      });

      const completedTurn: ChatTurn = {
        id: turnId,
        question: query,
        createdAt: nowIso,
        reply: res,
      };

      setSessions((prev) =>
        prev
          .map((s) => {
            if (s.id !== targetSessionId) return s;
            const nextTurns = replaceTurnId
              ? s.turns.map((t) => (t.id === replaceTurnId ? completedTurn : t))
              : [...s.turns, completedTurn];
            return { ...s, updatedAt: new Date().toISOString(), turns: nextTurns };
          })
          .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
      );

      if (res.chart_spec) {
        setShowTableMap((m) => ({ ...m, [turnId]: false }));
      }
    } catch (e: any) {
      const msg = e.message || "Không thể gửi yêu cầu tới Trợ lý AI";
      const failedTurn: ChatTurn = {
        id: turnId,
        question: query,
        createdAt: nowIso,
        error: msg,
      };
      setSessions((prev) =>
        prev.map((s) =>
          s.id === targetSessionId
            ? {
                ...s,
                updatedAt: new Date().toISOString(),
                turns: replaceTurnId
                  ? s.turns.map((t) => (t.id === replaceTurnId ? failedTurn : t))
                  : [...s.turns, failedTurn],
              }
            : s
        )
      );
      onToast?.(msg);
    } finally {
      setAsking(false);
      setPendingQuestion("");
    }
  };

  const copyAnswer = async (turnId: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(turnId);
      onToast?.("Đã sao chép câu trả lời.");
      setTimeout(() => setCopiedId((c) => (c === turnId ? null : c)), 1800);
    } catch {
      onToast?.("Không thể sao chép tự động.");
    }
  };

  const filteredSessions = useMemo(() => {
    const q = historySearch.trim().toLowerCase();
    if (!q) return sessions;
    return sessions.filter(
      (s) =>
        s.title.toLowerCase().includes(q) ||
        s.turns.some(
          (t) =>
            t.question.toLowerCase().includes(q) ||
            (t.reply?.answer || "").toLowerCase().includes(q)
        )
    );
  }, [sessions, historySearch]);

  const products = intel?.product_intelligence || [];
  const customers = intel?.customer_360 || [];

  const productChartSpec: ChartSpec | null =
    products.length > 0
      ? {
          type: "bar",
          title: "Phân tích phản hồi theo sản phẩm",
          labels: products.slice(0, 8).map((p) => p.product_id),
          series: [
            { name: "Tiêu cực", data: products.slice(0, 8).map((p) => p.negative), color: "#EF4444" },
            { name: "Tích cực", data: products.slice(0, 8).map((p) => p.positive), color: "#10B981" },
            { name: "Ưu tiên", data: products.slice(0, 8).map((p) => p.priority_flags), color: "#F59E0B" },
          ],
        }
      : null;

  const customerChartSpec: ChartSpec | null =
    customers.length > 0
      ? {
          type: "bar",
          title: "Hồ sơ rủi ro khách hàng B2B",
          labels: customers.slice(0, 8).map((c) => c.customer_id),
          series: [
            { name: "Tổng phản hồi", data: customers.slice(0, 8).map((c) => c.items), color: "#0EA5E9" },
            { name: "Tiêu cực", data: customers.slice(0, 8).map((c) => c.negative_items), color: "#EF4444" },
            { name: "Cảnh báo ưu tiên", data: customers.slice(0, 8).map((c) => c.priority_flags), color: "#F59E0B" },
          ],
        }
      : null;

  return (
    <motion.div
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.16, ease: "easeOut" }}
      className="space-y-4"
    >
      {/* Top Compact Mode Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex flex-wrap items-center gap-1 rounded-xl border border-slate-200/80 bg-white p-1 dark:border-zinc-800 dark:bg-[#181B22]">
          <button
            type="button"
            onClick={() => setSubTab("copilot")}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              subTab === "copilot"
                ? "bg-emerald-600 text-white dark:bg-emerald-500 dark:text-zinc-950"
                : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-100"
            }`}
          >
            <Bot className="h-3.5 w-3.5" /> Trò chuyện AI
          </button>
          <button
            type="button"
            onClick={() => setSubTab("product")}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              subTab === "product"
                ? "bg-emerald-600 text-white dark:bg-emerald-500 dark:text-zinc-950"
                : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-100"
            }`}
          >
            <Package className="h-3.5 w-3.5" /> {VI_WORKSPACE.copilot.tabProducts}
          </button>
          <button
            type="button"
            onClick={() => setSubTab("customer")}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              subTab === "customer"
                ? "bg-emerald-600 text-white dark:bg-emerald-500 dark:text-zinc-950"
                : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-100"
            }`}
          >
            <Building2 className="h-3.5 w-3.5" /> {VI_WORKSPACE.copilot.tabCustomers}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="positive" className={`${pillBadge} gap-1`}>
            <ShieldCheck className="h-3 w-3" /> Số liệu trực tiếp PostgreSQL
          </Badge>
          <Badge
            variant="neutral"
            className={`${pillBadge} gap-1 border border-slate-200 bg-white text-slate-700 dark:border-zinc-700 dark:bg-[#181B22] dark:text-zinc-200`}
          >
            <Cpu className="h-3 w-3 text-emerald-500" /> {llmModeLabel(latestLlmMode)}
          </Badge>
        </div>
      </div>

      {/* === TAB 1: CHATGPT / GEMINI STYLE AI CHAT === */}
      {subTab === "copilot" && (
        <div className="flex h-[calc(100vh-175px)] min-h-[580px] overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-xs dark:border-zinc-800/90 dark:bg-[#14171D]">
          {/* Left Sidebar: Conversation History */}
          {sidebarOpen && (
            <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200/80 bg-slate-50/70 lg:w-72 dark:border-zinc-800/80 dark:bg-[#101318]">
              <div className="p-3">
                <button
                  type="button"
                  onClick={startNewChat}
                  className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-emerald-600 px-3.5 py-2.5 text-xs font-semibold text-white transition hover:bg-emerald-700 dark:bg-emerald-500 dark:text-zinc-950 dark:hover:bg-emerald-400"
                >
                  <MessageSquarePlus className="h-4 w-4" />
                  Đoạn chat mới
                </button>

                <div className="relative mt-2.5">
                  <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                  <input
                    value={historySearch}
                    onChange={(e) => setHistorySearch(e.target.value)}
                    placeholder="Tìm lịch sử trò chuyện..."
                    className="w-full rounded-lg border border-slate-200/90 bg-white py-1.5 pr-3 pl-8 text-xs text-slate-800 outline-none transition focus:border-emerald-500 dark:border-zinc-800 dark:bg-[#181B22] dark:text-zinc-100 dark:focus:border-emerald-400"
                  />
                </div>
              </div>

              <div className="flex-1 space-y-1 overflow-y-auto px-2 pb-2">
                <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-zinc-500">
                  Lịch sử trò chuyện ({filteredSessions.length})
                </div>

                {filteredSessions.length === 0 ? (
                  <div className="px-3 py-6 text-center text-xs text-slate-400 dark:text-zinc-500">
                    {sessions.length === 0
                      ? "Chưa có lịch sử. Hãy bắt đầu câu hỏi đầu tiên!"
                      : "Không tìm thấy đoạn chat phù hợp."}
                  </div>
                ) : (
                  filteredSessions.map((sess) => {
                    const isActive = sess.id === activeSessionId;
                    const isEditing = editingSessionId === sess.id;
                    return (
                      <div
                        key={sess.id}
                        className={`group flex items-center gap-2 rounded-xl px-2.5 py-2 text-xs transition ${
                          isActive
                            ? "bg-emerald-50 text-emerald-900 dark:bg-emerald-500/15 dark:text-emerald-200"
                            : "text-slate-700 hover:bg-slate-200/60 dark:text-zinc-300 dark:hover:bg-zinc-800/70"
                        }`}
                      >
                        <MessageSquare className="h-3.5 w-3.5 shrink-0 opacity-65" />
                        {isEditing ? (
                          <input
                            autoFocus
                            value={editingTitle}
                            onChange={(e) => setEditingTitle(e.target.value)}
                            onBlur={() => commitRename(sess.id)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") commitRename(sess.id);
                              if (e.key === "Escape") setEditingSessionId(null);
                            }}
                            className="min-w-0 flex-1 rounded border border-emerald-500 bg-white px-1.5 py-0.5 text-xs text-slate-900 outline-none dark:bg-zinc-900 dark:text-zinc-100"
                          />
                        ) : (
                          <button
                            type="button"
                            onClick={() => setActiveSessionId(sess.id)}
                            className="min-w-0 flex-1 cursor-pointer text-left"
                          >
                            <div className="truncate font-medium">{sess.title}</div>
                            <div className="mt-0.5 flex items-center gap-1.5 text-[10px] opacity-65">
                              <span>{sess.turns.length} lượt</span>
                              <span>·</span>
                              <span>{formatDateShort(sess.updatedAt)}</span>
                            </div>
                          </button>
                        )}

                        {!isEditing && (
                          <div className="flex shrink-0 items-center gap-0.5 opacity-0 transition group-hover:opacity-100">
                            <button
                              type="button"
                              title="Đổi tên"
                              onClick={(e) => {
                                e.stopPropagation();
                                setEditingSessionId(sess.id);
                                setEditingTitle(sess.title);
                              }}
                              className="cursor-pointer rounded p-1 text-slate-500 hover:bg-slate-300/60 hover:text-slate-900 dark:text-zinc-400 dark:hover:bg-zinc-700 dark:hover:text-zinc-100"
                            >
                              <Edit3 className="h-3 w-3" />
                            </button>
                            <button
                              type="button"
                              title="Xóa đoạn chat"
                              onClick={(e) => {
                                e.stopPropagation();
                                deleteSession(sess.id);
                              }}
                              className="cursor-pointer rounded p-1 text-slate-500 hover:bg-rose-100 hover:text-rose-600 dark:text-zinc-400 dark:hover:bg-rose-950/60 dark:hover:text-rose-400"
                            >
                              <Trash2 className="h-3 w-3" />
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>

              <div className="border-t border-slate-200/80 p-3 text-[11px] text-slate-500 dark:border-zinc-800/80 dark:text-zinc-400">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 font-medium text-emerald-700 dark:text-emerald-400">
                    <ShieldCheck className="h-3.5 w-3.5" /> RFP Guard EX-01..06
                  </span>
                  {sessions.length > 0 && (
                    <button
                      type="button"
                      onClick={clearAllSessions}
                      className="cursor-pointer text-[11px] text-slate-400 hover:text-rose-500 dark:text-zinc-500 dark:hover:text-rose-400"
                    >
                      Xóa hết
                    </button>
                  )}
                </div>
              </div>
            </aside>
          )}

          {/* Main Chat Panel */}
          <div className="flex min-w-0 flex-1 flex-col bg-white dark:bg-[#14171D]">
            {/* Chat Header */}
            <div className="flex items-center justify-between gap-3 border-b border-slate-200/80 px-4 py-2.5 dark:border-zinc-800/80">
              <div className="flex min-w-0 items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => setSidebarOpen((o) => !o)}
                  title={sidebarOpen ? "Ẩn lịch sử trò chuyện" : "Hiện lịch sử trò chuyện"}
                  className="cursor-pointer rounded-lg p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
                >
                  {sidebarOpen ? <PanelLeftClose className="h-4 w-4" /> : <PanelLeftOpen className="h-4 w-4" />}
                </button>
                <div className="min-w-0">
                  <div className="truncate text-sm font-semibold text-slate-900 dark:text-zinc-100">
                    {activeSession ? activeSession.title : "Trợ lý phân tích VoC AI"}
                  </div>
                </div>
              </div>

              {activeSession && (
                <button
                  type="button"
                  onClick={startNewChat}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-50 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
                >
                  <MessageSquarePlus className="h-3.5 w-3.5" /> Chat mới
                </button>
              )}
            </div>

            {/* Message Feed */}
            <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-8">
              <div className="mx-auto max-w-3xl space-y-6">
                {/* Empty Welcome Screen (Gemini / ChatGPT style) */}
                {turns.length === 0 && !asking && (
                  <div className="flex flex-col items-center justify-center py-8 text-center">
                    <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-500 to-teal-600 text-white shadow-md shadow-emerald-500/20">
                      <Sparkles className="h-7 w-7" />
                    </div>
                    <h2 className="mt-4 font-display text-xl font-bold tracking-tight text-slate-900 sm:text-2xl dark:text-zinc-50">
                      Xin chào! Tôi có thể phân tích gì cho bạn hôm nay?
                    </h2>
                    <p className="mt-2 max-w-xl text-xs leading-relaxed text-slate-500 sm:text-sm dark:text-zinc-400">
                      Trợ lý truy vấn trực tiếp dữ liệu thật trên PostgreSQL, hỗ trợ hỏi đáp nhiều lượt, vẽ biểu đồ động và luôn trích nguồn văn bản gốc.
                    </p>

                    <div className="mt-7 grid w-full grid-cols-1 gap-2.5 text-left sm:grid-cols-2 lg:grid-cols-3">
                      {STARTER_CARDS.map((card) => (
                        <button
                          key={card.title}
                          type="button"
                          onClick={() => askCopilot(card.prompt)}
                          className="group flex cursor-pointer flex-col justify-between rounded-xl border border-slate-200/80 bg-slate-50/60 p-3.5 transition hover:border-emerald-500/50 hover:bg-emerald-50/40 dark:border-zinc-800 dark:bg-[#181B22] dark:hover:border-emerald-500/40 dark:hover:bg-emerald-500/10"
                        >
                          <span className="text-[10px] font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
                            {card.category}
                          </span>
                          <span className="mt-1.5 text-xs font-medium text-slate-800 group-hover:text-emerald-950 dark:text-zinc-200 dark:group-hover:text-emerald-100">
                            {card.title}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* Conversation Turns */}
                {turns.map((t) => (
                  <div key={t.id} className="space-y-4">
                    {/* User Message Bubble (Right aligned) */}
                    <div className="flex justify-end">
                      <div className="flex max-w-[85%] items-end gap-2.5">
                        <div className="rounded-2xl rounded-br-sm bg-emerald-600 px-4 py-2.5 text-[13.5px] leading-relaxed text-white shadow-2xs dark:bg-emerald-600/90">
                          <div className="whitespace-pre-wrap">{t.question}</div>
                          <div className="mt-1 text-right text-[10px] text-emerald-100/80">
                            {formatTimeShort(t.createdAt)}
                          </div>
                        </div>
                        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-700 dark:bg-zinc-800 dark:text-zinc-200">
                          <User className="h-3.5 w-3.5" />
                        </div>
                      </div>
                    </div>

                    {/* Assistant Response (Left aligned) */}
                    <div className="flex items-start gap-3">
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-600 dark:bg-emerald-500/20 dark:text-emerald-400">
                        <Bot className="h-4 w-4" />
                      </div>

                      <div className="min-w-0 flex-1 space-y-3">
                        {/* Error Bubble */}
                        {t.error && (
                          <div className="rounded-2xl border border-rose-200 bg-rose-50/90 p-3.5 text-xs text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
                            <div className="font-semibold">Không thể xử lý câu hỏi</div>
                            <p className="mt-1">{t.error}</p>
                            <button
                              type="button"
                              onClick={() => askCopilot(t.question, t.id)}
                              className="mt-2 inline-flex cursor-pointer items-center gap-1 rounded-lg bg-rose-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-rose-700"
                            >
                              <RotateCcw className="h-3 w-3" /> Thử lại
                            </button>
                          </div>
                        )}

                        {/* Normal Reply */}
                        {t.reply && (
                          <div className="space-y-3">
                            {/* Header Badges */}
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-xs font-semibold text-slate-900 dark:text-zinc-100">
                                Trợ lý Song Nhật VoC
                              </span>
                              <Badge
                                variant={t.reply.blocked_by_rfp ? "negative" : "neutral"}
                                className={pillBadge}
                              >
                                {intentLabelVi(t.reply.intent)}
                              </Badge>
                              {t.reply.llm_mode && (
                                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600 dark:bg-zinc-800 dark:text-zinc-400">
                                  {llmModeLabel(t.reply.llm_mode)}
                                </span>
                              )}
                            </div>

                            {/* RFP Exclusion Banner */}
                            {t.reply.blocked_by_rfp && (
                              <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50/80 px-3.5 py-2.5 text-xs text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/35 dark:text-rose-300">
                                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                                <span>
                                  Ranh giới RFP <strong>{t.reply.exclusion_code || "EX"}</strong> đã kích hoạt để đảm bảo tuân thủ quy định phân tích.
                                </span>
                              </div>
                            )}

                            {/* Markdown Answer */}
                            <div className="rounded-2xl rounded-tl-sm border border-slate-200/70 bg-slate-50/60 px-4 py-3.5 dark:border-zinc-800/80 dark:bg-[#181B22]">
                              {renderRichAnswer(t.reply.answer)}

                              {/* Action Toolbar inside reply */}
                              <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-200/70 pt-2.5 dark:border-zinc-800/80">
                                <button
                                  type="button"
                                  onClick={() => copyAnswer(t.id, t.reply!.answer)}
                                  className="inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium text-slate-500 transition hover:bg-slate-200/70 hover:text-slate-900 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
                                >
                                  {copiedId === t.id ? (
                                    <>
                                      <Check className="h-3 w-3 text-emerald-500" /> Đã chép
                                    </>
                                  ) : (
                                    <>
                                      <Copy className="h-3 w-3" /> Sao chép
                                    </>
                                  )}
                                </button>
                                <button
                                  type="button"
                                  disabled={asking}
                                  onClick={() => askCopilot(t.question, t.id)}
                                  className="inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium text-slate-500 transition hover:bg-slate-200/70 hover:text-slate-900 disabled:opacity-40 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
                                >
                                  <RotateCcw className="h-3 w-3" /> Tạo lại
                                </button>
                              </div>
                            </div>

                            {/* Follow-up Suggestions */}
                            {t.reply.suggestions && t.reply.suggestions.length > 0 && (
                              <div className="flex flex-wrap gap-1.5">
                                {t.reply.suggestions.map((sug) => (
                                  <button
                                    key={sug}
                                    type="button"
                                    disabled={asking}
                                    onClick={() => askCopilot(sug)}
                                    className="cursor-pointer rounded-full border border-emerald-200 bg-emerald-50/70 px-3 py-1 text-[11px] font-medium text-emerald-800 transition hover:bg-emerald-100 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300 dark:hover:bg-emerald-500/20"
                                  >
                                    {sug}
                                  </button>
                                ))}
                              </div>
                            )}

                            {/* Grounded Metrics Mini-Bar */}
                            {t.reply.grounded_metrics &&
                              Object.keys(t.reply.grounded_metrics).length > 0 && (
                                <div className="flex flex-wrap items-center gap-2 rounded-xl border border-emerald-200/70 bg-emerald-50/40 px-3.5 py-2 text-[11px] dark:border-emerald-900/40 dark:bg-emerald-950/20">
                                  <span className="inline-flex items-center gap-1 font-semibold text-emerald-700 dark:text-emerald-400">
                                    <Database className="h-3 w-3" /> Số liệu xác thực:
                                  </span>
                                  {"valid_items" in t.reply.grounded_metrics && (
                                    <span className="rounded bg-white px-2 py-0.5 text-slate-700 dark:bg-zinc-900 dark:text-zinc-200">
                                      Hợp lệ: <strong>{formatNumberVi(t.reply.grounded_metrics.valid_items)}</strong>
                                    </span>
                                  )}
                                  {"known_cases" in t.reply.grounded_metrics && (
                                    <span className="rounded bg-white px-2 py-0.5 text-slate-700 dark:bg-zinc-900 dark:text-zinc-200">
                                      Vụ việc: <strong>{formatNumberVi(t.reply.grounded_metrics.known_cases)}</strong>
                                    </span>
                                  )}
                                  {"priority_flags" in t.reply.grounded_metrics && (
                                    <span className="rounded bg-white px-2 py-0.5 text-rose-700 dark:bg-zinc-900 dark:text-rose-400">
                                      Ưu tiên: <strong>{formatNumberVi(t.reply.grounded_metrics.priority_flags)}</strong>
                                    </span>
                                  )}
                                </div>
                              )}

                            {/* Dynamic ECharts Visualization */}
                            {t.reply.chart_spec && (
                              <div className="rounded-xl border border-slate-200/80 bg-white p-4 dark:border-zinc-800 dark:bg-[#181B22]">
                                <div className="mb-2 flex items-center justify-between gap-2">
                                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-800 dark:text-zinc-100">
                                    <BarChart3 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                                    {t.reply.chart_spec.title || "Biểu đồ phân tích"}
                                  </span>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setShowTableMap((m) => ({ ...m, [t.id]: !m[t.id] }))
                                    }
                                    className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600 hover:bg-slate-50 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
                                  >
                                    <Table2 className="h-3 w-3" />
                                    {showTableMap[t.id] ? "Ẩn bảng số" : "Xem bảng số"}
                                  </button>
                                </div>
                                <EChartBox spec={t.reply.chart_spec} height={260} />

                                {showTableMap[t.id] && t.reply.chart_spec.labels && (
                                  <div className="mt-3 overflow-x-auto rounded-lg border border-slate-200/80 dark:border-zinc-800">
                                    <table className="w-full text-left text-xs">
                                      <thead className="bg-slate-50 text-[11px] text-slate-500 dark:bg-zinc-900 dark:text-zinc-400">
                                        <tr>
                                          <th className="px-3 py-2 font-semibold">Danh mục</th>
                                          {(t.reply.chart_spec.series || []).map((s) => (
                                            <th key={s.name} className="px-3 py-2 text-right font-semibold">
                                              {s.name}
                                            </th>
                                          ))}
                                        </tr>
                                      </thead>
                                      <tbody className="divide-y divide-slate-100 dark:divide-zinc-800">
                                        {t.reply.chart_spec.labels.map((lbl, rowIdx) => (
                                          <tr key={lbl}>
                                            <td className="px-3 py-1.5 font-medium text-slate-800 dark:text-zinc-200">
                                              {lbl}
                                            </td>
                                            {(t.reply!.chart_spec!.series || []).map((s) => (
                                              <td
                                                key={s.name}
                                                className="px-3 py-1.5 text-right font-mono tabular-nums text-slate-700 dark:text-zinc-300"
                                              >
                                                {formatNumberVi(s.data[rowIdx] ?? 0)}
                                              </td>
                                            ))}
                                          </tr>
                                        ))}
                                      </tbody>
                                    </table>
                                  </div>
                                )}
                              </div>
                            )}

                            {/* Citations */}
                            {t.reply.citations && t.reply.citations.length > 0 && (
                              <div className="space-y-2">
                                <div className="text-[11px] font-semibold text-slate-500 dark:text-zinc-400">
                                  Bằng chứng trích nguồn ({t.reply.citations.length})
                                </div>
                                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                                  {t.reply.citations.map((c) => (
                                    <div
                                      key={c.record_id}
                                      className="flex flex-col justify-between rounded-xl border border-slate-200/80 bg-white p-3 transition hover:border-emerald-400/60 dark:border-zinc-800 dark:bg-[#181B22]"
                                    >
                                      <div>
                                        <div className="flex items-center justify-between gap-2">
                                          <span className="font-mono text-xs font-semibold text-emerald-700 dark:text-emerald-400">
                                            {c.record_id}
                                          </span>
                                          <Badge variant={sentVariant(c.sentiment)} className={pillBadge}>
                                            {sentimentLabelVi(c.sentiment)}
                                          </Badge>
                                        </div>
                                        <div className="mt-0.5 text-[11px] text-slate-500 dark:text-zinc-400">
                                          {c.channel || "unknown"} · {c.product_id || "unknown"}
                                        </div>
                                        <p className="mt-1.5 line-clamp-2 text-xs text-slate-700 dark:text-zinc-300">
                                          “{c.evidence_span || c.excerpt || ""}”
                                        </p>
                                      </div>
                                      <button
                                        type="button"
                                        onClick={() => onInspectRecord(c.record_id)}
                                        className="mt-2 inline-flex w-fit cursor-pointer items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:border-emerald-500 hover:text-emerald-700 dark:border-zinc-700 dark:text-zinc-300 dark:hover:border-emerald-400 dark:hover:text-emerald-300"
                                      >
                                        <Eye className="h-3 w-3" /> Xem gốc
                                      </button>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                ))}

                {/* Live Pending User Turn + Thinking Indicator */}
                {asking && (
                  <div className="space-y-4">
                    {pendingQuestion && (
                      <div className="flex justify-end">
                        <div className="flex max-w-[85%] items-end gap-2.5">
                          <div className="rounded-2xl rounded-br-sm bg-emerald-600 px-4 py-2.5 text-[13.5px] leading-relaxed text-white">
                            {pendingQuestion}
                          </div>
                          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-700 dark:bg-zinc-800 dark:text-zinc-200">
                            <User className="h-3.5 w-3.5" />
                          </div>
                        </div>
                      </div>
                    )}
                    <div className="flex items-start gap-3">
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-600 dark:bg-emerald-500/20 dark:text-emerald-400">
                        <Bot className="h-4 w-4 animate-pulse" />
                      </div>
                      <div className="flex items-center gap-2.5 rounded-2xl border border-slate-200/70 bg-slate-50 px-4 py-3 text-xs text-slate-600 dark:border-zinc-800 dark:bg-[#181B22] dark:text-zinc-300">
                        <span className="flex gap-1">
                          <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:-0.2s]" />
                          <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:-0.1s]" />
                          <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500" />
                        </span>
                        <span>Đang truy vấn PostgreSQL và tổng hợp câu trả lời...</span>
                      </div>
                    </div>
                  </div>
                )}

                <div ref={endRef} />
              </div>
            </div>

            {/* Sticky Bottom Composer (ChatGPT / Gemini Style) */}
            <div className="border-t border-slate-200/80 bg-white/95 px-4 py-3 backdrop-blur-xs sm:px-8 dark:border-zinc-800/80 dark:bg-[#14171D]/95">
              <div className="mx-auto max-w-3xl">
                <div className="flex items-end gap-2 rounded-2xl border border-slate-300/90 bg-slate-50/70 px-3 py-2 transition focus-within:border-emerald-500 focus-within:bg-white focus-within:ring-2 focus-within:ring-emerald-500/20 dark:border-zinc-700/90 dark:bg-[#1B1F27] dark:focus-within:border-emerald-400 dark:focus-within:bg-[#1B1F27]">
                  <textarea
                    ref={textareaRef}
                    rows={1}
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        if (!asking && question.trim()) askCopilot();
                      }
                    }}
                    placeholder="Nhắn tin cho Trợ lý VoC AI... (Enter để gửi, Shift+Enter xuống dòng)"
                    className="max-h-36 min-h-[24px] flex-1 resize-none bg-transparent py-1 text-[13.5px] leading-relaxed text-slate-900 outline-none placeholder:text-slate-400 dark:text-zinc-100 dark:placeholder:text-zinc-500"
                  />
                  {question && !asking && (
                    <button
                      type="button"
                      onClick={() => setQuestion("")}
                      className="mb-1 cursor-pointer rounded-lg p-1.5 text-slate-400 hover:bg-slate-200/70 hover:text-slate-700 dark:hover:bg-zinc-800 dark:hover:text-zinc-200"
                      title="Xóa nội dung"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={asking || !question.trim()}
                    onClick={() => askCopilot()}
                    className="mb-0.5 flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-xl bg-emerald-600 text-white transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-40 dark:bg-emerald-500 dark:text-zinc-950 dark:hover:bg-emerald-400"
                    title="Gửi tin nhắn"
                  >
                    {asking ? (
                      <RefreshCw className="h-4 w-4 animate-spin" />
                    ) : (
                      <Send className="h-4 w-4" />
                    )}
                  </button>
                </div>
                <div className="mt-1.5 text-center text-[11px] text-slate-400 dark:text-zinc-500">
                  Mọi con số đều được xác thực trực tiếp từ PostgreSQL · Tuân thủ ranh giới RFP (EX-01..EX-06)
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* === TAB 2: PRODUCT INTELLIGENCE === */}
      {subTab === "product" && (
        <div className="space-y-4">
          {intelError && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700 dark:border-rose-900/50 dark:bg-rose-950/40 dark:text-rose-300">
              {intelError}
            </div>
          )}
          <div className={`${cardShell} p-5`}>
            <div className="mb-4 flex items-center justify-between gap-2">
              <div>
                <h3 className="font-display text-sm font-bold text-slate-900 dark:text-zinc-50">
                  Phân tích chất lượng theo dòng sản phẩm
                </h3>
                <p className="text-xs text-slate-500 dark:text-zinc-400">
                  Tổng hợp từ dữ liệu phản hồi hợp lệ trên PostgreSQL
                </p>
              </div>
              <Button onClick={loadIntel} disabled={loadingIntel} className={saasBtn}>
                <RefreshCw className={`h-3.5 w-3.5 ${loadingIntel ? "animate-spin" : ""}`} /> Làm mới
              </Button>
            </div>
            {productChartSpec ? (
              <EChartBox spec={productChartSpec} height={300} />
            ) : (
              <div className="py-10 text-center text-xs text-slate-500 dark:text-zinc-400">
                Chưa có dữ liệu sản phẩm.
              </div>
            )}
          </div>

          {products.length > 0 && (
            <div className={`${cardShell} overflow-hidden`}>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200/80 bg-slate-50/80 text-[11px] uppercase text-slate-500 dark:border-zinc-800 dark:bg-zinc-900/60 dark:text-zinc-400">
                    <tr>
                      <th className="px-4 py-3 font-semibold">Sản phẩm</th>
                      <th className="px-4 py-3 text-right font-semibold">Phản hồi</th>
                      <th className="px-4 py-3 text-right font-semibold">Vụ việc</th>
                      <th className="px-4 py-3 text-right font-semibold">Tích cực</th>
                      <th className="px-4 py-3 text-right font-semibold">Tiêu cực</th>
                      <th className="px-4 py-3 text-right font-semibold">Ưu tiên</th>
                      <th className="px-4 py-3 font-semibold">Chủ đề chính</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-zinc-800/80">
                    {products.map((p) => (
                      <tr key={p.product_id} className="hover:bg-slate-50/70 dark:hover:bg-zinc-900/40">
                        <td className="px-4 py-3 font-mono font-semibold text-slate-900 dark:text-zinc-100">
                          {p.product_id}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums">{formatNumberVi(p.items)}</td>
                        <td className="px-4 py-3 text-right tabular-nums">{formatNumberVi(p.cases)}</td>
                        <td className="px-4 py-3 text-right tabular-nums text-emerald-600 dark:text-emerald-400">
                          {formatNumberVi(p.positive)}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums text-rose-600 dark:text-rose-400">
                          {formatNumberVi(p.negative)}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums font-semibold text-amber-600 dark:text-amber-400">
                          {formatNumberVi(p.priority_flags)}
                        </td>
                        <td className="px-4 py-3 text-slate-600 dark:text-zinc-300">{p.top_theme}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* === TAB 3: CUSTOMER 360 === */}
      {subTab === "customer" && (
        <div className="space-y-4">
          <div className={`${cardShell} p-5`}>
            <div className="mb-4 flex items-center justify-between gap-2">
              <div>
                <h3 className="font-display text-sm font-bold text-slate-900 dark:text-zinc-50">
                  Hồ sơ khách hàng B2B 360°
                </h3>
                <p className="text-xs text-slate-500 dark:text-zinc-400">
                  Theo dõi tần suất tương tác, phản hồi tiêu cực và cảnh báo an toàn theo từng khách hàng định danh
                </p>
              </div>
              <Button onClick={loadIntel} disabled={loadingIntel} className={saasBtn}>
                <RefreshCw className={`h-3.5 w-3.5 ${loadingIntel ? "animate-spin" : ""}`} /> Làm mới
              </Button>
            </div>
            {customerChartSpec ? (
              <EChartBox spec={customerChartSpec} height={300} />
            ) : (
              <div className="py-10 text-center text-xs text-slate-500 dark:text-zinc-400">
                Chưa có dữ liệu khách hàng định danh.
              </div>
            )}
          </div>

          {customers.length > 0 && (
            <div className={`${cardShell} overflow-hidden`}>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200/80 bg-slate-50/80 text-[11px] uppercase text-slate-500 dark:border-zinc-800 dark:bg-zinc-900/60 dark:text-zinc-400">
                    <tr>
                      <th className="px-4 py-3 font-semibold">Mã khách hàng</th>
                      <th className="px-4 py-3 text-right font-semibold">Phản hồi</th>
                      <th className="px-4 py-3 text-right font-semibold">Vụ việc</th>
                      <th className="px-4 py-3 text-right font-semibold">Tiêu cực</th>
                      <th className="px-4 py-3 text-right font-semibold">Ưu tiên</th>
                      <th className="px-4 py-3 font-semibold">Kênh tương tác</th>
                      <th className="px-4 py-3 font-semibold">Gần nhất</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-zinc-800/80">
                    {customers.map((c) => (
                      <tr key={c.customer_id} className="hover:bg-slate-50/70 dark:hover:bg-zinc-900/40">
                        <td className="px-4 py-3 font-mono font-semibold text-slate-900 dark:text-zinc-100">
                          {c.customer_id}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums">{formatNumberVi(c.items)}</td>
                        <td className="px-4 py-3 text-right tabular-nums">{formatNumberVi(c.cases)}</td>
                        <td className="px-4 py-3 text-right tabular-nums text-rose-600 dark:text-rose-400">
                          {formatNumberVi(c.negative_items)}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums font-semibold text-amber-600 dark:text-amber-400">
                          {formatNumberVi(c.priority_flags)}
                        </td>
                        <td className="px-4 py-3 text-slate-600 dark:text-zinc-300">
                          {(c.channels || []).join(", ")}
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] text-slate-500 dark:text-zinc-400">
                          {c.latest_time || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </motion.div>
  );
}
