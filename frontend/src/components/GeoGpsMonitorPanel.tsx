import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Compass,
  Crosshair,
  Globe,
  MapPin,
  Navigation,
  Radio,
  RefreshCw,
} from "lucide-react";
import { apiGet, num } from "../lib/api";

interface CountryCoord {
  iso3: string;
  name: string;
  lat: number;
  lon: number;
  region: string;
}

interface CountryMetric {
  iso3: string;
  country_name: string;
  who_region: string;
  n_systems: number;
  hri_3p_ces_score: number;
  mean_icu: number | null;
  mean_ed: number | null;
  mean_wait: number | null;
  critical_systems: number;
  strained_systems: number;
  lat: number;
  lon: number;
  status: "Critical" | "Strained" | "Moderate";
}

interface UserGpsState {
  active: boolean;
  lat: number | null;
  lon: number | null;
  accuracyMeters: number | null;
  updatedAt: string | null;
  error: string | null;
}

const COUNTRY_COORDS: Record<string, CountryCoord> = {
  // European Region
  GBR: { iso3: "GBR", name: "United Kingdom", lat: 54.0, lon: -2.0, region: "European Region" },
  IRL: { iso3: "IRL", name: "Ireland", lat: 53.3, lon: -8.0, region: "European Region" },
  FRA: { iso3: "FRA", name: "France", lat: 46.2, lon: 2.2, region: "European Region" },
  DEU: { iso3: "DEU", name: "Germany", lat: 51.2, lon: 10.4, region: "European Region" },
  NLD: { iso3: "NLD", name: "Netherlands", lat: 52.1, lon: 5.3, region: "European Region" },
  BEL: { iso3: "BEL", name: "Belgium", lat: 50.5, lon: 4.5, region: "European Region" },
  AUT: { iso3: "AUT", name: "Austria", lat: 47.5, lon: 14.5, region: "European Region" },
  CHE: { iso3: "CHE", name: "Switzerland", lat: 46.8, lon: 8.2, region: "European Region" },
  SWE: { iso3: "SWE", name: "Sweden", lat: 60.1, lon: 18.6, region: "European Region" },
  NOR: { iso3: "NOR", name: "Norway", lat: 61.5, lon: 8.5, region: "European Region" },
  DNK: { iso3: "DNK", name: "Denmark", lat: 56.2, lon: 9.5, region: "European Region" },
  FIN: { iso3: "FIN", name: "Finland", lat: 62.9, lon: 25.7, region: "European Region" },
  ESP: { iso3: "ESP", name: "Spain", lat: 40.4, lon: -3.7, region: "European Region" },
  PRT: { iso3: "PRT", name: "Portugal", lat: 39.4, lon: -8.2, region: "European Region" },
  ITA: { iso3: "ITA", name: "Italy", lat: 42.8, lon: 12.6, region: "European Region" },
  GRC: { iso3: "GRC", name: "Greece", lat: 39.1, lon: 21.8, region: "European Region" },
  POL: { iso3: "POL", name: "Poland", lat: 51.9, lon: 19.1, region: "European Region" },
  CZE: { iso3: "CZE", name: "Czechia", lat: 49.8, lon: 15.5, region: "European Region" },
  HUN: { iso3: "HUN", name: "Hungary", lat: 47.2, lon: 19.5, region: "European Region" },
  ROU: { iso3: "ROU", name: "Romania", lat: 45.9, lon: 25.0, region: "European Region" },
  UKR: { iso3: "UKR", name: "Ukraine", lat: 48.4, lon: 31.2, region: "European Region" },
  TUR: { iso3: "TUR", name: "T\u00fcrkiye", lat: 39.0, lon: 35.2, region: "European Region" },
  ISR: { iso3: "ISR", name: "Israel", lat: 31.0, lon: 34.9, region: "European Region" },
  RUS: { iso3: "RUS", name: "Russia", lat: 61.5, lon: 105.3, region: "European Region" },

  // Region of the Americas
  USA: { iso3: "USA", name: "United States", lat: 39.8, lon: -98.6, region: "Region of the Americas" },
  CAN: { iso3: "CAN", name: "Canada", lat: 56.1, lon: -106.3, region: "Region of the Americas" },
  MEX: { iso3: "MEX", name: "Mexico", lat: 23.6, lon: -102.5, region: "Region of the Americas" },
  BRA: { iso3: "BRA", name: "Brazil", lat: -14.2, lon: -51.9, region: "Region of the Americas" },
  ARG: { iso3: "ARG", name: "Argentina", lat: -38.4, lon: -63.6, region: "Region of the Americas" },
  COL: { iso3: "COL", name: "Colombia", lat: 4.6, lon: -74.3, region: "Region of the Americas" },
  CHL: { iso3: "CHL", name: "Chile", lat: -35.7, lon: -71.5, region: "Region of the Americas" },
  PER: { iso3: "PER", name: "Peru", lat: -9.2, lon: -75.0, region: "Region of the Americas" },
  ECU: { iso3: "ECU", name: "Ecuador", lat: -1.8, lon: -78.2, region: "Region of the Americas" },
  VEN: { iso3: "VEN", name: "Venezuela", lat: 6.4, lon: -66.6, region: "Region of the Americas" },
  CRI: { iso3: "CRI", name: "Costa Rica", lat: 9.7, lon: -83.8, region: "Region of the Americas" },
  PAN: { iso3: "PAN", name: "Panama", lat: 8.5, lon: -80.8, region: "Region of the Americas" },
  JAM: { iso3: "JAM", name: "Jamaica", lat: 18.1, lon: -77.3, region: "Region of the Americas" },
  DOM: { iso3: "DOM", name: "Dominican Republic", lat: 18.7, lon: -70.2, region: "Region of the Americas" },
  CUB: { iso3: "CUB", name: "Cuba", lat: 21.5, lon: -77.8, region: "Region of the Americas" },

  // African Region
  NGA: { iso3: "NGA", name: "Nigeria", lat: 9.1, lon: 8.7, region: "African Region" },
  ZAF: { iso3: "ZAF", name: "South Africa", lat: -30.6, lon: 22.9, region: "African Region" },
  KEN: { iso3: "KEN", name: "Kenya", lat: -0.02, lon: 37.9, region: "African Region" },
  ETH: { iso3: "ETH", name: "Ethiopia", lat: 9.1, lon: 40.5, region: "African Region" },
  UGA: { iso3: "UGA", name: "Uganda", lat: 1.4, lon: 32.3, region: "African Region" },
  MWI: { iso3: "MWI", name: "Malawi", lat: -13.3, lon: 34.3, region: "African Region" },
  RWA: { iso3: "RWA", name: "Rwanda", lat: -1.9, lon: 29.9, region: "African Region" },
  GHA: { iso3: "GHA", name: "Ghana", lat: 7.9, lon: -1.0, region: "African Region" },
  SEN: { iso3: "SEN", name: "Senegal", lat: 14.5, lon: -14.5, region: "African Region" },
  TZA: { iso3: "TZA", name: "Tanzania", lat: -6.4, lon: 34.9, region: "African Region" },
  CMR: { iso3: "CMR", name: "Cameroon", lat: 7.4, lon: 12.4, region: "African Region" },
  CIV: { iso3: "CIV", name: "C\u00f4te d'Ivoire", lat: 7.5, lon: -5.5, region: "African Region" },
  AGO: { iso3: "AGO", name: "Angola", lat: -11.2, lon: 17.9, region: "African Region" },
  DZA: { iso3: "DZA", name: "Algeria", lat: 28.0, lon: 1.7, region: "African Region" },
  ZWE: { iso3: "ZWE", name: "Zimbabwe", lat: -19.0, lon: 29.2, region: "African Region" },
  ZMB: { iso3: "ZMB", name: "Zambia", lat: -13.1, lon: 27.8, region: "African Region" },
  MOZ: { iso3: "MOZ", name: "Mozambique", lat: -18.7, lon: 35.5, region: "African Region" },
  BWA: { iso3: "BWA", name: "Botswana", lat: -22.3, lon: 24.7, region: "African Region" },
  NAM: { iso3: "NAM", name: "Namibia", lat: -22.9, lon: 18.5, region: "African Region" },
  COD: { iso3: "COD", name: "DR Congo", lat: -4.0, lon: 21.8, region: "African Region" },
  MLI: { iso3: "MLI", name: "Mali", lat: 17.6, lon: -4.0, region: "African Region" },
  NER: { iso3: "NER", name: "Niger", lat: 17.6, lon: 8.1, region: "African Region" },
  BFA: { iso3: "BFA", name: "Burkina Faso", lat: 12.2, lon: -1.6, region: "African Region" },
  MDG: { iso3: "MDG", name: "Madagascar", lat: -18.8, lon: 46.9, region: "African Region" },
  SLE: { iso3: "SLE", name: "Sierra Leone", lat: 8.5, lon: -11.8, region: "African Region" },

  // Eastern Mediterranean Region
  EGY: { iso3: "EGY", name: "Egypt", lat: 26.8, lon: 30.8, region: "Eastern Mediterranean Region" },
  MAR: { iso3: "MAR", name: "Morocco", lat: 31.8, lon: -7.1, region: "Eastern Mediterranean Region" },
  TUN: { iso3: "TUN", name: "Tunisia", lat: 33.9, lon: 9.5, region: "Eastern Mediterranean Region" },
  SAU: { iso3: "SAU", name: "Saudi Arabia", lat: 23.9, lon: 45.1, region: "Eastern Mediterranean Region" },
  ARE: { iso3: "ARE", name: "United Arab Emirates", lat: 23.4, lon: 53.8, region: "Eastern Mediterranean Region" },
  QAT: { iso3: "QAT", name: "Qatar", lat: 25.4, lon: 51.2, region: "Eastern Mediterranean Region" },
  JOR: { iso3: "JOR", name: "Jordan", lat: 30.6, lon: 36.2, region: "Eastern Mediterranean Region" },
  LBN: { iso3: "LBN", name: "Lebanon", lat: 33.9, lon: 35.9, region: "Eastern Mediterranean Region" },
  IRQ: { iso3: "IRQ", name: "Iraq", lat: 33.2, lon: 43.7, region: "Eastern Mediterranean Region" },
  IRN: { iso3: "IRN", name: "Iran", lat: 32.4, lon: 53.7, region: "Eastern Mediterranean Region" },
  PAK: { iso3: "PAK", name: "Pakistan", lat: 30.4, lon: 69.3, region: "Eastern Mediterranean Region" },
  OMN: { iso3: "OMN", name: "Oman", lat: 21.5, lon: 55.9, region: "Eastern Mediterranean Region" },
  KWT: { iso3: "KWT", name: "Kuwait", lat: 29.3, lon: 47.5, region: "Eastern Mediterranean Region" },
  SDN: { iso3: "SDN", name: "Sudan", lat: 12.9, lon: 30.2, region: "Eastern Mediterranean Region" },

  // South-East Asia Region
  IND: { iso3: "IND", name: "India", lat: 20.6, lon: 78.9, region: "South-East Asia Region" },
  IDN: { iso3: "IDN", name: "Indonesia", lat: -0.8, lon: 113.9, region: "South-East Asia Region" },
  THA: { iso3: "THA", name: "Thailand", lat: 15.9, lon: 100.9, region: "South-East Asia Region" },
  BGD: { iso3: "BGD", name: "Bangladesh", lat: 23.7, lon: 90.4, region: "South-East Asia Region" },
  LKA: { iso3: "LKA", name: "Sri Lanka", lat: 7.9, lon: 80.8, region: "South-East Asia Region" },
  NPL: { iso3: "NPL", name: "Nepal", lat: 28.4, lon: 84.1, region: "South-East Asia Region" },
  MMR: { iso3: "MMR", name: "Myanmar", lat: 21.9, lon: 95.9, region: "South-East Asia Region" },

  // Western Pacific Region
  AUS: { iso3: "AUS", name: "Australia", lat: -25.3, lon: 133.8, region: "Western Pacific Region" },
  NZL: { iso3: "NZL", name: "New Zealand", lat: -41.3, lon: 174.8, region: "Western Pacific Region" },
  JPN: { iso3: "JPN", name: "Japan", lat: 36.2, lon: 138.3, region: "Western Pacific Region" },
  KOR: { iso3: "KOR", name: "South Korea", lat: 36.5, lon: 127.8, region: "Western Pacific Region" },
  CHN: { iso3: "CHN", name: "China", lat: 35.9, lon: 104.2, region: "Western Pacific Region" },
  SGP: { iso3: "SGP", name: "Singapore", lat: 1.35, lon: 103.8, region: "Western Pacific Region" },
  MYS: { iso3: "MYS", name: "Malaysia", lat: 4.2, lon: 101.9, region: "Western Pacific Region" },
  VNM: { iso3: "VNM", name: "Vietnam", lat: 14.1, lon: 108.3, region: "Western Pacific Region" },
  PHL: { iso3: "PHL", name: "Philippines", lat: 12.9, lon: 121.8, region: "Western Pacific Region" },
  KHM: { iso3: "KHM", name: "Cambodia", lat: 12.6, lon: 104.9, region: "Western Pacific Region" },
  PNG: { iso3: "PNG", name: "Papua New Guinea", lat: -6.3, lon: 143.9, region: "Western Pacific Region" },
};

const MAP_WIDTH = 1000;
const MAP_HEIGHT = 460;

function project(lat: number, lon: number): { x: number; y: number } {
  const x = ((lon + 180) / 360) * MAP_WIDTH;
  const clampedLat = Math.max(-60, Math.min(80, lat));
  const y = ((80 - clampedLat) / 140) * MAP_HEIGHT;
  return { x, y };
}

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const r = 6371;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(a));
}

function formatCoord(val: number, pos: string, neg: string): string {
  return `${Math.abs(val).toFixed(2)}\u00B0 ${val >= 0 ? pos : neg}`;
}

export function GeoGpsMonitorPanel({ onNavigate }: { onNavigate: (page: string) => void }) {
  const [resilienceData, setResilienceData] = useState<any>(null);
  const [regionFilter, setRegionFilter] = useState<string>("ALL");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [selectedIso3, setSelectedIso3] = useState<string>("");
  const [livePolling, setLivePolling] = useState<boolean>(true);
  const [lastSync, setLastSync] = useState<string>("");
  const [syncing, setSyncing] = useState<boolean>(false);
  const [gps, setGps] = useState<UserGpsState>({
    active: false,
    lat: null,
    lon: null,
    accuracyMeters: null,
    updatedAt: null,
    error: null,
  });
  const watchIdRef = useRef<number | null>(null);

  const loadGeoTelemetry = async () => {
    setSyncing(true);
    try {
      const payload = await apiGet("/api/resilience");
      setResilienceData(payload);
      setLastSync(new Date().toLocaleTimeString());
    } catch {
      // Keep last known dataset if polling fails transiently
    } finally {
      setSyncing(false);
    }
  };

  useEffect(() => {
    loadGeoTelemetry();
  }, []);

  useEffect(() => {
    if (!livePolling) return;
    const timer = window.setInterval(() => {
      loadGeoTelemetry();
    }, 30000);
    return () => window.clearInterval(timer);
  }, [livePolling]);

  useEffect(() => {
    return () => {
      if (watchIdRef.current !== null && navigator.geolocation) {
        navigator.geolocation.clearWatch(watchIdRef.current);
      }
    };
  }, []);

  const toggleLiveGps = () => {
    if (gps.active) {
      if (watchIdRef.current !== null && navigator.geolocation) {
        navigator.geolocation.clearWatch(watchIdRef.current);
        watchIdRef.current = null;
      }
      setGps((prev) => ({ ...prev, active: false, error: null }));
      return;
    }

    if (!navigator.geolocation) {
      setGps((prev) => ({
        ...prev,
        active: false,
        error: "Browser Geolocation API is unavailable on this device.",
      }));
      return;
    }

    setGps((prev) => ({ ...prev, active: true, error: null }));
    watchIdRef.current = navigator.geolocation.watchPosition(
      (pos) => {
        setGps({
          active: true,
          lat: pos.coords.latitude,
          lon: pos.coords.longitude,
          accuracyMeters: Math.round(pos.coords.accuracy),
          updatedAt: new Date().toLocaleTimeString(),
          error: null,
        });
      },
      (err) => {
        setGps((prev) => ({
          ...prev,
          active: false,
          error: err.message || "Unable to obtain GPS lock.",
        }));
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 5000 }
    );
  };

  const countries = useMemo<CountryMetric[]>(() => {
    const rawCountries: any[] = resilienceData?.countries_2024q4 || [];
    const rawSystems: any[] = resilienceData?.systems_2024q4 || [];

    const sysByIso: Record<string, any[]> = {};
    for (const s of rawSystems) {
      const code = String(s.iso3 || "");
      if (!sysByIso[code]) sysByIso[code] = [];
      sysByIso[code].push(s);
    }

    if (rawCountries.length === 0) {
      return Object.values(COUNTRY_COORDS).map((c) => ({
        iso3: c.iso3,
        country_name: c.name,
        who_region: c.region,
        n_systems: 0,
        hri_3p_ces_score: 0,
        mean_icu: null,
        mean_ed: null,
        mean_wait: null,
        critical_systems: 0,
        strained_systems: 0,
        lat: c.lat,
        lon: c.lon,
        status: "Moderate",
      }));
    }

    return rawCountries
      .map((c) => {
        const iso3 = String(c.iso3 || "");
        const coord = COUNTRY_COORDS[iso3];
        if (!coord) return null;
        const sysList = sysByIso[iso3] || [];
        const avg = (field: string) =>
          sysList.length > 0
            ? sysList.reduce((acc, item) => acc + Number(item[field] || 0), 0) / sysList.length
            : null;
        const critical = sysList.filter((s) => s.hri_resilience_tier === "Critical Vulnerability").length;
        const strained = sysList.filter((s) => s.hri_resilience_tier === "Strained").length;
        const score = Number(c.hri_3p_ces_score || 0);
        const status: "Critical" | "Strained" | "Moderate" =
          score < 35 || critical >= Math.max(1, Math.ceil(sysList.length / 2))
            ? "Critical"
            : score < 50 || strained > 0
              ? "Strained"
              : "Moderate";

        return {
          iso3,
          country_name: String(c.country_name || coord.name),
          who_region: String(c.who_region || coord.region),
          n_systems: Number(c.n_systems || sysList.length),
          hri_3p_ces_score: score,
          mean_icu: avg("icu_occupancy_pct"),
          mean_ed: avg("ed_4hr_pct"),
          mean_wait: avg("elective_wait_weeks"),
          critical_systems: critical,
          strained_systems: strained,
          lat: coord.lat,
          lon: coord.lon,
          status,
        };
      })
      .filter((x): x is CountryMetric => x !== null);
  }, [resilienceData]);

  const regions = useMemo(
    () => Array.from(new Set(countries.map((c) => c.who_region))).sort(),
    [countries]
  );

  const visibleCountries = useMemo(
    () =>
      countries.filter((c) => {
        if (regionFilter !== "ALL" && c.who_region !== regionFilter) return false;
        if (statusFilter !== "ALL" && c.status !== statusFilter) return false;
        return true;
      }),
    [countries, regionFilter, statusFilter]
  );

  const selected = useMemo(() => {
    const exact =
      visibleCountries.find((c) => c.iso3 === selectedIso3) ||
      countries.find((c) => c.iso3 === selectedIso3);
    if (exact) return exact;
    const pool = visibleCountries.length > 0 ? visibleCountries : countries;
    const rank = { Critical: 0, Strained: 1, Moderate: 2 };
    return [...pool].sort(
      (a, b) => rank[a.status] - rank[b.status] || a.hri_3p_ces_score - b.hri_3p_ces_score
    )[0];
  }, [visibleCountries, countries, selectedIso3]);

  const nearestToUser = useMemo(() => {
    if (gps.lat === null || gps.lon === null || countries.length === 0) return null;
    let best = countries[0];
    let minKm = haversineKm(gps.lat, gps.lon, best.lat, best.lon);
    for (const c of countries.slice(1)) {
      const dist = haversineKm(gps.lat, gps.lon, c.lat, c.lon);
      if (dist < minKm) {
        minKm = dist;
        best = c;
      }
    }
    return { country: best, distanceKm: Math.round(minKm) };
  }, [gps.lat, gps.lon, countries]);

  const statusColor = (status: CountryMetric["status"]) => {
    if (status === "Critical") return "#e11d48";
    if (status === "Strained") return "#d97706";
    return "#1c7869";
  };

  const userPoint =
    gps.lat !== null && gps.lon !== null ? project(gps.lat, gps.lon) : null;

  return (
    <section className="dashboard-panel space-y-4">
      <div className="dashboard-panel-head flex-wrap">
        <div>
          <span className="dashboard-kicker inline-flex items-center gap-1.5">
            <Globe size={13} /> GEOGRAPHICAL GPS & LIVE MONITORING
          </span>
          <h2>Global health-system telemetry map</h2>
          <p>
            GPS-indexed monitoring across {countries.length} countries with live device location lock and regional strain overlays.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={toggleLiveGps}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
              gps.active
                ? "border-sky-300 bg-sky-50 text-sky-800"
                : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
            }`}
          >
            <Crosshair size={14} />
            {gps.active ? "GPS Tracking Active" : "Enable Live GPS"}
          </button>

          <button
            type="button"
            onClick={() => setLivePolling((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
              livePolling
                ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
            }`}
          >
            <Radio size={14} className={livePolling ? "animate-pulse" : ""} />
            {livePolling ? "Live Monitor: ON" : "Live Monitor: PAUSED"}
          </button>

          <button
            type="button"
            onClick={loadGeoTelemetry}
            disabled={syncing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw size={13} className={syncing ? "animate-spin" : ""} />
            {lastSync ? `Synced ${lastSync}` : "Sync now"}
          </button>
        </div>
      </div>

      {/* Filters + GPS status strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <label className="font-semibold text-slate-600" htmlFor="geo-region-filter">
            WHO Region:
          </label>
          <select
            id="geo-region-filter"
            value={regionFilter}
            onChange={(e) => setRegionFilter(e.target.value)}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-800"
          >
            <option value="ALL">All regions ({countries.length})</option>
            {regions.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>

          <label className="ml-2 font-semibold text-slate-600" htmlFor="geo-status-filter">
            Status:
          </label>
          <select
            id="geo-status-filter"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-800"
          >
            <option value="ALL">All statuses</option>
            <option value="Critical">Critical</option>
            <option value="Strained">Strained</option>
            <option value="Moderate">Moderate</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-slate-600">
          {gps.lat !== null && gps.lon !== null ? (
            <>
              <span className="inline-flex items-center gap-1 font-medium text-sky-800">
                <Navigation size={13} />
                Device GPS: {formatCoord(gps.lat, "N", "S")}, {formatCoord(gps.lon, "E", "W")}
                {gps.accuracyMeters ? ` (\u00B1${gps.accuracyMeters}m)` : ""}
              </span>
              {nearestToUser && (
                <button
                  type="button"
                  onClick={() => setSelectedIso3(nearestToUser.country.iso3)}
                  className="font-semibold text-teal-700 underline underline-offset-2"
                >
                  Nearest hub: {nearestToUser.country.country_name} ({nearestToUser.distanceKm.toLocaleString()} km)
                </button>
              )}
            </>
          ) : gps.error ? (
            <span className="font-medium text-amber-700">{gps.error}</span>
          ) : (
            <span className="inline-flex items-center gap-1">
              <Compass size={13} /> Click “Enable Live GPS” to lock device coordinates onto the map
            </span>
          )}
        </div>
      </div>

      {/* Map + Selected Telemetry Inspector */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2 overflow-hidden rounded-xl border border-slate-200 bg-slate-950 p-3">
          <svg
            viewBox={`0 0 ${MAP_WIDTH} ${MAP_HEIGHT}`}
            className="h-auto w-full select-none"
            role="img"
            aria-label="Global GPS health system telemetry map"
          >
            <defs>
              <radialGradient id="gpsOceanBg" cx="50%" cy="45%" r="65%">
                <stop offset="0%" stopColor="#132635" />
                <stop offset="100%" stopColor="#09131c" />
              </radialGradient>
            </defs>
            <rect width={MAP_WIDTH} height={MAP_HEIGHT} fill="url(#gpsOceanBg)" rx={10} />

            {/* Lat / Lon GPS Grid */}
            {[-120, -60, 0, 60, 120].map((lon) => {
              const x = project(0, lon).x;
              return (
                <g key={`lon-${lon}`}>
                  <line x1={x} y1={0} x2={x} y2={MAP_HEIGHT} stroke="#1f3a4d" strokeDasharray="3 5" strokeWidth={1} />
                  <text x={x + 4} y={MAP_HEIGHT - 8} fill="#5c7d92" fontSize={10}>
                    {lon === 0 ? "0°" : `${Math.abs(lon)}°${lon > 0 ? "E" : "W"}`}
                  </text>
                </g>
              );
            })}
            {[60, 30, 0, -30].map((lat) => {
              const y = project(lat, 0).y;
              return (
                <g key={`lat-${lat}`}>
                  <line x1={0} y1={y} x2={MAP_WIDTH} y2={y} stroke="#1f3a4d" strokeDasharray="3 5" strokeWidth={1} />
                  <text x={8} y={y - 4} fill="#5c7d92" fontSize={10}>
                    {lat === 0 ? "EQ" : `${Math.abs(lat)}°${lat > 0 ? "N" : "S"}`}
                  </text>
                </g>
              );
            })}

            {/* Simplified Continental Outlines */}
            <g fill="#163242" stroke="#285066" strokeWidth={1}>
              {/* North America */}
              <path d="M90,70 L215,58 L275,95 L268,160 L220,210 L195,248 L175,242 L152,195 L110,165 L82,115 Z" />
              {/* South America */}
              <path d="M235,255 L295,255 L345,300 L330,365 L285,435 L258,430 L248,355 L228,295 Z" />
              {/* Europe */}
              <path d="M458,72 L555,62 L590,95 L575,148 L520,158 L468,145 L452,112 Z" />
              {/* Africa */}
              <path d="M465,175 L555,172 L605,220 L595,305 L555,375 L515,365 L498,295 L455,245 Z" />
              {/* Asia */}
              <path d="M585,78 L785,68 L875,112 L860,185 L790,235 L705,242 L645,205 L595,165 Z" />
              {/* Australia & NZ */}
              <path d="M790,305 L888,302 L905,365 L850,392 L790,368 Z" />
              <path d="M935,382 L958,370 L965,405 L940,412 Z" />
            </g>

            {/* Line from User GPS to Nearest Monitored Country */}
            {userPoint && nearestToUser && (() => {
              const target = project(nearestToUser.country.lat, nearestToUser.country.lon);
              return (
                <line
                  x1={userPoint.x}
                  y1={userPoint.y}
                  x2={target.x}
                  y2={target.y}
                  stroke="#38bdf8"
                  strokeWidth={1.5}
                  strokeDasharray="4 4"
                />
              );
            })()}

            {/* Country GPS Telemetry Nodes */}
            {visibleCountries.map((c) => {
              const pt = project(c.lat, c.lon);
              const color = statusColor(c.status);
              const isSelected = selected?.iso3 === c.iso3;
              return (
                <g
                  key={c.iso3}
                  className="cursor-pointer"
                  onClick={() => setSelectedIso3(c.iso3)}
                >
                  {isSelected && (
                    <circle cx={pt.x} cy={pt.y} r={14} fill="none" stroke="#f8fafc" strokeWidth={1.8} opacity={0.85} />
                  )}
                  <circle cx={pt.x} cy={pt.y} r={isSelected ? 9 : 6.5} fill={color} opacity={0.28} />
                  <circle
                    cx={pt.x}
                    cy={pt.y}
                    r={isSelected ? 5.5 : 4}
                    fill={color}
                    stroke="#f8fafc"
                    strokeWidth={isSelected ? 1.5 : 0.9}
                  />
                  {isSelected && (
                    <text
                      x={pt.x + 11}
                      y={pt.y + 4}
                      fill="#f8fafc"
                      fontSize={11}
                      fontWeight={700}
                    >
                      {c.iso3}
                    </text>
                  )}
                  <title>
                    {`${c.country_name} (${c.iso3}) · HRI ${num(c.hri_3p_ces_score, 1)} · ICU ${
                      c.mean_icu !== null ? `${num(c.mean_icu, 1)}%` : "N/A"
                    } · GPS ${formatCoord(c.lat, "N", "S")}, ${formatCoord(c.lon, "E", "W")}`}
                  </title>
                </g>
              );
            })}

            {/* Live User GPS Beacon */}
            {userPoint && (
              <g>
                <circle cx={userPoint.x} cy={userPoint.y} r={12} fill="#38bdf8" opacity={0.25} />
                <circle cx={userPoint.x} cy={userPoint.y} r={5} fill="#0ea5e9" stroke="#ffffff" strokeWidth={2} />
                <text x={userPoint.x + 9} y={userPoint.y - 6} fill="#7dd3fc" fontSize={10} fontWeight={700}>
                  YOU (GPS)
                </text>
              </g>
            )}
          </svg>

          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300">
            <div className="flex items-center gap-4">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-[#1c7869]" /> Moderate
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Strained
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-rose-600" /> Critical
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-sky-400" /> Device GPS
              </span>
            </div>
            <span>Showing {visibleCountries.length} of {countries.length} GPS hubs</span>
          </div>
        </div>

        {/* Selected Node Details */}
        <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-4">
          {selected ? (
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[11px] font-bold uppercase tracking-wider text-teal-700">
                    {selected.iso3} · {selected.who_region}
                  </span>
                  <h3 className="mt-0.5 text-lg font-bold text-slate-900">{selected.country_name}</h3>
                  <div className="mt-1 inline-flex items-center gap-1 text-xs text-slate-600">
                    <MapPin size={13} className="text-teal-700" />
                    {formatCoord(selected.lat, "N", "S")}, {formatCoord(selected.lon, "E", "W")}
                  </div>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                    selected.status === "Critical"
                      ? "bg-rose-100 text-rose-800"
                      : selected.status === "Strained"
                        ? "bg-amber-100 text-amber-800"
                        : "bg-emerald-100 text-emerald-800"
                  }`}
                >
                  {selected.status}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                  <div className="text-slate-500">HRI 3P CES</div>
                  <div className="mt-1 text-lg font-bold text-slate-900">
                    {num(selected.hri_3p_ces_score, 1)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                  <div className="text-slate-500">Mean ICU Occ.</div>
                  <div className="mt-1 text-lg font-bold text-slate-900">
                    {selected.mean_icu !== null ? `${num(selected.mean_icu, 1)}%` : "—"}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                  <div className="text-slate-500">ED ≤ 4 Hours</div>
                  <div className="mt-1 text-lg font-bold text-slate-900">
                    {selected.mean_ed !== null ? `${num(selected.mean_ed, 1)}%` : "—"}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                  <div className="text-slate-500">Elective Wait</div>
                  <div className="mt-1 text-lg font-bold text-slate-900">
                    {selected.mean_wait !== null ? `${num(selected.mean_wait, 1)}w` : "—"}
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs text-slate-600">
                <strong className="text-slate-800">{selected.n_systems}</strong> monitored regional systems ·{" "}
                <strong className="text-rose-700">{selected.critical_systems}</strong> critical ·{" "}
                <strong className="text-amber-700">{selected.strained_systems}</strong> strained
              </div>
            </div>
          ) : (
            <div className="text-xs text-slate-500">Select a country node on the GPS map to inspect live metrics.</div>
          )}

          <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-200 pt-3">
            <button
              type="button"
              onClick={() => onNavigate("capacity")}
              className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800"
            >
              Inspect capacity →
            </button>
            <button
              type="button"
              onClick={() => onNavigate("early_warning")}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              Early warning →
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}