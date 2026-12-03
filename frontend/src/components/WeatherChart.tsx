import { useMemo } from "react";
import type { Series } from "../api/client";
import { t, tr } from "../i18n";
import { coverageGap, formatCoverage, formatDate, formatInstant, formatNumber, SOURCES, VARIABLES } from "../labels";
import { Chart, token } from "./Chart";
import { EvidenceBadge } from "./EvidenceBadge";
import { OriginButton, useProvenance } from "./ProvenancePanel";

/** Um painel por grandeza, com o mesmo eixo de datas: nunca dois eixos de valor sobrepostos. */
const PANELS = [
  { title: t("Precipitação diária"), variables: ["precipitation_sum"], type: "bar" },
  { title: t("Temperatura"), variables: ["temperature_2m_max", "temperature_2m_min"], type: "line" },
  { title: t("Vento"), variables: ["wind_gusts_10m_max", "wind_speed_10m_max"], type: "line" },
] as const;
const PANEL_HEIGHT = 150;

function buildOption(series: Series[]) {
  const text = token("--text-muted");
  const colors = [token("--series-2"), token("--series-1")];
  const dates = series[0]!.points.map((p) => p.date);
  const find = (variable: string) => series.find((s) => s.variable === variable);
  return {
    animation: false,
    aria: { enabled: false },
    textStyle: { color: text },
    title: PANELS.map((panel, i) => ({
      text: `${panel.title} (${find(panel.variables[0])?.unit})`,
      top: i * PANEL_HEIGHT,
      left: 0,
      textStyle: { fontSize: 13, color: token("--text") },
    })),
    legend: PANELS.slice(1).map((panel, i) => ({
      data: panel.variables.map((v) => VARIABLES[v]!),
      top: (i + 1) * PANEL_HEIGHT,
      right: 0,
      textStyle: { color: text },
    })),
    grid: PANELS.map((_, i) => ({ left: 48, right: 12, top: i * PANEL_HEIGHT + 30, height: PANEL_HEIGHT - 58 })),
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    tooltip: {
      trigger: "axis",
      renderMode: "richText",
      formatter: (items: { dataIndex: number }[]) => {
        const index = items[0]!.dataIndex;
        const lines = series.map((s) => {
          const value = s.points[index]!.value;
          return `${value === null ? t("sem dado") : `${formatNumber(value)} ${s.unit}`}  ${VARIABLES[s.variable]}`;
        });
        return [formatDate(dates[index]), ...lines].join("\n");
      },
    },
    xAxis: PANELS.map((_, i) => ({
      type: "category",
      gridIndex: i,
      data: dates,
      axisLabel: { formatter: (d: string) => formatDate(d).slice(0, -5), color: text },
      axisLine: { lineStyle: { color: token("--border") } },
      axisTick: { show: false },
    })),
    yAxis: PANELS.map((_, i) => ({
      type: "value",
      gridIndex: i,
      scale: i === 1,
      splitNumber: 3,
      axisLabel: { color: text },
      splitLine: { lineStyle: { color: token("--border") } },
    })),
    series: PANELS.flatMap((panel, i) =>
      panel.variables.flatMap((variable, j) => {
        const found = find(variable);
        return found
          ? [{
              name: VARIABLES[variable],
              id: variable,
              type: panel.type,
              xAxisIndex: i,
              yAxisIndex: i,
              data: found.points.map((p) => p.value),
              color: panel.type === "bar" ? token("--series-1") : colors[j],
              connectNulls: false,
              // Com poucos pontos, um dia isolado entre lacunas precisa aparecer.
              showSymbol: dates.length <= 62,
              symbolSize: 6,
              lineStyle: { width: 2 },
              itemStyle: panel.type === "bar" ? { borderRadius: [4, 4, 0, 0] } : {},
              barMaxWidth: 24,
            }]
          : [];
      }),
    ),
  };
}

export function WeatherChart({ series }: { series: Series[] }) {
  const open = useProvenance();
  const option = useMemo(() => buildOption(series), [series]);
  const first = series[0]!;
  const points = first.points;
  const gap = coverageGap(first.coverage, points[0]!.date, points.at(-1)!.date);
  const missing = points.filter((_, i) => series.every((s) => s.points[i]!.value === null)).length;

  if (missing === points.length) return <p className="state">{gap ?? t("Nenhum dado meteorológico coletado neste período.")}</p>;
  return (
    <div>
      <p className="notice">
        <EvidenceBadge value={first.evidence_class} /> {tr(first.limitations)}
      </p>
      <Chart
        option={option}
        height={PANELS.length * PANEL_HEIGHT}
        label={t("Séries diárias de precipitação, temperatura e vento. Os valores estão na tabela a seguir.")}
        onClick={({ seriesName, dataIndex }) => {
          const found = series.find((s) => VARIABLES[s.variable] === seriesName);
          const point = found?.points[dataIndex];
          if (found && point?.id) {
            open({ title: `${seriesName}, ${formatDate(point.date)}`, refs: [{ fact_type: "weather_observation", id: point.id }] });
          }
        }}
      />
      {gap && <p className="notice">{gap}</p>}
      {!gap && missing > 0 && <p className="notice">{t("{0} de {1} dias sem dado coletado.", missing, points.length)}</p>}
      <details>
        <summary>{t("Ver valores em tabela")}</summary>
        <div className="scroll">
          <table>
            <thead>
              <tr><th>{t("Data")}</th>{series.map((s) => <th key={s.variable} className="number">{VARIABLES[s.variable]} ({s.unit})</th>)}</tr>
            </thead>
            <tbody>
              {points.map((point, i) => (
                <tr key={point.date}>
                  <th scope="row">{formatDate(point.date)}</th>
                  {series.map((s) => {
                    const item = s.points[i]!;
                    return (
                      <td key={s.variable} className="number">
                        {item.value === null ? t("sem dado") : formatNumber(item.value)}{" "}
                        {item.id && <OriginButton title={`${VARIABLES[s.variable]}, ${formatDate(item.date)}`} refs={[{ fact_type: "weather_observation", id: item.id }]} />}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      <small>
        {t(
          "Fonte: {0}, modelo {1}. Resolução da grade: {2}. Cobertura: {3}. Coletado em {4}. Clique em um ponto para ver a origem.",
          SOURCES.open_meteo,
          first.model,
          series.map((s) => `${VARIABLES[s.variable]!.toLowerCase()} ${s.resolution_km} km`).join(", "),
          formatCoverage(first.coverage),
          formatInstant(first.coverage.last_success_at),
        )}
      </small>
    </div>
  );
}
