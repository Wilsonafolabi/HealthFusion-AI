import React from "react";
import { AlertTriangle, CheckCircle2, Info, ShieldAlert } from "lucide-react";

export function DisclosureBanner({
  text,
  tone = "info",
}: {
  text: string;
  tone?: "info" | "warning";
}) {
  const styles =
    tone === "warning"
      ? "bg-amber-50 border-amber-200 text-amber-900"
      : "bg-slate-100 border-slate-200 text-slate-700";
  return (
    <div className={`flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs leading-relaxed ${styles}`}>
      {tone === "warning" ? (
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
      ) : (
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
      )}
      <span>{text}</span>
    </div>
  );
}

export function KpiCard({
  label,
  value,
  subtext,
  accent = "teal",
}: {
  label: string;
  value: string | number;
  subtext?: string;
  accent?: "teal" | "blue" | "amber" | "rose";
}) {
  const accentMap = {
    teal: "text-teal-700",
    blue: "text-sky-700",
    amber: "text-amber-700",
    rose: "text-rose-700",
  };
  return (
    <div className={`kpi-card kpi-${accent} rounded-xl border border-slate-200 bg-white p-5 shadow-sm`}>
      <div className={`kpi-label text-xs font-semibold ${accentMap[accent]}`}>{label}</div>
      <div className="kpi-value mt-3 text-3xl font-semibold tracking-tight text-slate-900">{value}</div>
      {subtext && <div className="kpi-subtext mt-1.5 text-xs text-slate-500">{subtext}</div>}
    </div>
  );
}

export function EvidenceTag({
  kind,
}: {
  kind: "OBSERVED" | "ML_FORECAST" | "HYPOTHETICAL" | "JEV_VERDICT" | "HUMAN_DECISION";
}) {
  const map: Record<string, string> = {
    OBSERVED: "bg-slate-100 text-slate-800 border-slate-300",
    ML_FORECAST: "bg-indigo-50 text-indigo-800 border-indigo-200",
    HYPOTHETICAL: "bg-amber-50 text-amber-800 border-amber-300",
    JEV_VERDICT: "bg-teal-50 text-teal-800 border-teal-300",
    HUMAN_DECISION: "bg-emerald-50 text-emerald-800 border-emerald-300",
  };
  const labels: Record<string, string> = {
    OBSERVED: "Historical Observation (2018–2024)",
    ML_FORECAST: "Model forecast (2025 Q1)",
    HYPOTHETICAL: "Hypothetical Scenario Assumption",
    JEV_VERDICT: "Independent Governance Audit",
    HUMAN_DECISION: "Recorded human decision",
  };
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${map[kind]}`}>
      {labels[kind]}
    </span>
  );
}

export function VerdictBadge({ status }: { status: string }) {
  const upper = (status || "UNKNOWN").toUpperCase();
  if (upper === "VERIFIED") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-900">
        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
        VERIFIED
      </span>
    );
  }
  if (upper === "REQUIRES_REVIEW") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-900">
        <AlertTriangle className="h-4 w-4 text-amber-600" />
        REQUIRES_REVIEW
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-rose-100 px-3 py-1 text-xs font-bold text-rose-900">
      <ShieldAlert className="h-4 w-4 text-rose-600" />
      {upper}
    </span>
  );
}

export function LoadingState({ label = "Loading case-study data..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center rounded-xl border border-slate-200 bg-white p-12 text-sm text-slate-500">
      {label}
    </div>
  );
}
