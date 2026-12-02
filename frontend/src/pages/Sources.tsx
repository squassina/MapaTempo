import { type SourceStatus, useApi } from "../api/client";
import { AsyncState } from "../components/AsyncState";
import { formatCoverage, formatInstant, formatNumber } from "../labels";

const STATUS: Record<string, string> = {
  running: "◷ Em execução",
  succeeded: "✔ Concluída",
  partial: "◐ Parcial",
  failed: "✖ Falhou",
};

const statusText = (source: SourceStatus) => {
  if (!source.last_run_status) return "Nunca coletada";
  if (source.last_run_status === "partial" && !source.last_error) return "◐ Parcial: parou na cota diária e continua na próxima execução";
  return STATUS[source.last_run_status];
};

export function Sources() {
  const result = useApi("/data-sources/status");
  return (
    <main>
      <h1>Fontes de dados</h1>
      <p className="notice">Uma falha de coleta não significa ausência de eventos. Confira aqui a cobertura antes de interpretar um período sem registros.</p>
      <section className="card">
        <AsyncState result={result}>
          {(sources) => (
            <div className="scroll">
              <table>
                <thead>
                  <tr><th>Fonte</th><th>Última coleta</th><th>Último sucesso</th><th>Situação</th><th>Cobertura</th><th className="number">Municípios</th><th className="number">Problemas abertos</th></tr>
                </thead>
                <tbody>
                  {sources.map((source) => (
                    <tr key={source.source_id}>
                      <th scope="row">{source.name}</th>
                      <td>{statusText(source)}<br /><small>{source.last_run_at ? formatInstant(source.last_run_at) : ""}</small>
                        {source.last_error && <details><summary>Ver erro</summary><code>{source.last_error}</code></details>}
                      </td>
                      <td>{source.last_success_at ? formatInstant(source.last_success_at) : "nenhum"}</td>
                      <td>{source.is_late ? "⚠ Desatualizada" : "✔ Em dia"}</td>
                      <td>{source.coverage.from ? formatCoverage(source.coverage) : "não se aplica ou ainda não coletada"}</td>
                      <td className="number">{source.municipalities_covered == null ? "não se aplica" : `${formatNumber(source.municipalities_covered)} de 645`}</td>
                      <td className="number">{formatNumber(source.open_issues)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </AsyncState>
      </section>
    </main>
  );
}
