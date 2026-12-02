"""Atlas: planilha original em `raw` e regras de interpretação em SQL.

Os desastres, danos e prejuízos deixam de ser gravados pelo conector e passam a ser derivados de `raw`. Os arquivos
originais continuam guardados, e a próxima coleta do Atlas preenche as tabelas novas.
"""

from alembic import op
from sqlalchemy import text

revision = "0006"
down_revision = "0005"

# Cabeçalho da planilha, com os nomes da fonte.
COLUMNS = [
    "Protocolo_S2iD",
    "Nome_Municipio",
    "Sigla_UF",
    "regiao",
    "Data_Registro",
    "Data_Evento",
    "Cod_Cobrade",
    "tipologia",
    "descricao_tipologia",
    "grupo_de_desastre",
    "Cod_IBGE_Mun",
    "Setores Censitários",
    "Status",
    "DH_Descricao",
    "DH_MORTOS",
    "DH_FERIDOS",
    "DH_ENFERMOS",
    "DH_DESABRIGADOS",
    "DH_DESALOJADOS",
    "DH_DESAPARECIDOS",
    "DH_AFETADOS_SECA_ESTIAGEM",
    "DH_total_danos_humanos_diretos",
    "DH_OUTROS AFETADOS",
    "DM_Descricao",
    "DM_Uni Habita Danificadas",
    "DM_Uni Habita Destruidas",
    "DM_Uni Habita Valor",
    "DM_Inst Saúde Danificadas",
    "DM_Inst Saúde Destruidas",
    "DM_Inst Saúde Valor",
    "DM_Inst Ensino Danificadas",
    "DM_Inst Ensino Destruidas",
    "DM_Inst Ensino Valor",
    "DM_Inst Serviços Danificadas",
    "DM_Inst Serviços Destruidas",
    "DM_Inst Serviços Valor",
    "DM_Inst Comuni Danificadas",
    "DM_Inst Comuni Destruidas",
    "DM_Inst Comuni Valor",
    "DM_Obras de Infra Danificadas",
    "DM_Obras de Infra Destruidas",
    "DM_Obras de Infra Valor",
    "DM_total_danos_materiais",
    "DA_Descricao",
    "DA_Polui/cont da água",
    "DA_Polui/cont do ar",
    "DA_Polui/cont do solo",
    "DA_Dimi/exauri hídrico",
    "DA_Incêndi parques/APA's/APP's",
    "PEPL_Descricao",
    "PEPL_Assis_méd e emergên(R$)",
    "PEPL_Abast de água pot(R$)",
    "PEPL_sist de esgotos sanit(R$)",
    "PEPL_Sis limp e rec lixo (R$)",
    "PEPL_Sis cont pragas (R$)",
    "PEPL_distrib energia (R$)",
    "PEPL_Telecomunicações (R$)",
    "PEPL_Tran loc/reg/l_curso (R$)",
    "PEPL_Distrib combustíveis(R$)",
    "PEPL_Segurança pública (R$)",
    "PEPL_Ensino (R$)",
    "PEPL_total_publico",
    "PEPR_Descricao",
    "PEPR_Agricultura (R$)",
    "PEPR_Pecuária (R$)",
    "PEPR_Indústria (R$)",
    "PEPR_Comércio (R$)",
    "PEPR_Serviços (R$)",
    "PEPR_total_privado",
    "PE_PLePR",
]
FACILITIES = {
    "Uni Habita": "Unidades habitacionais",
    "Inst Saúde": "Instalações de saúde",
    "Inst Ensino": "Instalações de ensino",
    "Inst Serviços": "Instalações de serviços",
    "Inst Comuni": "Instalações comunitárias",
    "Obras de Infra": "Obras de infraestrutura",
}
HUMAN, MATERIAL = "DH_total_danos_humanos_diretos", "DM_total_danos_materiais"
PUBLIC, PRIVATE, LOSSES = "PEPL_total_publico", "PEPR_total_privado", "PE_PLePR"


def items() -> list[tuple]:
    """Coluna, fato, categoria, item, medida, unidade, total que a inclui e se ela própria é um total."""
    people = ("count", "pessoas")
    money = ("amount", "BRL")
    rows = [
        (column, "damage", "human", item, *people, HUMAN, False)
        for column, item in (
            ("DH_MORTOS", "Mortos"),
            ("DH_FERIDOS", "Feridos"),
            ("DH_ENFERMOS", "Enfermos"),
            ("DH_DESABRIGADOS", "Desabrigados"),
            ("DH_DESALOJADOS", "Desalojados"),
            ("DH_DESAPARECIDOS", "Desaparecidos"),
            ("DH_AFETADOS_SECA_ESTIAGEM", "Afetados por seca ou estiagem"),
        )
    ]
    rows.append(("DH_OUTROS AFETADOS", "damage", "human", "Outros afetados", *people, None, False))
    for column, name in FACILITIES.items():
        for suffix, label in (("Danificadas", "danificadas"), ("Destruidas", "destruídas")):
            rows.append(
                (f"DM_{column} {suffix}", "damage", "material", f"{name}: {label}", "count", "unidades", None, False)
            )
        rows.append((f"DM_{column} Valor", "damage", "material", f"{name}: valor", *money, MATERIAL, False))
    rows += [
        (column, "damage", "environmental", item, "text", None, None, False)
        for column, item in (
            ("DA_Polui/cont da água", "Poluição ou contaminação da água"),
            ("DA_Polui/cont do ar", "Poluição ou contaminação do ar"),
            ("DA_Polui/cont do solo", "Poluição ou contaminação do solo"),
            ("DA_Dimi/exauri hídrico", "Diminuição ou exaurimento hídrico"),
            ("DA_Incêndi parques/APA's/APP's", "Incêndio em parques, APAs ou APPs"),
        )
    ]
    rows += [
        (column, "loss", "public", sector, *money, PUBLIC, False)
        for column, sector in (
            ("PEPL_Assis_méd e emergên(R$)", "Assistência médica e emergências"),
            ("PEPL_Abast de água pot(R$)", "Abastecimento de água potável"),
            ("PEPL_sist de esgotos sanit(R$)", "Esgoto sanitário"),
            ("PEPL_Sis limp e rec lixo (R$)", "Limpeza urbana e lixo"),
            ("PEPL_Sis cont pragas (R$)", "Controle de pragas"),
            ("PEPL_distrib energia (R$)", "Distribuição de energia"),
            ("PEPL_Telecomunicações (R$)", "Telecomunicações"),
            ("PEPL_Tran loc/reg/l_curso (R$)", "Transportes"),
            ("PEPL_Distrib combustíveis(R$)", "Distribuição de combustíveis"),
            ("PEPL_Segurança pública (R$)", "Segurança pública"),
            ("PEPL_Ensino (R$)", "Ensino"),
        )
    ]
    rows += [
        (column, "loss", "private", sector, *money, PRIVATE, False)
        for column, sector in (
            ("PEPR_Agricultura (R$)", "Agricultura"),
            ("PEPR_Pecuária (R$)", "Pecuária"),
            ("PEPR_Indústria (R$)", "Indústria"),
            ("PEPR_Comércio (R$)", "Comércio"),
            ("PEPR_Serviços (R$)", "Serviços"),
        )
    ]
    # Um total só vira fato quando nenhuma parte foi informada. PE_PLePR nunca vira: só confere os outros dois.
    rows += [
        (HUMAN, "damage", "human", "unspecified", *people, None, True),
        (MATERIAL, "damage", "material", "unspecified", *money, None, True),
        (PUBLIC, "loss", "public", "unspecified", *money, LOSSES, True),
        (PRIVATE, "loss", "private", "unspecified", *money, LOSSES, True),
        (LOSSES, None, None, "unspecified", *money, None, True),
    ]
    return rows


RAW = """
    CREATE SCHEMA raw;
    GRANT USAGE ON SCHEMA raw TO app_rw;
    ALTER DEFAULT PRIVILEGES IN SCHEMA raw GRANT SELECT, INSERT ON TABLES TO app_rw;

    CREATE TABLE raw.atlas_release (
        raw_record_id uuid PRIMARY KEY REFERENCES app.raw_record,
        sha256 text NOT NULL UNIQUE,
        -- Letra de cada coluna na planilha original, para localizar a célula.
        column_letters jsonb NOT NULL
    );
    -- Planilha 'Cálculo Correção', que não tem cabeçalho fixo: as colunas são as letras.
    CREATE TABLE raw.atlas_correction (
        raw_record_id uuid NOT NULL REFERENCES raw.atlas_release,
        row_number integer NOT NULL,
        "A" text, "B" text, "C" text, "D" text, "E" text,
        PRIMARY KEY (raw_record_id, row_number)
    );
"""

FUNCTIONS = """
    CREATE FUNCTION app.try_numeric(value text) RETURNS numeric LANGUAGE sql STABLE
        RETURN CASE WHEN pg_input_is_valid(value, 'numeric') THEN value::numeric END;
    CREATE FUNCTION app.try_date(value text) RETURNS date LANGUAGE sql STABLE
        RETURN CASE WHEN pg_input_is_valid(value, 'timestamp') THEN value::timestamp::date END;
    -- '_x000D_' é como o Excel grava um retorno de carro.
    CREATE FUNCTION app.clean_text(value text) RETURNS text LANGUAGE sql IMMUTABLE
        RETURN nullif(btrim(replace(value, '_x000D_', ''), E' \\t\\r\\n'), '');
"""

# Fatores de correção por ano do evento. A data-base é a do mês com fator 1, e não a do cabeçalho, que está errado.
FACTOR = """
    CREATE VIEW app.atlas_factor AS
    WITH base AS (
        SELECT raw_record_id, min("B") AS month FROM raw.atlas_correction
        WHERE app.try_numeric("E") = 1 AND "B" ~ '^[0-9]{2}/[0-9]{4}$'
        GROUP BY raw_record_id HAVING count(*) = 1
    )
    SELECT c.raw_record_id, app.try_numeric(c."C")::integer AS year, app.try_numeric(c."E") AS factor,
        make_date(right(b.month, 4)::integer, left(b.month, 2)::integer, 1) AS price_base
    FROM raw.atlas_correction c JOIN base b USING (raw_record_id)
    WHERE app.try_numeric(c."C") IS NOT NULL AND app.try_numeric(c."E") IS NOT NULL
"""

# O que torna um registro utilizável. O município precisa existir em app.territory.
VALID = """
    CREATE VIEW app.atlas_sp_row AS
    SELECT o."Protocolo_S2iD" AS protocol, o.raw_record_id, o.row_number,
        o."Status" IN ('Registro', 'Reconhecido') AND app.try_date(o."Data_Evento") IS NOT NULL
            AND app.try_date(o."Data_Registro") IS NOT NULL AND t.ibge_code IS NOT NULL AS is_valid
    FROM raw.atlas_original o LEFT JOIN app.territory t ON t.ibge_code = o."Cod_IBGE_Mun"
    WHERE o."Sigla_UF" = 'SP'
"""

# A versão utilizável mais recente de cada protocolo: um registro retirado ou estragado na fonte mantém a anterior.
SOURCE_ROW = """
    CREATE VIEW app.atlas_source_row AS
    SELECT DISTINCT ON (v.protocol) v.protocol, v.raw_record_id, v.row_number, r.column_letters,
        p.ingestion_run_id, p.source_updated_at, p.retrieved_at, to_jsonb(o) AS original, to_jsonb(c) AS corrected
    FROM app.atlas_sp_row v
    JOIN raw.atlas_original o USING (raw_record_id, row_number)
    JOIN raw.atlas_release r USING (raw_record_id)
    JOIN app.raw_record p ON p.id = v.raw_record_id
    LEFT JOIN raw.atlas_corrected c
        ON c.raw_record_id = v.raw_record_id AND c."Protocolo_S2iD" = v.protocol
    WHERE v.is_valid
    ORDER BY v.protocol, p.retrieved_at DESC
"""

DISASTER = """
    CREATE MATERIALIZED VIEW app.disaster_record AS
    SELECT md5('atlas/' || s.protocol)::uuid AS id, 'atlas'::text AS source_id, s.protocol AS external_id,
        s.raw_record_id,
        'Atlas Valores Originais!' || (s.column_letters ->> 'Protocolo_S2iD') || s.row_number AS raw_locator,
        s.ingestion_run_id, s.source_updated_at, s.retrieved_at,
        (CASE s.original ->> 'Status' WHEN 'Reconhecido' THEN 'recognized' ELSE 'declared' END)::app.evidence_class
            AS evidence_class,
        'ok'::app.quality_status AS quality_status,
        s.original ->> 'Cod_IBGE_Mun' AS ibge_code, s.original ->> 'Cod_Cobrade' AS cobrade,
        s.original ->> 'descricao_tipologia' AS typology,
        s.original ->> 'grupo_de_desastre' AS disaster_group,
        app.try_date(s.original ->> 'Data_Evento') AS started_on,
        app.try_date(s.original ->> 'Data_Registro') AS registered_on,
        NULL::date AS ended_on,
        CASE s.original ->> 'Status' WHEN 'Reconhecido' THEN 'recognized' ELSE 'registered' END AS recognition_status,
        app.clean_text(s.original ->> 'DH_Descricao') AS human_description,
        app.clean_text(s.original ->> 'DM_Descricao') AS material_description,
        app.clean_text(s.original ->> 'DA_Descricao') AS environmental_description,
        app.clean_text(s.original ->> 'PEPL_Descricao') AS public_loss_description,
        app.clean_text(s.original ->> 'PEPR_Descricao') AS private_loss_description
    FROM app.atlas_source_row s
"""

# Uma linha por desastre e coluna mapeada, ainda com zeros e totais.
VALUE = """
    CREATE VIEW app.atlas_value AS
    WITH cell AS MATERIALIZED (
        SELECT d.id AS disaster_id, d.external_id AS protocol, d.started_on, s.raw_record_id, s.ingestion_run_id,
            s.source_updated_at, s.retrieved_at, s.original, s.corrected, s.column_letters, s.row_number
        FROM app.atlas_source_row s JOIN app.disaster_record d ON d.external_id = s.protocol
    ), value AS MATERIALIZED (
        SELECT c.disaster_id, c.protocol, c.raw_record_id, c.ingestion_run_id, c.source_updated_at, c.retrieved_at,
            'Atlas Valores Originais!' || (c.column_letters ->> i.column_name) || c.row_number AS raw_locator,
            i.*, app.clean_text(c.original ->> i.column_name) AS content,
            round(app.try_numeric(c.original ->> i.column_name), 2) AS amount,
            CASE WHEN f.factor <> 0 AND i.measure = 'amount'
                THEN nullif(round(app.try_numeric(c.corrected ->> i.column_name), 2), 0) END AS amount_corrected,
            f.price_base
        FROM cell c CROSS JOIN app.atlas_item i
        LEFT JOIN app.atlas_factor f
            ON f.raw_record_id = c.raw_record_id AND f.year = extract(year FROM c.started_on)
    ), part AS (
        SELECT disaster_id, total_column, sum(coalesce(amount, 0)) AS amount FROM value
        WHERE total_column IS NOT NULL GROUP BY disaster_id, total_column
    )
    SELECT v.*, CASE WHEN v.is_total THEN coalesce(p.amount, 0) END AS parts_amount
    FROM value v LEFT JOIN part p ON p.disaster_id = v.disaster_id AND p.total_column = v.column_name
"""

# Zero e vazio não viram fato: a fonte não os distingue de ausência.
FACT_COLUMNS = """
    md5('atlas/' || v.protocol || '/' || v.column_name)::uuid AS id, 'atlas'::text AS source_id,
    v.column_name AS external_id, v.raw_record_id, v.raw_locator, v.ingestion_run_id, v.source_updated_at,
    v.retrieved_at, 'declared'::app.evidence_class AS evidence_class, 'ok'::app.quality_status AS quality_status,
    v.disaster_id, v.amount_corrected, CASE WHEN v.amount_corrected IS NOT NULL THEN v.price_base END AS price_base
"""
DAMAGE = f"""
    CREATE MATERIALIZED VIEW app.damage_record AS
    SELECT {FACT_COLUMNS}, v.category, v.item, v.measure, v.unit,
        CASE WHEN v.measure <> 'text' THEN v.amount::numeric(18,2) END AS quantity,
        CASE WHEN v.measure = 'text' THEN v.content END AS text_value
    FROM app.atlas_value v
    WHERE v.fact = 'damage' AND (v.amount > 0 OR (v.measure = 'text' AND v.content IS NOT NULL))
        AND (NOT v.is_total OR v.parts_amount = 0)
"""
LOSS = f"""
    CREATE MATERIALIZED VIEW app.economic_loss AS
    SELECT {FACT_COLUMNS}, v.item AS sector, v.category AS loss_type, v.amount::numeric(18,2) AS amount_nominal,
        'BRL'::text AS currency
    FROM app.atlas_value v
    WHERE v.fact = 'loss' AND v.amount > 0 AND (NOT v.is_total OR v.parts_amount = 0)
"""

ISSUE = """
    CREATE VIEW app.atlas_issue AS
    WITH latest AS (
        SELECT r.raw_record_id FROM raw.atlas_release r JOIN app.raw_record p ON p.id = r.raw_record_id
        ORDER BY p.retrieved_at DESC LIMIT 1
    ), current_row AS MATERIALIZED (
        SELECT s.*, 'Atlas Valores Originais!' || (s.column_letters ->> 'Protocolo_S2iD') || s.row_number AS locator
        FROM app.atlas_source_row s
    ), value AS MATERIALIZED (SELECT * FROM app.atlas_value)
    SELECT o.raw_record_id,
        'Atlas Valores Originais!' || (r.column_letters ->> 'Protocolo_S2iD') || o.row_number AS raw_locator,
        'invalid_row' AS rule, 'error' AS severity,
        format('%s, município %s, status %s, evento %s, registro %s', v.protocol, o."Cod_IBGE_Mun", o."Status",
            o."Data_Evento", o."Data_Registro") AS detail
    FROM app.atlas_sp_row v JOIN latest USING (raw_record_id) JOIN raw.atlas_release r USING (raw_record_id)
    JOIN raw.atlas_original o USING (raw_record_id, row_number)
    WHERE v.is_valid IS NOT TRUE
    UNION ALL
    SELECT raw_record_id, raw_locator, 'registered_before_event', 'warning', external_id
    FROM app.disaster_record WHERE registered_on < started_on
    UNION ALL
    SELECT raw_record_id, locator, 'missing_in_release', 'warning', protocol || ' não está mais no arquivo publicado'
    FROM current_row s WHERE NOT EXISTS (
        SELECT FROM app.atlas_sp_row v JOIN latest USING (raw_record_id) WHERE v.protocol = s.protocol)
    UNION ALL
    SELECT raw_record_id, locator, 'missing_corrected', 'warning', protocol || ' não está na planilha de corrigidos'
    FROM current_row WHERE corrected IS NULL
    UNION ALL
    SELECT raw_record_id, raw_locator, 'negative_value', 'warning',
        format('%s, %s: valor negativo ignorado: %s', protocol, column_name, amount)
    FROM value WHERE measure <> 'text' AND amount < 0
    UNION ALL
    SELECT raw_record_id, raw_locator, 'invalid_number', 'warning',
        format('%s, %s: não é número: %s', protocol, column_name, content)
    FROM value WHERE measure <> 'text' AND content IS NOT NULL AND amount IS NULL
    UNION ALL
    SELECT raw_record_id, raw_locator, 'total_mismatch', 'warning',
        format('%s, %s: total %s difere da soma das partes %s', protocol, column_name, amount, parts_amount)
    FROM value WHERE is_total AND abs(coalesce(amount, 0) - parts_amount) > 1
        AND NOT (fact IS NOT NULL AND amount > 0 AND parts_amount = 0)
    UNION ALL
    SELECT l.raw_record_id, NULL, 'price_base_missing', 'error', 'A planilha de correção não tem um único fator 1'
    FROM latest l WHERE NOT EXISTS (SELECT FROM app.atlas_factor f WHERE f.raw_record_id = l.raw_record_id)
    UNION ALL
    SELECT DISTINCT l.raw_record_id, NULL, 'price_base_label', 'warning',
        format('O cabeçalho diz "%s", mas o fator 1 está em %s', c."E", to_char(f.price_base, 'MM/YYYY'))
    FROM latest l JOIN raw.atlas_correction c USING (raw_record_id) JOIN app.atlas_factor f USING (raw_record_id)
    WHERE c."E" ILIKE '%fator%' AND position(extract(year FROM f.price_base)::text IN c."E") = 0
"""

DERIVED = ("disaster_record", "damage_record", "economic_loss")
GRAPH_VIEWS = ("disaster", "damage", "economic_loss")


def upgrade() -> None:
    connection = op.get_bind()

    def run(statement: str) -> None:
        connection.exec_driver_sql(statement.replace("%", "%%"))

    run(RAW)
    columns = ",\n".join(f'"{name}" text' for name in COLUMNS)
    for table in ("atlas_original", "atlas_corrected"):
        run(f"""
            CREATE TABLE raw.{table} (
                raw_record_id uuid NOT NULL REFERENCES raw.atlas_release,
                row_number integer NOT NULL,
                {columns},
                PRIMARY KEY (raw_record_id, row_number),
                UNIQUE (raw_record_id, "Protocolo_S2iD")
            )""")
    run("""CREATE INDEX ON raw.atlas_original ("Protocolo_S2iD") WHERE "Sigla_UF" = 'SP'""")

    run("""
        CREATE TABLE app.atlas_item (
            column_name text PRIMARY KEY,
            fact text CHECK (fact IN ('damage', 'loss')),
            category text,
            item text NOT NULL,
            measure text NOT NULL CHECK (measure IN ('count', 'amount', 'text')),
            unit text,
            total_column text REFERENCES app.atlas_item DEFERRABLE INITIALLY DEFERRED,
            is_total boolean NOT NULL
        )""")
    connection.execute(
        text("INSERT INTO app.atlas_item VALUES (:a, :b, :c, :d, :e, :f, :g, :h)"),
        [dict(zip("abcdefgh", row, strict=True)) for row in items()],
    )
    run("REVOKE INSERT, UPDATE, DELETE ON app.atlas_item FROM app_rw")

    graph = {name: connection.scalar(text(f"SELECT pg_get_viewdef('graph.{name}')")) for name in GRAPH_VIEWS}
    for name in GRAPH_VIEWS:
        run(f"DROP VIEW graph.{name}")
    run("DROP TABLE app.economic_loss, app.damage_record, app.disaster_record")

    for statement in (FUNCTIONS, FACTOR, VALID, SOURCE_ROW, DISASTER, VALUE, DAMAGE, LOSS, ISSUE):
        run(statement)
    run("CREATE UNIQUE INDEX ON app.disaster_record (external_id)")
    run("CREATE INDEX ON app.disaster_record (ibge_code, started_on)")
    run("CREATE INDEX ON app.disaster_record (started_on, id)")
    run("CREATE INDEX ON app.damage_record (disaster_id)")
    run("CREATE INDEX ON app.economic_loss (disaster_id)")
    for name in DERIVED:
        run(f"CREATE UNIQUE INDEX ON app.{name} (id)")
        run(f"GRANT SELECT, MAINTAIN ON app.{name} TO app_rw")
    for name, definition in graph.items():
        run(f"CREATE VIEW graph.{name} AS {definition}")
        run(f"GRANT SELECT ON graph.{name} TO puppygraph_ro")
    # Sem isto, o conector acharia que o arquivo atual já foi carregado.
    run("UPDATE app.ingestion_run SET watermark = NULL WHERE source_id = 'atlas'")


def downgrade() -> None:
    raise NotImplementedError("Restaure um backup para voltar ao modelo anterior")
