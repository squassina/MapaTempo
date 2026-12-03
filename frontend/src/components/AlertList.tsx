import { type Coverage, useApi } from "../api/client";
import { t, tr } from "../i18n";
import { coverageGap, formatInstant, SOURCES } from "../labels";
import { AsyncState } from "./AsyncState";
import { EvidenceBadge } from "./EvidenceBadge";
import { OriginButton } from "./ProvenancePanel";

interface Collection {
  collected_days: number;
  period_days: number;
  coverage: Coverage;
}

/** A fonte não tem histórico: um dia sem coleta pode ter tido alertas. */
function collectionGap({ collected_days: collected, period_days: days }: Collection): string | null {
  if (collected >= days) return null;
  return t(
    days === 1
      ? "Houve coleta em {0} de {1} dia do período. Nos demais, pode ter havido alertas que não foram guardados."
      : "Houve coleta em {0} de {1} dias do período. Nos demais, pode ter havido alertas que não foram guardados.",
    collected,
    days,
  );
}

function emptyText(data: Collection, start: string, end: string): string {
  if (data.collected_days === 0) return coverageGap(data.coverage, start, end) ?? t("Sem coleta de alertas neste período.");
  const gap = collectionGap(data);
  return gap ? t("Nenhum alerta nas coletas feitas. {0}", gap) : t("Nenhum alerta coletado neste período, com coleta em todos os dias.");
}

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
      empty={(data) => (data.items.length ? null : emptyText(data, start, end))}
    >
      {(data) => {
        const gap = collectionGap(data);
        return (
          <>
            {gap && <p className="notice">{gap}</p>}
            <ul className="alerts">
              {data.items.map((alert) => (
                <li key={alert.ref.id}>
                  <EvidenceBadge value={alert.evidence_class} /> <strong>{tr(alert.event)}</strong>, {tr(alert.severity)}.{" "}
                  {t(
                    alert.ibge_codes.length === 1 ? "Vigência: {0} a {1}. {2} município de São Paulo." : "Vigência: {0} a {1}. {2} municípios de São Paulo.",
                    formatInstant(alert.valid_from), formatInstant(alert.valid_to), alert.ibge_codes.length,
                  )}{" "}
                  <OriginButton title={`${tr(alert.event)}, ${formatInstant(alert.valid_from)}`} refs={[alert.ref]} />
                </li>
              ))}
            </ul>
            {data.next_cursor && <p className="notice">{t("A lista mostra só os {0} alertas mais recentes. Reduza o período para ver os demais.", data.items.length)}</p>}
            <small>{t("Fonte: {0}, coletado em {1}.", SOURCES.inmet, formatInstant(data.coverage.last_success_at))}</small>
          </>
        );
      }}
    </AsyncState>
  );
}
