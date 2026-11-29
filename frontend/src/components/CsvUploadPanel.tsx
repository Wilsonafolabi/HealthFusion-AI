import React, { useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Play, Upload } from "lucide-react";
import { apiGet, apiPost } from "../lib/api";

interface CsvUploadPanelProps {
  title: string;
  description: string;
  templateFilename: string;
  requiredColumns: string[];
  uploadEndpoint: string;
  validation?: any;
  onUploaded: (result: any) => void;
}

export function CsvUploadPanel({
  title,
  description,
  templateFilename,
  requiredColumns,
  uploadEndpoint,
  validation,
  onUploaded,
}: CsvUploadPanelProps) {
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [uploading, setUploading] = useState(false);
  const [loadingSample, setLoadingSample] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const submitCsvText = async (filename: string, csvContent: string) => {
    setUploadError(null);
    const res = await apiPost(uploadEndpoint, {
      filename,
      csv_content: csvContent,
    });
    onUploaded(res);
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const text = await file.text();
      await submitCsvText(file.name, text);
    } catch (err: any) {
      setUploadError(err.message || "Upload failed");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handleLoadSample = async () => {
    setLoadingSample(true);
    try {
      const sample = await apiGet(`/api/sample-data/${templateFilename}`);
      await submitCsvText(sample.filename, sample.csv_content);
    } catch (err: any) {
      setUploadError(err.message || "Failed to load sample dataset");
    } finally {
      setLoadingSample(false);
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 text-teal-700" />
            <h2 className="text-base font-bold text-slate-900">{title}</h2>
          </div>
          <p className="mt-1 text-xs text-slate-600">{description}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleLoadSample}
            disabled={loadingSample || uploading}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-1.5 text-xs font-bold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-60"
          >
            <Play className="h-3.5 w-3.5" />
            {loadingSample ? "Loading Sample..." : "Load Sample Data (1-Click)"}
          </button>

          <a
            href={`/api/templates/${templateFilename}`}
            download={templateFilename}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Download CSV Template
          </a>

          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-teal-700 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-teal-800">
            <Upload className="h-3.5 w-3.5" />
            {uploading ? "Validating..." : "Upload CSV"}
            <input id="fld-csvuploadpanel-ctrl-1" name="fld-csvuploadpanel-ctrl-1"
              ref={fileRef}
              type="file"
              accept=".csv,text/csv"
              onChange={handleFileChange}
              className="hidden"
            />
          </label>
        </div>
      </div>

      <div className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
        <span className="font-semibold text-slate-700">Expected Schema Columns: </span>
        <span className="font-mono">{requiredColumns.join(", ")}</span>
      </div>

      {uploadError && (
        <div className="mt-3 flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{uploadError}</span>
        </div>
      )}

      {validation && (
        <div className="mt-3 space-y-2 rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            {validation.is_valid ? (
              <span className="inline-flex items-center gap-1 font-bold text-emerald-700">
                <CheckCircle2 className="h-4 w-4" />
                Schema & Integrity Validated
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 font-bold text-rose-700">
                <AlertTriangle className="h-4 w-4" />
                Validation Failed
              </span>
            )}
            <span>Rows Submitted: <strong>{validation.rows_submitted ?? 0}</strong></span>
            <span>Valid Rows: <strong>{validation.valid_rows ?? 0}</strong></span>
            {typeof validation.duplicate_rows === "number" && (
              <span>Duplicates: <strong>{validation.duplicate_rows}</strong></span>
            )}
          </div>

          {validation.errors?.length > 0 && (
            <ul className="list-disc space-y-1 pl-5 text-rose-700">
              {validation.errors.map((e: string, idx: number) => (
                <li key={idx}>{e}</li>
              ))}
            </ul>
          )}

          {validation.warnings?.length > 0 && (
            <ul className="list-disc space-y-1 pl-5 text-amber-800">
              {validation.warnings.map((w: string, idx: number) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
