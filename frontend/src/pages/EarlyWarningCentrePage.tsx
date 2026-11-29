import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BellRing,
  CheckCircle2,
  Download,
  FileText,
  PackageSearch,
  Printer,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sliders,
} from "lucide-react";
import { apiGet, apiPost, num } from "../lib/api";
import { DisclosureBanner, EvidenceTag, KpiCard, LoadingState } from "../components/UiBlocks";

type TabId = "alerts" | "report" | "prescriptive" | "governance" | "network_twin";


function renderInlineMarkdown(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={idx} className="font-bold text-slate-900">{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return <em key={idx} className="italic text-slate-800">{part.slice(1, -1)}</em>;
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return <code key={idx} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-teal-900">{part.slice(1, -1)}</code>;
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function ExecutiveBriefRenderer({ markdown }: { markdown: string }) {
  const lines = String(markdown || "").replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const line = raw.trim();

    if (!line) {
      i += 1;
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,})$/.test(line)) {
      blocks.push(<hr key={`hr-${i}`} className="my-4 border-slate-200" />);
      i += 1;
      continue;
    }

    // Headings (#, ##, ###)
    if (line.startsWith("### ")) {
      blocks.push(
        <h3 key={`h3-${i}`} className="mt-5 mb-2 text-xs font-extrabold uppercase tracking-wider text-teal-900">
          {renderInlineMarkdown(line.slice(4))}
        </h3>
      );
      i += 1;
      continue;
    }
    if (line.startsWith("## ")) {
      blocks.push(
        <h2 key={`h2-${i}`} className="mt-5 mb-2 border-b border-slate-200 pb-1 font-serif text-base font-normal text-teal-950">
          {renderInlineMarkdown(line.slice(3))}
        </h2>
      );
      i += 1;
      continue;
    }
    if (line.startsWith("# ")) {
      blocks.push(
        <h1 key={`h1-${i}`} className="mb-2 border-b border-slate-200 pb-2 font-serif text-xl font-normal tracking-tight text-teal-950">
          {renderInlineMarkdown(line.slice(2))}
        </h1>
      );
      i += 1;
      continue;
    }

    // Markdown table
    if (line.startsWith("|") && line.endsWith("|")) {
      const tableLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith("|") && lines[i].trim().endsWith("|")) {
        tableLines.push(lines[i].trim());
        i += 1;
      }
      const parseCells = (rowStr: string) =>
        rowStr
          .slice(1, -1)
          .split("|")
          .map((c) => c.trim());

      const headers = parseCells(tableLines[0]);
      const dataRows = tableLines
        .slice(1)
        .filter((r) => !/^\|[\s:-]+(\|[\s:-]+)*\|$/.test(r))
        .map(parseCells);

      blocks.push(
        <div key={`tbl-${i}`} className="my-3 overflow-x-auto rounded-lg border border-slate-200 shadow-2xs">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-teal-950/5">
              <tr>
                {headers.map((h, hi) => (
                  <th key={hi} className="px-3 py-2 font-bold text-teal-950">
                    {renderInlineMarkdown(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {dataRows.map((cells, ri) => (
                <tr key={ri} className={ri % 2 === 1 ? "bg-slate-50/60" : ""}>
                  {cells.map((cell, ci) => (
                    <td key={ci} className="px-3 py-2 align-top leading-relaxed text-slate-700 tabular-nums">
                      {renderInlineMarkdown(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Blockquote (> ...)
    if (line.startsWith(">")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>+\s?/, ""));
        i += 1;
      }
      blocks.push(
        <blockquote
          key={`bq-${i}`}
          className="my-3 rounded-r-lg border-l-4 border-amber-500 bg-amber-50/70 px-3.5 py-2.5 text-xs leading-relaxed text-slate-700"
        >
          {quoteLines.map((ql, qi) => (
            <div key={qi}>{renderInlineMarkdown(ql)}</div>
          ))}
        </blockquote>
      );
      continue;
    }

    // Bullet list (- or *)
    if (/^[-*]\s+/.test(raw.trim())) {
      const items: { nested: boolean; text: string }[] = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        const isNested = /^\s{2,}[-*]\s+/.test(lines[i]);
        items.push({
          nested: isNested,
          text: lines[i].replace(/^\s*[-*]\s+/, "").trim(),
        });
        i += 1;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="my-2.5 space-y-1.5 pl-4 text-xs leading-relaxed text-slate-700 list-disc marker:text-teal-700">
          {items.map((it, ii) => (
            <li key={ii} className={it.nested ? "ml-5 list-[circle] text-slate-600" : ""}>
              {renderInlineMarkdown(it.text)}
            </li>
          ))}
        </ul>
      );
      continue;
    }

    // Standard paragraph
    blocks.push(
      <p key={`p-${i}`} className="my-1.5 text-xs leading-relaxed text-slate-700">
        {renderInlineMarkdown(line)}
      </p>
    );
    i += 1;
  }

  return <div className="exec-brief-printable space-y-1 rounded-lg border border-slate-200 bg-[#fcfdfb] p-5">{blocks}</div>;
}

export function EarlyWarningCentrePage({
  onNavigate,
  onAlertsUpdated,
}: {
  onNavigate?: (page: string) => void;
  onAlertsUpdated?: () => void;
}) {
  const [tab, setTab] = useState<TabId>("alerts");
  const [alertsData, setAlertsData] = useState<any>(null);
  const [opsData, setOpsData] = useState<any>(null);
  const [auditData, setAuditData] = useState<any>(null);
  const [driftData, setDriftData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  // Filters & Notification states
  const [tierFilter, setTierFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [dispatchChannel, setDispatchChannel] = useState<string>("Clinical Ops Pager + Email");
  const [dispatchBusyId, setDispatchBusyId] = useState<string | null>(null);

  // AI Executive Report states
  const [audience, setAudience] = useState<string>("Health System Executive Board");
  const [focusCountry, setFocusCountry] = useState<string>("");
  const [reportResult, setReportResult] = useState<any>(null);
  const [reportLoading, setReportLoading] = useState(false);

  // Prescriptive Ops Surge Multiplier
  const [surgeMult, setSurgeMult] = useState<number>(1.15);

  // Pre-Flight Feasibility Verifier states
  const [feasibilityInput, setFeasibilityInput] = useState({
    target_code: "GBR",
    proposed_budget: 320,
    global_budget_cap: 320,
    flow_pillar_share: 0.35,
    capacity_pillar_share: 0.35,
    workforce_pillar_share: 0.30,
    icu_beds_added: 12,
    staff_fte_added: 18,
    implementation_lead_days: 14,
  });
  const [feasibilityResult, setFeasibilityResult] = useState<any>(null);
  const [selectedDossier, setSelectedDossier] = useState<any>(null);

  // 5 New Engines: Load-Balancing, Bed Twin, FEFO Stock-Swap, Float-Pool & Carbon Counter
  const [loadBalData, setLoadBalData] = useState<any>(null);
  const [alosCut, setAlosCut] = useState<number>(0.5);
  const [edGain, setEdGain] = useState<number>(5.0);
  const [bedTwinData, setBedTwinData] = useState<any>(null);
  const [stockSwapData, setStockSwapData] = useState<any>(null);
  const [floatPoolData, setFloatPoolData] = useState<any>(null);
  const [carbonData, setCarbonData] = useState<any>(null);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [a, o, au, dr, lb, bt, ss, fp, cb] = await Promise.all([
        apiGet("/api/intelligence/alerts"),
        apiGet(`/api/intelligence/prescriptive-ops?surge_demand_multiplier=${surgeMult}`),
        apiGet("/api/intelligence/audit-reports"),
        apiGet("/api/intelligence/model-drift"),
        apiGet("/api/intelligence/load-balancing"),
        apiGet(`/api/intelligence/bed-turnaround?alos_reduction_days=${alosCut}&ed_flow_gain_pct=${edGain}`),
        apiGet("/api/intelligence/stock-swap"),
        apiGet("/api/intelligence/float-pool"),
        apiGet("/api/intelligence/carbon-impact"),
      ]);
      setAlertsData(a);
      setOpsData(o);
      setAuditData(au);
      setDriftData(dr);
      setLoadBalData(lb);
      setBedTwinData(bt);
      setStockSwapData(ss);
      setFloatPoolData(fp);
      setCarbonData(cb);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    apiGet(`/api/intelligence/prescriptive-ops?surge_demand_multiplier=${surgeMult}`).then(setOpsData).catch(() => {});
  }, [surgeMult]);

  useEffect(() => {
    apiPost("/api/intelligence/verify-feasibility", feasibilityInput).then(setFeasibilityResult).catch(() => {});
  }, [feasibilityInput]);

  const handleDispatch = async (alertId: string) => {
    setDispatchBusyId(alertId);
    try {
      await apiPost(`/api/intelligence/alerts/${encodeURIComponent(alertId)}/notify`, {
        channel: dispatchChannel,
        recipient: "Regional Surge & Supply Duty Officer",
      });
      const updated = await apiGet("/api/intelligence/alerts");
      setAlertsData(updated);
      onAlertsUpdated?.();
    } finally {
      setDispatchBusyId(null);
    }
  };

  const handleAcknowledge = async (alertId: string) => {
    await apiPost(`/api/intelligence/alerts/${encodeURIComponent(alertId)}/acknowledge`, {});
    const updated = await apiGet("/api/intelligence/alerts");
    setAlertsData(updated);
    onAlertsUpdated?.();
  };

  const handleGenerateReport = async () => {
    setReportLoading(true);
    try {
      const res = await apiPost("/api/intelligence/executive-report", {
        audience,
        focus_country: focusCountry.trim() || null,
      });
      setReportResult(res);
    } finally {
      setReportLoading(false);
    }
  };

  const downloadTextFile = (filename: string, content: string) => {
    const blob = new Blob([String(content || "")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const filteredSystems = useMemo(() => {
    const list = alertsData?.hospital_risk_tracker || [];
    return list.filter((row: any) => {
      if (tierFilter !== "ALL" && row.risk_tier !== tierFilter) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        return (
          String(row.system_code).toLowerCase().includes(q) ||
          String(row.country_name).toLowerCase().includes(q) ||
          String(row.country_iso3).toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [alertsData, tierFilter, searchQuery]);

  if (loading && !alertsData) {
    return <LoadingState label="Initializing Early Warning & Prescriptive Intelligence Centre..." />;
  }

  const summary = alertsData?.summary || {};

  return (
    <div className="space-y-6">
      <div className="dashboard-page-head">
        <div>
          <div className="dashboard-kicker">AUTOMATED SURVEILLANCE · PRESCRIPTIVE OPS · GOVERNANCE</div>
          <h1>Early warning & action centre</h1>
          <p>
            Turns 2025 Q1 capacity forecasts, supply coverage telemetry, and JEV governance checks into automated threat alerts,
            prescriptive procurement/waste actions, executive briefs, and drift audits.
          </p>
        </div>
        <button
          type="button"
          className="dashboard-export"
          onClick={() => {
            setTab("report");
            handleGenerateReport();
          }}
        >
          <FileText size={15} />
          Generate AI executive brief
        </button>
      </div>

      <DisclosureBanner
        tone="warning"
        text="Simulated Early-Warning & Notification Telemetry: Alerts and dispatch logs combine synthetic case-study baselines (2018–2024), chronological 2025 Q1 ML forecasts, and sample operational templates. Human administrator sign-off remains mandatory."
      />

      {/* Top KPI Strip */}
      <div className="dashboard-kpi-grid">
        <KpiCard
          label="Active Early Warnings"
          value={summary.total_alerts ?? 0}
          subtext={`${summary.critical_count ?? 0} Critical · ${summary.warning_count ?? 0} Warning signals`}
          accent="rose"
        />
        <KpiCard
          label="212-System Risk Tracking"
          value={`${summary.critical_systems ?? 0} Critical`}
          subtext={`${summary.warning_systems ?? 0} Warning systems across 32 countries`}
          accent="amber"
        />
        <KpiCard
          label="Prescriptive Ops Queue"
          value={(opsData?.procurement_recommendations?.length ?? 0) + (opsData?.waste_reduction_recommendations?.length ?? 0)}
          subtext="Automated PO & FEFO waste-reduction actions"
          accent="teal"
        />
        <KpiCard
          label="Model Fleet & JEV Audits"
          value={`${auditData?.total_audited_decisions ?? 0} Dossiers`}
          subtext={driftData?.overall_health || "3 Active / 1 Advisory-Demoted"}
          accent="blue"
        />
      </div>

      {/* Sub-navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {[
          { id: "alerts", label: "1. Early Warning & Hospital Risk Tracker", icon: BellRing },
          { id: "report", label: "2. AI Executive Report Generator", icon: FileText },
          { id: "prescriptive", label: "3. Supply Shortage, PO & Waste Engine", icon: PackageSearch },
          { id: "governance", label: "4. Feasibility, Audit Dossiers & Model Drift", icon: ShieldCheck },
        ].map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id as TabId)}
              className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-bold transition ${
                active
                  ? "border-teal-700 bg-teal-900 text-white"
                  : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              <Icon size={15} />
              {item.label}
            </button>
          );
        })}
      </div>

      {/* =====================================================================
          TAB 1: EARLY WARNING ALERTS, NOTIFICATIONS & HOSPITAL RISK TRACKER
         ===================================================================== */}
      {tab === "alerts" && (
        <div className="space-y-6">
          <div className="dashboard-main-grid">
            {/* Active Alert Stream */}
            <div className="dashboard-panel space-y-4">
              <div className="dashboard-panel-head">
                <div>
                  <div className="dashboard-kicker">AUTOMATED THREAT DETECTION</div>
                  <h2>Live Early-Warning Alert Queue</h2>
                  <p>Triggered by 2025 Q1 ICU surge projections and supply reorder-threshold breaches.</p>
                </div>
                <div className="flex items-center gap-2">
                  <select id="fld-earlywarningcentrepage-ctrl-8" name="fld-earlywarningcentrepage-ctrl-8"
                    aria-label="Notification channel"
                    value={dispatchChannel}
                    onChange={(e) => setDispatchChannel(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700"
                  >
                    <option>Clinical Ops Pager + Email</option>
                    <option>Supply Chain SMS Escalation</option>
                    <option>Executive Slack / Teams Webhook</option>
                  </select>
                </div>
              </div>

              <div className="max-h-[460px] space-y-3 overflow-y-auto pr-1">
                {(alertsData?.alerts || []).slice(0, 18).map((alert: any) => (
                  <div
                    key={alert.alert_id}
                    className={`rounded-lg border p-3.5 ${
                      alert.severity === "Critical"
                        ? "border-rose-200 bg-rose-50/50"
                        : "border-amber-200 bg-amber-50/40"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                            alert.severity === "Critical"
                              ? "bg-rose-100 text-rose-900"
                              : "bg-amber-100 text-amber-900"
                          }`}
                        >
                          {alert.severity.toUpperCase()}
                        </span>
                        <span className="text-[11px] font-semibold text-slate-500">{alert.category}</span>
                      </div>
                      <span className="text-[11px] text-slate-500">{alert.provenance}</span>
                    </div>

                    <div className="mt-1.5 text-sm font-bold text-slate-900">{alert.title}</div>
                    <p className="mt-1 text-xs text-slate-700">{alert.detail}</p>
                    <p className="mt-1.5 text-xs font-semibold text-teal-800">
                      Recommended action: {alert.recommended_action}
                    </p>

                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={dispatchBusyId === alert.alert_id}
                        onClick={() => handleDispatch(alert.alert_id)}
                        className="inline-flex items-center gap-1.5 rounded-md bg-teal-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
                      >
                        <Send size={13} />
                        {dispatchBusyId === alert.alert_id ? "Dispatching..." : "Dispatch Alert Notification"}
                      </button>

                      {!alert.acknowledged ? (
                        <button
                          type="button"
                          onClick={() => handleAcknowledge(alert.alert_id)}
                          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          Acknowledge
                        </button>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700">
                          <CheckCircle2 size={14} /> Acknowledged
                        </span>
                      )}

                      {onNavigate && (
                        <button
                          type="button"
                          onClick={() => onNavigate("workbench")}
                          className="ml-auto text-xs font-bold text-teal-800 underline"
                        >
                          Simulate mitigation →
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Simulated Notification Dispatch Log */}
            <div className="dashboard-panel flex flex-col justify-between space-y-4">
              <div>
                <div className="dashboard-kicker">NOTIFICATION TELEMETRY</div>
                <h2>Simulated Dispatch Log</h2>
                <p className="mt-1 text-xs text-slate-600">
                  Every triggered notification generates an auditable dispatch receipt for clinical & supply duty officers.
                </p>

                <div className="mt-4 space-y-2.5">
                  {(alertsData?.recent_notifications || []).length === 0 ? (
                    <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-xs text-slate-500">
                      No alerts dispatched yet in this session. Click <strong>Dispatch Alert Notification</strong> on any warning card to test automated routing.
                    </div>
                  ) : (
                    (alertsData?.recent_notifications || []).map((n: any) => (
                      <div key={n.dispatch_id} className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3 text-xs">
                        <div className="flex items-center justify-between font-bold text-emerald-900">
                          <span>{n.dispatch_id}</span>
                          <span>{n.status}</span>
                        </div>
                        <div className="mt-1 text-slate-700">
                          Alert: <strong>{n.alert_id}</strong> → {n.channel}
                        </div>
                        <div className="mt-0.5 text-[11px] text-slate-500">{n.sent_at}</div>
                      </div>
                    ))
                  )}
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                <strong>Escalation Policy:</strong> Critical ICU (≥83%) and sub-7-day medical supply alerts auto-route to Regional Surge Duty Officers; Model B strain signals remain tagged for human review only.
              </div>
            </div>
          </div>

          {/* 212-System Hospital Risk Tracker Table */}
          <div className="dashboard-panel space-y-4">
            <div className="dashboard-panel-head">
              <div>
                <div className="dashboard-kicker">212 REGIONAL HEALTH SYSTEMS</div>
                <h2>Hospital & Regional Risk Tracker (2024 Q4 → 2025 Q1)</h2>
                <p>Composite operational risk index combining forecasted ICU occupancy, strain review signal, elective wait, and HRI vulnerability.</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input id="fld-earlywarningcentrepage-ctrl-9" name="fld-earlywarningcentrepage-ctrl-9"
                  type="text"
                  placeholder="Filter country or system..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
                />
                <select id="fld-earlywarningcentrepage-ctrl-10" name="fld-earlywarningcentrepage-ctrl-10"
                  aria-label="Filter risk tier"
                  value={tierFilter}
                  onChange={(e) => setTierFilter(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
                >
                  <option value="ALL">All Risk Tiers ({alertsData?.hospital_risk_tracker?.length ?? 212})</option>
                  <option value="Critical">Critical Risk Only</option>
                  <option value="Warning">Warning Risk Only</option>
                  <option value="Watch">Watch / Baseline</option>
                </select>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-xs">
                    <th className="py-2.5 pr-3">System</th>
                    <th className="py-2.5 pr-3">Country</th>
                    <th className="py-2.5 pr-3">Risk Tier</th>
                    <th className="py-2.5 pr-3">Risk Score</th>
                    <th className="py-2.5 pr-3">2024 Q4 ICU</th>
                    <th className="py-2.5 pr-3">2025 Q1 Forecast</th>
                    <th className="py-2.5 pr-3">Strain Signal (Review)</th>
                    <th className="py-2.5 pr-3">2025 Q1 Wait</th>
                    <th className="py-2.5">HRI Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {filteredSystems.slice(0, 35).map((row: any) => (
                    <tr key={row.system_code} className="hover:bg-slate-50">
                      <td className="py-2.5 pr-3 font-bold text-slate-900">{row.system_code}</td>
                      <td className="py-2.5 pr-3">{row.country_name}</td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                            row.risk_tier === "Critical"
                              ? "bg-rose-100 text-rose-900"
                              : row.risk_tier === "Warning"
                              ? "bg-amber-100 text-amber-900"
                              : "bg-emerald-50 text-emerald-800"
                          }`}
                        >
                          {row.risk_tier}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 font-bold">{num(row.composite_risk_score, 1)}</td>
                      <td className="py-2.5 pr-3">{num(row.icu_2024q4_pct, 1)}%</td>
                      <td className="py-2.5 pr-3 font-semibold text-teal-900">
                        {num(row.icu_forecast_2025q1_pct, 1)}% ({row.icu_delta_pp >= 0 ? "+" : ""}
                        {num(row.icu_delta_pp, 1)} pp)
                      </td>
                      <td className="py-2.5 pr-3">{num(row.strain_review_signal_pct, 1)}%</td>
                      <td className="py-2.5 pr-3">{num(row.elective_wait_2025q1_wks, 1)} wks</td>
                      <td className="py-2.5">{num(row.hri_ces_score, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* =====================================================================
          TAB 2: AUTOMATED EXECUTIVE REPORT GENERATION THROUGH AI
         ===================================================================== */}
      {tab === "report" && (
        <div className="dashboard-panel space-y-5">
          <div className="dashboard-panel-head">
            <div>
              <div className="dashboard-kicker">AUTOMATED EXECUTIVE BRIEFING</div>
              <h2>AI Executive Situation & Action Report Generator</h2>
              <p>Synthesizes active early warnings, 2025 Q1 ML forecasts, supply/waste recommendations, and model drift guardrails.</p>
            </div>
            <EvidenceTag kind="ML_FORECAST" />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div>
              <label htmlFor="fld-earlywarningcentrepage-target-audience-1" className="block text-xs font-bold text-slate-700">Target Audience</label>
              <select id="fld-earlywarningcentrepage-target-audience-1" name="fld-earlywarningcentrepage-target-audience-1"
                value={audience}
                onChange={(e) => setAudience(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
              >
                <option>Health System Executive Board</option>
                <option>Chief Medical & Nursing Officers</option>
                <option>Director of Supply Chain & Procurement</option>
                <option>Ministry / Regional Surge Taskforce</option>
              </select>
            </div>
            <div>
              <label htmlFor="fld-earlywarningcentrepage-country-iso3-filter-optional-2" className="block text-xs font-bold text-slate-700">Country ISO3 Filter (Optional)</label>
              <input id="fld-earlywarningcentrepage-country-iso3-filter-optional-2" name="fld-earlywarningcentrepage-country-iso3-filter-optional-2"
                type="text"
                placeholder="e.g. GBR, USA, JPN, NGA (blank = all 32)"
                value={focusCountry}
                onChange={(e) => setFocusCountry(e.target.value.toUpperCase())}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
              />
            </div>
            <div className="flex items-end">
              <button
                type="button"
                disabled={reportLoading}
                onClick={handleGenerateReport}
                className="w-full rounded-lg bg-teal-900 px-4 py-2.5 text-xs font-bold text-white hover:bg-teal-800 disabled:opacity-50"
              >
                {reportLoading ? "Synthesizing Executive Brief..." : "Generate AI Executive Brief"}
              </button>
            </div>
          </div>

          {reportResult && (
            <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
                <div>
                  <h3 className="text-base font-bold text-slate-900">{reportResult.title}</h3>
                  <span className="text-xs text-teal-800 font-semibold">Engine: {reportResult.generation_mode}</span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => downloadTextFile("HealthResilience_Executive_Brief.md", reportResult.markdown_report || reportResult.report_markdown || reportResult.executive_summary || "")}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
                  >
                    <Download size={14} /> Download .MD
                  </button>
                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
                  >
                    <Printer size={14} /> Print / PDF
                  </button>
                </div>
              </div>
              <ExecutiveBriefRenderer markdown={String(reportResult.markdown_report || reportResult.report_markdown || reportResult.executive_summary || "")} />
            </div>
          )}
        </div>
      )}

      {/* =====================================================================
          TAB 3: SUPPLY-SHORTAGE PREDICTION + PROCUREMENT & WASTE RECOMMENDATIONS
         ===================================================================== */}
      {tab === "prescriptive" && (
        <div className="space-y-6">
          <div className="dashboard-panel space-y-4">
            <div className="dashboard-panel-head">
              <div>
                <div className="dashboard-kicker">PREDICTIVE INVENTORY & PRESCRIPTIVE LOGISTICS</div>
                <h2>Supply-Shortage Runway Prediction</h2>
                <p>Projects item-level stock depletion days against supplier lead times under adjustable surge demand stress.</p>
              </div>
              <div className="flex items-center gap-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                <Sliders size={15} className="text-teal-800" />
                <label htmlFor="fld-earlywarningcentrepage-demand-surge-multiplier-x-3" className="text-xs font-bold text-slate-700">
                  Demand Surge Multiplier: <span className="text-teal-900">{surgeMult.toFixed(2)}x</span>
                </label>
                <input id="fld-earlywarningcentrepage-demand-surge-multiplier-x-3" name="fld-earlywarningcentrepage-demand-surge-multiplier-x-3"
                  type="range"
                  min={1.0}
                  max={1.5}
                  step={0.05}
                  value={surgeMult}
                  onChange={(e) => setSurgeMult(parseFloat(e.target.value))}
                />
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-xs">
                    <th className="py-2.5 pr-3">System</th>
                    <th className="py-2.5 pr-3">Item</th>
                    <th className="py-2.5 pr-3">Closing Stock</th>
                    <th className="py-2.5 pr-3">Baseline Runway</th>
                    <th className="py-2.5 pr-3">Surge Runway ({surgeMult.toFixed(2)}x)</th>
                    <th className="py-2.5 pr-3">Lead Time</th>
                    <th className="py-2.5 pr-3">Shortage Risk</th>
                    <th className="py-2.5">Recommended Reorder</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {(opsData?.shortage_predictions || []).map((row: any, idx: number) => (
                    <tr key={`${row.system_code}-${row.item_code}-${idx}`}>
                      <td className="py-2.5 pr-3 font-bold">{row.system_code}</td>
                      <td className="py-2.5 pr-3">{row.item_name}</td>
                      <td className="py-2.5 pr-3">{row.closing_stock}</td>
                      <td className="py-2.5 pr-3">{num(row.baseline_runway_days, 1)} days</td>
                      <td className="py-2.5 pr-3 font-bold text-rose-800">{num(row.surge_runway_days, 1)} days</td>
                      <td className="py-2.5 pr-3">{row.assumed_lead_time_days} days</td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                            row.stockout_before_delivery ? "bg-rose-100 text-rose-900" : "bg-amber-100 text-amber-900"
                          }`}
                        >
                          {row.stockout_before_delivery ? "Stockout Before Delivery" : "Buffer Tight"}
                        </span>
                      </td>
                      <td className="py-2.5 font-bold text-teal-900">+{row.recommended_reorder_qty.toLocaleString()} units</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="dashboard-lower-grid">
            {/* Automated Procurement Optimisation */}
            <div className="dashboard-panel space-y-3">
              <div className="dashboard-kicker">AUTOMATED PROCUREMENT OPTIMISATION</div>
              <h2>Recommended Purchase-Order & Vendor Actions</h2>
              {(opsData?.procurement_recommendations || []).map((rec: any, i: number) => (
                <div key={i} className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900">
                      {rec.item_name} ({rec.system_code})
                    </span>
                    <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-bold text-amber-900">
                      {rec.priority} Priority
                    </span>
                  </div>
                  <p className="mt-1.5 font-semibold text-teal-900">{rec.action}</p>
                  <p className="mt-1 text-slate-600">{rec.rationale}</p>
                </div>
              ))}
            </div>

            {/* Automated Waste-Reduction Recommendations */}
            <div className="dashboard-panel space-y-3">
              <div className="dashboard-kicker">AUTOMATED WASTE REDUCTION</div>
              <h2>FEFO Rotation & Expiry Prevention Actions</h2>
              {(opsData?.waste_reduction_recommendations || []).map((rec: any, i: number) => (
                <div key={i} className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900">
                      {rec.item_name} ({rec.system_code})
                    </span>
                    <span className="rounded bg-emerald-100 px-2 py-0.5 text-[11px] font-bold text-emerald-900">
                      {rec.priority} Priority
                    </span>
                  </div>
                  <p className="mt-1.5 font-semibold text-teal-900">{rec.action}</p>
                  <p className="mt-1 text-slate-600">{rec.rationale}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* =====================================================================
          TAB 4: FEASIBILITY VERIFICATION, DECISION AUDIT DOSSIERS & MODEL DRIFT
         ===================================================================== */}
      {tab === "governance" && (
        <div className="space-y-6">
          {/* Pre-Flight Intervention Feasibility Verifier */}
          <div className="dashboard-panel space-y-4">
            <div className="dashboard-panel-head">
              <div>
                <div className="dashboard-kicker">PRE-FLIGHT CONSTRAINT VALIDATOR</div>
                <h2>Automated Intervention Feasibility Verification</h2>
                <p>Validates budget ceilings, the 45% flow-pillar cap, clinical FTE-to-bed staffing ratios, and deployment lead times.</p>
              </div>
              {feasibilityResult && (
                <span
                  className={`rounded-full px-3 py-1 text-xs font-bold ${
                    feasibilityResult.feasible ? "bg-emerald-100 text-emerald-900" : "bg-rose-100 text-rose-900"
                  }`}
                >
                  {feasibilityResult.overall_status}
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 text-xs">
              <div>
                <label htmlFor="fld-earlywarningcentrepage-target-system-iso3-4" className="font-bold text-slate-700">Target System / ISO3</label>
                <input id="fld-earlywarningcentrepage-target-system-iso3-4" name="fld-earlywarningcentrepage-target-system-iso3-4"
                  type="text"
                  value={feasibilityInput.target_code}
                  onChange={(e) => setFeasibilityInput({ ...feasibilityInput, target_code: e.target.value.toUpperCase() })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
                />
              </div>
              <div>
                <label htmlFor="fld-earlywarningcentrepage-proposed-budget-cap-320-5" className="font-bold text-slate-700">Proposed Budget (Cap: 320)</label>
                <input id="fld-earlywarningcentrepage-proposed-budget-cap-320-5" name="fld-earlywarningcentrepage-proposed-budget-cap-320-5"
                  type="number"
                  value={feasibilityInput.proposed_budget}
                  onChange={(e) => setFeasibilityInput({ ...feasibilityInput, proposed_budget: Number(e.target.value) })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
                />
              </div>
              <div>
                <label htmlFor="fld-earlywarningcentrepage-flow-pillar-share-max-0-45-6" className="font-bold text-slate-700">Flow Pillar Share (Max 0.45)</label>
                <input id="fld-earlywarningcentrepage-flow-pillar-share-max-0-45-6" name="fld-earlywarningcentrepage-flow-pillar-share-max-0-45-6"
                  type="number"
                  step="0.05"
                  value={feasibilityInput.flow_pillar_share}
                  onChange={(e) => setFeasibilityInput({ ...feasibilityInput, flow_pillar_share: Number(e.target.value) })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
                />
              </div>
              <div>
                <label htmlFor="fld-earlywarningcentrepage-staff-fte-added-for-12-icu-beds-7" className="font-bold text-slate-700">Staff FTE Added (for 12 ICU Beds)</label>
                <input id="fld-earlywarningcentrepage-staff-fte-added-for-12-icu-beds-7" name="fld-earlywarningcentrepage-staff-fte-added-for-12-icu-beds-7"
                  type="number"
                  value={feasibilityInput.staff_fte_added}
                  onChange={(e) => setFeasibilityInput({ ...feasibilityInput, staff_fte_added: Number(e.target.value) })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {(feasibilityResult?.checks || []).map((chk: any, idx: number) => (
                <div
                  key={idx}
                  className={`rounded-lg border p-3 text-xs ${
                    chk.passed ? "border-emerald-200 bg-emerald-50/40" : "border-rose-200 bg-rose-50/50"
                  }`}
                >
                  <div className="flex items-center justify-between font-bold">
                    <span>{chk.check}</span>
                    <span>{chk.passed ? "PASS" : "FAIL"}</span>
                  </div>
                  <div className="mt-1 font-semibold text-slate-900">{chk.metric}</div>
                  <div className="mt-0.5 text-[11px] text-slate-600">{chk.rule}</div>
                </div>
              ))}
            </div>
          </div>

          {/* Automated Model Drift Monitoring */}
          <div className="dashboard-panel space-y-4">
            <div className="dashboard-panel-head">
              <div>
                <div className="dashboard-kicker">ML GOVERNANCE & CALIBRATION</div>
                <h2>Automated Model Drift & Guardrail Monitor</h2>
                <p>Tracks Population Stability Index (PSI), held-out persistence skill, and automated demotion rules across Models A–D.</p>
              </div>
              <span className="text-xs font-bold text-teal-800">{driftData?.overall_health}</span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-xs">
                    <th className="py-2 pr-3">Model</th>
                    <th className="py-2 pr-3">Algorithm</th>
                    <th className="py-2 pr-3">Held-Out Validation</th>
                    <th className="py-2 pr-3">PSI Drift</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Active Governance Rule</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {(driftData?.models || []).map((m: any) => (
                    <tr key={m.model_id}>
                      <td className="py-2.5 pr-3 font-bold text-slate-900">{m.model_id}</td>
                      <td className="py-2.5 pr-3">{m.algorithm || m.selected_algorithm || 'Trained Estimator'}</td>
                      <td className="py-2.5 pr-3">{m.held_out_metric}</td>
                      <td className="py-2.5 pr-3 font-bold">{m.psi_drift_score}</td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                            m.psi_drift_score >= 0.25
                              ? "bg-rose-100 text-rose-900"
                              : m.psi_drift_score >= 0.12
                              ? "bg-amber-100 text-amber-900"
                              : "bg-emerald-100 text-emerald-900"
                          }`}
                        >
                          {m.drift_status}
                        </span>
                      </td>
                      <td className="py-2.5 text-slate-700">{m.governance_action}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Dedicated Audit Reports for Every AI Decision */}
          <div className="dashboard-panel space-y-4">
            <div className="dashboard-panel-head">
              <div>
                <div className="dashboard-kicker">CRYPTOGRAPHIC EVIDENCE TRAIL</div>
                <h2>Dedicated Audit Dossiers per AI / JEV Decision</h2>
                <p>Every logged recommendation produces an immutable SHA-256 evidence digest and human sign-off record.</p>
              </div>
              <EvidenceTag kind="JEV_VERDICT" />
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-xs">
                    <th className="py-2 pr-3">Decision ID</th>
                    <th className="py-2 pr-3">Target</th>
                    <th className="py-2 pr-3">Strategy</th>
                    <th className="py-2 pr-3">JEV Status</th>
                    <th className="py-2 pr-3">Human Sign-Off</th>
                    <th className="py-2 pr-3">Evidence SHA-256</th>
                    <th className="py-2">Dossier</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {(auditData?.dossiers || []).slice(0, 12).map((d: any) => (
                    <tr key={d.decision_id}>
                      <td className="py-2.5 pr-3 font-bold text-slate-900">{d.decision_id}</td>
                      <td className="py-2.5 pr-3">{d.target_name} ({d.target_id})</td>
                      <td className="py-2.5 pr-3">{d.strategy}</td>
                      <td className="py-2.5 pr-3 font-semibold">{d.verification_status}</td>
                      <td className="py-2.5 pr-3">{d.human_approval_status}</td>
                      <td className="py-2.5 pr-3 font-mono text-[11px]">{d.evidence_sha256}</td>
                      <td className="py-2.5">
                        <button
                          type="button"
                          onClick={() => setSelectedDossier(d)}
                          className="font-bold text-teal-800 underline"
                        >
                          Inspect / Export
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {selectedDossier && (
              <div className="rounded-lg border border-teal-200 bg-teal-50/40 p-4 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <strong>Audit Certificate: {selectedDossier.decision_id} (SHA-256: {selectedDossier.evidence_sha256})</strong>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        downloadTextFile(
                          `${selectedDossier.decision_id}_audit_dossier.json`,
                          JSON.stringify(selectedDossier, null, 2)
                        )
                      }
                      className="rounded bg-teal-900 px-2.5 py-1 font-bold text-white"
                    >
                      Download JSON Dossier
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedDossier(null)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1 font-bold"
                    >
                      Close
                    </button>
                  </div>
                </div>
                <p>{selectedDossier.proposed_intervention}</p>
                <div className="flex flex-wrap gap-1.5">
                  {(selectedDossier.provenance_tags || []).map((tag: string) => (
                    <span key={tag} className="rounded-full border border-slate-300 bg-white px-2 py-0.5 text-[11px]">
                      {tag}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* =====================================================================
          TAB 5: LOAD-BALANCING, BED TWIN, STOCK-SWAP, FLOAT-POOL & CARBON
         ===================================================================== */}
      {tab === "network_twin" && (
        <div className="space-y-6">
          {/* Closed-Loop Carbon & Cost-per-Episode Impact Counter */}
          <div className="dashboard-panel space-y-4">
            <div className="dashboard-panel-head">
              <div>
                <div className="dashboard-kicker">CLOSED-LOOP SUSTAINABILITY & FINANCIAL ROI</div>
                <h2>Avoided Emissions & Operational Savings Counter</h2>
                <p>{carbonData?.boundary_disclosure}</p>
              </div>
              <EvidenceTag kind="HYPOTHETICAL" />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-4">
                <div className="text-[11px] font-extrabold uppercase text-emerald-900">Avoided Operational Carbon</div>
                <div className="mt-1 font-serif text-2xl text-slate-900">
                  {num(carbonData?.total_avoided_emissions_kgco2e, 0)} kgCO2e
                </div>
                <div className="mt-1 text-xs text-emerald-800">
                  Offsets {num(carbonData?.pct_footprint_offset, 2)}% of measured facility baseline
                </div>
              </div>
              <div className="rounded-lg border border-teal-200 bg-teal-50/50 p-4">
                <div className="text-[11px] font-extrabold uppercase text-teal-900">Projected Operational Savings</div>
                <div className="mt-1 font-serif text-2xl text-slate-900">
                  ${Number(carbonData?.total_projected_operational_savings_usd ?? 0).toLocaleString()}
                </div>
                <div className="mt-1 text-xs text-teal-800">Combined FEFO, PO & bed-day efficiency gains</div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                <div className="text-[11px] font-extrabold uppercase text-slate-700">Virtual Beds Unlocked (Twin)</div>
                <div className="mt-1 font-serif text-2xl text-slate-900">
                  +{num(bedTwinData?.total_virtual_beds_unlocked, 1)} Beds
                </div>
                <div className="mt-1 text-xs text-slate-600">
                  From -{alosCut.toFixed(1)}d ALOS & +{edGain.toFixed(0)}% ED 4hr flow
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {(carbonData?.breakdown || []).map((item: any, idx: number) => (
                <div key={idx} className="rounded-lg border border-slate-200 bg-white p-3.5 text-xs">
                  <div className="font-bold text-slate-900">{item.lever}</div>
                  <div className="mt-1 font-bold text-teal-800">
                    -{num(item.avoided_kgco2e, 0)} kgCO2e · ${Number(item.projected_savings_usd).toLocaleString()} saved
                  </div>
                  <p className="mt-1 text-slate-600">{item.mechanism}</p>
                </div>
              ))}
            </div>
          </div>

          {/* 1. Cross-Hospital Patient Load-Balancing Router */}
          <div className="dashboard-panel space-y-4">
            <div className="dashboard-panel-head">
              <div>
                <div className="dashboard-kicker">HUB-AND-SPOKE SURGE MATCHER</div>
                <h2>Cross-Hospital Patient Load-Balancing & Transfer Router</h2>
                <p>
                  Matches overloaded 2025 Q1 systems (≥80.5% ICU) with lower-occupancy same-country hubs ({loadBalData?.total_patients_rebalanced ?? 0} transfers staged).
                </p>
              </div>
              <EvidenceTag kind="ML_FORECAST" />
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-xs">
                    <th className="py-2 pr-3">Country</th>
                    <th className="py-2 pr-3">Overloaded System</th>
                    <th className="py-2 pr-3">Receiving Hub</th>
                    <th className="py-2 pr-3">Transfers</th>
                    <th className="py-2 pr-3">Source ICU (Before → After)</th>
                    <th className="py-2 pr-3">Hub ICU (Before → After)</th>
                    <th className="py-2">Relief</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {(loadBalData?.routes || []).slice(0, 12).map((r: any) => (
                    <tr key={r.route_id}>
                      <td className="py-2.5 pr-3 font-semibold">{r.country_name}</td>
                      <td className="py-2.5 pr-3 font-bold text-rose-900">{r.from_system} ({r.from_area})</td>
                      <td className="py-2.5 pr-3 font-bold text-teal-900">{r.to_system} ({r.to_area})</td>
                      <td className="py-2.5 pr-3 font-bold">{r.recommended_patient_transfers} patients</td>
                      <td className="py-2.5 pr-3">
                        {num(r.from_icu_before_pct, 1)}% → <strong>{num(r.from_icu_after_pct, 1)}%</strong>
                      </td>
                      <td className="py-2.5 pr-3">
                        {num(r.to_icu_before_pct, 1)}% → <strong>{num(r.to_icu_after_pct, 1)}%</strong>
                      </td>
                      <td className="py-2.5 font-bold text-emerald-700">-{num(r.icu_relief_pp, 1)} pp</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* 2. Bed-Turnaround & Discharge Bottleneck Simulator (Computational Twin) */}
          <div className="dashboard-panel space-y-4">
            <div className="dashboard-panel-head">
              <div>
                <div className="dashboard-kicker">COMPUTATIONAL TWIN</div>
                <h2>Bed-Turnaround & Discharge Bottleneck Simulator</h2>
                <p>Simulate virtual bed capacity unlocked by shortening Average Length of Stay (ALOS) and improving ED 4-hour flow.</p>
              </div>
              <div className="flex flex-wrap items-center gap-4 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                <label className="font-bold text-slate-700">
                  ALOS Cut: <span className="text-teal-900">-{alosCut.toFixed(1)}d</span>
                  <input id="fld-earlywarningcentrepage-ctrl-11" name="fld-earlywarningcentrepage-ctrl-11"
                    type="range"
                    min={0.1}
                    max={1.5}
                    step={0.1}
                    value={alosCut}
                    onChange={(e) => setAlosCut(parseFloat(e.target.value))}
                    className="ml-2 align-middle"
                  />
                </label>
                <label className="font-bold text-slate-700">
                  ED 4hr Gain: <span className="text-teal-900">+{edGain.toFixed(0)}%</span>
                  <input id="fld-earlywarningcentrepage-ctrl-12" name="fld-earlywarningcentrepage-ctrl-12"
                    type="range"
                    min={0}
                    max={15}
                    step={1}
                    value={edGain}
                    onChange={(e) => setEdGain(parseFloat(e.target.value))}
                    className="ml-2 align-middle"
                  />
                </label>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-xs">
                    <th className="py-2 pr-3">Country</th>
                    <th className="py-2 pr-3">ALOS (Base → Sim)</th>
                    <th className="py-2 pr-3">Elective Wait (Base → Sim)</th>
                    <th className="py-2 pr-3">Annual Bed-Days Freed</th>
                    <th className="py-2 pr-3">Virtual Beds Unlocked</th>
                    <th className="py-2">Avoidable CO2 Cut</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {(bedTwinData?.countries || []).slice(0, 10).map((c: any) => (
                    <tr key={c.iso3}>
                      <td className="py-2.5 pr-3 font-bold text-slate-900">{c.country_name}</td>
                      <td className="py-2.5 pr-3">{num(c.baseline_alos_days, 2)}d → <strong>{num(c.simulated_alos_days, 2)}d</strong></td>
                      <td className="py-2.5 pr-3">{num(c.baseline_wait_weeks, 1)}w → <strong>{num(c.projected_wait_weeks, 1)}w</strong></td>
                      <td className="py-2.5 pr-3">{Number(c.annual_bed_days_freed).toLocaleString()}</td>
                      <td className="py-2.5 pr-3 font-bold text-teal-900">+{num(c.virtual_beds_unlocked, 1)} beds</td>
                      <td className="py-2.5 text-emerald-700">-{Number(c.avoidable_co2_reduced_tonnes).toLocaleString()} t</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="dashboard-lower-grid">
            {/* 3. Cross-Facility FEFO Stock-Swap & Dual-Sourcing Matcher */}
            <div className="dashboard-panel space-y-3">
              <div className="dashboard-kicker">INTER-FACILITY LOGISTICS & HHI MITIGATION</div>
              <h2>FEFO Stock-Swap & Dual-Sourcing Matcher</h2>
              {(stockSwapData?.fefo_swaps || []).map((s: any) => (
                <div key={s.swap_id} className="rounded-lg border border-teal-200 bg-teal-50/40 p-3 text-xs">
                  <div className="font-bold text-teal-950">
                    Transfer {s.transfer_units} units of {s.item_name}: {s.from_facility} → {s.to_facility}
                  </div>
                  <div className="mt-1 text-slate-700">
                    Lifts {s.to_facility} runway from {s.to_cover_days_before}d to <strong>{s.to_cover_days_after}d</strong> · Avoids ${num(s.expiry_waste_avoided_usd, 2)} expiry loss
                  </div>
                </div>
              ))}
              {(stockSwapData?.dual_sourcing_plans || []).slice(0, 3).map((d: any, i: number) => (
                <div key={i} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-slate-900">Dual-Source Split: {d.primary_supplier}</div>
                  <div className="mt-1 text-teal-900 font-semibold">{d.recommended_split} (${Number(d.reallocated_volume_usd).toLocaleString()} reallocated)</div>
                </div>
              ))}
            </div>

            {/* 4. Clinical Burnout & Float-Pool Shift Rebalancer */}
            <div className="dashboard-panel space-y-3">
              <div className="dashboard-kicker">WORKFORCE SURGE PROTECTION</div>
              <h2>Clinical Burnout & Float-Pool Shift Rebalancer</h2>
              <p className="text-xs text-slate-600">
                Flags high-vacancy / high-burnout systems facing 2025 Q1 ICU surge ({floatPoolData?.total_float_fte_recommended ?? 0} float-pool FTEs staged).
              </p>
              <div className="max-h-[300px] space-y-2 overflow-y-auto pr-1">
                {(floatPoolData?.allocations || []).slice(0, 8).map((f: any) => (
                  <div key={f.system_code} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">{f.system_code} ({f.country_name})</span>
                      <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-bold text-amber-900">{f.priority}</span>
                    </div>
                    <div className="mt-1 text-slate-700">
                      Burnout: <strong>{f.burnout_index_2024q4}</strong> · Vacancy: <strong>{f.vacancy_rate_pct}%</strong> · 2025 Q1 ICU: <strong>{f.icu_forecast_2025q1_pct}%</strong>
                    </div>
                    <div className="mt-1 font-semibold text-teal-900">
                      Deploy +{f.recommended_float_pool_fte} Float Nurse FTEs (est. -{f.projected_burnout_relief_pts} pts burnout relief)
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
