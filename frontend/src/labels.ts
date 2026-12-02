import type { Coverage, EvidenceClass, Metric } from "./api/client";

export const EVIDENCE: Record<EvidenceClass, { label: string; icon: string; help: string }> = {
  observed: { label: "Observado", icon: "●", help: "Medido ou apurado pela fonte" },
  estimated: { label: "Estimado", icon: "≈", help: "Calculado por modelo ou projeção; não é medição" },
  forecast: { label: "Previsto", icon: "◷", help: "Previsão para um momento futuro" },
  alert: { label: "Alerta", icon: "▲", help: "Aviso emitido; não confirma que o fenômeno ocorreu" },
  declared: { label: "Declarado", icon: "✎", help: "Informado pelo responsável local" },
  recognized: { label: "Reconhecido", icon: "✔", help: "Desastre com reconhecimento oficial; os valores seguem declarados" },
  unverified: { label: "Não verificado", icon: "?", help: "Sem verificação" },
};

export const SOURCES: Record<string, string> = {
  atlas: "Atlas Digital de Desastres",
  ibge: "IBGE",
  inmet: "INMET",
  open_meteo: "Open-Meteo (ERA5)",
  sidra: "IBGE/SIDRA",
};

export const VARIABLES: Record<string, string> = {
  precipitation_sum: "Precipitação",
  temperature_2m_max: "Temperatura máxima",
  temperature_2m_min: "Temperatura mínima",
  wind_speed_10m_max: "Vento máximo",
  wind_gusts_10m_max: "Rajada máxima",
};

export const VALUE_STATUS: Record<Metric["value_status"], string> = {
  reported: "",
  not_available: "Não disponível",
  not_applicable: "Não se aplica",
  suppressed: "Sigiloso na fonte",
};

const number = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });
const money = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

export const formatNumber = (value: number): string => number.format(value);
export const formatMoney = (value: number): string => money.format(value);

/** 2023-02-18 → 18/02/2023, sem passar por fuso horário. */
export const formatDate = (iso: string | null | undefined): string =>
  iso ? iso.slice(0, 10).split("-").reverse().join("/") : "não informado";

export const formatInstant = (iso: string | null | undefined): string =>
  iso
    ? new Date(iso).toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo", dateStyle: "short", timeStyle: "short" })
    : "não informado";

export const formatMonth = (iso: string): string => `${iso.slice(5, 7)}/${iso.slice(0, 4)}`;

export const formatPeriod = (period: string): string => period.split("/").map((p) => (p.length > 4 ? formatDate(p) : p)).join(" a ");

const SINGULAR: Record<string, string> = { registros: "registro", municípios: "município", pessoas: "pessoa", unidades: "unidade" };

export function formatValue(value: number, unit: string): string {
  if (value === 1) unit = SINGULAR[unit] ?? unit;
  if (unit === "BRL") return formatMoney(value);
  if (unit === "Mil Reais") return `R$ ${formatNumber(value)} mil`;
  return `${formatNumber(value)} ${unit}`;
}

export const formatCoverage = (coverage: Coverage): string =>
  coverage.from && coverage.to ? `${formatDate(coverage.from)} a ${formatDate(coverage.to)}` : "sem cobertura";

/** O que falta cobrir do período pedido. Nulo se a fonte cobre tudo. */
export function coverageGap(coverage: Coverage, start: string, end: string): string | null {
  const { from, to } = coverage;
  if (!from || !to || from > end || to < start) return "Sem cobertura da fonte neste período.";
  if (from > start || to < end) return `Cobertura parcial: a fonte cobre de ${formatDate(from)} a ${formatDate(to)}.`;
  return null;
}

export function addDays(iso: string, days: number): string {
  const day = new Date(`${iso}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

export const daysBetween = (start: string, end: string): number =>
  Math.round((Date.parse(end) - Date.parse(start)) / 86_400_000) + 1;
