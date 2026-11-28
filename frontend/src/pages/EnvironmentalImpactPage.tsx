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
import { DisclosureBanner, LoadingState } from "../components/UiBlocks";
import { CsvUploadPanel } from "../components/CsvUploadPanel";

const ENV_COLS = [
  "system_code",
  "reporting_period",
  "electricity_consumption_kwh",
  "fuel_consumption_litres",
  "water_consumption_m3",
  "clinical_waste_kg",
  "general_waste_kg",
  "recycled_waste_kg",
  "patient_activity",
  "hospital_activity",
  "emission_factor_electricity",
  "emission_factor_fuel",
  "emission_factor_waste",
  "emission_factor_source",
];

export function EnvironmentalImpactPage() {
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    apiGet("/api/environmental/status").then(setData);
  }, []);

  if (!data) return <LoadingState />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Environmental Impact & Sustainability Monitor</h1>
        <p className="text-sm text-slate-600">
          Tracks facility electricity, fuel, water, clinical/general waste, recycling diversion, and partial operational emissions using documented factors.
        </p>
      </div>

      <CsvUploadPanel
        title="Upload Facility Environmental & Emission-Factor Records"
        description="Computes category emissions only where consumption and documented emission factors exist, explicitly separating included vs excluded footprint boundaries."
        templateFilename="environmental_metrics_template.csv"
        requiredColumns={ENV_COLS}
        uploadEndpoint="/api/environmental/upload"
        validation={data.validation}
        onUploaded={setData}
      />

      {!data.has_measured_data ? (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-5 text-amber-950">
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
            <div>
              <div className="text-sm font-bold">Direct Environmental & Emissions Measurements Unavailable</div>
              <p className="mt-1 text-xs leading-relaxed">{data.message}</p>
            </div>
          </div>
        </div>
      ) : (
        <>
          {data.boundary_disclosure && (
            <DisclosureBanner text={data.boundary_disclosure.statement} tone="warning" />
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-semibold text-slate-500">Measured Operational Emissions</div>
              <div className="mt-1 text-2xl font-extrabold text-slate-900">
                {num(data.summary?.total_measured_operational_emissions_kgco2e, 1)} kgCO2e
              </div>
              <div className="mt-1 text-xs text-slate-500">
                Intensity: {data.summary?.mean_emissions_kgco2e_per_patient_activity !== null
                  ? `${num(data.summary?.mean_emissions_kgco2e_per_patient_activity, 2)} kgCO2e/patient`
                  : "N/A"}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-semibold text-slate-500">Electricity & Fuel</div>
              <div className="mt-1 text-xl font-extrabold text-teal-800">{num(data.summary?.total_electricity_kwh, 0)} kWh</div>
              <div className="mt-1 text-xs text-slate-500">Fuel: {num(data.summary?.total_fuel_litres, 0)} L</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-semibold text-slate-500">Water Consumption</div>
              <div className="mt-1 text-2xl font-extrabold text-blue-800">{num(data.summary?.total_water_m3, 1)} m?</div>
              <div className="mt-1 text-xs text-slate-500">Facility operational water use</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-semibold text-slate-500">Waste Recycling Rate</div>
              <div className="mt-1 text-2xl font-extrabold text-emerald-700">{num(data.summary?.overall_recycling_rate_pct)}%</div>
              <div className="mt-1 text-xs text-slate-500">
                Clinical: {num(data.summary?.total_clinical_waste_kg, 0)} kg | Recycled: {num(data.summary?.total_recycled_waste_kg, 0)} kg
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-slate-900">Operational Emissions Trends by Category (kgCO2e)</h3>
              <div className="mt-3 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.trends || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="reporting_period" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="electricity_emissions_kgco2e" name="Electricity kgCO2e" stackId="em" fill="#0f766e" />
                    <Bar dataKey="fuel_emissions_kgco2e" name="Fuel kgCO2e" stackId="em" fill="#d97706" />
                    <Bar dataKey="waste_emissions_kgco2e" name="Waste kgCO2e" stackId="em" fill="#6366f1" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-slate-900">Waste Streams & Recycling Diversion Over Time</h3>
              <div className="mt-3 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.trends || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="reporting_period" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="clinical_waste_kg" name="Clinical Waste (kg)" stroke="#dc2626" strokeWidth={2} />
                    <Line type="monotone" dataKey="general_waste_kg" name="General Waste (kg)" stroke="#64748b" strokeWidth={2} />
                    <Line type="monotone" dataKey="recycled_waste_kg" name="Recycled Waste (kg)" stroke="#10b981" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {data.boundary_disclosure && (
            <div className="grid grid-cols-1 gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm md:grid-cols-2">
              <div>
                <h3 className="text-xs font-bold uppercase text-emerald-800">Included Operational Emissions Categories</h3>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-700">
                  {(data.boundary_disclosure.included_sources || []).map((s: string, i: number) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="text-xs font-bold uppercase text-amber-800">Excluded Categories (Not Complete Footprint)</h3>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-700">
                  {(data.boundary_disclosure.excluded_sources || []).map((s: string, i: number) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
