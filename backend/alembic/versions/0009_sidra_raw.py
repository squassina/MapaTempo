"""SIDRA: células originais em `raw` e indicadores derivados por SQL.

Os indicadores e a produção agrícola ficam vazios até a próxima coleta do SIDRA, que baixa as tabelas de novo.
"""

from alembic import op
from sqlalchemy import text

revision = "0009"
down_revision = "0008"

RAW = """
    CREATE TABLE raw.sidra_response (
        raw_record_id uuid PRIMARY KEY REFERENCES app.raw_record,
        table_id text NOT NULL,
        year integer NOT NULL
    );
    CREATE INDEX ON raw.sidra_response (table_id, year);
    -- Um item da resposta, com as chaves da fonte. O item 0 é o cabeçalho.
    CREATE TABLE raw.sidra_cell (
        raw_record_id uuid NOT NULL REFERENCES raw.sidra_response,
        item_index integer NOT NULL,
        "NC" text, "NN" text, "MC" text, "MN" text, "V" text,
        "D1C" text, "D1N" text, "D2C" text, "D2N" text, "D3C" text, "D3N" text, "D4C" text, "D4N" text,
        PRIMARY KEY (raw_record_id, item_index)
    );
"""

RULES = """
    -- O que cada variável pedida significa. `measure` vale só para a produção agrícola.
    CREATE TABLE app.sidra_variable (
        code text PRIMARY KEY,
        table_id text NOT NULL,
        position integer NOT NULL,
        indicator text CHECK (indicator IN ('population', 'gdp', 'value_added')),
        activity_id text REFERENCES app.economic_activity,
        measure text CHECK (measure IN ('planted_area', 'harvested_area', 'production', 'production_value')),
        evidence_class app.evidence_class NOT NULL,
        CHECK ((indicator IS NULL) <> (measure IS NULL)),
        CHECK ((indicator = 'value_added') = (activity_id IS NOT NULL))
    );
    INSERT INTO app.sidra_variable VALUES
        ('9324', '6579', 1, 'population', NULL, NULL, 'estimated'),
        ('37', '5938', 1, 'gdp', NULL, NULL, 'observed'),
        ('8331', '5457', 1, NULL, NULL, 'planted_area', 'observed'),
        ('216', '5457', 2, NULL, NULL, 'harvested_area', 'observed'),
        ('214', '5457', 3, NULL, NULL, 'production', 'observed'),
        ('215', '5457', 4, NULL, NULL, 'production_value', 'observed');
    INSERT INTO app.sidra_variable
        SELECT sidra_variable, '5938', 1 + row_number() OVER (ORDER BY id), 'value_added', id, NULL, 'observed'
        FROM app.economic_activity;

    -- No SIDRA, '-' é zero de verdade; os outros símbolos são ausência.
    CREATE TABLE app.sidra_symbol (symbol text PRIMARY KEY, value numeric, status app.value_status NOT NULL);
    INSERT INTO app.sidra_symbol VALUES
        ('-', 0, 'reported'), ('...', NULL, 'not_available'), ('..', NULL, 'not_applicable'), ('X', NULL, 'suppressed');
    REVOKE INSERT, UPDATE, DELETE ON app.sidra_variable, app.sidra_symbol FROM app_rw;
"""

# A coleta mais recente de cada tabela e ano. Uma tabela grande vem em várias respostas da mesma execução.
VALUE = """
    CREATE VIEW app.sidra_current AS
    SELECT r.raw_record_id, r.table_id, r.year, p.ingestion_run_id, p.source_updated_at, p.retrieved_at
    FROM raw.sidra_response r JOIN app.raw_record p ON p.id = r.raw_record_id
    WHERE p.ingestion_run_id = (
        SELECT p2.ingestion_run_id FROM raw.sidra_response r2 JOIN app.raw_record p2 ON p2.id = r2.raw_record_id
        WHERE r2.table_id = r.table_id AND r2.year = r.year ORDER BY p2.retrieved_at DESC LIMIT 1);

    -- `status` nulo indica um valor que não é número nem símbolo conhecido.
    CREATE VIEW app.sidra_value AS
    SELECT r.*, c.item_index, format('$[%s].V', c.item_index) AS raw_locator, c."D1C" AS ibge_code, c."V" AS content,
        nullif(c."MN", '') AS unit, c."D4C" AS crop_id, v.code, v.position, v.indicator, v.activity_id, v.measure,
        v.evidence_class, CASE WHEN s.symbol IS NULL THEN app.try_numeric(c."V") ELSE s.value END AS value,
        CASE WHEN s.symbol IS NOT NULL THEN s.status
            WHEN app.try_numeric(c."V") IS NOT NULL THEN 'reported'::app.value_status END AS status
    FROM app.sidra_current r JOIN raw.sidra_cell c USING (raw_record_id)
    JOIN app.sidra_variable v ON v.code = c."D2C" AND v.table_id = r.table_id
    LEFT JOIN app.sidra_symbol s ON s.symbol = c."V"
    WHERE c.item_index > 0
"""

PROVENANCE = """'sidra'::text AS source_id, NULL::text AS external_id, {0}raw_record_id, {0}ingestion_run_id,
        {0}source_updated_at, {0}retrieved_at, 'ok'::app.quality_status AS quality_status"""

# Uma variável sem nenhum valor em um ano ainda não foi publicada, e o ano não conta para ela.
INDICATOR = f"""
    CREATE MATERIALIZED VIEW app.municipal_indicator AS
    WITH marked AS (
        SELECT v.*, bool_or(v.status = 'reported') OVER w AS is_published, max(v.unit) OVER w AS group_unit
        FROM app.sidra_value v WHERE v.indicator IS NOT NULL
        WINDOW w AS (PARTITION BY v.code, v.year)
    )
    SELECT md5(concat_ws('/', 'sidra', m.code, m.ibge_code, m.year))::uuid AS id, {PROVENANCE.format("m.")},
        m.raw_locator, m.evidence_class, m.ibge_code, m.indicator, m.activity_id, m.year,
        m.value::numeric(20,2) AS value, m.status AS value_status, coalesce(m.group_unit, 'não informada') AS unit
    FROM marked m JOIN app.territory t USING (ibge_code)
    WHERE m.is_published AND m.status IS NOT NULL
"""

CROP = """
    CREATE MATERIALIZED VIEW app.crop AS
    SELECT DISTINCT ON (c."D4C") c."D4C" AS id, rtrim(c."D4N", '* ') AS name
    FROM app.sidra_current r JOIN raw.sidra_cell c USING (raw_record_id)
    WHERE r.table_id = '5457' AND c.item_index > 0 AND c."D4C" <> '0'
    ORDER BY c."D4C", r.year DESC
"""

# A categoria 0 é o total. Só entram culturas com alguma medida positiva: as demais são combinações vazias.
CROP_MEASURES = ",\n        ".join(
    f"""(max(v.value) FILTER (WHERE v.measure = '{measure}'))::numeric(20,2) AS {column},
        coalesce(max(v.status) FILTER (WHERE v.measure = '{measure}'), 'not_available') AS {measure}_status"""
    for measure, column in (
        ("planted_area", "planted_area_ha"),
        ("harvested_area", "harvested_area_ha"),
        ("production", "production"),
        ("production_value", "production_value_brl_thousand"),
    )
)
PRODUCTION = f"""
    CREATE MATERIALIZED VIEW app.agricultural_production AS
    SELECT md5(concat_ws('/', 'sidra', v.ibge_code, v.crop_id, v.year))::uuid AS id, {PROVENANCE.format("v.")},
        string_agg(v.raw_locator, ', ' ORDER BY v.position) AS raw_locator,
        'observed'::app.evidence_class AS evidence_class, v.ibge_code, v.crop_id, v.year,
        {CROP_MEASURES},
        coalesce(max(v.unit) FILTER (WHERE v.measure = 'production'), 'não informada') AS production_unit
    FROM app.sidra_value v JOIN app.territory t USING (ibge_code)
    WHERE v.measure IS NOT NULL AND v.crop_id <> '0' AND v.status IS NOT NULL
    GROUP BY v.ibge_code, v.crop_id, v.year, v.raw_record_id, v.ingestion_run_id, v.source_updated_at, v.retrieved_at
    HAVING max(v.value) > 0
"""

ISSUE = """
    CREATE VIEW app.sidra_issue AS
    SELECT raw_record_id, raw_locator, 'unknown_symbol' AS rule, 'error' AS severity,
        format('Tabela %s, variável %s, município %s, %s: valor desconhecido "%s"', table_id, code, ibge_code, year,
            content) AS detail
    FROM app.sidra_value WHERE status IS NULL
    UNION ALL
    SELECT DISTINCT r.raw_record_id, NULL, 'unknown_municipality', 'error',
        format('Tabela %s, %s: município %s', r.table_id, r.year, c."D1C")
    FROM app.sidra_current r JOIN raw.sidra_cell c USING (raw_record_id)
    WHERE c.item_index > 0 AND NOT EXISTS (SELECT FROM app.territory t WHERE t.ibge_code = c."D1C")
"""

GRAPH_VIEWS = ("crop", "exposed_to", "produces")


def upgrade() -> None:
    connection = op.get_bind()

    def run(statement: str) -> None:
        connection.exec_driver_sql(statement.replace("%", "%%"))

    run(RAW)
    run(RULES)
    graph = {name: connection.scalar(text(f"SELECT pg_get_viewdef('graph.{name}')")) for name in GRAPH_VIEWS}
    for name in GRAPH_VIEWS:
        run(f"DROP VIEW graph.{name}")
    run("DROP TABLE app.agricultural_production, app.municipal_indicator, app.crop")
    run("ALTER TABLE app.economic_activity DROP COLUMN sidra_variable")
    for statement in (VALUE, INDICATOR, CROP, PRODUCTION, ISSUE):
        run(statement)
    run("CREATE INDEX ON app.municipal_indicator (ibge_code, indicator, year)")
    run("CREATE INDEX ON app.agricultural_production (ibge_code, year)")
    run("CREATE INDEX ON app.agricultural_production (crop_id)")
    for name in ("crop", "municipal_indicator", "agricultural_production"):
        run(f"CREATE UNIQUE INDEX ON app.{name} (id)")
        run(f"GRANT SELECT, MAINTAIN ON app.{name} TO app_rw")
    for name, definition in graph.items():
        run(f"CREATE VIEW graph.{name} AS {definition}")
        run(f"GRANT SELECT ON graph.{name} TO puppygraph_ro")
    run("UPDATE app.ingestion_run SET watermark = NULL WHERE source_id = 'sidra'")


def downgrade() -> None:
    raise NotImplementedError("Restaure um backup para voltar ao modelo anterior")
