import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, Play, Scale } from "lucide-react";
import { apiGet, apiPost, num } from "../lib/api";
import { DisclosureBanner, EvidenceTag, LoadingState } from "../components/UiBlocks";

export function SustainabilityScenariosPage() {
  const [meta, setMeta] = useState<any>(null);
  const [params, setParams] = useState<any>(null);
  const [simResult, setSimResult] = useState<any>(null);
  const [allocResult, setAllocResult] = useState<any>(null);
  const [running, setRunning] = useState<boolean>(false);

  useEffect(() => {
    apiGet("/api/scenarios/presets").then((d) => {
      setMeta(d);
      setParams(d.default_params);
      setSimResult({
        active_scenario: d.default_comparison?.scenario_details?.[0],
        comparison: d.default_comparison,
      });
      setAllocResult(d.default_allocation);
    });
  }, []);

  const handlePresetChange = (sid: string) => {
    const presetOverrides = meta?.presets?.[sid]?.overrides || {};
    setParams((prev: any) => ({
      ...meta.default_params,
      ...prev,
      scenario_id: sid,
      ...presetOverrides,
    }));
  };

  const handleRunSimulation = async () => {
    if (!params) return;
    setRunning(true);
    try {
      const [sim, alloc] = await Promise.all([
        apiPost("/api/scenarios/simulate", params),
        apiPost("/api/scenarios/compare-allocation", {
          total_budget: 320,
          min_allocation_per_unit: 1.5,
          max_allocation_per_unit: 35.0,
        }),
      ]);
      setSimResult(sim);
      setAllocResult(alloc);
    } finally {
      setRunning(false);
    }
  };

  const handleExportScenario = () => {
    const payload = {
      exported_at_utc: new Date().toISOString(),
      disclaimer: "SIMULATED SCENARIO ? NOT AN OBSERVED HISTORICAL RESULT.",
      parameters: params,
      simulation: simResult,
      allocation_comparison: allocResult,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `simulated_sustainability_scenario_${params?.scenario_id || "custom"}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!meta || !params) return <LoadingState />;

  const active = simResult?.active_scenario;
  const compTable = simResult?.comparison?.comparison_table || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Test resource scenarios</h1>
          <p className="text-sm text-slate-600">
            Change supply and procurement assumptions to compare possible outcomes. These are simulated estimates, not measured savings.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <EvidenceTag kind="HYPOTHETICAL" />
          <button
            onClick={handleExportScenario}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export Scenario
          </button>
        </div>
      </div>

      <DisclosureBanner
        text="Simulation only. Results follow the assumptions entered here and do not show observed savings or clinical impact."
        tone="warning"
      />

      {/* Scenario Parameters Form */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-bold text-slate-900">1. Hypothetical Scenario Assumptions</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="sm:col-span-2">
            <label htmlFor="fld-sustainabilityscenariospage-scenario-archetype-1" className="block text-xs font-semibold text-slate-600">Scenario Archetype</label>
            <select id="fld-sustainabilityscenariospage-scenario-archetype-1" name="fld-sustainabilityscenariospage-scenario-archetype-1"
              value={params.scenario_id}
              onChange={(e) => handlePresetChange(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              {Object.entries(meta.presets || {}).map(([key, val]: [string, any]) => (
                <option key={key} value={key}>{val.label}</option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="fld-sustainabilityscenariospage-available-supply-budget-usd-2" className="block text-xs font-semibold text-slate-600">Available Supply Budget (USD)</label>
            <input id="fld-sustainabilityscenariospage-available-supply-budget-usd-2" name="fld-sustainabilityscenariospage-available-supply-budget-usd-2"
              type="number"
              value={params.available_supply_budget_usd}
              onChange={(e) => setParams({ ...params, available_supply_budget_usd: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label htmlFor="fld-sustainabilityscenariospage-opening-inventory-units-3" className="block text-xs font-semibold text-slate-600">Opening Inventory (Units)</label>
            <input id="fld-sustainabilityscenariospage-opening-inventory-units-3" name="fld-sustainabilityscenariospage-opening-inventory-units-3"
              type="number"
              value={params.opening_inventory_units}
              onChange={(e) => setParams({ ...params, opening_inventory_units: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label htmlFor="fld-sustainabilityscenariospage-expected-daily-demand-units-4" className="block text-xs font-semibold text-slate-600">Expected Daily Demand (Units)</label>
            <input id="fld-sustainabilityscenariospage-expected-daily-demand-units-4" name="fld-sustainabilityscenariospage-expected-daily-demand-units-4"
              type="number"
              value={params.expected_daily_demand_units}
              onChange={(e) => setParams({ ...params, expected_daily_demand_units: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label htmlFor="fld-sustainabilityscenariospage-supplier-lead-time-days-5" className="block text-xs font-semibold text-slate-600">Supplier Lead Time (Days)</label>
            <input id="fld-sustainabilityscenariospage-supplier-lead-time-days-5" name="fld-sustainabilityscenariospage-supplier-lead-time-days-5"
              type="number"
              value={params.supplier_lead_time_days}
              onChange={(e) => setParams({ ...params, supplier_lead_time_days: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label htmlFor="fld-sustainabilityscenariospage-reorder-threshold-units-6" className="block text-xs font-semibold text-slate-600">Reorder Threshold (Units)</label>
            <input id="fld-sustainabilityscenariospage-reorder-threshold-units-6" name="fld-sustainabilityscenariospage-reorder-threshold-units-6"
              type="number"
              value={params.reorder_threshold_units}
              onChange={(e) => setParams({ ...params, reorder_threshold_units: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label htmlFor="fld-sustainabilityscenariospage-procurement-order-qty-units-7" className="block text-xs font-semibold text-slate-600">Procurement Order Qty (Units)</label>
            <input id="fld-sustainabilityscenariospage-procurement-order-qty-units-7" name="fld-sustainabilityscenariospage-procurement-order-qty-units-7"
              type="number"
              value={params.procurement_quantity_units}
              onChange={(e) => setParams({ ...params, procurement_quantity_units: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label htmlFor="fld-sustainabilityscenariospage-expected-expiry-8" className="block text-xs font-semibold text-slate-600">Expected Expiry (%)</label>
            <input id="fld-sustainabilityscenariospage-expected-expiry-8" name="fld-sustainabilityscenariospage-expected-expiry-8"
              type="number"
              step="0.1"
              value={params.expected_expiry_pct}
              onChange={(e) => setParams({ ...params, expected_expiry_pct: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label htmlFor="fld-sustainabilityscenariospage-expected-damage-9" className="block text-xs font-semibold text-slate-600">Expected Damage (%)</label>
            <input id="fld-sustainabilityscenariospage-expected-damage-9" name="fld-sustainabilityscenariospage-expected-damage-9"
              type="number"
              step="0.1"
              value={params.expected_damage_pct}
              onChange={(e) => setParams({ ...params, expected_damage_pct: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label htmlFor="fld-sustainabilityscenariospage-intervention-cost-usd-10" className="block text-xs font-semibold text-slate-600">Intervention Cost (USD)</label>
            <input id="fld-sustainabilityscenariospage-intervention-cost-usd-10" name="fld-sustainabilityscenariospage-intervention-cost-usd-10"
              type="number"
              value={params.hypothetical_intervention_cost_usd}
              onChange={(e) => setParams({ ...params, hypothetical_intervention_cost_usd: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label htmlFor="fld-sustainabilityscenariospage-intervention-effectiveness-11" className="block text-xs font-semibold text-slate-600">Intervention Effectiveness (%)</label>
            <input id="fld-sustainabilityscenariospage-intervention-effectiveness-11" name="fld-sustainabilityscenariospage-intervention-effectiveness-11"
              type="number"
              min="0"
              max="100"
              value={params.hypothetical_intervention_effectiveness_pct}
              onChange={(e) => setParams({ ...params, hypothetical_intervention_effectiveness_pct: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
        </div>

        <div className="mt-4 flex justify-end">
          <button
            onClick={handleRunSimulation}
            disabled={running}
            className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-5 py-2 text-xs font-bold text-white hover:bg-teal-800 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {running ? "Simulating..." : "Run Simulated Scenario & Compare All 8 Strategies"}
          </button>
        </div>
      </div>

      {/* Simulated KPIs */}
      {active?.outcomes && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-[11px] font-bold uppercase text-amber-700">Simulated Service Level</div>
            <div className="mt-1 text-2xl font-extrabold text-slate-900">{num(active.outcomes.service_level_pct)}%</div>
            <div className="mt-1 text-xs text-slate-500">Simulated stockout days: {active.outcomes.stockout_days}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-[11px] font-bold uppercase text-amber-700">Simulated Total Waste</div>
            <div className="mt-1 text-2xl font-extrabold text-rose-700">{num(active.outcomes.total_waste_units, 1)} units</div>
            <div className="mt-1 text-xs text-slate-500">Rate: {num(active.outcomes.simulated_waste_rate_pct)}%</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-[11px] font-bold uppercase text-amber-700">Simulated Waste Financial Loss</div>
            <div className="mt-1 text-2xl font-extrabold text-slate-900">${num(active.outcomes.waste_financial_loss_usd, 2)}</div>
            <div className="mt-1 text-xs text-slate-500">Recycled diverted: {num(active.outcomes.recycled_waste_units, 1)} units</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-[11px] font-bold uppercase text-amber-700">Simulated Total Program Cost</div>
            <div className="mt-1 text-2xl font-extrabold text-teal-800">${num(active.outcomes.total_program_cost_usd, 2)}</div>
            <div className="mt-1 text-xs text-slate-500">
              {active.outcomes.within_budget ? "Within $350,000 USD facility budget" : "Exceeds $350,000 USD facility budget"}
            </div>
          </div>
        </div>
      )}

      {/* Charts: Trajectory + 8-Scenario Comparison */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-bold text-slate-900">Simulated 90-Day Inventory & Waste Trajectory</h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={active?.trajectory || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="day" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="closing_stock_units" name="Closing Stock (Units)" stroke="#0f766e" strokeWidth={2} />
                <Line type="monotone" dataKey="cumulative_waste_units" name="Cumulative Waste (Units)" stroke="#dc2626" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-bold text-slate-900">8-Strategy Simulated Waste vs Service Level Comparison</h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={compTable}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="scenario_label" tick={{ fontSize: 9 }} interval={0} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="service_level_pct" name="Service Level (%)" fill="#0f766e" radius={[4, 4, 0, 0]} />
                <Bar dataKey="stockout_days" name="Stockout Days" fill="#d97706" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Optimisation Engine Extension Comparison */}
      {allocResult && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Scale className="h-4 w-4 text-teal-700" />
              <h2 className="text-base font-bold text-slate-900">
                Constrained Resource Allocation Extension (Supply, Demand & Waste Strategies)
              </h2>
            </div>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-800">
              Input Provenance: {allocResult.input_data_provenance}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-600">{allocResult.disclaimer}</p>
          <div className="mt-3 overflow-auto">
            <table className="min-w-full text-left text-xs">
              <thead className="bg-slate-100 text-slate-700">
                <tr>
                  <th className="px-3 py-2">Allocation Strategy</th>
                  <th className="px-3 py-2">Budget Used / Limit (Stage-6 Units)</th>
                  <th className="px-3 py-2">Constraint Feasible</th>
                  <th className="px-3 py-2">Simulated Mean Post-HRI</th>
                  <th className="px-3 py-2">Simulated Min Unit HRI</th>
                  <th className="px-3 py-2">Mean HRI Gain</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(allocResult.strategy_comparison || []).map((r: any) => (
                  <tr key={r.strategy} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-bold text-slate-900">{r.strategy}</td>
                    <td className="px-3 py-2">{num(r.budget_used)} / {num(r.budget_limit)}</td>
                    <td className="px-3 py-2 font-semibold text-emerald-700">{r.is_feasible ? "FEASIBLE" : "INFEASIBLE"}</td>
                    <td className="px-3 py-2">{num(r.mean_hri_post)}</td>
                    <td className="px-3 py-2">{num(r.min_unit_hri_post)}</td>
                    <td className="px-3 py-2 font-semibold text-teal-800">+{num(r.mean_hri_gain)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
