import React, { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  Boxes,
  BrainCircuit,
  ChartNoAxesCombined,
  CircleGauge,
  ClipboardList,
  FlaskConical,
  HeartPulse,
  Leaf,
  PackageCheck,
  Scale,
  ShieldAlert,
  UsersRound,
  X,
} from "lucide-react";
import { LandingPage } from "./pages/LandingPage";
import {
  CapacityRecoveryPage,
  DiseaseTrendsPage,
  ExecutiveOverviewPage,
  SpendingEfficiencyPage,
  WorkforceIntelligencePage,
} from "./pages/AnalyticsPages";
import { PredictiveIntelligencePage, ResilienceIndexPage } from "./pages/PredictiveResiliencePages";
import { AiAssistantPage, DecisionWorkbenchPage } from "./pages/WorkbenchAssistantPages";
import { SupplyAvailabilityPage } from "./pages/SupplyAvailabilityPage";
import { ProcurementWastePage } from "./pages/ProcurementWastePage";
import { EnvironmentalImpactPage } from "./pages/EnvironmentalImpactPage";
import { SustainabilityScenariosPage } from "./pages/SustainabilityScenariosPage";
import { EarlyWarningCentrePage } from "./pages/EarlyWarningCentrePage";
import { apiGet, apiPost } from "./lib/api";

const NAV_ITEMS = [
  { id: "overview", label: "Executive overview", group: "Understand", icon: CircleGauge },
  { id: "capacity", label: "Capacity & recovery", group: "Understand", icon: HeartPulse },
  { id: "workforce", label: "Workforce", group: "Understand", icon: UsersRound },
  { id: "spending", label: "Spending & efficiency", group: "Understand", icon: BarChart3 },
  { id: "disease", label: "Disease trends", group: "Understand", icon: Activity },
  { id: "early_warning", label: "Early warning & actions", group: "Decide", icon: ShieldAlert },
  { id: "predictive", label: "Predictive intelligence", group: "Decide", icon: ChartNoAxesCombined },
  { id: "resilience", label: "Resilience index", group: "Decide", icon: Scale },
  { id: "workbench", label: "Decision workbench", group: "Decide", icon: FlaskConical },
  { id: "assistant", label: "AI assistant", group: "Decide", icon: BrainCircuit },
  { id: "supply", label: "Supply availability", group: "Operations", icon: PackageCheck },
  { id: "procurement_waste", label: "Procurement & waste", group: "Operations", icon: ClipboardList },
  { id: "environmental", label: "Environmental impact", group: "Operations", icon: Leaf },
  { id: "sustainability_scenarios", label: "Resource scenarios", group: "Operations", icon: Boxes },
];

const DEMO_PATH = [
  { id: "overview", label: "Evidence", next: "predictive", nextLabel: "Review the forecasts" },
  { id: "predictive", label: "Forecast", next: "early_warning", nextLabel: "Inspect early-warning alerts & actions" },
  { id: "early_warning", label: "Early warning", next: "workbench", nextLabel: "Compare decisions" },
  { id: "workbench", label: "Decision", next: "overview", nextLabel: "Return to evidence" },
];

export default function App() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [alertDrawerOpen, setAlertDrawerOpen] = useState(false);
  const [alertFeed, setAlertFeed] = useState<any>(null);
  const [dispatchingId, setDispatchingId] = useState<string | null>(null);
  const [activePage, setActivePage] = useState<string>("landing");
  const demoStep = DEMO_PATH.find((step) => step.id === activePage);

  const refreshAlertFeed = () => {
    apiGet("/api/intelligence/alerts").then(setAlertFeed).catch(() => {});
  };

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [activePage]);

  useEffect(() => {
    refreshAlertFeed();
  }, []);

  if (activePage === "landing") {
    return <LandingPage onNavigate={setActivePage} />;
  }

  const totalAlerts = alertFeed?.summary?.total_alerts ?? 0;
  const criticalAlerts = alertFeed?.summary?.critical_count ?? 0;

  return (
    <div className="app-shell flex min-h-screen">
      {/* Mobile Top Bar */}
      <div className="mobile-bar lg:hidden fixed top-0 inset-x-0 z-30 h-14 flex items-center justify-between px-4">
        <button
          type="button"
          onClick={() => setMobileNavOpen(true)}
          aria-label="Open navigation menu"
          className="mobile-menu-button"
        >
          ☰ Menu
        </button>
        <span className="text-sm font-bold tracking-tight">HealthResilience</span>
        <button
          type="button"
          onClick={() => setAlertDrawerOpen(true)}
          className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-bold text-rose-900"
        >
          <Bell size={13} />
          {totalAlerts}
        </button>
      </div>

      {mobileNavOpen && (
        <button
          type="button"
          aria-label="Close navigation menu"
          onClick={() => setMobileNavOpen(false)}
          className="fixed inset-0 z-40 bg-slate-950/60 lg:hidden"
        />
      )}

      {/* Slide-Over Early Warning Notification Drawer */}
      {alertDrawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/50">
          <div className="flex h-full w-full max-w-md flex-col border-l border-slate-200 bg-[#fdfefb] p-5 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <div className="text-[11px] font-extrabold uppercase tracking-wider text-teal-800">
                  EARLY WARNING & NOTIFICATIONS
                </div>
                <h2 className="text-base font-bold text-slate-900">
                  {totalAlerts} Active Signals ({criticalAlerts} Critical)
                </h2>
              </div>
              <button
                type="button"
                aria-label="Close alert drawer"
                onClick={() => setAlertDrawerOpen(false)}
                className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>

            <div className="my-3 flex-1 space-y-2.5 overflow-y-auto pr-1">
              {(alertFeed?.alerts || []).slice(0, 12).map((a: any) => (
                <div
                  key={a.alert_id}
                  className={`rounded-lg border p-3 text-xs ${
                    a.severity === "Critical" ? "border-rose-200 bg-rose-50/60" : "border-amber-200 bg-amber-50/50"
                  }`}
                >
                  <div className="flex items-center justify-between font-bold">
                    <span className={a.severity === "Critical" ? "text-rose-900" : "text-amber-900"}>
                      {a.severity.toUpperCase()} · {a.category}
                    </span>
                    <span className="text-[11px] text-slate-500">{a.system_code}</span>
                  </div>
                  <div className="mt-1 font-bold text-slate-900">{a.title}</div>
                  <p className="mt-1 text-slate-600">{a.recommended_action}</p>
                  <div className="mt-2 flex items-center gap-2">
                    <button
                      type="button"
                      disabled={dispatchingId === a.alert_id}
                      onClick={async () => {
                        setDispatchingId(a.alert_id);
                        try {
                          await apiPost(`/api/intelligence/alerts/${encodeURIComponent(a.alert_id)}/notify`, {
                            channel: "Clinical Ops Pager + Email",
                            recipient: "Regional Duty Officer",
                          });
                          setAlertFeed((prev: any) => {
                            if (!prev) return prev;
                            const remaining = (prev.alerts || []).filter((item: any) => item.alert_id !== a.alert_id);
                            return {
                              ...prev,
                              alerts: remaining,
                              summary: {
                                ...prev.summary,
                                total_alerts: Math.max(0, (prev.summary?.total_alerts ?? remaining.length + 1) - 1),
                                critical_count:
                                  a.severity === "Critical"
                                    ? Math.max(0, (prev.summary?.critical_count ?? 1) - 1)
                                    : prev.summary?.critical_count ?? 0,
                              },
                            };
                          });
                          refreshAlertFeed();
                        } finally {
                          setDispatchingId(null);
                        }
                      }}
                      className="rounded bg-teal-900 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-teal-800 disabled:opacity-50"
                    >
                      {dispatchingId === a.alert_id ? "Dispatching..." : "Dispatch Alert"}
                    </button>
                  </div>
                </div>
              ))}
            </div>

            <button
              type="button"
              onClick={() => {
                setAlertDrawerOpen(false);
                setActivePage("early_warning");
              }}
              className="w-full rounded-lg bg-teal-900 py-2.5 text-xs font-bold text-white hover:bg-teal-800"
            >
              Open Full Early Warning & Action Centre →
            </button>
          </div>
        </div>
      )}

      <aside
        className={`app-sidebar fixed inset-y-0 left-0 z-50 transform transition-transform duration-200 ${
          mobileNavOpen ? "translate-x-0" : "-translate-x-full"
        } lg:translate-x-0 lg:sticky lg:top-0 lg:h-screen lg:shrink-0 flex shrink-0 flex-col`}
      >
        <div className="sidebar-brand px-4 py-5">
          <div className="flex items-center gap-2 text-teal-800">
            <img src="/healthresilience-mark.svg" alt="" width="35" height="35" className="brand-mark" />
            <span className="sidebar-reveal text-base font-bold tracking-tight text-slate-900">HealthResilience</span>
          </div>
          <div className="sidebar-reveal mt-1 text-xs text-slate-500">Team Fusion · Health systems lab</div>
          <button
            type="button"
            aria-label="Close navigation menu"
            className="absolute right-4 top-4 lg:hidden"
            onClick={() => setMobileNavOpen(false)}
          >
            <X size={18} />
          </button>
          <button
            onClick={() => {
              setActivePage("landing");
              setMobileNavOpen(false);
            }}
            className="sidebar-home mt-5 inline-flex w-full items-center gap-2 px-3 py-2 text-sm font-semibold"
            aria-label="Project home"
            title="Project home"
          >
            <span aria-hidden="true">←</span>
            <span className="sidebar-reveal">Project home</span>
          </button>
        </div>

        <nav aria-label="Module navigation" className="flex-1 overflow-y-auto p-3">
          {NAV_ITEMS.map((item) => {
            const active = activePage === item.id;
            return (
              <React.Fragment key={item.id}>
                {NAV_ITEMS.findIndex((other) => other.group === item.group) === NAV_ITEMS.indexOf(item) && (
                  <div className="sidebar-group">{item.group}</div>
                )}
                <button
                  onClick={() => {
                    setActivePage(item.id);
                    setMobileNavOpen(false);
                  }}
                  aria-current={active ? "page" : undefined}
                  className={`sidebar-link flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm transition ${
                    active ? "is-active" : ""
                  }`}
                  aria-label={item.label}
                  title={item.label}
                >
                  <item.icon size={19} strokeWidth={1.8} aria-hidden="true" />
                  <span className="sidebar-reveal">{item.label}</span>
                </button>
              </React.Fragment>
            );
          })}
        </nav>

        <div className="sidebar-footer p-4 text-xs text-slate-600">
          <span className="sidebar-status">
            <span className="status-dot" />
            <span className="sidebar-reveal">Case study · synthetic data</span>
          </span>
          <p className="sidebar-reveal mt-2 leading-relaxed">
            Analysis and scenarios are for exploration. Human review remains required.
          </p>
        </div>
      </aside>

      <main className="min-w-0 w-full pt-14 lg:pt-0 flex-1 overflow-auto">
        <div className="workspace-topbar">
          <div className="topbar-path">
            <span>HealthResilience</span>
            <span>/</span>
            <strong>{NAV_ITEMS.find((item) => item.id === activePage)?.label}</strong>
          </div>
          <div className="topbar-context">
            <button
              type="button"
              onClick={() => setAlertDrawerOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-full border border-rose-200 bg-rose-50 px-3 py-1 text-[11px] font-extrabold text-rose-900 hover:bg-rose-100"
            >
              <Bell size={13} />
              <span>{totalAlerts} ALERTS ({criticalAlerts} CRITICAL)</span>
            </button>
            <span>2024 Q4 DATA SNAPSHOT</span>
            <span className="topbar-status">
              <i /> SYNTHETIC DATA
            </span>
          </div>
        </div>
        <div className="workspace-content mx-auto max-w-7xl">
          {demoStep && (
            <div className="demo-path" aria-label="Demo path">
              <span>DEMO PATH</span>
              {DEMO_PATH.map((step, index) => (
                <button
                  key={step.id}
                  className={activePage === step.id ? "current" : ""}
                  onClick={() => setActivePage(step.id)}
                  aria-current={activePage === step.id ? "step" : undefined}
                >
                  {index + 1}. {step.label}
                </button>
              ))}
            </div>
          )}
          {activePage === "overview" && <ExecutiveOverviewPage onNavigate={setActivePage} />}
          {activePage === "capacity" && <CapacityRecoveryPage />}
          {activePage === "workforce" && <WorkforceIntelligencePage />}
          {activePage === "spending" && <SpendingEfficiencyPage />}
          {activePage === "disease" && <DiseaseTrendsPage />}
          {activePage === "early_warning" && (
            <EarlyWarningCentrePage onNavigate={setActivePage} onAlertsUpdated={refreshAlertFeed} />
          )}
          {activePage === "predictive" && <PredictiveIntelligencePage />}
          {activePage === "resilience" && <ResilienceIndexPage />}
          {activePage === "workbench" && <DecisionWorkbenchPage />}
          {activePage === "assistant" && <AiAssistantPage />}
          {activePage === "supply" && <SupplyAvailabilityPage />}
          {activePage === "procurement_waste" && <ProcurementWastePage />}
          {activePage === "environmental" && <EnvironmentalImpactPage />}
          {activePage === "sustainability_scenarios" && <SustainabilityScenariosPage />}
          {demoStep && (
            <div className="demo-next">
              <div>
                <span>CONTINUE THE STORY</span>
                <p>{demoStep.nextLabel}</p>
              </div>
              <button onClick={() => setActivePage(demoStep.next)}>Next step →</button>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
