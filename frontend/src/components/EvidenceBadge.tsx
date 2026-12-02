import type { EvidenceClass } from "../api/client";
import { EVIDENCE } from "../labels";

/** Texto e ícone: a classe da evidência nunca depende só de cor. */
export function EvidenceBadge({ value }: { value: EvidenceClass }) {
  const { label, icon, help } = EVIDENCE[value];
  return (
    <span className={`badge badge-${value}`} title={help}>
      <span aria-hidden="true">{icon}</span> {label}
    </span>
  );
}
