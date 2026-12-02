import type { Metric } from "../api/client";
import { coverageGap, formatInstant, formatMonth, formatPeriod, formatValue, SOURCES, VALUE_STATUS } from "../labels";
import { EvidenceBadge } from "./EvidenceBadge";
import { OriginButton } from "./ProvenancePanel";

export function MetricCard({ metric, emptyText }: { metric: Metric; emptyText?: string }) {
  const { coverage } = metric;
  const [start, end] = metric.period.split("/");
  const gap = end ? coverageGap(coverage, start!, end) : null;
  const title = metric.dimension ? `${metric.label}: ${metric.dimension}` : metric.label;
  return (
    <article className="metric" aria-label={title}>
      <h3>{title}</h3>
      <p className={metric.value === null ? "metric-value metric-empty" : "metric-value"}>
        {metric.value === null ? (emptyText ?? VALUE_STATUS[metric.value_status]) : formatValue(metric.value, metric.unit)}
      </p>
      <p><EvidenceBadge value={metric.evidence_class} /> <OriginButton title={title} refs={metric.refs} truncated={metric.refs_truncated} /></p>
      <small>
        {end ? "Período" : "Ano de referência"}: {formatPeriod(metric.period)}.
        {metric.price_base && ` Corrigido para ${formatMonth(metric.price_base)}.`} Fonte: {SOURCES[coverage.source_id]}, coletado em{" "}
        {formatInstant(coverage.last_success_at)}.{gap && ` ${gap}`}
      </small>
      {metric.note && <details><summary>Como ler este valor</summary><small>{metric.note}</small></details>}
    </article>
  );
}
