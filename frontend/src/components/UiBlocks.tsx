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
  const borderMap = {
    teal: "border-t-teal-600",
    blue: "border-t-blue-600",
    amber: "border-t-amber-500",
    rose: "border-t-rose-600",
  };
  return (
    <div className={`rounded-xl border border-slate-200 border-t-4 ${borderMap[accent]} bg-white p-4 shadow-sm`}>
      <div className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</div>
      <div className="mt-1.5 text-2xl font-bold text-slate-900">{value}</div>
      {subtext && <div className="mt-1 text-xs text-slate-500">{subtext}</div>}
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
    ML_FORECAST: "Trained ML Prediction (2025 Q1)",
    HYPOTHETICAL: "Hypothetical Scenario Assumption",
    JEV_VERDICT: "Independent Governance Audit",
    HUMAN_DECISION: "Human Administrator Authority",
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

export function LoadingState({ label = "Loading verified analytical data..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center rounded-xl border border-slate-200 bg-white p-12 text-sm text-slate-500">
      {label}
    </div>
  );
}
