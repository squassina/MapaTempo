import { vi } from "vitest";
import type { Alert, Coverage, DisasterEvent, Metric, Provenance, Series } from "../src/api/client";

export const ID = "11111111-1111-4111-8111-111111111111";
export const coverage = (from: string | null, to: string | null, source_id = "atlas"): Coverage => ({ source_id, from, to, last_success_at: from && "2026-12-02T12:00:00Z" });
export const ATLAS = coverage("1991-01-01", "2025-12-31");

export const metric = (change: Partial<Metric> = {}): Metric => ({
  key: "deaths", label: "Mortes declaradas", value: 56, value_status: "reported", unit: "pessoas", period: "2023-02-01/2023-02-28",
  evidence_class: "declared", coverage: ATLAS, refs: [{ fact_type: "damage", id: ID }], refs_truncated: false, ...change,
});
export const event: DisasterEvent = {
  id: ID, protocol: "SP-F-3550704-13214-20230218", ibge_code: "3550704", municipality: "São Sebastião", cobrade: "13214", typology: "Chuvas Intensas",
  started_on: "2023-02-18", registered_on: "2023-02-19", ended_on: null, recognition_status: "recognized", evidence_class: "recognized", ref: { fact_type: "disaster", id: ID },
};
export const series: Series = {
  variable: "precipitation_sum", unit: "mm", model: "era5_seamless", resolution_km: 25, evidence_class: "estimated",
  limitations: "Pode subestimar muito os extremos locais.", coverage: coverage("2023-01-01", "2026-11-20", "open_meteo"),
  points: [{ date: "2023-02-18", value: 66.5, id: ID }, { date: "2023-02-19", value: null, id: null }],
};
export const alert: Alert = {
  event: "Tempestade", severity: "Perigo", valid_from: "2026-12-02T13:00:00Z", valid_to: "2026-12-03T03:00:00Z", ibge_codes: ["3550704"], geometry: null,
  evidence_class: "alert", ref: { fact_type: "weather_alert", id: ID },
};
export const provenance: Provenance = {
  source: { id: "atlas", name: "Atlas Digital", license: null, attribution: "Fonte: Atlas" }, external_id: "DH_MORTOS", url: "https://exemplo.gov.br/atlas.xlsx",
  retrieved_at: "2026-12-02T12:00:00Z", source_updated_at: null, valid_period: "2023-02-18", release_version: "v1.1", raw_record_id: ID,
  raw_locator: "Atlas Valores Originais!O123", transformations: ["Zero e vazio não geram registro."], quality_status: "ok", evidence_class: "declared", limitations: "Sujeito a erro.",
};
export const map = {
  type: "FeatureCollection", coverage: ATLAS,
  features: [["3550704", "São Sebastião", 1], ["3550308", "São Paulo", 0]].map(([ibge_code, name, disaster_count]) => ({
    type: "Feature", geometry: { type: "Polygon", coordinates: [] }, properties: { ibge_code, name, disaster_count, id: ID },
  })),
};

/** Responde pela rota mais específica e guarda os endereços pedidos. Um `Error` vira resposta 503, e uma promessa atrasa a resposta. */
export function mockApi(routes: Record<string, unknown>): string[] {
  const calls: string[] = [];
  const order = Object.keys(routes).sort((a, b) => b.length - a.length);
  vi.stubGlobal("fetch", async (url: string) => {
    calls.push(url);
    const route = order.find((r) => url.startsWith(`/api/v1${r}`));
    const body = route ? await routes[route] : undefined;
    if (body instanceof Error) return new Response(JSON.stringify({ detail: body.message }), { status: 503 });
    return new Response(JSON.stringify(body ?? { detail: "rota sem resposta no teste" }), { status: body === undefined ? 404 : 200 });
  });
  return calls;
}

export const dashboardRoutes = {
  "/territories/map": map,
  "/phenomena": ["Chuvas Intensas", "Enxurradas"],
  "/dashboard/summary": { metrics: [metric()] },
  "/weather/series": [series],
  "/events": { items: [event], next_cursor: null, coverage: ATLAS },
  "/alerts": { items: [], next_cursor: null, coverage: coverage(null, null, "inmet"), collected_days: 0, period_days: 28 },
  "/exposure/economy": [],
  "/exposure/agriculture": [],
};
