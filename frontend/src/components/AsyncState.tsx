import type { ReactNode } from "react";
import type { Result } from "../api/client";
import { t } from "../i18n";

interface Props<T> {
  result: Result<T>;
  /** Mensagem para resposta vazia, ou nulo se há o que mostrar. */
  empty?: (data: T) => string | null;
  children: (data: T) => ReactNode;
}

/** Carregando, erro e vazio tratados do mesmo modo em todas as telas. */
export function AsyncState<T>({ result, empty, children }: Props<T>) {
  const { data, error, loading } = result;
  if (error) return <p className="state state-error" role="alert">{error}</p>;
  if (data === undefined) return loading ? <p className="state" role="status">{t("Carregando…")}</p> : null;
  const message = empty?.(data);
  return (
    <div className={loading ? "refreshing" : undefined} aria-busy={loading}>
      {message ? <p className="state">{message}</p> : children(data)}
    </div>
  );
}
