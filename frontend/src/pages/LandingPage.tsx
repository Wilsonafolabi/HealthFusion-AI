import React, { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Bot,
  BrainCircuit,
  CheckCircle2,
  DollarSign,
  HeartPulse,
  LayoutDashboard,
  Scale,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";
import { apiGet, num } from "../lib/api";

const MODULES = [
  {
    id: "overview",
    step: "01",
    title: "Executive Overview",
    desc: "Cross-national KPIs, pandemic recovery trajectories, and top/bottom country resilience benchmarks.",
    icon: LayoutDashboard,
  },
  {
    id: "capacity",
    step: "02",
    title: "Capacity & Recovery",
    desc: "Quarterly ICU occupancy, ED 4-hour turnaround, bed capacity, and UK vs EU/OECD peer recovery gaps.",
    icon: Activity,
  },
  {
    id: "workforce",
    step: "03",
    title: "Workforce Intelligence",
    desc: "Annual Q4-aligned clinician density, vacancy pressures, and burnout dynamics across income tiers.",
    icon: Users,
  },
  {
    id: "spending",
    step: "04",
    title: "Spending & Efficiency",
    desc: "Per-capita healthcare expenditure evaluated against length-of-stay and readmission efficiency proxies.",
    icon: DollarSign,
  },
  {
    id: "disease",
    step: "05",
    title: "Disease Trends",
    desc: "Cardiovascular prevalence, diabetes burden, and recorded cancer incidence across WHO regions.",
    icon: HeartPulse,
  },
  {
    id: "predictive",
    step: "06",
    title: "Predictive Intelligence",
    desc: "Out-of-time 2025 Q1 forecasts with 90% prediction intervals and local feature risk attributions.",
    icon: BrainCircuit,
  },
  {
    id: "resilience",
    step: "07",
    title: "Resilience Index",
    desc: "3-Pillar CES bottleneck-sensitive scoring reconciled with 4-dimension linear rankings.",
    icon: BarChart3,
  },
  {
    id: "workbench",
    step: "08",
    title: "Decision Workbench",
    desc: "Constrained resource allocation, Monte Carlo stress testing, governance audit, and executive sign-off.",
    icon: Scale,
  },
  {
    id: "assistant",
    step: "09",
    title: "AI Healthcare Assistant",
    desc: "Natural-language intelligence grounded directly in 15 verified deterministic analytical engines.",
    icon: Bot,
  },
];

export function LandingPage({ onNavigate }: { onNavigate: (page: string) => void }) {
  const [overview, setOverview] = useState<any>(null);

  useEffect(() => {
    apiGet("/api/overview").then(setOverview).catch(() => setOverview(null));
  }, []);

  const kpis = overview?.kpis;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-700 text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <div className="text-base font-extrabold tracking-tight text-slate-900">HealthResilience AI</div>
              <div className="text-[11px] font-medium text-slate-500">Team Fusion ? Healthcare Decision Intelligence</div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => onNavigate("workbench")}
              className="hidden rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 sm:inline-flex"
            >
              Decision Workbench
            </button>
            <button
              onClick={() => onNavigate("overview")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-xs font-bold text-white shadow-sm hover:bg-teal-800"
            >
              Launch Platform
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </header>

      <section className="relative overflow-hidden border-b border-slate-200 bg-gradient-to-br from-slate-950 via-slate-900 to-teal-950 text-white">
        <div className="mx-auto max-w-7xl px-6 py-16 lg:py-20">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-full border border-teal-400/30 bg-teal-500/10 px-3.5 py-1 text-xs font-semibold text-teal-300">
              <Sparkles className="h-3.5 w-3.5" />
              <span>End-to-End Health System Surveillance, Forecasting & Governance</span>
            </div>

            <h1 className="mt-5 text-3xl font-extrabold tracking-tight text-white sm:text-5xl sm:leading-tight">
              Anticipate Hospital Strain. Optimise Resilience. Govern Every Decision.
            </h1>

            <p className="mt-4 text-sm leading-relaxed text-slate-300 sm:text-base">
              HealthResilience AI unifies longitudinal health-system surveillance, out-of-time capacity forecasting,
              bottleneck-sensitive resilience scoring, constrained multi-pillar resource allocation, and audited
              human-in-the-loop governance across <strong className="text-white">32 countries</strong> and{" "}
              <strong className="text-white">212 regional health systems</strong>.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <button
                onClick={() => onNavigate("overview")}
                className="inline-flex items-center gap-2 rounded-xl bg-teal-500 px-5 py-3 text-sm font-bold text-slate-950 shadow-lg transition hover:bg-teal-400"
              >
                Enter Executive Dashboard
                <ArrowRight className="h-4 w-4" />
              </button>
              <button
                onClick={() => onNavigate("workbench")}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-800/80 px-5 py-3 text-sm font-semibold text-white transition hover:bg-slate-800"
              >
                Run Allocation & Audit Simulation
              </button>
              <button
                onClick={() => onNavigate("assistant")}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700/80 px-4 py-3 text-sm font-semibold text-teal-300 transition hover:bg-slate-800/60"
              >
                <Bot className="h-4 w-4" />
                Ask AI Assistant
              </button>
            </div>
          </div>

          <div className="mt-12 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Global Surveillance Scope</div>
              <div className="mt-1 text-2xl font-extrabold text-white">
                {kpis ? `${kpis.countries_count} Countries ? ${kpis.systems_count} Systems` : "32 Countries ? 212 Systems"}
              </div>
              <div className="mt-1 text-xs text-teal-300">5,936 quarterly & 1,484 annual records</div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">2024 Q4 ICU Occupancy</div>
              <div className="mt-1 text-2xl font-extrabold text-white">
                {kpis ? `${num(kpis.mean_icu_occupancy_2024q4)}%` : "76.14%"}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                Mean ED 4-Hr: {kpis ? `${num(kpis.mean_ed_4hr_2024q4)}%` : "72.40%"}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">2025 Q1 Strain Watchlist</div>
              <div className="mt-1 text-2xl font-extrabold text-amber-400">
                {kpis ? `${kpis.systems_high_or_elevated_strain_2025q1} Systems` : "Elevated Risk Alerts"}
              </div>
              <div className="mt-1 text-xs text-slate-400">Out-of-time validated ML forecasts</div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Optimisation & Governance</div>
              <div className="mt-1 text-2xl font-extrabold text-emerald-400">8 Strategies ? 5 Allocation Policies</div>
              <div className="mt-1 text-xs text-slate-400">100% constraint-verified + human sign-off</div>
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-6 py-14">
        <div className="max-w-2xl">
          <h2 className="text-xl font-extrabold text-slate-900 sm:text-2xl">Four Integrated Decision Pillars</h2>
          <p className="mt-1.5 text-sm text-slate-600">
            Designed with strict separation between historical observations, ML predictions, hypothetical scenario assumptions, and human decision authority.
          </p>
        </div>

        <div className="mt-6 grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-4">
          {[
            {
              title: "5-Track Descriptive Surveillance",
              body: "Audits pandemic recovery trajectories, UK vs EU/OECD peer gaps, annual workforce burnout, spending proxies, and WHO disease equity.",
            },
            {
              title: "Leakage-Free 2025 Q1 Forecasts",
              body: "Chronologically split models with causal Q4 workforce alignment, 90% prediction intervals, and non-causal local feature attributions.",
            },
            {
              title: "3-Pillar CES Resilience Index",
              body: "Penalises single-pillar bottlenecks across Capacity, Workforce, and Flow (? = ?0.5) while reconciling against 4-dimension linear scoring.",
            },
            {
              title: "Audited Constrained Allocation",
              body: "Evaluates utilitarian, equity, maximin, and CVaR-robust allocations under correlated shocks with independent verification and human sign-off.",
            },
          ].map((item) => (
            <div key={item.title} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center gap-2 text-teal-700">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <h3 className="text-sm font-bold text-slate-900">{item.title}</h3>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">{item.body}</p>
            </div>
          ))}
        </div>

        <div className="mt-14">
          <div>
            <h2 className="text-xl font-extrabold text-slate-900 sm:text-2xl">Explore the 9 Intelligence Modules</h2>
            <p className="mt-1 text-sm text-slate-600">Select any module below to jump directly into its interactive workspace.</p>
          </div>

          <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {MODULES.map((m) => {
              const Icon = m.icon;
              return (
                <button
                  key={m.id}
                  onClick={() => onNavigate(m.id)}
                  className="group flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-teal-500 hover:shadow-md"
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <span className="rounded-md bg-teal-50 px-2 py-0.5 font-mono text-xs font-bold text-teal-800">
                        MODULE {m.step}
                      </span>
                      <Icon className="h-5 w-5 text-slate-400 transition group-hover:text-teal-600" />
                    </div>
                    <h3 className="mt-3 text-base font-bold text-slate-900 group-hover:text-teal-800">{m.title}</h3>
                    <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{m.desc}</p>
                  </div>
                  <div className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-teal-700">
                    <span>Open module</span>
                    <ArrowRight className="h-3.5 w-3.5 transition group-hover:translate-x-0.5" />
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </section>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-col justify-between gap-3 px-6 py-6 text-xs text-slate-500 sm:flex-row sm:items-center">
          <div>
            <strong className="text-slate-700">HealthResilience AI ? Team Fusion.</strong> All performance, workforce, epidemiological, and spending values in the underlying dataset are synthetic; do not cite as official government or WHO statistics.
          </div>
          <button
            onClick={() => onNavigate("overview")}
            className="shrink-0 font-semibold text-teal-700 hover:text-teal-800"
          >
            Enter Platform ?
          </button>
        </div>
      </footer>
    </div>
  );
}
