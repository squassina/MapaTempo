import { useEffect, useRef, useState } from "react";
import { type AskEvent, ask, useApi } from "../api/client";
import { AsyncState } from "../components/AsyncState";
import { EvidenceBadge } from "../components/EvidenceBadge";
import { OriginButton } from "../components/ProvenancePanel";
import { t, tr } from "../i18n";
import { formatCoverage, formatDate, formatInstant, formatNumber, SOURCES } from "../labels";

type Query = Extract<AskEvent, { type: "query" }>;

interface Turn {
  question: string;
  queries: Query[];
  step: number;
  answer?: { text: string; consulted: boolean; model: string };
  error?: string;
}

const HISTORY = 4;
const EXAMPLES = [
  t("Quais municípios tiveram mais desastres registrados em 2023?"),
  t("Quais vizinhos de Bertioga tiveram desastres em fevereiro de 2023?"),
  t("Quais culturas são produzidas nos municípios com registro de estiagem desde 2020?"),
];
/** Colunas com identificador de registro levam à origem. */
const FACTS: Record<string, string> = {
  disaster_id: "disaster",
  damage_id: "damage",
  loss_id: "economic_loss",
  alert_id: "weather_alert",
  observation_id: "weather_observation",
};
const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;

function Cell({ column, value }: { column: string; value: unknown }) {
  if (value === null || value === undefined) return <>{t("não informado")}</>;
  if (typeof value === "number") return <>{/a[nñ]o|year/i.test(column) ? value : formatNumber(value)}</>;
  const text = typeof value === "object" ? JSON.stringify(value) : String(value);
  const fact = FACTS[column.split(".").pop()!];
  if (fact && UUID.test(text)) {
    return <>{fact === "disaster" && <a href={`/eventos/${text}`}>{t("Abrir")}</a>} <OriginButton title={t("registro {0}", text.slice(0, 8))} refs={[{ fact_type: fact, id: text }]} /></>;
  }
  return <>{/^\d{4}-\d{2}-\d{2}$/.test(text) ? formatDate(text) : text}</>;
}

function QueryCard({ query, position }: { query: Query; position: number }) {
  return (
    <div className="card">
      <h3>{t(query.error ? "Consulta {0}, recusada" : query.rows.length === 1 ? "Consulta {0}: {1} linha" : "Consulta {0}: {1} linhas", position, query.rows.length)}</h3>
      {query.error && (
        <>
          <p className="state-error">{t("A consulta escrita pela IA não pôde ser executada e não trouxe dados.")}</p>
          <details><summary>{t("Ver erro")}</summary><code>{query.error}</code></details>
        </>
      )}
      {!query.error && query.rows.length === 0 && <p className="state">{t("Nenhum registro na fonte para esta consulta. Isso não prova que nada ocorreu.")}</p>}
      {query.rows.length > 0 && (
        <div className="scroll">
          <table>
            <thead><tr>{query.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>
              {query.rows.map((row, i) => <tr key={i}>{row.map((value, j) => <td key={j}><Cell column={query.columns[j]!} value={value} /></td>)}</tr>)}
            </tbody>
          </table>
        </div>
      )}
      {query.truncated && <p className="notice">{t("⚠ O resultado pode ter sido cortado em {0} linhas.", query.rows.length)}</p>}
      {query.sources.map((s) => (
        <p key={`${s.source_id}${s.evidence_class}`}>
          <EvidenceBadge value={s.evidence_class} />{" "}
          <small>
            {SOURCES[s.source_id]}.{s.coverage.from && ` ${t("Cobertura: {0}.", formatCoverage(s.coverage))}`} {t("Coletado em {0}.", formatInstant(s.coverage.last_success_at))}
          </small>
        </p>
      ))}
      <details><summary>{t("Ver consulta em Cypher")}</summary><pre>{query.cypher}</pre></details>
    </div>
  );
}

/** Aviso que não depende de o modelo seguir as instruções. */
function mixesDamageAndLoss(queries: Query[]): boolean {
  const used = queries.filter((q) => !q.error).map((q) => q.cypher).join("\n");
  return /\b(Damage|HAS_DAMAGE)\b/.test(used) && /\b(EconomicLoss|HAS_LOSS)\b/.test(used);
}

function TurnView({ turn, running }: { turn: Turn; running: boolean }) {
  return (
    <>
      <p className="question">{turn.question}</p>
      {turn.queries.map((query, i) => <QueryCard key={i} query={query} position={i + 1} />)}
      {running && <p className="state" role="status">{turn.step > 1 ? t("Analisando os dados…") : t("Pensando…")} {t("Um modelo local pode levar alguns minutos.")}</p>}
      {turn.error && <p className="state-error" role="alert">{turn.error}</p>}
      {turn.answer && (
        <section className="card" aria-label={t("Resposta")}>
          <EvidenceBadge value="unverified" /> <small>{t("Resposta gerada por IA ({0}). Confira com os dados consultados acima. Proximidade no tempo e no espaço não demonstra causa.", turn.answer.model)}</small>
          {!turn.answer.consulted && <p className="notice">{t("⚠ Esta resposta não se baseia nos dados: nenhuma consulta funcionou.")}</p>}
          {mixesDamageAndLoss(turn.queries) && <p className="notice">{t("⚠ As consultas usam danos e prejuízos. O mesmo montante pode estar nos dois: desconsidere qualquer soma entre eles.")}</p>}
          <p className="answer">{turn.answer.text}</p>
        </section>
      )}
    </>
  );
}

export function Ask() {
  const status = useApi("/ask/status");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  /** Só na memória da página: a chave é do visitante e não pode ficar gravada. */
  const [key, setKey] = useState("");
  const [running, setRunning] = useState(false);
  const keyHost = status.data?.key_host;
  const missingKey = Boolean(keyHost) && !key.trim();
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);

  async function send(question: string) {
    const history = turns
      .flatMap((t) => (t.answer ? [{ question: t.question, answer: t.answer.text.slice(0, 8000) }] : []))
      .slice(-HISTORY);
    const update = (change: (turn: Turn) => Turn) => setTurns((all) => [...all.slice(0, -1), change(all.at(-1)!)]);
    setTurns((all) => [...all, { question, queries: [], step: 0 }]);
    setText("");
    setRunning(true);
    controller.current = new AbortController();
    let finished = false;
    try {
      await ask({ question, history }, (event) => {
        finished ||= event.type === "answer" || event.type === "error";
        update((turn) => {
          if (event.type === "thinking") return { ...turn, step: event.step };
          if (event.type === "query") return { ...turn, queries: [...turn.queries, event] };
          if (event.type === "answer") return { ...turn, answer: event };
          return { ...turn, error: tr(event.message) };
        });
      }, controller.current.signal, key.trim());
      if (!finished) update((turn) => ({ ...turn, error: t("A conexão foi encerrada antes da resposta.") }));
    } catch (reason) {
      const message = controller.current.signal.aborted ? t("Pergunta cancelada.") : (reason as Error).message;
      update((turn) => ({ ...turn, error: message }));
    } finally {
      setRunning(false);
    }
  }

  return (
    <main>
      <h1>{t("Perguntar ao grafo")}</h1>
      <AsyncState result={status}>
        {({ enabled, reachable, model }) => (
          <p className="notice">
            {!enabled && t("A IA não está configurada neste servidor. O restante do sistema funciona normalmente.")}
            {enabled && !reachable && t("⚠ O servidor de IA não está respondendo. Modelo configurado: {0}.", model)}
            {enabled && reachable && t("✔ Modelo em uso: {0}. As perguntas são registradas, sem identificar você, e enviadas, com os dados consultados, ao serviço de IA configurado pelo operador.", model)}
          </p>
        )}
      </AsyncState>
      <div className="chat" aria-live="polite">
        {turns.map((turn, i) => <TurnView key={i} turn={turn} running={running && i === turns.length - 1} />)}
      </div>
      <form
        className="card ask"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim() && !running && !missingKey) void send(text.trim());
        }}
      >
        {keyHost && (
          <>
            <label htmlFor="ai-key">{t("Sua chave de IA ({0})", keyHost)}</label>
            <input id="ai-key" type="password" autoComplete="off" required pattern="\s*[!-~]+\s*" maxLength={500} aria-describedby="ai-key-help" value={key} onChange={(e) => setKey(e.target.value)} />
            <small id="ai-key-help">{t("Crie a chave na sua conta do provedor, que pode cobrar pelo uso. Ela passa por este servidor a cada pergunta, nunca é gravada e some ao fechar ou recarregar a página.")}</small>
          </>
        )}
        <label htmlFor="question">{t("Sua pergunta")}</label>
        <textarea
          id="question"
          value={text}
          maxLength={1000}
          disabled={!status.data?.enabled}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              e.currentTarget.form!.requestSubmit();
            }
          }}
        />
        <p>
          <button type="submit" disabled={running || !text.trim() || missingKey || !status.data?.enabled}>{t("Perguntar")}</button>{" "}
          {running && <button type="button" onClick={() => controller.current?.abort()}>{t("Cancelar")}</button>}{" "}
          {!running && turns.length > 0 && <button type="button" onClick={() => setTurns([])}>{t("Nova conversa")}</button>}
        </p>
        {turns.length === 0 && (
          <ul>{EXAMPLES.map((e) => <li key={e}><button type="button" className="link" disabled={!status.data?.enabled} onClick={() => setText(e)}>{e}</button></li>)}</ul>
        )}
      </form>
    </main>
  );
}
