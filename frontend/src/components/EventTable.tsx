import { useEffect, useState } from "react";
import { type DisasterEvent, get, useApi } from "../api/client";
import type { Filters } from "../filters";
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
          : (coverageGap(data.coverage, filters.start, filters.end) ?? `Nenhum registro na fonte. Cobertura: ${formatCoverage(data.coverage)}.`)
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
                <thead><tr><th>Início</th><th>Município</th><th>Fenômeno</th><th>Situação</th><th>Detalhes</th></tr></thead>
                <tbody>
                  {items.map((event) => (
                    <tr key={event.id}>
                      <td>{formatDate(event.started_on)}</td>
                      <td>{event.municipality}</td>
                      <td>{event.typology}</td>
                      <td><EvidenceBadge value={event.evidence_class} /></td>
                      <td>
                        <a href={`/eventos/${event.id}`} aria-label={`Abrir ${event.typology} em ${event.municipality}, ${formatDate(event.started_on)}`}>Abrir</a>{" "}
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
                Carregar mais
              </button>
            )}
            {error && <p className="state-error" role="alert">{error}</p>}
            <small>Fonte: {SOURCES.atlas}, coletado em {formatInstant(data.coverage.last_success_at)}.</small>
          </>
        );
      }}
    </AsyncState>
  );
}
