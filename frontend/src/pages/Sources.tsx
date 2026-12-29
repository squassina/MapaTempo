import { type SourceStatus, useApi } from "../api/client";
import { AsyncState } from "../components/AsyncState";
import { t, tr } from "../i18n";
import { formatCoverage, formatInstant, formatNumber } from "../labels";

const MUNICIPALITIES = 645;
const STATUS: Record<string, string> = {
  running: t("◷ Em execução"),
  succeeded: t("✔ Concluída"),
  partial: t("◐ Parcial"),
  failed: t("✖ Falhou"),
};

const statusText = (source: SourceStatus) => {
  if (!source.last_run_status) return t("Nunca coletada");
  if (source.last_run_status === "partial" && !source.last_error) return t("◐ Parcial: parou na cota diária e continua na próxima execução");
  return STATUS[source.last_run_status];
};

export function Sources() {
  const result = useApi("/data-sources/status");
  return (
    <main>
      <h1>{t("Fontes de dados")}</h1>
      <p className="notice">{t("Uma falha de coleta não significa ausência de eventos. Confira aqui a cobertura antes de interpretar um período sem registros.")}</p>
      <section className="card">
        <AsyncState result={result}>
          {(sources) => (
            <div className="scroll">
              <table>
                <thead>
                  <tr><th>{t("Fonte")}</th><th>{t("Última coleta")}</th><th>{t("Último sucesso")}</th><th>{t("Situação")}</th><th>{t("Cobertura")}</th><th className="number">{t("Municípios")}</th><th className="number">{t("Problemas abertos")}</th></tr>
                </thead>
                <tbody>
                  {sources.map((source) => (
                    <tr key={source.source_id}>
                      <th scope="row">{tr(source.name)}</th>
                      <td>{statusText(source)}<br /><small>{source.last_run_at ? formatInstant(source.last_run_at) : ""}</small>
                        {source.last_error && <details><summary>{t("Ver erro")}</summary><code>{source.last_error}</code></details>}
                      </td>
                      <td>{source.last_success_at ? formatInstant(source.last_success_at) : t("nenhum")}</td>
                      <td>{source.is_late ? t("⚠ Desatualizada") : t("✔ Em dia")}</td>
                      <td>{source.coverage.from ? formatCoverage(source.coverage) : t("não se aplica ou ainda não coletada")}</td>
                      <td className="number">{source.municipalities_covered == null ? t("não se aplica") : t("{0} de {1}", formatNumber(source.municipalities_covered), MUNICIPALITIES)}</td>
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
