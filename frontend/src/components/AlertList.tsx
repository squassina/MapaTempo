import { useApi } from "../api/client";
import { coverageGap, formatInstant, SOURCES } from "../labels";
import { AsyncState } from "./AsyncState";
import { EvidenceBadge } from "./EvidenceBadge";
import { OriginButton } from "./ProvenancePanel";

interface Props {
  ibgeCode: string | null;
  start: string;
  end: string;
}

export function AlertList({ ibgeCode, start, end }: Props) {
  const result = useApi("/alerts", { ibge_code: ibgeCode, start, end });
  return (
    <AsyncState
      result={result}
      empty={(data) =>
        data.items.length
          ? null
          : (coverageGap(data.coverage, start, end) ?? "Nenhum alerta coletado neste período, com cobertura da fonte.")
      }
    >
      {(data) => {
        const gap = coverageGap(data.coverage, start, end);
        return (
          <>
            {gap && <p className="notice">{gap}</p>}
            <ul className="alerts">
              {data.items.map((alert) => (
                <li key={alert.ref.id}>
                  <EvidenceBadge value={alert.evidence_class} /> <strong>{alert.event}</strong>, {alert.severity}.{" "}
                  Vigência: {formatInstant(alert.valid_from)} a {formatInstant(alert.valid_to)}. {alert.ibge_codes.length}{" "}
                  {alert.ibge_codes.length === 1 ? "município" : "municípios"} de São Paulo.{" "}
                  <OriginButton title={`${alert.event}, ${formatInstant(alert.valid_from)}`} refs={[alert.ref]} />
                </li>
              ))}
            </ul>
            {data.next_cursor && <p className="notice">A lista mostra só os {data.items.length} alertas mais recentes. Reduza o período para ver os demais.</p>}
            <small>Fonte: {SOURCES.inmet}, coletado em {formatInstant(data.coverage.last_success_at)}.</small>
          </>
        );
      }}
    </AsyncState>
  );
}
