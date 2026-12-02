import { type Metric, useApi } from "../api/client";
import { formatInstant, formatValue, SOURCES, VALUE_STATUS } from "../labels";
import { AsyncState } from "./AsyncState";
import { MetricCard } from "./MetricCard";
import { OriginButton } from "./ProvenancePanel";

const cell = (metric: Metric | undefined) =>
  !metric ? "Não disponível" : metric.value === null ? VALUE_STATUS[metric.value_status] : formatValue(metric.value, metric.unit);

export function ExposurePanel({ ibgeCode }: { ibgeCode: string }) {
  const economy = useApi("/exposure/economy", { ibge_code: ibgeCode });
  const agriculture = useApi("/exposure/agriculture", { ibge_code: ibgeCode });
  return (
    <>
      <p className="notice">A exposição mostra o que existe no município. Ela não indica perda.</p>
      <AsyncState result={economy} empty={(data) => (data.length ? null : "Indicadores não coletados para este município.")}>
        {(metrics) => {
          const years = [...new Set(metrics.map((m) => m.period))].sort();
          return (
            <>
              {years.length > 1 && <p className="notice">⚠ Os indicadores têm anos de referência diferentes: {years.join(", ")}. Não compare os valores diretamente.</p>}
              <div className="metrics">{metrics.map((m) => <MetricCard key={m.key} metric={m} />)}</div>
            </>
          );
        }}
      </AsyncState>
      <h3>Produção agrícola</h3>
      <AsyncState result={agriculture} empty={(data) => (data.length ? null : "Nenhuma cultura com produção informada na fonte.")}>
        {(metrics) => {
          const crops = Map.groupBy(metrics, (m) => m.dimension!);
          const first = metrics[0]!;
          return (
            <>
              <div className="scroll">
                <table>
                  <caption>Ano de referência: {first.period}</caption>
                  <thead>
                    <tr><th>Cultura</th><th className="number">Área plantada</th><th className="number">Área colhida</th><th className="number">Produção</th><th className="number">Valor</th><th>Origem</th></tr>
                  </thead>
                  <tbody>
                    {[...crops].map(([crop, items]) => (
                      <tr key={crop}>
                        <th scope="row">{crop}</th>
                        {["planted_area", "harvested_area", "production", "production_value"].map((key) => (
                          <td key={key} className="number">{cell(items.find((m) => m.key === key))}</td>
                        ))}
                        <td><OriginButton title={`${crop}, ${first.period}`} refs={items[0]!.refs} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <small>Fonte: {SOURCES.sidra}, coletado em {formatInstant(first.coverage.last_success_at)}. Valores nominais do ano.</small>
            </>
          );
        }}
      </AsyncState>
    </>
  );
}
