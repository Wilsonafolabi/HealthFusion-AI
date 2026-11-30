import React, { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download } from "lucide-react";
import { apiGet, num, pickNum } from "../lib/api";
import { DisclosureBanner, EvidenceTag, KpiCard, LoadingState } from "../components/UiBlocks";
import landingData from "../data/landing.json";
import { GeoGpsMonitorPanel } from "../components/GeoGpsMonitorPanel";

/* ================= PAGE 1: EXECUTIVE OVERVIEW ================= */
export function ExecutiveOverviewPage({ onNavigate }: { onNavigate: (page: string) => void }) {
  const [data, setData] = useState<any>(null);
  const [brief, setBrief] = useState<any>(null);
  const [err, setErr] = useState<string>("");

  useEffect(() => {
    apiGet("/api/overview").then(setData).catch((e) => setErr(e.message));
    apiGet("/api/reporting/board-report").then(setBrief).catch(() => undefined);
  }, []);

  if (err) return <DisclosureBanner text={err} tone="warning" />;
  if (!data) return <LoadingState />;
  const k = data.kpis;
  const downloadBrief = () => {
    if (!brief?.markdown_report) return;
    const url = URL.createObjectURL(new Blob([brief.markdown_report], { type: "text/markdown;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "team-fusion-health-board-brief.md";
    link.click();
    URL.revokeObjectURL(url);
  };

  return <div className="dashboard-page space-y-6">
    <div className="dashboard-page-head"><div><span className="dashboard-kicker">OVERVIEW / 2024 Q4 SNAPSHOT</span><h1>Health systems at a glance</h1><p>Capacity, recovery and resilience across {k.countries_count} countries and {k.systems_count} regional systems.</p></div><button type="button" onClick={downloadBrief} disabled={!brief?.markdown_report} className="dashboard-export"><Download size={15} /> Download board brief</button></div>
    <div className="dashboard-context"><span>DATA WINDOW <strong>2018 Q1 — 2024 Q4</strong></span><span>FORECAST <strong>2025 Q1</strong></span><span className="dashboard-synthetic">SYNTHETIC CASE STUDY</span></div>

    <div className="dashboard-kpi-grid">
      <KpiCard label="Countries / systems" value={`${k.countries_count} / ${k.systems_count}`} subtext={`${k.quarterly_records.toLocaleString()} quarterly records`} accent="teal" />
      <KpiCard label="Mean ICU occupancy" value={`${num(k.mean_icu_occupancy_2024q4)}%`} subtext="2024 Q4 · regional systems" accent="blue" />
      <KpiCard label="Mean elective wait" value={`${num(k.mean_elective_wait_2024q4)} weeks`} subtext="2024 Q4 · regional systems" accent="amber" />
      <KpiCard label="Elevated strain probability" value={`${k.systems_high_or_elevated_strain_2025q1} systems`} subtext="2025 Q1 forecast · ≥35% probability" accent="rose" />
    </div>

    <div className="dashboard-main-grid"><section className="dashboard-panel dashboard-trend"><div className="dashboard-panel-head"><div><span className="dashboard-kicker">CAPACITY SIGNAL</span><h2>ICU pressure, quarter by quarter</h2><p>Country-equal mean across the synthetic case study.</p></div><button onClick={() => onNavigate("capacity")}>Explore capacity →</button></div><div className="dashboard-chart" role="img" aria-label="Quarterly ICU occupancy and emergency care performance from 2018 to 2024"><ResponsiveContainer width="100%" height="100%"><AreaChart data={landingData.trajectory} margin={{ top: 10, right: 12, left: -24, bottom: 0 }}><defs><linearGradient id="dashboardIcuFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#1c7869" stopOpacity={0.18}/><stop offset="100%" stopColor="#1c7869" stopOpacity={0}/></linearGradient></defs><CartesianGrid vertical={false} stroke="#e1e9df" strokeDasharray="3 5"/><XAxis dataKey="quarter" interval={6} tickLine={false} axisLine={false} tick={{ fill: "#6d8277", fontSize: 11 }}/><YAxis domain={[50,95]} tickLine={false} axisLine={false} tick={{ fill: "#6d8277", fontSize: 11 }}/><Tooltip formatter={(v: number) => `${num(v,1)}%`} contentStyle={{ border: "1px solid #d5e2d5", borderRadius: 8 }}/><Area type="monotone" dataKey="icu" name="ICU occupancy" stroke="#1c7869" strokeWidth={3} fill="url(#dashboardIcuFill)"/><Area type="monotone" dataKey="ed" name="ED within 4 hours" stroke="#c98759" strokeWidth={2.5} fill="transparent"/></AreaChart></ResponsiveContainer></div><div className="dashboard-legend"><span><i className="dashboard-legend-icu"/>ICU occupancy</span><span><i className="dashboard-legend-ed"/>ED within 4 hours</span></div></section>
    <section className="dashboard-panel dashboard-priority"><div className="dashboard-panel-head"><div><span className="dashboard-kicker">RESILIENCE INDEX</span><h2>Where support may matter</h2><p>Lowest scoring countries in the 2024 Q4 index.</p></div></div><div className="dashboard-rank-list">{(data.bottom_countries_hri || []).slice(-5).reverse().map((country: any) => <div key={country.iso3}><span>{country.country_name}</span><div className="dashboard-score"><i style={{ width: `${Math.max(4, Number(country.hri_3p_ces_score))}%` }}/></div><strong>{num(country.hri_3p_ces_score,1)}</strong></div>)}</div><button className="dashboard-panel-link" onClick={() => onNavigate("resilience")}>View all 32 countries →</button></section></div>

    <GeoGpsMonitorPanel onNavigate={onNavigate} />

    <div className="dashboard-lower-grid"><section className="dashboard-panel"><div className="dashboard-panel-head"><div><span className="dashboard-kicker">EVIDENCE</span><h2>What the case study shows</h2><p>Findings drawn from the synthetic analysis.</p></div></div><ol className="dashboard-findings">{(brief?.headline_findings || []).slice(0,3).map((finding: any, index: number) => <li key={finding.title}><span>0{index+1}</span><div><strong>{finding.title}</strong><p>{finding.evidence}</p></div></li>)}</ol></section>
    <section className="dashboard-panel"><div className="dashboard-panel-head"><div><span className="dashboard-kicker">RECOVERY</span><h2>Phases of pressure</h2><p>Measures retain their own units.</p></div></div><div className="overflow-x-auto"><table className="dashboard-phase-table"><thead><tr><th>Phase</th><th>ICU %</th><th>ED 4h %</th><th>Wait, weeks</th></tr></thead><tbody>{(data.pandemic_phase_summary || []).map((row: any) => <tr key={row.pandemic_phase}><td>{row.pandemic_phase}</td><td>{num(pickNum(row,["mean_icu_occupancy_pct","icu_occupancy_pct"]),1)}</td><td>{num(pickNum(row,["mean_ed_4hr_pct","ed_4hr_pct"]),1)}</td><td>{num(pickNum(row,["mean_elective_wait_weeks","elective_wait_weeks"]),1)}</td></tr>)}</tbody></table></div></section></div>
    <DisclosureBanner text={data.disclosures?.synthetic_data || "All case-study values are synthetic."} />
  </div>;
}

/* ================= PAGE 2: CAPACITY & RECOVERY ================= */
export function CapacityRecoveryPage() {
  const [data, setData] = useState<any>(null);
  const [selectedIso3, setSelectedIso3] = useState<string>("");

  useEffect(() => {
    const q = selectedIso3 ? `?iso3=${encodeURIComponent(selectedIso3)}` : "";
    apiGet(`/api/analytics/capacity${q}`).then(setData);
  }, [selectedIso3]);

  if (!data) return <LoadingState />;

  const traj = (data.quarterly_trajectory || []).map((r: any) => ({
    q: r.year_quarter,
    icu: pickNum(r, ["mean_icu_occupancy_pct", "icu_occupancy_pct"]),
    ed4hr: pickNum(r, ["mean_ed_4hr_pct", "ed_4hr_pct"]),
    wait: pickNum(r, ["mean_elective_wait_weeks", "elective_wait_weeks"]),
  }));

  const ukPeers = (data.uk_vs_peers_annual || []).map((r: any) => ({
    year: r.year,
    group: r.peer_group || r.group || r.cohort || "Group",
    wait: pickNum(r, ["mean_elective_wait_weeks", "elective_wait_weeks"]),
    ed4hr: pickNum(r, ["mean_ed_4hr_pct", "ed_4hr_pct"]),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Capacity & recovery</h1>
          <p className="text-sm text-slate-600">ICU occupancy, ED 4-hour turnaround, bed capacity, and post-pandemic elective backlog recovery.</p>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="fld-analyticspages-filter-iso3-1" className="text-xs font-semibold text-slate-600">Filter ISO3:</label>
          <select id="fld-analyticspages-filter-iso3-1" name="fld-analyticspages-filter-iso3-1"
            value={selectedIso3}
            onChange={(e) => setSelectedIso3(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium"
          >
            <option value="">All 32 Countries (212 Systems)</option>
            {["GBR", "USA", "JPN", "DEU", "FRA", "NOR", "SWE", "KEN", "NGA", "BRA", "IND", "ZAF"].map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>
      </div>

      <DisclosureBanner text={data.disclosure} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">Quarterly Operational Trajectory (2018 Q1 – 2024 Q4)</h2>
          <div className="mt-3 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={traj}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="q" tick={{ fontSize: 10 }} interval={3} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line type="monotone" dataKey="icu" name="ICU Occupancy (%)" stroke="#0f766e" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="ed4hr" name="ED 4-Hr (%)" stroke="#2563eb" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="wait" name="Elective Wait (Wks)" stroke="#dc2626" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">UK vs EU/OECD Peer Annual Recovery Benchmark</h2>
          <p className="mb-3 text-xs text-slate-500">Annual trajectory showing persistent UK elective waiting list and ED 4-hour divergence.</p>
          <div className="max-h-72 overflow-auto">
            <table className="min-w-full text-left text-xs">
              <thead className="sticky top-0 bg-slate-100 text-slate-700">
                <tr>
                  <th className="px-3 py-2">Year</th>
                  <th className="px-3 py-2">Cohort</th>
                  <th className="px-3 py-2">Elective Wait (Wks)</th>
                  <th className="px-3 py-2">ED 4-Hr (%)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {ukPeers.slice(0, 28).map((r: any, idx: number) => (
                  <tr key={idx} className="hover:bg-slate-50">
                    <td className="px-3 py-1.5 font-medium">{r.year}</td>
                    <td className="px-3 py-1.5">{r.group}</td>
                    <td className="px-3 py-1.5 font-semibold text-amber-800">{num(r.wait)}</td>
                    <td className="px-3 py-1.5">{num(r.ed4hr)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">2024 Q4 Highest-Occupancy Health Systems</h2>
        <div className="max-h-80 overflow-auto">
          <table className="min-w-full text-left text-xs">
            <thead className="sticky top-0 bg-slate-100 text-slate-700">
              <tr>
                <th className="px-3 py-2">System</th>
                <th className="px-3 py-2">Country</th>
                <th className="px-3 py-2">Area</th>
                <th className="px-3 py-2">Beds / 1k</th>
                <th className="px-3 py-2">ICU Occ (%)</th>
                <th className="px-3 py-2">ED 4-Hr (%)</th>
                <th className="px-3 py-2">Elective Wait (Wks)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data.systems_2024q4 || []).slice(0, 25).map((s: any) => (
                <tr key={s.system_code} className="hover:bg-slate-50">
                  <td className="px-3 py-2 font-semibold text-slate-900">{s.system_code} — {s.system_name}</td>
                  <td className="px-3 py-2">{s.country_name}</td>
                  <td className="px-3 py-2">{s.area_type}</td>
                  <td className="px-3 py-2">{num(s.beds_per_1000)}</td>
                  <td className="px-3 py-2 font-bold text-rose-700">{num(s.icu_occupancy_pct)}%</td>
                  <td className="px-3 py-2">{num(s.ed_4hr_pct)}%</td>
                  <td className="px-3 py-2">{num(s.elective_wait_weeks)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

/* ================= PAGE 3: WORKFORCE INTELLIGENCE ================= */
export function WorkforceIntelligencePage() {
  const [data, setData] = useState<any>(null);
  useEffect(() => {
    apiGet("/api/analytics/workforce").then(setData);
  }, []);

  if (!data) return <LoadingState />;

  const wfTrends = (data.workforce_by_year_income || []).map((r: any) => ({
    year: r.survey_year || r.year,
    income: r.income_group,
    burnout: pickNum(r, ["mean_burnout_index", "burnout_index"]),
    vacancy: pickNum(r, ["mean_vacancy_rate_pct", "vacancy_rate_pct"]),
    nurses: pickNum(r, ["mean_nurses_per_1000", "nurses_per_1000"]),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Workforce pressure</h1>
        <p className="text-sm text-slate-600">Annual Q4-aligned clinical staffing density, vacancy rates, and burnout trajectories (n = 1,484 survey records).</p>
      </div>
      <DisclosureBanner text={`${data.methodological_note} ${data.disclosure}`} tone="warning" />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">Annual Workforce Burnout & Vacancy by Income Group</h2>
          <div className="mt-3 max-h-72 overflow-auto">
            <table className="min-w-full text-left text-xs">
              <thead className="sticky top-0 bg-slate-100 text-slate-700">
                <tr>
                  <th className="px-3 py-2">Survey Year</th>
                  <th className="px-3 py-2">Income Group</th>
                  <th className="px-3 py-2">Mean Burnout</th>
                  <th className="px-3 py-2">Vacancy Rate (%)</th>
                  <th className="px-3 py-2">Nurses / 1k</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {wfTrends.map((r: any, i: number) => (
                  <tr key={i} className="hover:bg-slate-50">
                    <td className="px-3 py-1.5 font-medium">{r.year}</td>
                    <td className="px-3 py-1.5">{r.income}</td>
                    <td className="px-3 py-1.5 font-semibold text-rose-700">{num(r.burnout)}</td>
                    <td className="px-3 py-1.5">{num(r.vacancy)}%</td>
                    <td className="px-3 py-1.5">{num(r.nurses)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">Workforce Statistical Correlations</h2>
          <p className="mb-3 text-xs text-slate-500">Observed associations across annual workforce and operational strain indicators (non-causal).</p>
          <div className="max-h-72 overflow-auto">
            <table className="min-w-full text-left text-xs">
              <thead className="sticky top-0 bg-slate-100 text-slate-700">
                <tr>
                  <th className="px-3 py-2">Variable Pair</th>
                  <th className="px-3 py-2">Correlation (r)</th>
                  <th className="px-3 py-2">p-value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data.correlations || []).map((c: any, idx: number) => (
                  <tr key={idx} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-medium">{c.pair || `${c.var_x || c.feature_1 || ""} vs ${c.var_y || c.feature_2 || ""}`}</td>
                    <td className="px-3 py-2 font-bold text-teal-800">{num(pickNum(c, ["pearson_r", "r", "correlation"]), 3)}</td>
                    <td className="px-3 py-2">{num(pickNum(c, ["p_value", "pvalue"]), 4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">Highest Burnout Health Systems (2024 Q4 Causal Survey)</h2>
        <div className="max-h-72 overflow-auto">
          <table className="min-w-full text-left text-xs">
            <thead className="sticky top-0 bg-slate-100 text-slate-700">
              <tr>
                <th className="px-3 py-2">System</th>
                <th className="px-3 py-2">Country</th>
                <th className="px-3 py-2">Burnout Index</th>
                <th className="px-3 py-2">Vacancy (%)</th>
                <th className="px-3 py-2">Doctors / 1k</th>
                <th className="px-3 py-2">Nurses / 1k</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data.systems_workforce_2024q4 || []).slice(0, 20).map((s: any) => (
                <tr key={s.system_code} className="hover:bg-slate-50">
                  <td className="px-3 py-2 font-semibold">{s.system_code} — {s.system_name}</td>
                  <td className="px-3 py-2">{s.country_name}</td>
                  <td className="px-3 py-2 font-bold text-rose-700">{num(s.burnout_index_causal)}</td>
                  <td className="px-3 py-2">{num(s.vacancy_rate_pct_causal)}%</td>
                  <td className="px-3 py-2">{num(s.doctors_per_1000_causal)}</td>
                  <td className="px-3 py-2">{num(s.nurses_per_1000_causal)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

/* ================= PAGE 4: SPENDING & RESOURCE EFFICIENCY ================= */
export function SpendingEfficiencyPage() {
  const [data, setData] = useState<any>(null);
  useEffect(() => {
    apiGet("/api/analytics/spending").then(setData);
  }, []);

  if (!data) return <LoadingState />;

  const scatterData = (data.country_efficiency_2024 || []).map((r: any) => ({
    country: r.country_name,
    spend: pickNum(r, ["health_spend_per_capita_usd", "mean_health_spend_per_capita_usd"]),
    ed4hr: pickNum(r, ["ed_4hr_pct", "mean_ed_4hr_pct"]),
    alos: pickNum(r, ["avg_length_of_stay_days", "mean_avg_length_of_stay_days"]),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Spending & efficiency</h1>
        <p className="text-sm text-slate-600">Per-capita healthcare expenditure compared against operational throughput and avoidable bed-day efficiency proxies.</p>
      </div>
      <DisclosureBanner text={`${data.methodological_note} ${data.disclosure}`} tone="warning" />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">2024 Spending per Capita (USD) vs ED 4-Hour Performance (%)</h2>
          <div className="mt-3 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" dataKey="spend" name="Spend/Capita (USD)" tick={{ fontSize: 11 }} />
                <YAxis type="number" dataKey="ed4hr" name="ED 4-Hr (%)" tick={{ fontSize: 11 }} />
                <Tooltip cursor={{ strokeDasharray: "3 3" }} />
                <Scatter name="Countries (2024)" data={scatterData} fill="#0f766e" />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">Country Spending & Efficiency Proxy Summary (2024)</h2>
          <div className="mt-3 max-h-72 overflow-auto">
            <table className="min-w-full text-left text-xs">
              <thead className="sticky top-0 bg-slate-100 text-slate-700">
                <tr>
                  <th className="px-3 py-2">Country</th>
                  <th className="px-3 py-2">Spend / Capita ($)</th>
                  <th className="px-3 py-2">ALOS (Days)</th>
                  <th className="px-3 py-2">30d Readm (%)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data.country_efficiency_2024 || []).map((r: any, idx: number) => (
                  <tr key={idx} className="hover:bg-slate-50">
                    <td className="px-3 py-1.5 font-semibold">{r.country_name}</td>
                    <td className="px-3 py-1.5">${num(pickNum(r, ["health_spend_per_capita_usd", "mean_health_spend_per_capita_usd"]), 0)}</td>
                    <td className="px-3 py-1.5">{num(pickNum(r, ["avg_length_of_stay_days", "mean_avg_length_of_stay_days"]))}</td>
                    <td className="px-3 py-1.5">{num(pickNum(r, ["readmission_30d_pct", "mean_readmission_30d_pct"]))}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ================= PAGE 5: DISEASE TRENDS ================= */
export function DiseaseTrendsPage() {
  const [data, setData] = useState<any>(null);
  useEffect(() => {
    apiGet("/api/analytics/disease").then(setData);
  }, []);

  if (!data) return <LoadingState />;

  const whoData = (data.who_region_disease_2024 || []).map((r: any) => ({
    region: r.who_region,
    cvd: pickNum(r, ["mean_cardiovascular_prevalence_pct", "cardiovascular_prevalence_pct"]),
    diabetes: pickNum(r, ["mean_diabetes_prevalence_pct", "diabetes_prevalence_pct"]),
    cancer: pickNum(r, ["mean_cancer_incidence_per_100k", "cancer_incidence_per_100k"]),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Disease trends</h1>
        <p className="text-sm text-slate-600">Cardiovascular prevalence, diabetes prevalence, and recorded cancer incidence across WHO regions (2024).</p>
      </div>
      <DisclosureBanner text={`${data.methodological_note} ${data.disclosure}`} tone="warning" />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">Cardiovascular & Diabetes Prevalence (%) by WHO Region</h2>
          <div className="mt-3 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={whoData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="region" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="cvd" name="Cardiovascular Prev (%)" fill="#0f766e" radius={[4, 4, 0, 0]} />
                <Bar dataKey="diabetes" name="Diabetes Prev (%)" fill="#2563eb" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-bold text-slate-900">WHO Regional Disease Summary Table (2024)</h2>
          <div className="mt-3 overflow-auto">
            <table className="min-w-full text-left text-xs">
              <thead className="bg-slate-100 text-slate-700">
                <tr>
                  <th className="px-3 py-2">WHO Region</th>
                  <th className="px-3 py-2">Cardiovascular (%)</th>
                  <th className="px-3 py-2">Diabetes (%)</th>
                  <th className="px-3 py-2">Cancer (/100k)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {whoData.map((r: any, idx: number) => (
                  <tr key={idx} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-semibold">{r.region}</td>
                    <td className="px-3 py-2">{num(r.cvd)}%</td>
                    <td className="px-3 py-2">{num(r.diabetes)}%</td>
                    <td className="px-3 py-2">{num(r.cancer, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
