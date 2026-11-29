import React, { useEffect, useState } from "react";
import { Activity, BarChart3, Boxes, BrainCircuit, ChartNoAxesCombined, CircleGauge, ClipboardList, FlaskConical, HeartPulse, Leaf, PackageCheck, Scale, UsersRound, X } from "lucide-react";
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

const NAV_ITEMS = [
  { id: "overview", label: "Executive overview", group: "Understand", icon: CircleGauge },
  { id: "capacity", label: "Capacity & recovery", group: "Understand", icon: HeartPulse },
  { id: "workforce", label: "Workforce", group: "Understand", icon: UsersRound },
  { id: "spending", label: "Spending & efficiency", group: "Understand", icon: BarChart3 },
  { id: "disease", label: "Disease trends", group: "Understand", icon: Activity },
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
  { id: "predictive", label: "Forecast", next: "workbench", nextLabel: "Compare decisions" },
  { id: "workbench", label: "Decision", next: "overview", nextLabel: "Return to evidence" },
];

export default function App() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [activePage, setActivePage] = useState<string>("landing");
  const demoStep = DEMO_PATH.find((step) => step.id === activePage);

  useEffect(() => { window.scrollTo(0, 0); }, [activePage]);

  if (activePage === "landing") {
    return <LandingPage onNavigate={setActivePage} />;
  }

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
        <span className="text-xs text-slate-500">Team Fusion</span>
      </div>
      {mobileNavOpen && (
        <button
          type="button"
          aria-label="Close navigation menu"
          onClick={() => setMobileNavOpen(false)}
          className="fixed inset-0 z-40 bg-slate-950/60 lg:hidden"
        />
      )}
      <aside className={`app-sidebar fixed inset-y-0 left-0 z-50 transform transition-transform duration-200 ${mobileNavOpen ? "translate-x-0" : "-translate-x-full"} lg:translate-x-0 lg:sticky lg:top-0 lg:h-screen lg:shrink-0 flex shrink-0 flex-col`}>
        <div className="sidebar-brand px-4 py-5">
          <div className="flex items-center gap-2 text-teal-800">
            <img src="/healthresilience-mark.svg" alt="" width="35" height="35" className="brand-mark" /><span className="sidebar-reveal text-base font-bold tracking-tight text-slate-900">HealthResilience</span>
          </div>
          <div className="sidebar-reveal mt-1 text-xs text-slate-500">Team Fusion · Health systems lab</div>
          <button type="button" aria-label="Close navigation menu" className="absolute right-4 top-4 lg:hidden" onClick={() => setMobileNavOpen(false)}><X size={18} /></button>
          <button
            onClick={() => { setActivePage("landing"); setMobileNavOpen(false); }}
            className="sidebar-home mt-5 inline-flex w-full items-center gap-2 px-3 py-2 text-sm font-semibold" aria-label="Project home" title="Project home"
          >
            <span aria-hidden="true">←</span><span className="sidebar-reveal">Project home</span>
          </button>
        </div>

        <nav aria-label="Module navigation" className="flex-1 overflow-y-auto p-3">
          {NAV_ITEMS.map((item) => {
            const active = activePage === item.id;
            return (
              <React.Fragment key={item.id}>
              {(NAV_ITEMS.findIndex((other) => other.group === item.group) === NAV_ITEMS.indexOf(item)) && <div className="sidebar-group">{item.group}</div>}
              <button
                onClick={() => { setActivePage(item.id); setMobileNavOpen(false); }}
                aria-current={active ? "page" : undefined}
                className={`sidebar-link flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm transition ${active ? "is-active" : ""}`}
                aria-label={item.label} title={item.label}
              >
                <item.icon size={19} strokeWidth={1.8} aria-hidden="true" /><span className="sidebar-reveal">{item.label}</span>
              </button>
              </React.Fragment>
            );
          })}
        </nav>

        <div className="sidebar-footer p-4 text-xs text-slate-600">
          <span className="sidebar-status"><span className="status-dot" /><span className="sidebar-reveal">Case study · synthetic data</span></span>
          <p className="sidebar-reveal mt-2 leading-relaxed">Analysis and scenarios are for exploration. Human review remains required.</p>
        </div>
      </aside>

      <main className="min-w-0 w-full pt-14 lg:pt-0 flex-1 overflow-auto">
        <div className="workspace-topbar"><div className="topbar-path"><span>HealthResilience</span><span>/</span><strong>{NAV_ITEMS.find((item) => item.id === activePage)?.label}</strong></div><div className="topbar-context"><span>2024 Q4 DATA SNAPSHOT</span><span className="topbar-status"><i /> SYNTHETIC DATA</span></div></div>
        <div className="workspace-content mx-auto max-w-7xl">
          {demoStep && (
            <div className="demo-path" aria-label="Demo path">
              <span>DEMO PATH</span>
              {DEMO_PATH.map((step, index) => (
                <button key={step.id} className={activePage === step.id ? "current" : ""} onClick={() => setActivePage(step.id)} aria-current={activePage === step.id ? "step" : undefined}>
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
          {activePage === "predictive" && <PredictiveIntelligencePage />}
          {activePage === "resilience" && <ResilienceIndexPage />}
          {activePage === "workbench" && <DecisionWorkbenchPage />}
          {activePage === "assistant" && <AiAssistantPage />}
          {activePage === "supply" && <SupplyAvailabilityPage />}
          {activePage === "procurement_waste" && <ProcurementWastePage />}
          {activePage === "environmental" && <EnvironmentalImpactPage />}
          {activePage === "sustainability_scenarios" && <SustainabilityScenariosPage />}
          {demoStep && (
            <div className="demo-next"><div><span>CONTINUE THE STORY</span><p>{demoStep.nextLabel}</p></div><button onClick={() => setActivePage(demoStep.next)}>Next step →</button></div>
          )}
        </div>
      </main>
    </div>
  );
}
