import { useEffect, useState } from "react";
import { type DisasterEvent, get, useApi } from "../api/client";
import type { Filters } from "../filters";
import { t, tr } from "../i18n";
import { coverageGap, formatCoverage, formatDate, formatInstant, SOURCES } from "../labels";
import { AsyncState } from "./AsyncState";
import { EvidenceBadge } from "./EvidenceBadge";
import { OriginButton } from "./ProvenancePanel";

export function EventTable({ filters }: { filters: Filters }) {
  const result = useApi("/events", { ...filters });
  const [more, setMore] = useState<{ items: DisasterEvent[]; cursor: string | null } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setMore(null);
    setError(null);
  }, [result.data]);

  return (
    <AsyncState
      result={result}
      empty={(data) =>
        data.items.length
          ? null
          : (coverageGap(data.coverage, filters.start, filters.end) ?? t("Nenhum registro na fonte. Cobertura: {0}.", formatCoverage(data.coverage)))
      }
    >
      {(data) => {
        const items = [...data.items, ...(more?.items ?? [])];
        const cursor = more ? more.cursor : data.next_cursor;
        const gap = coverageGap(data.coverage, filters.start, filters.end);
        return (
          <>
            {gap && <p className="notice">{gap}</p>}
            <div className="scroll">
              <table>
                <thead><tr><th>{t("Início")}</th><th>{t("Município")}</th><th>{t("Fenômeno")}</th><th>{t("Situação")}</th><th>{t("Detalhes")}</th></tr></thead>
                <tbody>
                  {items.map((event) => (
                    <tr key={event.id}>
                      <td>{formatDate(event.started_on)}</td>
                      <td>{event.municipality}</td>
                      <td>{tr(event.typology)}</td>
                      <td><EvidenceBadge value={event.evidence_class} /></td>
                      <td>
                        <a href={`/eventos/${event.id}`} aria-label={t("Abrir {0} em {1}, {2}", tr(event.typology), event.municipality, formatDate(event.started_on))}>{t("Abrir")}</a>{" "}
                        <OriginButton title={event.protocol} refs={[event.ref]} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {cursor && (
              <button
                type="button"
                onClick={() =>
                  get("/events", { ...filters, cursor }).then(
                    (page) => setMore({ items: [...(more?.items ?? []), ...page.items], cursor: page.next_cursor }),
                    (reason: Error) => setError(reason.message),
                  )
                }
              >
                {t("Carregar mais")}
              </button>
            )}
            {error && <p className="state-error" role="alert">{error}</p>}
            <small>{t("Fonte: {0}, coletado em {1}.", SOURCES.atlas, formatInstant(data.coverage.last_success_at))}</small>
          </>
        );
      }}
    </AsyncState>
  );
}
