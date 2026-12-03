import type { Coverage, EvidenceClass, Metric } from "./api/client";
import { language, locale, t, tr } from "./i18n";

export const EVIDENCE: Record<EvidenceClass, { label: string; icon: string; help: string }> = {
  observed: { label: t("Observado"), icon: "●", help: t("Medido ou apurado pela fonte") },
  estimated: { label: t("Estimado"), icon: "≈", help: t("Calculado por modelo ou projeção; não é medição") },
  forecast: { label: t("Previsto"), icon: "◷", help: t("Previsão para um momento futuro") },
  alert: { label: t("Alerta"), icon: "▲", help: t("Aviso emitido; não confirma que o fenômeno ocorreu") },
  declared: { label: t("Declarado"), icon: "✎", help: t("Informado pelo responsável local") },
  recognized: { label: t("Reconhecido"), icon: "✔", help: t("Desastre com reconhecimento oficial; os valores seguem declarados") },
  unverified: { label: t("Não verificado"), icon: "?", help: t("Sem verificação") },
};

export const SOURCES: Record<string, string> = {
  atlas: t("Atlas Digital de Desastres"),
  ibge: "IBGE",
  inmet: "INMET",
  open_meteo: "Open-Meteo (ERA5)",
  sidra: "IBGE/SIDRA",
};

export const VARIABLES: Record<string, string> = {
  precipitation_sum: t("Precipitação"),
  temperature_2m_max: t("Temperatura máxima"),
  temperature_2m_min: t("Temperatura mínima"),
  wind_speed_10m_max: t("Vento máximo"),
  wind_gusts_10m_max: t("Rajada máxima"),
};

export const VALUE_STATUS: Record<Metric["value_status"], string> = {
  reported: "",
  not_available: t("Não disponível"),
  not_applicable: t("Não se aplica"),
  suppressed: t("Sigiloso na fonte"),
};

const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 2 });
const money = new Intl.NumberFormat(locale, { style: "currency", currency: "BRL", currencyDisplay: "narrowSymbol" });

export const formatNumber = (value: number): string => number.format(value);
export const formatMoney = (value: number): string => money.format(value);

// Em inglês o mês vai por extenso: 01/02 seria lido como 2 de janeiro nos Estados Unidos.
const dateStyle = language === "en" ? "medium" : "short";

/** 2023-02-18 → 18/02/2023 ou 18 Feb 2023, sem deslocar o dia pelo fuso horário. */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return t("não informado");
  const day = iso.slice(0, 10);
  return language === "en" ? new Date(day).toLocaleDateString(locale, { timeZone: "UTC", dateStyle }) : day.split("-").reverse().join("/");
}

export const formatInstant = (iso: string | null | undefined): string =>
  iso
    ? new Date(iso).toLocaleString(locale, { timeZone: "America/Sao_Paulo", dateStyle, timeStyle: "short" })
    : t("não informado");

export const formatMonth = (iso: string): string => `${iso.slice(5, 7)}/${iso.slice(0, 4)}`;

export function formatPeriod(period: string): string {
  const [from, to] = period.split("/").map((p) => (p.length > 4 ? formatDate(p) : p));
  return to ? t("{0} a {1}", from, to) : from!;
}

const SINGULAR: Record<string, string> = { registros: "registro", municípios: "município", pessoas: "pessoa", unidades: "unidade" };

export function formatValue(value: number, unit: string): string {
  if (value === 1) unit = SINGULAR[unit] ?? unit;
  if (unit === "BRL") return formatMoney(value);
  if (unit === "Mil Reais") return t("R$ {0} mil", formatNumber(value));
  return `${formatNumber(value)} ${tr(unit)}`;
}

export const formatCoverage = (coverage: Coverage): string =>
  coverage.from && coverage.to ? t("{0} a {1}", formatDate(coverage.from), formatDate(coverage.to)) : t("sem cobertura");

/** O que falta cobrir do período pedido. Nulo se a fonte cobre tudo. */
export function coverageGap(coverage: Coverage, start: string, end: string): string | null {
  const { from, to } = coverage;
  if (!from || !to || from > end || to < start) return t("Sem cobertura da fonte neste período.");
  if (from > start || to < end) return t("Cobertura parcial: a fonte cobre de {0} a {1}.", formatDate(from), formatDate(to));
  return null;
}

export function addDays(iso: string, days: number): string {
  const day = new Date(`${iso}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

export const daysBetween = (start: string, end: string): number =>
  Math.round((Date.parse(end) - Date.parse(start)) / 86_400_000) + 1;
