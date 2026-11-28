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
import { AlertCircle } from "lucide-react";
import { apiGet, num } from "../lib/api";
import { LoadingState } from "../components/UiBlocks";
import { CsvUploadPanel } from "../components/CsvUploadPanel";

const PROC_COLS = [
  "purchase_order_id",
  "system_code",
  "order_date",
  "item_code",
  "item_category",
  "quantity_ordered",
  "quantity_received",
  "unit_price_usd",
  "total_order_value_usd",
  "supplier_name",
  "expected_delivery_date",
  "actual_delivery_date",
];

const WASTE_COLS = [
  "system_code",
  "reporting_date",
  "item_code",
  "item_category",
  "quantity_purchased",
  "quantity_consumed",
  "quantity_expired",
  "quantity_damaged",
  "quantity_discarded",
  "unit_cost_usd",
  "waste_reason",
  "disposal_method",
];

export function ProcurementWastePage() {
  const [procData, setProcData] = useState<any>(null);
  const [wasteData, setWasteData] = useState<any>(null);

  useEffect(() => {
    apiGet("/api/procurement/status").then(setProcData);
    apiGet("/api/waste/status").then(setWasteData);
  }, []);

  if (!procData || !wasteData) return <LoadingState />;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Procurement & Avoidable Wastage Intelligence</h1>
        <p className="text-sm text-slate-600">
          Evaluates purchase-order delivery performance, supplier concentration, expired/damaged stock, and audited financial wastage.
        </p>
      </div>

      {/* SECTION 1: PROCUREMENT */}
      <div className="space-y-4">
        <CsvUploadPanel
          title="1. Procurement Purchase-Order Records"
          description="Calculates ordered vs received quantities, unfulfilled backorders, delivery delays, supplier reliability, and expenditure concentration."
          templateFilename="procurement_template.csv"
          requiredColumns={PROC_COLS}
          uploadEndpoint="/api/procurement/upload"
          validation={procData.validation}
          onUploaded={setProcData}
        />

        {!procData.has_measured_data ? (
          <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950">
            <div className="flex items-start gap-2.5">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
              <span>{procData.message}</span>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="text-xs font-semibold text-slate-500">Total Procurement Expenditure</div>
                <div className="mt-1 text-2xl font-extrabold text-slate-900">${num(procData.summary?.total_expenditure_usd, 2)}</div>
                <div className="mt-1 text-xs text-slate-500">{procData.summary?.total_valid_orders} valid purchase orders</div>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="text-xs font-semibold text-slate-500">Order Fill Rate</div>
                <div className="mt-1 text-2xl font-extrabold text-teal-800">{num(procData.summary?.overall_fill_rate_pct)}%</div>
                <div className="mt-1 text-xs text-slate-500">Unfulfilled: {num(procData.summary?.total_unfulfilled_quantity, 0)} units</div>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="text-xs font-semibold text-slate-500">Mean Delivery Delay</div>
                <div className="mt-1 text-2xl font-extrabold text-amber-700">
                  {procData.summary?.mean_delivery_delay_days !== null ? `${num(procData.summary?.mean_delivery_delay_days)} days` : "N/A"}
                </div>
                <div className="mt-1 text-xs text-slate-500">On-time rate: {num(procData.summary?.on_time_delivery_rate_pct)}%</div>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="text-xs font-semibold text-slate-500">Supplier Concentration (HHI)</div>
                <div className="mt-1 text-2xl font-extrabold text-indigo-800">{num(procData.summary?.supplier_concentration_hhi, 0)}</div>
                <div className="mt-1 text-xs text-slate-500">0?10,000 spend concentration scale</div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-sm font-bold text-slate-900">Procurement Expenditure & Order Trends</h3>
                <div className="mt-3 h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={procData.expenditure_trends || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="order_month" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Line type="monotone" dataKey="expenditure_usd" name="Expenditure (USD)" stroke="#0f766e" strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-sm font-bold text-slate-900">Ordered vs Received Quantities & Supplier Delivery</h3>
                <div className="mt-3 h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={procData.by_supplier || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="supplier_name" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="quantity_ordered" name="Ordered" fill="#2563eb" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="quantity_received" name="Received" fill="#10b981" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* SECTION 2: WASTAGE */}
      <div className="space-y-4">
        <CsvUploadPanel
          title="2. Clinical & Inventory Wastage Tracking Records"
          description="Computes expired, damaged, and discarded wastage with double-counting safeguards and explicit formula/denominator disclosure."
          templateFilename="waste_tracking_template.csv"
          requiredColumns={WASTE_COLS}
          uploadEndpoint="/api/waste/upload"
          validation={wasteData.validation}
          onUploaded={setWasteData}
        />

        {!wasteData.has_measured_data ? (
          <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950">
            <div className="flex items-start gap-2.5">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
              <span>{wasteData.message}</span>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {wasteData.formula_metadata && (
              <div className="rounded-xl border border-teal-200 bg-teal-50/70 p-3.5 text-xs text-teal-950">
                <div><strong>Waste Formula:</strong> {wasteData.formula_metadata.waste_quantity_formula}</div>
                <div className="mt-1">
                  <strong>Waste Rate Formula:</strong> {wasteData.formula_metadata.waste_rate_formula} |{" "}
                  <strong>Validated Denominator Counts:</strong> {JSON.stringify(wasteData.formula_metadata.denominator_breakdown)}
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="text-xs font-semibold text-slate-500">Total Waste Quantity</div>
                <div className="mt-1 text-2xl font-extrabold text-rose-700">{num(wasteData.summary?.total_waste_quantity, 0)} units</div>
                <div className="mt-1 text-xs text-slate-500">
                  Expired: {num(wasteData.summary?.total_quantity_expired, 0)} | Damaged: {num(wasteData.summary?.total_quantity_damaged, 0)}
                </div>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="text-xs font-semibold text-slate-500">Measured Waste Rate</div>
                <div className="mt-1 text-2xl font-extrabold text-amber-700">{num(wasteData.summary?.overall_waste_rate_pct)}%</div>
                <div className="mt-1 text-xs text-slate-500">Denominator: {num(wasteData.summary?.total_denominator_quantity, 0)} units</div>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="text-xs font-semibold text-slate-500">Estimated Financial Waste</div>
                <div className="mt-1 text-2xl font-extrabold text-slate-900">${num(wasteData.summary?.total_financial_waste_usd, 2)}</div>
                <div className="mt-1 text-xs text-slate-500">Waste quantity ? unit cost</div>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="text-xs font-semibold text-slate-500">Consumption Utilisation</div>
                <div className="mt-1 text-2xl font-extrabold text-teal-800">{num(wasteData.summary?.overall_consumption_utilisation_pct)}%</div>
                <div className="mt-1 text-xs text-slate-500">Consumed: {num(wasteData.summary?.total_quantity_consumed, 0)} units</div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-sm font-bold text-slate-900">Wastage Breakdown & Consumption by Category</h3>
                <div className="mt-3 h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={wasteData.by_category || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="item_category" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="quantity_expired" name="Expired" fill="#dc2626" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="quantity_damaged" name="Damaged" fill="#d97706" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="quantity_consumed" name="Consumed" fill="#0f766e" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-sm font-bold text-slate-900">Financial Waste & Waste Rate by Health System</h3>
                <div className="mt-3 max-h-60 overflow-auto">
                  <table className="min-w-full text-left text-xs">
                    <thead className="sticky top-0 bg-slate-100 text-slate-700">
                      <tr>
                        <th className="px-2.5 py-1.5">System</th>
                        <th className="px-2.5 py-1.5">Consumed</th>
                        <th className="px-2.5 py-1.5">Waste Units</th>
                        <th className="px-2.5 py-1.5">Waste Rate</th>
                        <th className="px-2.5 py-1.5">Financial Waste</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {(wasteData.by_system || []).map((s: any) => (
                        <tr key={s.system_code} className="hover:bg-slate-50">
                          <td className="px-2.5 py-1.5 font-semibold">{s.system_code}</td>
                          <td className="px-2.5 py-1.5">{num(s.quantity_consumed, 0)}</td>
                          <td className="px-2.5 py-1.5 text-rose-700 font-semibold">{num(s.waste_quantity, 0)}</td>
                          <td className="px-2.5 py-1.5">{num(s.waste_rate_pct)}%</td>
                          <td className="px-2.5 py-1.5 font-bold">${num(s.financial_waste_usd, 2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
