import { useEffect, useRef, useState } from "react";
import { t, tr } from "../i18n";
import type { components, paths } from "./schema";

type Schemas = components["schemas"];
export type FactRef = Schemas["FactRef"];
export type Coverage = Schemas["Coverage"];
export type Metric = Schemas["Metric"];
export type Series = Schemas["Series"];
export type Alert = Schemas["Alert"];
export type DisasterEvent = Schemas["Event"];
export type Damage = Schemas["Damage"];
export type Loss = Schemas["Loss"];
export type Provenance = Schemas["Provenance"];
export type Graph = Schemas["Graph"];
export type SourceStatus = Schemas["SourceStatus"];
export type AskEvent = Schemas["AskEvent"];
export type EvidenceClass = Schemas["EvidenceClass"];

type Body<P extends keyof paths> = paths[P]["get"] extends { responses: { 200: { content: infer C } } }
  ? C[keyof C]
  : never;
export type MapData = Body<"/territories/map">;
export type Params = Record<string, string | number | null | undefined>;

/** Rota do contrato; `{nome}` é substituído por params.nome, e o restante vira query string. */
export function buildUrl(path: string, params: Params = {}): string {
  const rest = new URLSearchParams();
  let url = path;
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === "") continue;
    if (url.includes(`{${key}}`)) url = url.replace(`{${key}}`, encodeURIComponent(value));
    else rest.set(key, String(value));
  }
  const query = rest.toString();
  return `/api/v1${url}${query ? `?${query}` : ""}`;
}

async function get<P extends keyof paths>(path: P, params?: Params, signal?: AbortSignal): Promise<Body<P>> {
  const response = await fetch(buildUrl(path, params), { signal, headers: { Accept: "application/json" } });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? tr(body.detail) : t("Erro {0} ao consultar os dados", response.status));
  }
  return response.json();
}

/** Envia a pergunta e chama `onEvent` a cada evento do servidor, até a resposta ou o erro. */
export async function ask(
  body: { question: string; history: { question: string; answer: string }[] },
  onEvent: (event: AskEvent) => void,
  signal: AbortSignal,
  key: string,
): Promise<void> {
  const response = await fetch(buildUrl("/ask"), {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(key && { "X-AI-Key": key }) },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) {
    const failure = await response.json().catch(() => null);
    throw new Error(typeof failure?.detail === "string" ? tr(failure.detail) : t("Erro {0} ao enviar a pergunta", response.status));
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    const blocks = (buffer + decoder.decode(value, { stream: true })).split("\n\n");
    buffer = blocks.pop()!;
    for (const block of blocks) if (block.startsWith("data: ")) onEvent(JSON.parse(block.slice(6)));
  }
}

export interface Result<T> {
  data: T | undefined;
  error: string | undefined;
  loading: boolean;
}

/** Consulta ao mudar os parâmetros; `params` nulo não consulta. Mantém o dado anterior enquanto recarrega. */
export function useApi<P extends keyof paths>(path: P, params: Params | null = {}): Result<Body<P>> {
  const [state, setState] = useState<Result<Body<P>>>({ data: undefined, error: undefined, loading: params !== null });
  const key = params && JSON.stringify(params);
  useEffect(() => {
    if (key === null) {
      setState({ data: undefined, error: undefined, loading: false });
      return;
    }
    const controller = new AbortController();
    setState((previous) => ({ ...previous, error: undefined, loading: true }));
    get(path, JSON.parse(key), controller.signal).then(
      (data) => setState({ data, error: undefined, loading: false }),
      (error: Error) => {
        if (!controller.signal.aborted) setState({ data: undefined, error: error.message, loading: false });
      },
    );
    return () => controller.abort();
  }, [path, key]);
  return state;
}

/** Consulta sob demanda que completa `owner`, o resultado já na tela. Quando ele muda, o que foi juntado e os pedidos em curso são descartados. */
export function useMore<P extends keyof paths, T>(path: P, owner: unknown, empty: T, join: (previous: T, found: Body<P>) => T) {
  const fresh = { owner, value: empty, error: undefined as string | undefined, loading: false };
  const [state, setState] = useState(fresh);
  const pending = useRef(new AbortController());
  useEffect(() => {
    const controller = new AbortController();
    pending.current = controller;
    return () => controller.abort();
  }, [owner]);
  const load = (params: Params) => {
    const { signal } = pending.current;
    const update = (change: (previous: typeof state) => Partial<typeof state>) =>
      setState((previous) => {
        const base = previous.owner === owner ? previous : fresh;
        return { ...base, ...change(base) };
      });
    update(() => ({ error: undefined, loading: true }));
    get(path, params, signal).then(
      (found) => {
        if (!signal.aborted) update((previous) => ({ value: join(previous.value, found), loading: false }));
      },
      (reason: Error) => {
        if (!signal.aborted) update(() => ({ error: reason.message, loading: false }));
      },
    );
  };
  return { ...(state.owner === owner ? state : fresh), load };
}
