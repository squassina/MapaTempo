"""Open-Meteo: resposta original em `raw` e abertura em dias e variáveis por SQL.

As observações já gravadas são apagadas e precisam ser coletadas de novo: elas não têm a resposta em `raw`.
"""

from alembic import op

revision = "0007"
down_revision = "0006"

RAW = """
    -- Um local de uma resposta, como a API devolveu. As três primeiras colunas depois da chave descrevem o pedido.
    CREATE TABLE raw.open_meteo_daily (
        raw_record_id uuid NOT NULL REFERENCES app.raw_record,
        location_index integer NOT NULL,
        ibge_code text NOT NULL,
        requested_on date NOT NULL,
        is_list boolean NOT NULL,
        body jsonb NOT NULL,
        PRIMARY KEY (raw_record_id, location_index)
    );
"""

VARIABLES = """
    CREATE TABLE app.weather_variable (
        name text PRIMARY KEY,
        position integer NOT NULL UNIQUE,
        unit text NOT NULL,
        -- Resolução da grade de origem: ERA5 para chuva e vento, ERA5-Land para temperatura.
        resolution_km double precision NOT NULL,
        min_value double precision NOT NULL,
        max_value double precision NOT NULL
    );
    INSERT INTO app.weather_variable VALUES
        ('precipitation_sum', 1, 'mm', 25, 0, 2000),
        ('temperature_2m_max', 2, '°C', 11, -30, 60),
        ('temperature_2m_min', 3, '°C', 11, -30, 60),
        ('wind_speed_10m_max', 4, 'km/h', 25, 0, 400),
        ('wind_gusts_10m_max', 5, 'km/h', 25, 0, 400);
    REVOKE INSERT, UPDATE, DELETE ON app.weather_variable FROM app_rw;
"""

# Nulos no fim da série, nos 10 dias anteriores ao pedido, ainda não foram publicados: não são lacuna e ficam de fora.
VALUE = """
    CREATE VIEW app.open_meteo_value AS
    WITH cell AS (
        SELECT r.raw_record_id, r.location_index, r.ibge_code, r.requested_on, r.is_list, r.body,
            v.name AS variable, v.unit, v.resolution_km, v.min_value, v.max_value,
            t.ordinal::integer - 1 AS position, t.day::date AS local_date,
            (r.body -> 'daily' -> v.name ->> (t.ordinal::integer - 1))::double precision AS value
        FROM raw.open_meteo_daily r CROSS JOIN app.weather_variable v
        CROSS JOIN LATERAL jsonb_array_elements_text(r.body -> 'daily' -> 'time') WITH ORDINALITY AS t(day, ordinal)
    ), marked AS (
        SELECT c.*, max(c.position) FILTER (WHERE c.value IS NOT NULL)
            OVER (PARTITION BY c.raw_record_id, c.location_index, c.variable) AS last_known
        FROM cell c
    )
    SELECT md5(concat_ws('/', 'open_meteo', m.ibge_code, m.variable, m.local_date, p.release_version))::uuid AS id,
        m.raw_record_id,
        format('%s.daily.%s[%s]', CASE WHEN m.is_list THEN format('$[%s]', m.location_index) ELSE '$' END,
            m.variable, m.position) AS raw_locator,
        p.ingestion_run_id, p.source_updated_at, p.retrieved_at,
        CASE WHEN m.value NOT BETWEEN m.min_value AND m.max_value THEN 'suspect' ELSE 'ok' END::app.quality_status
            AS quality_status,
        m.ibge_code, m.variable, m.value,
        CASE WHEN m.value IS NULL THEN 'not_available' ELSE 'reported' END::app.value_status AS value_status,
        m.unit, m.local_date::timestamp AT TIME ZONE 'America/Sao_Paulo' AS valid_from,
        (m.local_date + 1)::timestamp AT TIME ZONE 'America/Sao_Paulo' AS valid_to,
        m.local_date, p.release_version AS model, (m.body ->> 'latitude')::double precision AS grid_lat,
        (m.body ->> 'longitude')::double precision AS grid_lon, m.resolution_km
    FROM marked m JOIN app.raw_record p ON p.id = m.raw_record_id
    WHERE m.value IS NOT NULL OR m.position < m.last_known OR m.local_date < m.requested_on - 10
"""

# Com todas as respostas no argumento, reconstrói a tabela inteira. Vale sempre a coleta mais recente de cada dia.
LOAD = """
    CREATE FUNCTION app.load_weather(responses uuid[], OUT row_count bigint, OUT last_day date) LANGUAGE sql
    BEGIN ATOMIC
        WITH loaded AS (
            INSERT INTO app.weather_observation (id, source_id, raw_record_id, raw_locator, ingestion_run_id,
                source_updated_at, retrieved_at, evidence_class, quality_status, ibge_code, variable, value,
                value_status, unit, valid_from, valid_to, local_date, model, grid_lat, grid_lon, resolution_km)
            SELECT DISTINCT ON (ibge_code, variable, local_date, model) id, 'open_meteo', raw_record_id, raw_locator,
                ingestion_run_id, source_updated_at, retrieved_at, 'estimated', quality_status, ibge_code, variable,
                value, value_status, unit, valid_from, valid_to, local_date, model, grid_lat, grid_lon, resolution_km
            FROM app.open_meteo_value WHERE raw_record_id = ANY (responses)
            ORDER BY ibge_code, variable, local_date, model, retrieved_at DESC
            ON CONFLICT ON CONSTRAINT weather_observation_key DO UPDATE SET
                raw_record_id = EXCLUDED.raw_record_id, raw_locator = EXCLUDED.raw_locator,
                ingestion_run_id = EXCLUDED.ingestion_run_id, source_updated_at = EXCLUDED.source_updated_at,
                retrieved_at = EXCLUDED.retrieved_at, quality_status = EXCLUDED.quality_status,
                value = EXCLUDED.value, value_status = EXCLUDED.value_status, unit = EXCLUDED.unit,
                valid_from = EXCLUDED.valid_from, valid_to = EXCLUDED.valid_to, grid_lat = EXCLUDED.grid_lat,
                grid_lon = EXCLUDED.grid_lon, resolution_km = EXCLUDED.resolution_km, updated_at = now()
            RETURNING local_date
        )
        SELECT count(*), max(local_date) FROM loaded;
    END;

    CREATE FUNCTION app.rebuild_weather(OUT row_count bigint, OUT last_day date) LANGUAGE plpgsql AS $$
    BEGIN
        TRUNCATE app.weather_observation;
        SELECT l.row_count, l.last_day INTO row_count, last_day
        FROM app.load_weather(ARRAY(SELECT DISTINCT raw_record_id FROM raw.open_meteo_daily)) l;
    END $$;
"""

ISSUE = """
    CREATE VIEW app.open_meteo_issue AS
    SELECT raw_record_id, raw_locator, 'implausible_value' AS rule, 'warning' AS severity,
        format('%s, %s, %s: %s', ibge_code, local_date, variable, value) AS detail
    FROM app.open_meteo_value WHERE quality_status = 'suspect'
"""


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("TRUNCATE app.weather_observation")
    connection.exec_driver_sql("UPDATE app.ingestion_run SET watermark = NULL WHERE source_id = 'open_meteo'")
    connection.exec_driver_sql(
        "UPDATE app.source SET coverage_start = NULL, coverage_end = NULL WHERE id = 'open_meteo'"
    )
    # A aplicação só faz consultas curtas, e compilar cada uma custava 0,9 s por lote contra 0,02 s de execução.
    connection.exec_driver_sql("ALTER ROLE app_rw SET jit = off")
    for statement in (RAW, VARIABLES, VALUE, LOAD, ISSUE):
        connection.exec_driver_sql(statement.replace("%", "%%"))


def downgrade() -> None:
    raise NotImplementedError("Restaure um backup para voltar ao modelo anterior")
