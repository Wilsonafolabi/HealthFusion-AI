import React, { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Bot,
  BrainCircuit,
  DollarSign,
  HeartPulse,
  Home,
  LayoutDashboard,
  Leaf,
  PackageCheck,
  Recycle,
  Scale,
  ShieldCheck,
  Sliders,
  Users,
} from "lucide-react";
import { apiGet } from "./lib/api";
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
  { id: "overview", label: "1. Executive Overview", icon: LayoutDashboard },
  { id: "capacity", label: "2. Capacity & Recovery", icon: Activity },
  { id: "workforce", label: "3. Workforce Intelligence", icon: Users },
  { id: "spending", label: "4. Spending & Efficiency", icon: DollarSign },
  { id: "disease", label: "5. Disease Trends", icon: HeartPulse },
  { id: "predictive", label: "6. Predictive Intelligence", icon: BrainCircuit },
  { id: "resilience", label: "7. Resilience Index", icon: BarChart3 },
  { id: "workbench", label: "8. Decision Workbench", icon: Scale },
  { id: "assistant", label: "9. AI Healthcare Assistant", icon: Bot },
  { id: "supply", label: "10. Supply Availability", icon: PackageCheck },
  { id: "procurement_waste", label: "11. Procurement & Waste", icon: Recycle },
  { id: "environmental", label: "12. Environmental Impact", icon: Leaf },
  { id: "sustainability_scenarios", label: "13. Resource Scenarios", icon: Sliders },
];

export default function App() {
  const [activePage, setActivePage] = useState<string>("landing");
  const [health, setHealth] = useState<any>(null);

  useEffect(() => {
    apiGet("/api/health").then(setHealth).catch(() => setHealth(null));
  }, []);

  if (activePage === "landing") {
    return <LandingPage onNavigate={setActivePage} />;
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200 bg-slate-900 text-slate-100">
        <div className="border-b border-slate-800 px-5 py-4">
          <div className="flex items-center gap-2 text-teal-400">
            <ShieldCheck className="h-6 w-6" />
            <span className="text-base font-extrabold tracking-tight text-white">HealthResilience AI</span>
          </div>
          <div className="mt-1 text-[11px] text-slate-400">Team Fusion ? Decision Intelligence</div>
          <button
            onClick={() => setActivePage("landing")}
            className="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 transition hover:bg-slate-800 hover:text-white"
          >
            <Home className="h-3.5 w-3.5 text-teal-400" />
            Back to Landing Page
          </button>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActivePage(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-1.5 text-left text-xs font-medium transition ${
                  active
                    ? "bg-teal-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-4 text-[11px] text-slate-400">
          <div className="flex items-center justify-between">
            <span>Clinical AI Assistant:</span>
            <span className={health?.groq_configured ? "font-semibold text-emerald-400" : "text-amber-400"}>
              {health?.groq_configured ? "Online" : "Standby"}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between">
            <span>Governance Audit:</span>
            <span className={health?.typesafe_jev_configured ? "font-semibold text-emerald-400" : "text-amber-400"}>
              {health?.typesafe_jev_configured ? "Active" : "Standby"}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between">
            <span>Analytical Engines:</span>
            <span className="font-semibold text-slate-200">20 verified</span>
          </div>
        </div>
      </aside>

      <main className="min-w-0 w-full pt-14 lg:pt-0 flex-1 overflow-auto p-6 lg:p-8">
        <div className="mx-auto max-w-7xl">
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
        </div>
      </main>
    </div>
  );
}
