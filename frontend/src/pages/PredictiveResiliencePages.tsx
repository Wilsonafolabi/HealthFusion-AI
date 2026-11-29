import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiGet, num, pickNum } from "../lib/api";
import { DisclosureBanner, EvidenceTag, LoadingState } from "../components/UiBlocks";

/* ================= PAGE 6: PREDICTIVE INTELLIGENCE ================= */
export function PredictiveIntelligencePage() {
  const [data, setData] = useState<any>(null);
  const [selectedSystem, setSelectedSystem] = useState<string>("GBR-R01");
  const [sysDetail, setSysDetail] = useState<any>(null);

  useEffect(() => {
    apiGet("/api/ml/overview").then(setData);
  }, []);

  useEffect(() => {
    if (!selectedSystem) return;
    apiGet(`/api/ml/system/${encodeURIComponent(selectedSystem)}`).then(setSysDetail).catch(() => setSysDetail(null));
  }, [selectedSystem]);

  if (!data) return <LoadingState />;

  const shapB = (data.global_shap?.model_b_icu_strain || []).slice(0, 10).map((r: any) => ({
    feature: r.feature,
    importance: pickNum(r, ["mean_abs_shap", "importance"]),
  }));

  const localShap = (sysDetail?.local_shap_drivers?.model_b_icu_strain || []).slice(0, 8);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">What the models forecast</h1>
          <p className="text-sm text-slate-600">Chronologically validated 2025 Q1 forecasts for ICU occupancy, elevated strain risk (≥85%), and elective waiting times.</p>
        </div>
        <EvidenceTag kind="ML_FORECAST" />
      </div>

      <DisclosureBanner text={`${data.methodological_note} ${data.disclosure}`} tone="warning" />

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">Out-of-Time Model Evaluation vs Persistence Baseline</h2>
        <div className="overflow-auto">
          <table className="min-w-full text-left text-xs">
            <thead className="bg-slate-100 text-slate-700">
              <tr>
                <th className="px-3 py-2">Task / Target</th>
                <th className="px-3 py-2">Model</th>
                <th className="px-3 py-2">MAE</th>
                <th className="px-3 py-2">RMSE</th>
                <th className="px-3 py-2">R² / ROC-AUC</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data.model_comparison || []).map((m: any, idx: number) => (
                <tr key={idx} className="hover:bg-slate-50">
                  <td className="px-3 py-2 font-semibold">{m.task || m.model_key}</td>
                  <td className="px-3 py-2">{m.candidate || m.model_name}</td>
                  <td className="px-3 py-2">{num(m.mae, 3)}</td>
                  <td className="px-3 py-2 font-semibold">{num(m.rmse, 3)}</td>
                  <td className="px-3 py-2">{m.roc_auc ? `AUC ${num(m.roc_auc, 3)}` : num(m.r2, 3)}</td>
                  <td className="px-3 py-2">{(m.selected_ml || m.is_selected) ? "Selected" : "Benchmark"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">Global SHAP Feature Importance — Model B (ICU Strain Risk)</h2>
          <p className="mb-3 text-xs text-slate-500">Mean |SHAP| contribution on held-out test quarters (non-causal attribution).</p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={[...shapB].reverse()} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="feature" width={150} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="importance" name="Mean |SHAP|" fill="#4f46e5" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-slate-900">Individual System Forecast & Local SHAP</h2>
              <p className="text-xs text-slate-500">Select a health system to inspect 2025 Q1 predictions and feature drivers.</p>
            </div>
            <select id="fld-predictiveresiliencepages-ctrl-1" name="fld-predictiveresiliencepages-ctrl-1"
              value={selectedSystem}
              onChange={(e) => setSelectedSystem(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold"
            >
              {(data.forecasts_2025q1 || []).slice(0, 60).map((f: any) => (
                <option key={f.system_code} value={f.system_code}>
                  {f.system_code} ({f.country_name})
                </option>
              ))}
            </select>
          </div>

          {sysDetail && (
            <div className="mt-4 space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2 rounded-lg bg-slate-50 p-3 text-xs">
                <div>
                  <div className="text-slate-500">Pred ICU (2025 Q1)</div>
                  <div className="text-sm font-bold text-slate-900">
                    {num((sysDetail.model_a_icu_occupancy?.predicted_next_quarter_pct ?? sysDetail.model_a_icu_occupancy?.predicted_icu_occupancy_pct))}%
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Strain Prob (≥85%)</div>
                  <div className="text-sm font-bold text-rose-700">
                    {num(((sysDetail.model_b_icu_strain?.high_strain_probability ?? sysDetail.model_b_icu_strain?.elevated_strain_probability) || 0) * 100, 1)}%
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Pred Elective Wait</div>
                  <div className="text-sm font-bold text-amber-800">
                    {num((sysDetail.model_c_elective_wait?.predicted_next_quarter_weeks ?? sysDetail.model_c_elective_wait?.predicted_elective_wait_weeks))} wks
                  </div>
                </div>
              </div>
              <div className="space-y-1.5">
                {localShap.map((d: any, i: number) => {
                  const sv = Number(d.shap_contribution ?? d.shap_value ?? 0);
                  return (
                    <div key={i} className="flex items-center justify-between rounded border border-slate-100 px-3 py-1.5 text-xs">
                      <span className="font-medium text-slate-700">
                        {d.feature}{d.feature_value !== undefined && d.feature_value !== null ? ` (${d.feature_value})` : ""}
                      </span>
                      <span className={`font-bold ${sv >= 0 ? "text-rose-700" : "text-teal-700"}`}>
                        {sv >= 0 ? "+" : ""}{num(sv, 4)}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">Top 25 Systems by 2025 Q1 Elevated Strain Probability</h2>
        <div className="max-h-80 overflow-auto">
          <table className="min-w-full text-left text-xs">
            <thead className="sticky top-0 bg-slate-100 text-slate-700">
              <tr>
                <th className="px-3 py-2">System</th>
                <th className="px-3 py-2">Country</th>
                <th className="px-3 py-2">2024 Q4 ICU</th>
                <th className="px-3 py-2">2025 Q1 Pred ICU (90% CI)</th>
                <th className="px-3 py-2">Strain Prob (≥85%)</th>
                <th className="px-3 py-2">2025 Q1 Pred Wait</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data.forecasts_2025q1 || []).slice(0, 25).map((f: any) => (
                <tr key={f.system_code} className="hover:bg-slate-50">
                  <td className="px-3 py-2 font-semibold">{f.system_code} — {f.system_name}</td>
                  <td className="px-3 py-2">{f.country_name}</td>
                  <td className="px-3 py-2">{num(f.current_icu_occupancy_pct)}%</td>
                  <td className="px-3 py-2 font-semibold text-indigo-800">
                    {num(f.pred_icu_occupancy_pct)}% ({num(f.pred_icu_ci90_low)}–{num(f.pred_icu_ci90_high)})
                  </td>
                  <td className="px-3 py-2 font-bold text-rose-700">{num(Number(f.pred_icu_high_strain_prob) * 100, 1)}%</td>
                  <td className="px-3 py-2">{num(f.pred_elective_wait_weeks)} wks</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

/* ================= PAGE 7: RESILIENCE INDEX ================= */
export function ResilienceIndexPage() {
  const [data, setData] = useState<any>(null);
  useEffect(() => {
    apiGet("/api/resilience").then(setData);
  }, []);

  if (!data) return <LoadingState />;

  const countries = data.countries_2024q4 || [];
  const reconScatter = countries.map((c: any) => ({
    country: c.country_name,
    hri4d: Number(c.hri_4d_score),
    hri3p: Number(c.hri_3p_ces_score),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Resilience index</h1>
        <p className="text-sm text-slate-600">Compare a proposed bottleneck-sensitive score with a simpler four-measure score across the case-study systems.</p>
      </div>
      <DisclosureBanner text={data.disclosure} tone="warning" />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">Formulation Reconciliation: 4-Dimension Linear vs 3-Pillar CES</h2>
          <p className="mb-3 text-xs text-slate-500">CES penalises single-pillar bottlenecks (e.g., UK scores 48.54 on 4D Linear vs 36.83 on 3P CES).</p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" dataKey="hri4d" name="4-Dimension HRI" domain={[40, 75]} tick={{ fontSize: 11 }} />
                <YAxis type="number" dataKey="hri3p" name="3-Pillar CES HRI" domain={[30, 70]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Scatter name="32 Countries" data={reconScatter} fill="#0f766e" />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">Weighting & CES Substitution Sensitivity Analysis</h2>
          <p className="mb-3 text-xs text-slate-500">Rank stability across 6 alternative weighting and elasticity specifications.</p>
          <div className="overflow-auto">
            <table className="min-w-full text-left text-xs">
              <thead className="bg-slate-100 text-slate-700">
                <tr>
                  <th className="px-3 py-2">Scheme</th>
                  <th className="px-3 py-2">CES ρ</th>
                  <th className="px-3 py-2">Spearman r</th>
                  <th className="px-3 py-2">Mean Rank Shift</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data.sensitivity_analysis || []).map((s: any) => (
                  <tr key={s.scheme_id} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-medium">{s.label}</td>
                    <td className="px-3 py-2">{s.ces_rho}</td>
                    <td className="px-3 py-2 font-bold text-teal-800">{num(s.spearman_r_vs_baseline, 4)}</td>
                    <td className="px-3 py-2">{num(s.mean_abs_rank_shift, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">Complete 32-Country Resilience Ranking (2024 Q4)</h2>
        <div className="max-h-96 overflow-auto">
          <table className="min-w-full text-left text-xs">
            <thead className="sticky top-0 bg-slate-100 text-slate-700">
              <tr>
                <th className="px-3 py-2">Rank</th>
                <th className="px-3 py-2">Country</th>
                <th className="px-3 py-2">WHO Region</th>
                <th className="px-3 py-2">3P CES HRI</th>
                <th className="px-3 py-2">4D Linear HRI</th>
                <th className="px-3 py-2">Capacity Pillar</th>
                <th className="px-3 py-2">Workforce Pillar</th>
                <th className="px-3 py-2">Flow Pillar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {countries.map((c: any) => (
                <tr key={c.iso3} className="hover:bg-slate-50">
                  <td className="px-3 py-2 font-bold">#{c.country_rank_3p}</td>
                  <td className="px-3 py-2 font-semibold">{c.country_name} ({c.iso3})</td>
                  <td className="px-3 py-2">{c.who_region}</td>
                  <td className="px-3 py-2 font-bold text-teal-800">{num(c.hri_3p_ces_score)}</td>
                  <td className="px-3 py-2">{num(c.hri_4d_score)}</td>
                  <td className="px-3 py-2">{num(c.hri_pillar_capacity)}</td>
                  <td className="px-3 py-2">{num(c.hri_pillar_workforce)}</td>
                  <td className="px-3 py-2">{num(c.hri_pillar_flow_utilisation)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
