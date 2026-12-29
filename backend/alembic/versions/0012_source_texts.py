"""Licença, atribuição e limitações das fontes, conferidas nos termos publicados."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"

SOURCES = [
    {
        "id": "ibge",
        "name": "IBGE: localidades e malhas",
        "url": "https://servicodados.ibge.gov.br/api/docs/",
        "license": "Instituto Brasileiro de Geografia e Estatística (IBGE). Disponibilização regida pela LAI, "
        "pelo Decreto nº 8.777/2016 e pela Lei nº 5.534/1968.",
        "attribution": "Instituto Brasileiro de Geografia e Estatística (IBGE)",
        "limitations": "Malha de qualidade intermediária, adequada a mapas estaduais e não a limites de precisão.",
    },
    {
        "id": "sidra",
        "name": "IBGE: SIDRA",
        "url": "https://apisidra.ibge.gov.br/",
        "license": "Não há licença nominal anexada. Disponibilização regida pela Lei nº 12.527/2011, "
        "pelo Decreto nº 8.777/2016 e pela Lei nº 5.534/1968.",
        "attribution": "Instituto Brasileiro de Geografia e Estatística (IBGE) — SIDRA",
        "limitations": "Cada indicador tem seu próprio ano de referência. "
        "Valores municipais não descrevem áreas menores.",
    },
    {
        "id": "atlas",
        "name": "Atlas Digital de Desastres no Brasil",
        "url": "https://atlasdigital.mdr.gov.br/paginas/institucional.xhtml",
        "license": "É permitida a reprodução total ou parcial dos dados desta plataforma, desde que citada a fonte.",
        "attribution": "Atlas Digital de Desastres no Brasil — SEDEC/MIDR e CEPED/UFSC.",
        "limitations": "Registros preenchidos pelos entes federados e sujeitos a erro. Desastres cobrem 1991–2025; "
        "danos e prejuízos monetários cobrem 1995–2022. A fonte não informa a data de término, "
        "e zero não distingue ausência de dano de valor não informado.",
    },
    {
        "id": "inmet",
        "name": "INMET: dados meteorológicos e avisos",
        "url": "https://portal.inmet.gov.br/",
        "license": "Não há licença nominal anexada. Publicação integrada ao Plano de Dados Abertos do MAPA "
        "sob o Decreto nº 8.777/2016.",
        "attribution": "Instituto Nacional de Meteorologia (INMET) / Ministério da Agricultura e Pecuária (MAPA)",
        "limitations": "Estações automáticas fornecem dados brutos sem consistência ou validação. "
        "Registros seguem horário UTC. A fonte só publica avisos vigentes. Não há histórico anterior ao início "
        "da coleta, e avisos emitidos durante falhas de coleta podem faltar.",
    },
]


def upgrade() -> None:
    statement = sa.text(
        "UPDATE app.source SET name = :name, url = :url, license = :license, attribution = :attribution, "
        "limitations = :limitations WHERE id = :id"
    )
    for source in SOURCES:
        op.execute(statement.bindparams(**source))


def downgrade() -> None:
    """Só textos: a versão anterior do esquema funciona com os novos."""
