import { useEffect, useState } from "react";
import { type FactRef, get, useApi } from "../api/client";
import { AsyncState } from "../components/AsyncState";
import { EvidenceBadge } from "../components/EvidenceBadge";
import { type Edge, GraphView, type Node, nodeName, RELATIONS, TYPES } from "../components/GraphView";
import { OriginButton } from "../components/ProvenancePanel";
import { t } from "../i18n";
import { EVIDENCE, formatDate, formatMonth, formatValue } from "../labels";

const FACT_TYPES: Record<string, string> = {
  WeatherObservation: "weather_observation",
  WeatherAlert: "weather_alert",
  Disaster: "disaster",
  Damage: "damage",
  EconomicLoss: "economic_loss",
};
const keyOf = (id: string) => id.slice(id.indexOf(":") + 1);

function NodeDetails({ node, edges, onExpand }: { node: Node; edges: Edge[]; onExpand: () => void }) {
  const p = node.properties as Record<string, string | number | null>;
  const [territory, setTerritory] = useState<FactRef | null>(null);
  useEffect(() => {
    setTerritory(null);
    if (node.label !== "Territory") return;
    get("/territories", { query: keyOf(node.id) }).then((found) => setTerritory(found[0]?.ref ?? null), () => {});
  }, [node]);
  const fact = FACT_TYPES[node.label];
  const refs = fact ? [{ fact_type: fact, id: keyOf(node.id) }] : territory ? [territory] : [];
  // O valor da exposição pertence à relação com o município, não à atividade ou à cultura.
  const facts = edges.filter((e) => (e.from === node.id || e.to === node.id) && e.properties.edge_id);
  return (
    <aside className="card" aria-live="polite">
      <h2>{TYPES[node.label]!.label}: {nodeName(node)}</h2>
      {typeof p.evidence_class === "string" && p.evidence_class in EVIDENCE && <EvidenceBadge value={p.evidence_class as keyof typeof EVIDENCE} />}
      <dl>
        {p.protocol && <><dt>{t("Protocolo")}</dt><dd>{p.protocol}</dd></>}
        {p.quantity != null && <><dt>{t("Valor declarado")}</dt><dd>{formatValue(Number(p.quantity), String(p.unit))}</dd></>}
        {p.text_value && <><dt>{t("Informação declarada")}</dt><dd>{p.text_value}</dd></>}
        {p.amount_nominal != null && <><dt>{t("Valor nominal declarado")}</dt><dd>{formatValue(Number(p.amount_nominal), "BRL")}</dd></>}
        {p.amount_corrected != null && <><dt>{t("Valor corrigido")}</dt><dd>{t("{0} (base {1})", formatValue(Number(p.amount_corrected), "BRL"), formatMonth(String(p.price_base)))}</dd></>}
        {facts.map((edge) => {
          const e = edge.properties as Record<string, string | number>;
          const crop = edge.type === "PRODUCES";
          const text = crop ? (e.production == null ? t("não disponível") : formatValue(Number(e.production), String(e.production_unit))) : formatValue(Number(e.value_added), String(e.unit));
          return (
            <div key={e.edge_id}>
              <dt>{t(crop ? "Produção em {0}" : "Valor adicionado em {0}", e.year)}</dt>
              <dd>{text} <OriginButton title={`${nodeName(node)}, ${e.year}`} refs={[{ fact_type: crop ? "agricultural_production" : "municipal_indicator", id: String(e.edge_id) }]} /></dd>
            </div>
          );
        })}
      </dl>
      <p>
        <button type="button" onClick={onExpand}>{t("Expandir vizinhos")}</button> <OriginButton title={nodeName(node)} refs={refs} />{" "}
        {node.label === "Disaster" && <a href={`/eventos/${keyOf(node.id)}`}>{t("Abrir desastre")}</a>}
      </p>
    </aside>
  );
}

function merge<T>(current: T[], added: T[], key: (item: T) => string): T[] {
  return [...new Map([...current, ...added].map((item) => [key(item), item])).values()];
}

const clamp = (text: string, max: number) => Math.min(max, Math.max(0, Number(text)));

/** Municípios da onda por distância, com os desastres de cada um. Equivale ao desenho e funciona pelo teclado. */
function WaveList({ nodes, edges }: { nodes: Node[]; edges: Edge[] }) {
  const rows = nodes
    .filter((n) => n.label === "Territory" && n.properties.hops != null)
    .map((place) => ({
      id: place.id,
      name: nodeName(place),
      hops: Number(place.properties.hops),
      events: nodes.filter((n) => n.label === "Disaster" && edges.some((e) => e.type === "OCCURRED_IN" && e.from === n.id && e.to === place.id)),
    }))
    .sort((a, b) => a.hops - b.hops || a.name.localeCompare(b.name));
  return (
    <section className="card">
      <h2>{t(rows.length === 1 ? "{0} município na onda" : "{0} municípios na onda", rows.length)}</h2>
      <div className="scroll">
        <table>
          <thead><tr><th>{t("Município")}</th><th>{t("Distância da origem")}</th><th>{t("Desastres registrados")}</th></tr></thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <th scope="row">{row.name}</th>
                <td>{row.hops === 0 ? t("origem") : row.hops === 1 ? t("1 divisa") : t("{0} divisas", row.hops)}</td>
                <td>{row.events.map((e) => <div key={e.id}><a href={`/eventos/${keyOf(e.id)}`}>{nodeName(e)}</a></div>)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <small>{t("Divisas calculadas na malha simplificada do IBGE. Municípios sem divisa por terra, como Ilhabela, não entram na onda, e a onda não atravessa um município sem registro.")}</small>
    </section>
  );
}

export function GraphPage({ disasterId }: { disasterId: string }) {
  const [wave, setWave] = useState(() => new URLSearchParams(window.location.search).get("ver") === "onda");
  const [before, setBefore] = useState(3);
  const [after, setAfter] = useState(7);
  const [days, setDays] = useState(2);
  const [anyTypology, setAnyTypology] = useState(false);
  const chain = useApi("/graph/evidence-chain/{disaster_id}", wave ? null : { disaster_id: disasterId, days_before: before, days_after: after });
  const spread = useApi("/graph/wave/{disaster_id}", wave ? { disaster_id: disasterId, days, any_typology: String(anyTypology) } : null);
  const result = wave ? spread : chain;
  const show = (next: boolean) => {
    setWave(next);
    setSelected(`Disaster:${disasterId}`);
    window.history.replaceState(null, "", next ? "?ver=onda" : window.location.pathname);
  };
  const [extra, setExtra] = useState<{ nodes: Node[]; edges: Edge[]; truncated: boolean }>({ nodes: [], edges: [], truncated: false });
  const [hidden, setHidden] = useState<string[]>(["WeatherObservation"]);
  const [selected, setSelected] = useState(`Disaster:${disasterId}`);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => setExtra({ nodes: [], edges: [], truncated: false }), [result.data]);

  return (
    <main>
      <h1>{wave ? t("Onda de desastres") : t("Cadeia de evidências")}</h1>
      <p className="tabs">
        <button type="button" aria-pressed={!wave} onClick={() => show(false)}>{t("Cadeia de evidências")}</button>{" "}
        <button type="button" aria-pressed={wave} onClick={() => show(true)}>{t("Onda de desastres")}</button>
      </p>
      <form className="filters" onSubmit={(e) => e.preventDefault()}>
        {wave ? (
          <>
            <label>{t("Dias antes e depois")}<input type="number" min={0} max={15} value={days} onChange={(e) => setDays(clamp(e.target.value, 15))} /></label>
            <label className="check"><input type="checkbox" checked={anyTypology} onChange={(e) => setAnyTypology(e.target.checked)} /> {t("Incluir outros fenômenos")}</label>
          </>
        ) : (
          <>
            <label>{t("Dias antes do início")}<input type="number" min={0} max={30} value={before} onChange={(e) => setBefore(clamp(e.target.value, 30))} /></label>
            <label>{t("Dias depois do início")}<input type="number" min={0} max={30} value={after} onChange={(e) => setAfter(clamp(e.target.value, 30))} /></label>
          </>
        )}
      </form>
      <AsyncState result={result}>
        {(data) => {
          const nodes = merge(data.nodes, extra.nodes, (n) => n.id);
          const edges = merge(data.edges, extra.edges, (e) => `${e.from}|${e.type}|${e.to}`);
          const shown = nodes.filter((n) => !hidden.includes(n.label));
          const node = nodes.find((n) => n.id === selected) ?? nodes[0]!;
          const types = Object.keys(TYPES).filter((label) => nodes.some((n) => n.label === label));
          const expand = () => {
            setError(null);
            get("/graph/neighborhood", { label: node.label, id: keyOf(node.id), start: data.window.from, end: data.window.to }).then(
              (found) => setExtra((previous) => ({
                nodes: [...previous.nodes, ...found.nodes],
                edges: [...previous.edges, ...found.edges],
                truncated: previous.truncated || found.truncated,
              })),
              (reason: Error) => setError(reason.message),
            );
          };
          return (
            <>
              <p className="notice">
                <strong>{t("Possível associação.")}</strong>{" "}
                {t(
                  wave
                    ? "Os registros estão em municípios ligados por divisas e na janela de {0} a {1}. Isso não demonstra relação de causa."
                    : "Os registros compartilham o município e a janela de {0} a {1}. Isso não demonstra relação de causa.",
                  formatDate(data.window.from),
                  formatDate(data.window.to),
                )}
              </p>
              {(data.truncated || extra.truncated) && <p className="notice">{t("⚠ O resultado foi limitado: há mais registros do que os mostrados.")}</p>}
              {error && <p className="state-error" role="alert">{error}</p>}
              {wave && <WaveList nodes={data.nodes} edges={data.edges} />}
              <fieldset className="legend">
                <legend>{t("Mostrar")}</legend>
                {types.map((label) => (
                  <label key={label}>
                    <input
                      type="checkbox"
                      checked={!hidden.includes(label)}
                      onChange={(e) => setHidden(e.target.checked ? hidden.filter((h) => h !== label) : [...hidden, label])}
                    />
                    <span style={{ background: `var(${TYPES[label]!.token})` }} aria-hidden="true" />
                    {TYPES[label]!.label} ({nodes.filter((n) => n.label === label).length})
                  </label>
                ))}
              </fieldset>
              <section className="split">
                <div className="card"><GraphView nodes={shown} edges={edges} selected={node.id} onSelect={setSelected} /></div>
                <div>
                  <NodeDetails node={node} edges={edges} onExpand={expand} />
                  <div className="card node-list">
                    <h2>{t("Registros")}</h2>
                    {types.filter((label) => !hidden.includes(label)).map((label) => (
                      <details key={label} open={shown.length <= 40}>
                        <summary>{TYPES[label]!.label}</summary>
                        <ul>
                          {shown.filter((n) => n.label === label).map((n) => (
                            <li key={n.id}>
                              <button type="button" className="link" aria-pressed={n.id === node.id} onClick={() => setSelected(n.id)}>{nodeName(n)}</button>{" "}
                              <small>{[...new Set(edges.filter((e) => e.from === n.id || e.to === n.id).map((e) => RELATIONS[e.type]))].join(", ")}</small>
                            </li>
                          ))}
                        </ul>
                      </details>
                    ))}
                  </div>
                </div>
              </section>
            </>
          );
        }}
      </AsyncState>
    </main>
  );
}
