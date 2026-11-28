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
import { AlertCircle, Package } from "lucide-react";
import { apiGet, num } from "../lib/api";
import { DisclosureBanner, EvidenceTag, LoadingState } from "../components/UiBlocks";
import { CsvUploadPanel } from "../components/CsvUploadPanel";

const REQUIRED_COLS = [
  "country_code",
  "system_code",
  "reporting_date",
  "item_code",
  "item_name",
  "item_category",
  "opening_stock",
  "quantity_received",
  "quantity_consumed",
  "quantity_expired",
  "quantity_damaged",
  "closing_stock",
  "reorder_level",
  "average_daily_consumption",
  "supplier_lead_time_days",
  "unit_cost_usd",
  "supplier_name",
];

export function SupplyAvailabilityPage() {
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    apiGet("/api/supply/status").then(setData);
  }, []);

  if (!data) return <LoadingState />;

  const proxies = data.capacity_proxies;
  const hasMeasured = Boolean(data.has_measured_data);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Medical Supply Availability Intelligence</h1>
          <p className="text-sm text-slate-600">
            Reconciles user-supplied hospital inventory records alongside contextual 2024 Q4 operational-pressure proxies.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <EvidenceTag kind="OBSERVED" />
          {hasMeasured && (
            <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-900">
              User-Supplied Operational Data
            </span>
          )}
        </div>
      </div>

      <CsvUploadPanel
        title="Upload Operational Supply & Inventory Records"
        description="Validates stock balance reconciliation (opening + received - consumed - expired - damaged), stock coverage days, reorder thresholds, and measured stockouts."
        templateFilename="supply_inventory_template.csv"
        requiredColumns={REQUIRED_COLS}
        uploadEndpoint="/api/supply/upload"
        validation={data.validation}
        onUploaded={(res) => setData((prev: any) => ({ ...res, capacity_proxies: prev?.capacity_proxies }))}
      />

      {!hasMeasured ? (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-5 text-amber-950">
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
            <div>
              <div className="text-sm font-bold">Measured Inventory Data Unavailable</div>
              <p className="mt-1 text-xs leading-relaxed">
                {data.message ||
                  "Direct inventory data is not included in the supplied challenge dataset. Upload operational inventory records to activate measured supply analysis."}
              </p>
            </div>
          </div>
        </div>
      ) : (
        <>
          {/* Measured KPI Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-semibold text-slate-500">Total Closing Stock (Units)</div>
              <div className="mt-1 text-2xl font-extrabold text-slate-900">{num(data.summary?.total_closing_stock, 0)}</div>
              <div className="mt-1 text-xs text-slate-500">Value: ${num(data.summary?.total_closing_value_usd, 2)}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-semibold text-slate-500">Mean Stock Coverage</div>
              <div className="mt-1 text-2xl font-extrabold text-teal-800">
                {data.summary?.mean_stock_coverage_days !== null ? `${num(data.summary?.mean_stock_coverage_days)} days` : "N/A"}
              </div>
              <div className="mt-1 text-xs text-slate-500">Closing stock / daily consumption</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-semibold text-slate-500">Items Below Reorder Threshold</div>
              <div className="mt-1 text-2xl font-extrabold text-amber-600">{data.summary?.items_below_reorder_count ?? 0}</div>
              <div className="mt-1 text-xs text-slate-500">Out of {data.summary?.total_valid_records ?? 0} validated records</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-semibold text-slate-500">Measured Stockout Events</div>
              <div className="mt-1 text-2xl font-extrabold text-rose-700">{data.summary?.stockout_events_count ?? 0}</div>
              <div className="mt-1 text-xs text-slate-500">Rate: {num(data.summary?.stockout_rate_pct)}%</div>
            </div>
          </div>

          {/* Measured Charts */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-slate-900">Inventory Movement & Closing Stock by Category</h3>
              <div className="mt-3 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.by_category || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="item_category" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="quantity_received" name="Received" fill="#0f766e" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="quantity_consumed" name="Consumed" fill="#2563eb" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="closing_stock" name="Closing Stock" fill="#10b981" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-slate-900">Supplier Lead-Time Comparison (Days)</h3>
              <div className="mt-3 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.by_supplier || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="supplier_name" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="mean_lead_time_days" name="Mean Lead Time (Days)" fill="#d97706" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="max_lead_time_days" name="Max Lead Time (Days)" fill="#dc2626" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-slate-900">Measured Stockout & Reorder History</h3>
              <div className="mt-3 h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.stockout_history || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="reporting_date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="stockout_events" name="Stockout Events" stroke="#dc2626" strokeWidth={2} />
                    <Line type="monotone" dataKey="reorder_alerts" name="Reorder Alerts" stroke="#d97706" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-slate-900">Supply Risk & Stockout Summary by Health System</h3>
              <div className="mt-3 max-h-60 overflow-auto">
                <table className="min-w-full text-left text-xs">
                  <thead className="sticky top-0 bg-slate-100 text-slate-700">
                    <tr>
                      <th className="px-2.5 py-1.5">System</th>
                      <th className="px-2.5 py-1.5">Closing</th>
                      <th className="px-2.5 py-1.5">Avg Cov (d)</th>
                      <th className="px-2.5 py-1.5">Reorder</th>
                      <th className="px-2.5 py-1.5">Stockouts</th>
                      <th className="px-2.5 py-1.5">Risk Score</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(data.by_system || []).map((s: any) => (
                      <tr key={s.system_code} className="hover:bg-slate-50">
                        <td className="px-2.5 py-1.5 font-semibold">{s.system_code} ({s.country_code})</td>
                        <td className="px-2.5 py-1.5">{num(s.total_closing_stock, 0)}</td>
                        <td className="px-2.5 py-1.5">{num(s.mean_coverage_days)}</td>
                        <td className="px-2.5 py-1.5 text-amber-700 font-semibold">{s.items_below_reorder}</td>
                        <td className="px-2.5 py-1.5 text-rose-700 font-semibold">{s.stockout_events}</td>
                        <td className="px-2.5 py-1.5 font-bold">{num(s.supply_risk_score, 1)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {data.reorder_items?.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-slate-900">Items Below Reorder Threshold or Lead-Time Coverage</h3>
              <div className="mt-3 max-h-64 overflow-auto">
                <table className="min-w-full text-left text-xs">
                  <thead className="sticky top-0 bg-slate-100 text-slate-700">
                    <tr>
                      <th className="px-2.5 py-1.5">System</th>
                      <th className="px-2.5 py-1.5">Date</th>
                      <th className="px-2.5 py-1.5">Item</th>
                      <th className="px-2.5 py-1.5">Category</th>
                      <th className="px-2.5 py-1.5">Closing</th>
                      <th className="px-2.5 py-1.5">Reorder Lvl</th>
                      <th className="px-2.5 py-1.5">Coverage (d)</th>
                      <th className="px-2.5 py-1.5">Lead Time (d)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.reorder_items.map((r: any, idx: number) => (
                      <tr key={idx} className="hover:bg-slate-50">
                        <td className="px-2.5 py-1.5 font-semibold">{r.system_code}</td>
                        <td className="px-2.5 py-1.5">{r.reporting_date}</td>
                        <td className="px-2.5 py-1.5">{r.item_code} ? {r.item_name}</td>
                        <td className="px-2.5 py-1.5">{r.item_category}</td>
                        <td className="px-2.5 py-1.5 font-bold text-rose-700">{num(r.closing_stock, 0)}</td>
                        <td className="px-2.5 py-1.5">{num(r.reorder_level, 0)}</td>
                        <td className="px-2.5 py-1.5">{r.stock_coverage_days !== null ? num(r.stock_coverage_days) : "N/A"}</td>
                        <td className="px-2.5 py-1.5">{num(r.supplier_lead_time_days, 0)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}

      {/* Contextual Existing Dataset Operational-Pressure Proxies */}
      {proxies && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Package className="h-4 w-4 text-slate-700" />
              <h2 className="text-base font-bold text-slate-900">
                Contextual Capacity & Operational-Pressure Proxies (2024 Q4 Observed Dataset)
              </h2>
            </div>
            <EvidenceTag kind="OBSERVED" />
          </div>
          <div className="mt-2">
            <DisclosureBanner text={proxies.disclaimer} tone="info" />
          </div>
          <div className="mt-4 max-h-72 overflow-auto">
            <table className="min-w-full text-left text-xs">
              <thead className="sticky top-0 bg-slate-100 text-slate-700">
                <tr>
                  <th className="px-2.5 py-1.5">System</th>
                  <th className="px-2.5 py-1.5">Country</th>
                  <th className="px-2.5 py-1.5">ICU Occ (%)</th>
                  <th className="px-2.5 py-1.5">ED 4-Hr (%)</th>
                  <th className="px-2.5 py-1.5">Elective Wait (Wks)</th>
                  <th className="px-2.5 py-1.5">Operational Pressure Index</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(proxies.top_operational_pressure_systems || []).slice(0, 12).map((s: any) => (
                  <tr key={s.system_code} className="hover:bg-slate-50">
                    <td className="px-2.5 py-1.5 font-semibold">{s.system_code} ? {s.system_name}</td>
                    <td className="px-2.5 py-1.5">{s.country_name}</td>
                    <td className="px-2.5 py-1.5">{num(s.icu_occupancy_pct)}%</td>
                    <td className="px-2.5 py-1.5">{num(s.ed_4hr_pct)}%</td>
                    <td className="px-2.5 py-1.5">{num(s.elective_wait_weeks)}</td>
                    <td className="px-2.5 py-1.5 font-bold text-amber-800">{num(s.operational_pressure_index)}</td>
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
