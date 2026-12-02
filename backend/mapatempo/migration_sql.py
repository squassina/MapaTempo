"""Trechos de SQL repetidos nas migrações."""

import re

# Colunas de proveniência de toda tabela de fatos (data-model.md).
PROVENANCE = """
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id text NOT NULL REFERENCES app.source,
    external_id text,
    raw_record_id uuid NOT NULL REFERENCES app.raw_record,
    raw_locator text NOT NULL,
    ingestion_run_id uuid NOT NULL REFERENCES app.ingestion_run,
    source_updated_at timestamptz,
    retrieved_at timestamptz NOT NULL,
    evidence_class app.evidence_class NOT NULL,
    quality_status app.quality_status NOT NULL DEFAULT 'ok',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
"""


def value_check(value: str, status: str) -> str:
    """O valor é nulo se, e somente se, o status for diferente de 'reported'."""
    return f"CHECK (({value} IS NOT NULL) = ({status} = 'reported'))"


def quote(value: str) -> str:
    """Senha para CREATE ROLE, que não aceita parâmetros."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("As senhas do banco devem ter só letras, números, '-' e '_', e não podem ser vazias")
    return f"'{value}'"
