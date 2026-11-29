
const RENDER_BACKEND_FALLBACK = "https://healthresilience-ai.onrender.com";

async function fetchWithRenderFallback(path: string, init?: RequestInit): Promise<Response> {
  if (
    path.startsWith("/api/") &&
    typeof window !== "undefined" &&
    !window.location.hostname.includes("localhost") &&
    !window.location.hostname.includes("127.0.0.1") &&
    !window.location.origin.includes("onrender.com")
  ) {
    return fetch(`${RENDER_BACKEND_FALLBACK}${path}`, init);
  }
  return fetch(path, init);
}

export async function apiGet<T = any>(path: string): Promise<T> {
  const res = await fetchWithRenderFallback(path);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`GET ${path} failed (${res.status}): ${text}`);
  }
  return res.json();
}

export async function apiPost<T = any>(path: string, body: unknown): Promise<T> {
  const res = await fetchWithRenderFallback(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`POST ${path} failed (${res.status}): ${text}`);
  }
  return res.json();
}

export function num(val: unknown, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  return Number(val).toFixed(digits);
}

export function pickNum(row: Record<string, any>, candidates: string[]): number {
  for (const key of candidates) {
    if (row[key] !== undefined && row[key] !== null && !Number.isNaN(Number(row[key]))) {
      return Number(row[key]);
    }
  }
  return 0;
}
