import { type Metric, useApi } from "../api/client";
import { t, tr } from "../i18n";
import { formatInstant, formatValue, SOURCES, VALUE_STATUS } from "../labels";
import { AsyncState } from "./AsyncState";
import { MetricCard } from "./MetricCard";
import { OriginButton } from "./ProvenancePanel";

const cell = (metric: Metric | undefined) =>
  !metric ? t("Não disponível") : metric.value === null ? VALUE_STATUS[metric.value_status] : formatValue(metric.value, metric.unit);

export function ExposurePanel({ ibgeCode }: { ibgeCode: string }) {
  const economy = useApi("/exposure/economy", { ibge_code: ibgeCode });
  const agriculture = useApi("/exposure/agriculture", { ibge_code: ibgeCode });
  return (
    <>
      <p className="notice">{t("A exposição mostra o que existe no município. Ela não indica perda.")}</p>
      <AsyncState result={economy} empty={(data) => (data.length ? null : t("Indicadores não coletados para este município."))}>
        {(metrics) => {
          const years = [...new Set(metrics.map((m) => m.period))].sort();
          return (
            <>
              {years.length > 1 && <p className="notice">{t("⚠ Os indicadores têm anos de referência diferentes: {0}. Não compare os valores diretamente.", years.join(", "))}</p>}
              <div className="metrics">{metrics.map((m) => <MetricCard key={m.key} metric={m} />)}</div>
            </>
          );
        }}
      </AsyncState>
      <h3>{t("Produção agrícola")}</h3>
      <AsyncState result={agriculture} empty={(data) => (data.length ? null : t("Nenhuma cultura com produção informada na fonte."))}>
        {(metrics) => {
          const crops = Map.groupBy(metrics, (m) => m.dimension!);
          const first = metrics[0]!;
          return (
            <>
              <div className="scroll">
                <table>
                  <caption>{t("Ano de referência: {0}", first.period)}</caption>
                  <thead>
                    <tr><th>{t("Cultura")}</th><th className="number">{t("Área plantada")}</th><th className="number">{t("Área colhida")}</th><th className="number">{t("Produção")}</th><th className="number">{t("Valor")}</th><th>{t("Origem")}</th></tr>
                  </thead>
                  <tbody>
                    {[...crops].map(([crop, items]) => (
                      <tr key={crop}>
                        <th scope="row">{tr(crop)}</th>
                        {["planted_area", "harvested_area", "production", "production_value"].map((key) => (
                          <td key={key} className="number">{cell(items.find((m) => m.key === key))}</td>
                        ))}
                        <td><OriginButton title={`${tr(crop)}, ${first.period}`} refs={items[0]!.refs} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <small>{t("Fonte: {0}, coletado em {1}.", SOURCES.sidra, formatInstant(first.coverage.last_success_at))} {t("Valores nominais do ano.")}</small>
            </>
          );
        }}
      </AsyncState>
    </>
  );
}
