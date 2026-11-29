import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Bot, CheckCircle, Download, Play, Send, ShieldCheck } from "lucide-react";
import { apiGet, apiPost, num } from "../lib/api";
import { DisclosureBanner, EvidenceTag, LoadingState, VerdictBadge } from "../components/UiBlocks";
import { FormattedChatMessage } from "../components/FormattedChatMessage";

const SOURCE_LABELS: Record<string, string> = {
  health_data_query: "Health Panel Records",
  capacity_analysis: "Capacity & Occupancy Analysis",
  pandemic_recovery_analysis: "Pandemic Recovery Benchmark",
  workforce_analysis: "Workforce & Burnout Survey",
  spending_efficiency_analysis: "Spending & Efficiency Proxies",
  disease_trend_analysis: "WHO Epidemiological Trends",
  forecast_health_strain: "2025 Q1 ICU Strain Forecaster",
  forecast_elective_waits: "2025 Q1 Elective Wait Forecaster",
  calculate_resilience: "Healthcare Resilience Index (CES)",
  explain_prediction: "Feature Attribution Engine",
  optimise_resource_allocation: "Constrained Resource Optimiser",
  run_scenario_simulation: "Monte Carlo Stress Simulator",
  compare_allocation_strategies: "Strategy Trade-Off Matrix",
  verify_decision: "Governance Verification Engine",
  generate_decision_report: "Executive Decision Brief",
};

export function DecisionWorkbenchPage() {
  const [defaults, setDefaults] = useState<any>(null);
  const [scope, setScope] = useState<string>("countries");
  const [countryIso3, setCountryIso3] = useState<string>("GBR");
  const [strategy, setStrategy] = useState<string>("atkinson_equity");
  const [scenarioId, setScenarioId] = useState<string>("pandemic_surge");
  const [budget, setBudget] = useState<number>(320);
  const [showAllChartUnits, setShowAllChartUnits] = useState<boolean>(false);
  const [minAlloc] = useState<number>(1.5);

  const [optResult, setOptResult] = useState<any>(null);
  const [optLoading, setOptLoading] = useState<boolean>(false);

  const [targetId, setTargetId] = useState<string>("GBR");
  const [intervention, setIntervention] = useState<string>(
    "Allocate Atkinson-equity resilience support across UK capacity, workforce, and operational flow pillars."
  );
  const [justification, setJustification] = useState<string>(
    "United Kingdom ranks #32 on 2024 Q4 CES HRI (36.83) with severe elective waiting backlogs and ED 4-hour pressure."
  );
  const [auditRecord, setAuditRecord] = useState<any>(null);
  const [auditLoading, setAuditLoading] = useState<boolean>(false);

  const [adminName, setAdminName] = useState<string>("Healthcare Operations Director");
  const [humanNotes, setHumanNotes] = useState<string>("");
  const [humanConfirmed, setHumanConfirmed] = useState<any>(null);
  const [auditHistory, setAuditHistory] = useState<any[]>([]);

  const refreshAudit = () => {
    apiGet("/api/workbench/audit-history").then((r) => setAuditHistory(r.records || []));
  };

  useEffect(() => {
    apiGet("/api/workbench/defaults").then((d) => {
      setDefaults(d);
      setAuditHistory(d.audit_history || []);
    });
  }, []);

  const handleRunOptimisation = async () => {
    setOptLoading(true);
    try {
      const res = await apiPost("/api/workbench/optimise", {
        scope,
        country_iso3: scope === "country_systems" ? countryIso3 : null,
        strategy,
        scenario_id: scenarioId,
        total_budget: Number(budget),
        min_allocation_per_unit: Number(minAlloc),
      });
      setOptResult(res);
    } finally {
      setOptLoading(false);
    }
  };

  const handleSubmitAudit = async () => {
    setAuditLoading(true);
    setHumanConfirmed(null);
    try {
      const rec = await apiPost("/api/workbench/verify", {
        target_id: targetId,
        decision_type: "resource_allocation",
        proposed_intervention: intervention,
        decision_justification: justification,
        strategy,
        scenario_id: scenarioId,
        total_budget: Number(budget),
      });
      setAuditRecord(rec);
      refreshAudit();
    } finally {
      setAuditLoading(false);
    }
  };

  const handleHumanSignoff = async (status: "APPROVED_BY_ADMINISTRATOR" | "DEFERRED_BY_ADMINISTRATOR") => {
    if (!auditRecord?.decision_id) return;
    const res = await apiPost("/api/workbench/human-decision", {
      decision_id: auditRecord.decision_id,
      administrator_name: adminName,
      human_status: status,
      notes: humanNotes,
    });
    setHumanConfirmed(res);
    refreshAudit();
  };

  const handleExportReport = () => {
    const payload = {
      exported_at_utc: new Date().toISOString(),
      parameters: { scope, countryIso3, strategy, scenarioId, budget, minAlloc },
      optimisation_result: optResult,
      governance_verification_record: auditRecord,
      human_decision: humanConfirmed,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `healthresilience_decision_${auditRecord?.decision_id || "brief"}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!defaults) return <LoadingState />;

  const activeComp = optResult?.strategy_comparison || defaults.default_comparison || [];
  const activeAllocs =
    optResult?.unit_allocations || (defaults.default_allocations || []).filter((r: any) => r.strategy === strategy);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Compare resource decisions</h1>
          <p className="text-sm text-slate-600">
            Compare allocation strategies under hypothetical stress, inspect the evidence, and record a demonstration review decision.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <EvidenceTag kind="HYPOTHETICAL" />
          <EvidenceTag kind="JEV_VERDICT" />
          <EvidenceTag kind="HUMAN_DECISION" />
        </div>
      </div>

      <DisclosureBanner text={`${defaults.assumption_disclosure} ${defaults.synthetic_data_disclosure}`} tone="warning" />

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-bold text-slate-900">1. Constrained Resource Allocation & Stress Simulator</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-6">
          <div>
            <label htmlFor="fld-workbenchassistantpages-allocation-scope-1" className="block text-xs font-semibold text-slate-600">Allocation Scope</label>
            <select id="fld-workbenchassistantpages-allocation-scope-1" name="fld-workbenchassistantpages-allocation-scope-1" value={scope} onChange={(e) => setScope(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs">
              <option value="countries">All 32 Countries</option>
              <option value="country_systems">Country Health Systems</option>
            </select>
          </div>
          {scope === "country_systems" && (
            <div>
              <label htmlFor="fld-workbenchassistantpages-country-iso3-2" className="block text-xs font-semibold text-slate-600">Country ISO3</label>
              <select id="fld-workbenchassistantpages-country-iso3-2" name="fld-workbenchassistantpages-country-iso3-2" value={countryIso3} onChange={(e) => setCountryIso3(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs">
                {["GBR", "USA", "JPN", "DEU", "FRA", "NOR", "KEN", "NGA", "BRA", "IND", "ZAF"].map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label htmlFor="fld-workbenchassistantpages-optimisation-strategy-3" className="block text-xs font-semibold text-slate-600">Optimisation Strategy</label>
            <select id="fld-workbenchassistantpages-optimisation-strategy-3" name="fld-workbenchassistantpages-optimisation-strategy-3" value={strategy} onChange={(e) => setStrategy(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs">
              {(defaults.strategies || []).map((s: string) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="fld-workbenchassistantpages-stress-scenario-4" className="block text-xs font-semibold text-slate-600">Stress Scenario</label>
            <select id="fld-workbenchassistantpages-stress-scenario-4" name="fld-workbenchassistantpages-stress-scenario-4" value={scenarioId} onChange={(e) => setScenarioId(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs">
              {(defaults.scenarios || []).map((sc: any) => (
                <option key={sc.scenario_id} value={sc.scenario_id}>{sc.scenario_id}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="fld-workbenchassistantpages-hypothetical-budget-5" className="block text-xs font-semibold text-slate-600">Hypothetical Budget</label>
            <input id="fld-workbenchassistantpages-hypothetical-budget-5" name="fld-workbenchassistantpages-hypothetical-budget-5"
              type="number"
              value={budget}
              min={20}
              max={5000}
              onChange={(e) => setBudget(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
            />
          </div>
          <div className="flex items-end">
            <button
              onClick={handleRunOptimisation}
              disabled={optLoading}
              className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-xs font-bold text-white hover:bg-teal-800 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {optLoading ? "Solving..." : "Run Optimisation"}
            </button>
          </div>
        </div>

        {optResult?.constraint_validation && (
          <div className="mt-4 flex flex-wrap items-center gap-3 rounded-lg bg-teal-50/80 px-3.5 py-2 text-xs text-teal-950">
            <span className="font-bold">
              Constraint Check: {optResult.constraint_validation.is_feasible ? "FEASIBLE" : "INFEASIBLE"}
            </span>
            <span>Budget Used: {num(optResult.constraint_validation.budget_used)} / {num(optResult.constraint_validation.budget_limit)}</span>
            <span>Flow Share: {num(optResult.constraint_validation.flow_share_used * 100, 1)}% (Limit: {num(optResult.constraint_validation.flow_share_limit * 100, 0)}%)</span>
            <span>Post-Alloc Pop-Weighted HRI: <strong>{num(optResult.summary_metrics?.pop_weighted_hri_post)}</strong></span>
          </div>
        )}

        <div className="mt-5 grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div>
            <h3 className="mb-2 text-xs font-bold uppercase text-slate-500">Out-of-Sample Strategy Comparison ({scenarioId})</h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={activeComp}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="strategy" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="expected_system_hri_oos" name="Expected System HRI (OOS)" fill="#0f766e" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="expected_worst_unit_hri_oos" name="Expected Worst-Unit HRI" fill="#2563eb" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div>
            <h3 className="mb-2 text-xs font-bold uppercase text-slate-500">Top Allocated Units ({strategy})</h3>
            <div className="max-h-64 overflow-auto">
              <table className="min-w-full text-left text-xs">
                <thead className="sticky top-0 bg-slate-100 text-slate-700">
                  <tr>
                    <th className="px-2.5 py-1.5">Unit</th>
                    <th className="px-2.5 py-1.5">Beds</th>
                    <th className="px-2.5 py-1.5">WF</th>
                    <th className="px-2.5 py-1.5">Flow</th>
                    <th className="px-2.5 py-1.5">Total</th>
                    <th className="px-2.5 py-1.5">HRI Gain</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {activeAllocs.slice(0, 12).map((u: any) => (
                    <tr key={u.unit_code} className="hover:bg-slate-50">
                      <td className="px-2.5 py-1.5 font-semibold">{u.unit_code} ? {u.unit_name}</td>
                      <td className="px-2.5 py-1.5">{num(u.alloc_capacity)}</td>
                      <td className="px-2.5 py-1.5">{num(u.alloc_workforce)}</td>
                      <td className="px-2.5 py-1.5">{num(u.alloc_flow)}</td>
                      <td className="px-2.5 py-1.5 font-bold text-teal-800">{num(u.alloc_total)}</td>
                      <td className="px-2.5 py-1.5 font-semibold text-emerald-700">+{num(u.hri_gain)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">2. Review the decision evidence</h2>
            <button
              onClick={handleExportReport}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" />
              Export Brief
            </button>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Check the evidence and constraints behind a proposed allocation before a human review.
          </p>

          <div className="mt-4 space-y-3">
            <div>
              <label htmlFor="fld-workbenchassistantpages-target-country-iso3-or-system-co-6" className="block text-xs font-semibold text-slate-600">Target Country ISO3 or System Code</label>
              <input id="fld-workbenchassistantpages-target-country-iso3-or-system-co-6" name="fld-workbenchassistantpages-target-country-iso3-or-system-co-6"
                value={targetId}
                onChange={(e) => setTargetId(e.target.value)}
                placeholder="e.g. GBR or GBR-R01"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label htmlFor="fld-workbenchassistantpages-proposed-operational-interventio-7" className="block text-xs font-semibold text-slate-600">Proposed Operational Intervention</label>
              <textarea id="fld-workbenchassistantpages-proposed-operational-interventio-7" name="fld-workbenchassistantpages-proposed-operational-interventio-7"
                rows={2}
                value={intervention}
                onChange={(e) => setIntervention(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label htmlFor="fld-workbenchassistantpages-evidence-justification-8" className="block text-xs font-semibold text-slate-600">Evidence Justification</label>
              <textarea id="fld-workbenchassistantpages-evidence-justification-8" name="fld-workbenchassistantpages-evidence-justification-8"
                rows={2}
                value={justification}
                onChange={(e) => setJustification(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
            </div>
            <button
              onClick={handleSubmitAudit}
              disabled={auditLoading}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-700 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              <ShieldCheck className="h-4 w-4" />
              {auditLoading ? "Running Governance Audit..." : "Submit Decision for Governance Verification"}
            </button>
          </div>

          {auditRecord && (
            <div className="mt-4 space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold text-slate-700">Decision ID: {auditRecord.decision_id}</span>
                <VerdictBadge status={auditRecord.verification_status} />
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-xs">
                <div>
                  <span className="text-slate-500">Confidence:</span>{" "}
                  <strong>{auditRecord.verdict_confidence !== null ? `${num(auditRecord.verdict_confidence * 100, 1)}%` : "N/A"}</strong>
                </div>
                <div>
                  <span className="text-slate-500">Evidence Check:</span>{" "}
                  <strong>{num(auditRecord.evidence_sufficient_prob, 2)}</strong>
                </div>
                <div>
                  <span className="text-slate-500">Constraint Check:</span>{" "}
                  <strong>{num(auditRecord.constraints_valid_prob, 2)}</strong>
                </div>
              </div>

              <div className="border-t border-slate-200 pt-3">
                <div className="mb-2 text-xs font-bold text-slate-800">3. Final Human Administrator Decision Authority</div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <input id="fld-workbenchassistantpages-ctrl-9" name="fld-workbenchassistantpages-ctrl-9"
                    value={adminName}
                    onChange={(e) => setAdminName(e.target.value)}
                    placeholder="Administrator Name / Role"
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                  <input id="fld-workbenchassistantpages-ctrl-10" name="fld-workbenchassistantpages-ctrl-10"
                    value={humanNotes}
                    onChange={(e) => setHumanNotes(e.target.value)}
                    placeholder="Sign-off condition or rationale"
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button
                    onClick={() => handleHumanSignoff("APPROVED_BY_ADMINISTRATOR")}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
                  >
                    <CheckCircle className="h-3.5 w-3.5" />
                    Approve Decision
                  </button>
                  <button
                    onClick={() => handleHumanSignoff("DEFERRED_BY_ADMINISTRATOR")}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    Defer for Further Review
                  </button>
                </div>
                {humanConfirmed && (
                  <div className="mt-2 text-xs font-semibold text-emerald-800">
                    Recorded: {humanConfirmed.human_status} by {humanConfirmed.administrator_name}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">Decision review history</h2>
          <p className="mb-3 text-xs text-slate-500">Recorded verification results and demonstration review decisions. Names entered here are not authenticated.</p>
          <div className="max-h-[440px] space-y-2.5 overflow-auto">
            {auditHistory.length === 0 && (
              <div className="rounded-lg bg-slate-50 p-4 text-xs text-slate-500">No decisions submitted yet.</div>
            )}
            {auditHistory.map((item: any) => (
              <div key={item.decision_id} className="rounded-lg border border-slate-200 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-900">{item.decision_id} ? {item.target_name} ({item.target_id})</span>
                  <VerdictBadge status={item.verification_status} />
                </div>
                <div className="mt-1 text-slate-600">{item.proposed_intervention}</div>
                <div className="mt-1.5 flex flex-wrap items-center justify-between text-[11px] text-slate-500">
                  <span>Strategy: {item.strategy_used}</span>
                  <span className="font-semibold text-slate-700">{item.human_approval_status}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export function AiAssistantPage() {
  const [messages, setMessages] = useState<any[]>([
    {
      role: "assistant",
      content:
        "Welcome to the HealthResilience AI Assistant. Ask any question about historical hospital capacity, 2025 Q1 strain forecasts, system risk drivers, country resilience rankings, or resource allocation trade-offs across all 32 countries and 212 health systems.",
      tools: [],
    },
  ]);
  const [input, setInput] = useState<string>("");
  const [sending, setSending] = useState<boolean>(false);

  const samplePrompts = [
    "Which health systems are likely to experience elevated ICU pressure in 2025 Q1?",
    "Why is GBR-R01 considered high risk according to feature attributions?",
    "Compare equal allocation against maximin and stochastic_risk_robust under pandemic_surge.",
    "Which countries have the lowest 2024 Q4 Healthcare Resilience Index scores?",
  ];

  const sendPrompt = async (promptText: string) => {
    const q = promptText.trim();
    if (!q || sending) return;
    const nextHistory = [...messages, { role: "user", content: q, tools: [] }];
    setMessages(nextHistory);
    setInput("");
    setSending(true);
    try {
      const resp = await apiPost("/api/assistant/chat", {
        query: q,
        conversation_history: nextHistory.map((m) => ({ role: m.role, content: m.content })),
      });
      setMessages([
        ...nextHistory,
        {
          role: "assistant",
          content: resp.answer,
          tools: resp.tool_calls_executed || [],
        },
      ]);
    } catch (e: any) {
      setMessages([
        ...nextHistory,
        { role: "assistant", content: `Unable to complete request: ${e.message}`, tools: [] },
      ]);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Ask about the case study</h1>
          <p className="text-sm text-slate-600">
            Ask about the synthetic data, model forecasts and allocation scenarios. Check numerical answers against the linked analyses.
          </p>
        </div>
        <EvidenceTag kind="OBSERVED" />
      </div>

      <div className="flex flex-wrap gap-2">
        {samplePrompts.map((p) => (
          <button
            key={p}
            onClick={() => sendPrompt(p)}
            className="rounded-full border border-teal-200 bg-teal-50 px-3 py-1 text-xs font-medium text-teal-900 hover:bg-teal-100"
          >
            {p}
          </button>
        ))}
      </div>

      <div className="flex h-[480px] flex-col rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex-1 space-y-4 overflow-auto p-4">
          {messages.map((m, idx) => (
            <div key={idx} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-3xl rounded-2xl px-4 py-3 text-xs leading-relaxed ${
                  m.role === "user"
                    ? "bg-teal-700 text-white"
                    : "border border-slate-200 bg-slate-50 text-slate-800"
                }`}
              >
                {m.role === "assistant" && (
                  <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold text-teal-800">
                    <Bot className="h-3.5 w-3.5" />
                    <span>HealthResilience AI</span>
                  </div>
                )}

                {m.role === "user" ? (
                  <div>{m.content}</div>
                ) : (
                  <FormattedChatMessage content={m.content} />
                )}

                {m.tools && m.tools.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-slate-200 pt-2">
                    <span className="text-[10px] font-semibold uppercase text-slate-500">Evidence sources:</span>
                    {Array.from(new Set(m.tools.map((t: any) => SOURCE_LABELS[t.tool_name] || "Analytical Dataset"))).map(
                      (label: any, i: number) => (
                        <span key={i} className="rounded bg-teal-100/80 px-2 py-0.5 text-[10px] font-semibold text-teal-900">
                          {label}
                        </span>
                      )
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
          {sending && (
            <div className="text-xs italic text-slate-500">Checking the case-study analysis...</div>
          )}
        </div>

        <div className="border-t border-slate-200 p-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendPrompt(input);
            }}
            className="flex gap-2"
          >
            <input id="fld-workbenchassistantpages-ctrl-11" name="fld-workbenchassistantpages-ctrl-11"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about pandemic recovery, 2025 Q1 forecasts, HRI rankings, or resource optimisation..."
              className="flex-1 rounded-lg border border-slate-300 px-3.5 py-2 text-xs focus:border-teal-600 focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-xs font-bold text-white hover:bg-teal-800 disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
              Send
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
