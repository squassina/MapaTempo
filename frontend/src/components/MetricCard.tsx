import type { Metric } from "../api/client";
import { t, tr } from "../i18n";
import { coverageGap, formatInstant, formatMonth, formatPeriod, formatValue, SOURCES, VALUE_STATUS } from "../labels";
import { EvidenceBadge } from "./EvidenceBadge";
import { OriginButton } from "./ProvenancePanel";

export function MetricCard({ metric, emptyText }: { metric: Metric; emptyText?: string }) {
  const { coverage } = metric;
  const [start, end] = metric.period.split("/");
  const gap = end ? coverageGap(coverage, start!, end) : null;
  const title = metric.dimension ? `${tr(metric.label)}: ${tr(metric.dimension)}` : tr(metric.label);
  return (
    <article className="metric" aria-label={title}>
      <h3>{title}</h3>
      <p className={metric.value === null ? "metric-value metric-empty" : "metric-value"}>
        {metric.value === null ? (emptyText ?? VALUE_STATUS[metric.value_status]) : formatValue(metric.value, metric.unit)}
      </p>
      <p><EvidenceBadge value={metric.evidence_class} /> <OriginButton title={title} refs={metric.refs} truncated={metric.refs_truncated} /></p>
      <small>
        {t(end ? "Período: {0}" : "Ano de referência: {0}", formatPeriod(metric.period))}.
        {metric.price_base && ` ${t("Corrigido para {0}.", formatMonth(metric.price_base))}`}{" "}
        {t("Fonte: {0}, coletado em {1}.", SOURCES[coverage.source_id], formatInstant(coverage.last_success_at))}{gap && ` ${gap}`}
      </small>
      {metric.note && <details><summary>{t("Como ler este valor")}</summary><small>{tr(metric.note)}</small></details>}
    </article>
  );
}
