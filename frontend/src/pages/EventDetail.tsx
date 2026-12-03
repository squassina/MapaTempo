import { type Damage, type Loss, useApi } from "../api/client";
import { AlertList } from "../components/AlertList";
import { AsyncState } from "../components/AsyncState";
import { EvidenceBadge } from "../components/EvidenceBadge";
import { OriginButton } from "../components/ProvenancePanel";
import { WeatherChart } from "../components/WeatherChart";
import { filtersToSearch } from "../filters";
import { t, tr } from "../i18n";
import { addDays, formatDate, formatMoney, formatMonth, formatValue, SOURCES } from "../labels";

const BEFORE = 3;
const AFTER = 7;
const DESCRIPTIONS: Record<string, string> = {
  human_description: t("Danos humanos"),
  material_description: t("Danos materiais"),
  environmental_description: t("Danos ambientais"),
  public_loss_description: t("Prejuízos públicos"),
  private_loss_description: t("Prejuízos privados"),
};
const CATEGORIES: Record<Damage["category"], string> = { human: t("Humano"), material: t("Material"), environmental: t("Ambiental") };
const name = (text: string) => (text === "unspecified" ? t("Não especificado") : tr(text));
const corrected = (item: Damage | Loss) =>
  item.amount_corrected == null ? t("não disponível") : t("{0} (base {1})", formatMoney(item.amount_corrected), formatMonth(item.price_base!));

function Weather({ code, start, end }: { code: string; start: string; end: string }) {
  const series = useApi("/weather/series", { ibge_code: code, start, end });
  return <AsyncState result={series}>{(data) => <WeatherChart series={data} />}</AsyncState>;
}

export function EventDetail({ id }: { id: string }) {
  const result = useApi("/events/{id}", { id });
  return (
    <main>
      <AsyncState result={result}>
        {(event) => {
          const start = addDays(event.started_on, -BEFORE);
          const end = addDays(event.started_on, AFTER);
          const texts = Object.entries(event.descriptions ?? {}).filter(([, text]) => text);
          return (
            <>
              <h1>{t("{0} em {1}, {2}", tr(event.typology), event.municipality, formatDate(event.started_on))}</h1>
              <p>
                <EvidenceBadge value={event.evidence_class} /> <OriginButton title={event.protocol} refs={[event.ref]} />{" "}
                <a className="button" href={`/grafo/${event.id}`}>{t("Explorar cadeia de evidências")}</a>{" "}
                <a className="button" href={`/grafo/${event.id}?ver=onda`}>{t("Ver onda de desastres")}</a>{" "}
                <a href={`/${filtersToSearch({ ibge_code: event.ibge_code, start, end, phenomenon: null })}`}>{t("Ver no painel")}</a>
              </p>
              <section className="card">
                <h2>{t("Registro")}</h2>
                <dl>
                  <dt>{t("Protocolo")}</dt><dd>{event.protocol}</dd>
                  <dt>COBRADE</dt><dd>{event.cobrade}</dd>
                  <dt>{t("Início")}</dt><dd>{formatDate(event.started_on)}</dd>
                  <dt>{t("Registro")}</dt><dd>{formatDate(event.registered_on)}</dd>
                  <dt>{t("Término")}</dt><dd>{formatDate(event.ended_on)}</dd>
                  <dt>{t("Situação")}</dt>
                  <dd>{event.recognition_status === "recognized" ? t("Desastre reconhecido oficialmente. Os valores abaixo são declarados.") : t("Registrado, sem reconhecimento na fonte.")}</dd>
                </dl>
                <small>{t("Fonte: {0}.", SOURCES.atlas)}</small>
              </section>
              <section className="card">
                <h2>{t("Danos declarados")}</h2>
                {event.damages.length === 0 ? <p className="state">{t("Não informado na fonte.")}</p> : (
                  <div className="scroll">
                    <table>
                      <thead><tr><th>{t("Tipo")}</th><th>{t("Item")}</th><th className="number">{t("Declarado (nominal)")}</th><th className="number">{t("Corrigido")}</th><th>{t("Origem")}</th></tr></thead>
                      <tbody>
                        {event.damages.map((damage) => (
                          <tr key={damage.ref.id}>
                            <td>{CATEGORIES[damage.category]}</td>
                            <th scope="row">{name(damage.item)}</th>
                            <td className="number">{damage.quantity == null ? damage.text_value : formatValue(damage.quantity, damage.unit ?? "")}</td>
                            <td className="number">{damage.measure === "amount" ? corrected(damage) : ""}</td>
                            <td><OriginButton title={name(damage.item)} refs={[damage.ref]} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
              <section className="card">
                <h2>{t("Prejuízos econômicos declarados")}</h2>
                <p className="notice">{t("O mesmo montante pode aparecer em danos materiais e em prejuízos. Não some as duas tabelas.")}</p>
                {event.losses.length === 0 ? <p className="state">{t("Não informado na fonte.")}</p> : (
                  <div className="scroll">
                    <table>
                      <thead><tr><th>{t("Tipo")}</th><th>{t("Setor")}</th><th className="number">{t("Declarado (nominal)")}</th><th className="number">{t("Corrigido")}</th><th>{t("Origem")}</th></tr></thead>
                      <tbody>
                        {event.losses.map((loss) => (
                          <tr key={loss.ref.id}>
                            <td>{loss.loss_type === "public" ? t("Público") : t("Privado")}</td>
                            <th scope="row">{name(loss.sector)}</th>
                            <td className="number">{formatMoney(loss.amount_nominal)}</td>
                            <td className="number">{corrected(loss)}</td>
                            <td><OriginButton title={name(loss.sector)} refs={[loss.ref]} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
              {texts.length > 0 && (
                <section className="card">
                  <h2>{t("Descrições do registro")}</h2>
                  {texts.map(([key, text]) => (
                    <details key={key}><summary>{DESCRIPTIONS[key]}</summary><p className="prose">{text}</p></details>
                  ))}
                </section>
              )}
              <section className="card">
                <h2>{t("Clima entre {0} e {1}", formatDate(start), formatDate(end))}</h2>
                <p className="notice">{t("Janela de análise de {0} dias antes a {1} dias depois do início. Não é a duração do desastre, e a proximidade no tempo é só uma possível associação.", BEFORE, AFTER)}</p>
                <Weather code={event.ibge_code} start={start} end={end} />
              </section>
              <section className="card">
                <h2>{t("Alertas oficiais na mesma janela")}</h2>
                <AlertList ibgeCode={event.ibge_code} start={start} end={end} />
              </section>
            </>
          );
        }}
      </AsyncState>
    </main>
  );
}
