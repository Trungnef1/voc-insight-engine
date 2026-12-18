import React, { useCallback, useEffect, useState } from "react";
import { MotionConfig, motion } from "motion/react";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { FilterBar, type FilterState } from "@/components/layout/FilterBar";
import { Sidebar } from "@/components/layout/Sidebar";
import { Topbar, type DensityMode } from "@/components/layout/Topbar";
import { Card } from "@/components/ui/card";
import { apiRequest, clearSessionAuth, getSessionAuth, logoutWithRevocation, setSessionAuth } from "@/lib/api";
import { VI_WORKSPACE } from "@/locales/vi-VN-workspace";
import type { AIProviderInfo, FeedbackItem, OverviewData, RoleType, ViewType } from "@/types/voc";
import { ExplorerView } from "@/views/ExplorerView";
import { GovernanceView } from "@/views/GovernanceView";
import { IntakeView } from "@/views/IntakeView";
import { OverviewView } from "@/views/OverviewView";
import { ReportsView } from "@/views/ReportsView";
import { ReviewView } from "@/views/ReviewView";
import { ThemesView } from "@/views/ThemesView";
import { CopilotView } from "@/views/CopilotView";
import { LandingPage } from "@/views/LandingPage";
import { LoginPage } from "@/views/LoginPage";
import { PlatformPage } from "@/views/PlatformPage";
import { FeaturesPage } from "@/views/FeaturesPage";
import { TechnologyPage } from "@/views/TechnologyPage";
import { AboutPage } from "@/views/AboutPage";
import type { PublicRoute } from "@/components/landing/PublicNav";

const DEFAULT_FILTERS: FilterState = {
  period: "all",
  site: "all",
  channel: "all",
  product_id: "all",
  theme_id: "all",
  sentiment: "all",
  q: "",
  page: 1,
};

type SurfaceMode = PublicRoute | "login" | "workspace";

export default function App() {
  const [surfaceMode, setSurfaceMode] = useState<SurfaceMode>(() => {
    const sess = getSessionAuth();
    const h = window.location.hash;
    if (h === "#workspace") return sess ? "workspace" : "login";
    if (h === "#login") return "login";
    if (h === "#platform") return "platform";
    if (h === "#features") return "features";
    if (h === "#technology") return "technology";
    if (h === "#about") return "about";
    return "landing";
  });
  const [view, setView] = useState<ViewType>("overview");
  const [role, setRole] = useState<RoleType>(() => getSessionAuth()?.role || "admin");
  const [sessionNotice, setSessionNotice] = useState<string>(() =>
    window.location.hash === "#workspace" && !getSessionAuth()
      ? "Vui lòng đăng nhập để truy cập Intelligence Workspace."
      : ""
  );
  const [dark, setDark] = useState<boolean>(() => localStorage.getItem("voc-theme") === "dark");
  const [density, setDensity] = useState<DensityMode>(
    () => (localStorage.getItem("voc_density") === "compact" ? "compact" : "comfortable")
  );
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(
    () => localStorage.getItem("voc_sidebar_collapsed") === "true"
  );
  const [mobileOpen, setMobileOpen] = useState(false);
  const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [toast, setToast] = useState("");

  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [explorerData, setExplorerData] = useState<{ total: number; items: FeedbackItem[] }>({ total: 0, items: [] });
  const [reviewQueue, setReviewQueue] = useState<{ total_matching: number; items: FeedbackItem[] }>({
    total_matching: 0,
    items: [],
  });
  const [intakeData, setIntakeData] = useState<any>(null);
  const [reportsData, setReportsData] = useState<any>(null);
  const [actionsList, setActionsList] = useState<any[]>([]);
  const [govData, setGovData] = useState<any>(null);
  const [providers, setProviders] = useState<AIProviderInfo[]>([]);
  const [evalSummary, setEvalSummary] = useState<any>(null);
  const [intelData, setIntelData] = useState<any>(null);
  const [drawerItem, setDrawerItem] = useState<FeedbackItem | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("voc-theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    localStorage.setItem("voc_density", density);
  }, [density]);

  useEffect(() => {
    localStorage.setItem("voc_sidebar_collapsed", String(sidebarCollapsed));
  }, [sidebarCollapsed]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (surfaceMode !== "workspace") return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "[") {
        setSidebarCollapsed((c) => !c);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [surfaceMode]);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(""), 3200);
  };

  const loadView = useCallback(async () => {
    setLoading(true);
    setErrorMsg("");
    try {
      const ovQ = new URLSearchParams({
        period: filters.period,
        site: filters.site,
        channel: filters.channel,
        product_id: filters.product_id,
      });
      if (view === "overview") {
        setOverview(await apiRequest<OverviewData>(`/api/overview?${ovQ}`, role));
      } else if (view === "explorer" || view === "priority") {
        const eq = new URLSearchParams({
          period: filters.period,
          site: filters.site,
          channel: filters.channel,
          product_id: filters.product_id,
          theme_id: filters.theme_id,
          sentiment: filters.sentiment,
          priority_only: view === "priority" ? "true" : "false",
          q: filters.q,
          page: String(filters.page),
          page_size: "20",
        });
        const [ov, exp] = await Promise.all([
          apiRequest<OverviewData>(`/api/overview?${ovQ}`, role),
          apiRequest(`/api/explorer?${eq}`, role),
        ]);
        setOverview(ov);
        setExplorerData(exp);
      } else if (view === "themes") {
        const [ov, pv, ev] = await Promise.all([
          apiRequest<OverviewData>(`/api/overview?${ovQ}`, role),
          apiRequest<{ providers: AIProviderInfo[] }>("/api/ai/providers", role),
          apiRequest<any>("/api/ai/evaluation", role).catch(() => null),
        ]);
        setOverview(ov);
        setProviders(pv.providers || []);
        setEvalSummary(ev);
      } else if (view === "review") {
        const [rq, ov] = await Promise.all([
          apiRequest("/api/review/queue?mode=needs_review&limit=25", role),
          apiRequest<OverviewData>(`/api/overview?${ovQ}`, role),
        ]);
        setReviewQueue(rq);
        setOverview(ov);
      } else if (view === "intake") {
        const [intk, ov] = await Promise.all([
          apiRequest("/api/intake", role),
          apiRequest<OverviewData>(`/api/overview?${ovQ}`, role),
        ]);
        setIntakeData(intk);
        setOverview(ov);
      } else if (view === "reports") {
        const [rep, act] = await Promise.all([
          apiRequest("/api/reports", role),
          apiRequest("/api/actions", role),
        ]);
        setReportsData(rep);
        setActionsList(act.actions || []);
      } else if (view === "governance") {
        setGovData(await apiRequest("/api/governance", role));
      } else if (view === "copilot") {
        setIntelData(await apiRequest("/api/intelligence/summary", role));
      }
    } catch (e: any) {
      setErrorMsg(e.message);
    } finally {
      setLoading(false);
    }
  }, [filters, overview, role, view]);

  useEffect(() => {
    if (surfaceMode !== "workspace") return;
    loadView();
  }, [surfaceMode, view, role, filters.period, filters.site, filters.channel, filters.product_id, filters.theme_id, filters.sentiment, filters.page]);

  const openItemDrawer = async (recordId: string) => {
    try {
      setDrawerItem(await apiRequest<FeedbackItem>(`/api/item/${encodeURIComponent(recordId)}`, role));
    } catch (e: any) {
      showToast(`Lỗi: ${e.message}`);
    }
  };

  useEffect(() => {
    const onExpired = () => {
      setSessionNotice("Phiên làm việc đã hết hạn. Vui lòng đăng nhập lại.");
      window.location.hash = "login";
      setSurfaceMode("login");
    };
    window.addEventListener("voc:session-expired", onExpired);
    return () => window.removeEventListener("voc:session-expired", onExpired);
  }, []);

  const enterWorkspaceOrLogin = () => {
    if (getSessionAuth()) {
      window.location.hash = "workspace";
      setSurfaceMode("workspace");
    } else {
      setSessionNotice("Vui lòng đăng nhập để truy cập Intelligence Workspace.");
      window.location.hash = "login";
      setSurfaceMode("login");
    }
  };

  const navigatePublic = (route: PublicRoute) => {
    window.location.hash = route === "landing" ? "" : route;
    window.scrollTo({ top: 0, behavior: "auto" });
    setSurfaceMode(route);
  };

  const openLogin = () => {
    window.location.hash = "login";
    setSurfaceMode("login");
  };

  if (
    surfaceMode === "landing" ||
    surfaceMode === "platform" ||
    surfaceMode === "features" ||
    surfaceMode === "technology" ||
    surfaceMode === "about"
  ) {
    return (
      <MotionConfig reducedMotion="user">
        <div className="min-h-screen bg-[#050608] text-zinc-100">
          <motion.div
            key={surfaceMode}
            initial={{ opacity: 0.92 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.15, ease: "easeOut" }}
          >
            {surfaceMode === "landing" && (
              <LandingPage
                onNavigate={navigatePublic}
                onOpenLogin={openLogin}
                onEnterWorkspace={enterWorkspaceOrLogin}
              />
            )}
            {surfaceMode === "platform" && (
              <PlatformPage
                onNavigate={navigatePublic}
                onOpenLogin={openLogin}
                onEnterWorkspace={enterWorkspaceOrLogin}
              />
            )}
            {surfaceMode === "features" && (
              <FeaturesPage
                onNavigate={navigatePublic}
                onOpenLogin={openLogin}
                onEnterWorkspace={enterWorkspaceOrLogin}
              />
            )}
            {surfaceMode === "technology" && (
              <TechnologyPage
                onNavigate={navigatePublic}
                onOpenLogin={openLogin}
                onEnterWorkspace={enterWorkspaceOrLogin}
              />
            )}
            {surfaceMode === "about" && (
              <AboutPage
                onNavigate={navigatePublic}
                onOpenLogin={openLogin}
                onEnterWorkspace={enterWorkspaceOrLogin}
              />
            )}
          </motion.div>
        </div>
      </MotionConfig>
    );
  }

  if (surfaceMode === "login") {
    return (
      <MotionConfig reducedMotion="user">
        <LoginPage
          sessionNotice={sessionNotice}
          onBackToSite={() => {
            setSessionNotice("");
            window.location.hash = "";
            setSurfaceMode("landing");
          }}
          onSuccess={(chosenRole, username) => {
            setSessionNotice("");
            setRole(chosenRole);
            window.location.hash = "workspace";
            setSurfaceMode("workspace");
            showToast(`Đã đăng nhập: ${username} (${chosenRole})`);
          }}
        />
      </MotionConfig>
    );
  }

  return (
    <MotionConfig reducedMotion="user">
    <div
      data-density={density}
      className="flex min-h-screen bg-[#FAF9F6] text-slate-900 transition-colors dark:bg-[#111318] dark:text-zinc-100"
    >
      <Sidebar
        view={view}
        role={role}
        overview={overview}
        mobileOpen={mobileOpen}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        onCloseMobile={() => setMobileOpen(false)}
        onSelectView={setView}
        onBackToSite={() => {
          window.location.hash = "";
          setSurfaceMode("landing");
        }}
        onSignOut={() => {
          void logoutWithRevocation(role);
          setSessionNotice("Bạn đã đăng xuất và thu hồi phiên làm việc (SEC 02).");
          window.location.hash = "login";
          setSurfaceMode("login");
          showToast("Đã đăng xuất và thu hồi token phiên");
        }}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          view={view}
          overview={overview}
          dark={dark}
          density={density}
          onToggleDark={() => setDark((d) => !d)}
          onToggleDensity={() => setDensity((d) => (d === "comfortable" ? "compact" : "comfortable"))}
          onOpenMobile={() => setMobileOpen(true)}
          onRefresh={loadView}
          onGoReports={() => setView("reports")}
          onGoExplorer={() => setView("explorer")}
        />

        <main className="w-full px-4 py-5 lg:px-7">
          {(view === "overview" || view === "explorer") && (
            <FilterBar
              filters={filters}
              overview={overview}
              onChange={(patch) => setFilters((f) => ({ ...f, ...patch }))}
              onRefresh={loadView}
              onReset={() => setFilters(DEFAULT_FILTERS)}
            />
          )}

          {errorMsg && (
            <Card className="mb-4 border-red-200 bg-red-50 p-4 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300">
              Lỗi tải dữ liệu: {errorMsg}
            </Card>
          )}

          {loading && !overview && (
            <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="h-24 animate-pulse rounded-xl bg-slate-200/70 dark:bg-slate-800" />
              ))}
            </div>
          )}

          {view === "overview" && overview && (
            <OverviewView
              overview={overview}
              role={role}
              dark={dark}
              onSelectTheme={(tid) => {
                setFilters((f) => ({ ...f, theme_id: tid, page: 1 }));
                setView("explorer");
              }}
              onGoExplorer={() => setView("explorer")}
              onGoReview={() => setView("review")}
              onGoPriority={() => setView("priority")}
              onGoIntake={() => setView("intake")}
              onGoReports={() => setView("reports")}
              onGoGovernance={() => setView("governance")}
              onGoCopilot={() => setView("copilot")}
            />
          )}

          {(view === "explorer" || view === "priority") && (
            <ExplorerView
              priorityOnly={view === "priority"}
              role={role}
              filters={filters}
              data={explorerData}
              loading={loading}
              error={errorMsg}
              onChangeFilter={(patch) => setFilters((f) => ({ ...f, ...patch }))}
              onSearch={loadView}
              onInspect={openItemDrawer}
              onEnqueueReview={async (recordId) => {
                try {
                  await apiRequest("/api/review/enqueue", role, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                      record_id: recordId,
                      reason: "manual_review_requested_INS08",
                    }),
                  });
                  showToast(`Đã đưa ${recordId} vào hàng đợi kiểm duyệt (INS-08).`);
                  await loadView();
                } catch (e: any) {
                  showToast(`Lỗi đưa vào hàng đợi: ${e?.message || "Không thành công"}`);
                }
              }}
              onGoReview={() => setView("review")}
            />
          )}

          {view === "themes" && overview && (
            <ThemesView
              role={role}
              overview={overview}
              providers={providers}
              evalSummary={evalSummary}
              onDrillTheme={(tid) => {
                setFilters((f) => ({ ...f, theme_id: tid, page: 1 }));
                setView("explorer");
              }}
              onError={(m) => showToast(`Lỗi: ${m}`)}
            />
          )}

          {view === "review" && (
            <ReviewView role={role} queue={reviewQueue} onReload={loadView} onToast={showToast} />
          )}

          {view === "intake" && intakeData && (
            <IntakeView role={role} data={intakeData} onReload={loadView} onToast={showToast} />
          )}

          {view === "reports" && (
            <ReportsView
              role={role}
              reportsData={reportsData}
              actionsList={actionsList}
              loading={loading}
              error={errorMsg}
              onInspectRecord={openItemDrawer}
              onReload={loadView}
              onToast={showToast}
            />
          )}

          {view === "governance" && govData && (
            <GovernanceView data={govData} role={role} onToast={showToast} />
          )}

          {view === "copilot" && (
            <CopilotView
              role={role}
              intelData={intelData}
              onInspectRecord={openItemDrawer}
              onToast={showToast}
            />
          )}
        </main>
      </div>

      <EvidenceDrawer
        item={drawerItem}
        canDelete={role === "admin"}
        onDelete={async (id) => {
          try {
            await apiRequest(`/api/item/${encodeURIComponent(id)}`, role, { method: "DELETE" });
            setDrawerItem(null);
            showToast(`Đã xóa bản ghi ${id} (đã ghi deletion_ledger & cập nhật báo cáo).`);
            await loadView();
          } catch (e: any) {
            showToast(`Lỗi xóa bản ghi: ${e?.message || "Không thành công"}`);
          }
        }}
        onClose={() => setDrawerItem(null)}
        onCopyId={(id) => {
          navigator.clipboard?.writeText(id);
          showToast(VI_WORKSPACE.app.copiedRecordId(id));
        }}
      />

      {toast && (
        <div
          role="status"
          className="fixed right-5 bottom-5 z-50 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-medium text-slate-800 shadow-lg dark:border-emerald-500/35 dark:bg-[#1B1F27] dark:text-emerald-300"
        >
          {toast}
        </div>
      )}
    </div>
    </MotionConfig>
  );
}
