import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { type FactRef, useApi } from "../api/client";
import { formatInstant, formatPeriod } from "../labels";
import { AsyncState } from "./AsyncState";
import { EvidenceBadge } from "./EvidenceBadge";

interface Request {
  title: string;
  refs: FactRef[];
  truncated?: boolean;
}

const Context = createContext<(request: Request) => void>(() => {});

export const useProvenance = () => useContext(Context);

export function ProvenanceProvider({ children }: { children: ReactNode }) {
  const [request, setRequest] = useState<Request | null>(null);
  const close = useCallback(() => setRequest(null), []);
  return (
    <Context value={setRequest}>
      {children}
      {request && <ProvenancePanel {...request} onClose={close} />}
    </Context>
  );
}

/** Botão padrão para abrir a origem de um valor. */
export function OriginButton({ title, refs, truncated }: Request) {
  const open = useProvenance();
  if (!refs.length) return null;
  return (
    <button type="button" className="origin" aria-label={`Ver origem: ${title}`} onClick={() => open({ title, refs, truncated })}>
      Origem
    </button>
  );
}

const isWeb = (url: string) => /^https?:\/\//i.test(url);
const missing = "não informado pela fonte";

export function ProvenancePanel({ title, refs, truncated, onClose }: Request & { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [index, setIndex] = useState(0);
  const ref = refs[index]!;
  const result = useApi("/evidence/{fact_type}/{id}", { fact_type: ref.fact_type, id: ref.id });
  useEffect(() => dialog.current?.showModal(), []);

  return (
    <dialog ref={dialog} className="provenance" aria-labelledby="provenance-title" onClose={onClose}>
      <header>
        <h2 id="provenance-title">Origem: {title}</h2>
        <button type="button" onClick={() => dialog.current?.close()}>Fechar</button>
      </header>
      {refs.length > 1 && (
        <label>
          Registro que compõe o valor
          <select value={index} onChange={(event) => setIndex(Number(event.target.value))}>
            {refs.map((item, position) => (
              <option key={item.id} value={position}>{position + 1} de {refs.length}</option>
            ))}
          </select>
        </label>
      )}
      {truncated && <p className="notice">A lista mostra só os primeiros {refs.length} registros que compõem este valor.</p>}
      <AsyncState result={result}>
        {(data) => (
          <>
            <p>
              <a className="button" href={`/api/v1/raw-records/${data.raw_record_id}`} download>Baixar original</a>{" "}
              <EvidenceBadge value={data.evidence_class} />
              {data.quality_status === "suspect" && <span className="badge">⚠ Valor suspeito</span>}
            </p>
            <dl>
              <dt>Fonte</dt>
              <dd>{data.source.name}</dd>
              <dt>Posição no original</dt>
              <dd><code>{data.raw_locator}</code></dd>
              <dt>Identificador na fonte</dt>
              <dd>{data.external_id ?? missing}</dd>
              <dt>Endereço consultado</dt>
              <dd>{isWeb(data.url) ? <a href={data.url} target="_blank" rel="noreferrer">{data.url}</a> : data.url}</dd>
              <dt>Período de validade</dt>
              <dd>{data.valid_period ? formatPeriod(data.valid_period) : missing}</dd>
              <dt>Coletado em</dt>
              <dd>{formatInstant(data.retrieved_at)}</dd>
              <dt>Atualizado na fonte em</dt>
              <dd>{data.source_updated_at ? formatInstant(data.source_updated_at) : missing}</dd>
              <dt>Versão ou modelo</dt>
              <dd>{data.release_version ?? missing}</dd>
              <dt>Transformações</dt>
              <dd><ul>{data.transformations.map((text) => <li key={text}>{text}</li>)}</ul></dd>
              <dt>Limitações</dt>
              <dd>{data.limitations}</dd>
              <dt>Licença e atribuição</dt>
              <dd>{data.source.license ?? "licença não confirmada"}. {data.source.attribution}</dd>
            </dl>
          </>
        )}
      </AsyncState>
    </dialog>
  );
}
