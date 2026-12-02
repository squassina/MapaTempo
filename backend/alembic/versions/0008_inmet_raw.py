"""INMET: avisos do país inteiro em `raw` e interpretação por SQL.

Os avisos já gravados são apagados e voltam na próxima coleta, a partir das respostas guardadas em arquivo.
"""

from alembic import op

revision = "0008"
down_revision = "0007"

RAW = """
    -- Respostas já lidas. As que faltam aqui são lidas do arquivo na próxima coleta.
    CREATE TABLE raw.inmet_response (raw_record_id uuid PRIMARY KEY REFERENCES app.raw_record);

    -- Cada versão distinta de um aviso, como a API devolveu. A mesma versão se repete em muitas coletas.
    CREATE TABLE raw.inmet_alert (
        alert_id text NOT NULL,
        body_md5 text NOT NULL,
        body jsonb NOT NULL,
        PRIMARY KEY (alert_id, body_md5)
    );
    -- Onde cada versão apareceu: a chave da resposta ('hoje', 'futuro') e a posição.
    CREATE TABLE raw.inmet_sighting (
        raw_record_id uuid NOT NULL REFERENCES raw.inmet_response,
        source_key text NOT NULL,
        source_index integer NOT NULL,
        alert_id text NOT NULL,
        body_md5 text NOT NULL,
        PRIMARY KEY (raw_record_id, source_key, source_index),
        FOREIGN KEY (alert_id, body_md5) REFERENCES raw.inmet_alert
    );
"""

FUNCTIONS = """
    -- A fonte não informa o fuso. Suposição a confirmar com o INMET (spike S2). O PostgreSQL já aceita 24:00.
    CREATE FUNCTION app.inmet_time(value text) RETURNS timestamptz LANGUAGE sql STABLE
        RETURN CASE WHEN value ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}'
                AND pg_input_is_valid(value, 'timestamp')
            THEN value::timestamp AT TIME ZONE 'America/Sao_Paulo' END;

    CREATE FUNCTION app.json_texts(value jsonb) RETURNS text[] LANGUAGE sql IMMUTABLE
        RETURN CASE jsonb_typeof(value)
            WHEN 'array' THEN ARRAY(SELECT jsonb_array_elements_text(value))
            WHEN 'string' THEN ARRAY[value #>> '{}']
            ELSE '{}'::text[] END;

    -- Nulo para GeoJSON ilegível ou geometria inválida.
    CREATE FUNCTION app.try_geojson(value text) RETURNS public.geometry LANGUAGE plpgsql IMMUTABLE AS $$
    DECLARE shape public.geometry;
    BEGIN
        shape := public.ST_SetSRID(public.ST_GeomFromGeoJSON(value), 4326);
        RETURN CASE WHEN public.ST_IsValid(shape) THEN shape END;
    EXCEPTION WHEN OTHERS THEN
        RETURN NULL;
    END $$;
"""

# Só avisos que citam algum município de app.territory, pelos códigos IBGE da fonte e não por interseção espacial.
VALUE = """
    CREATE VIEW app.inmet_value AS
    SELECT md5('inmet/' || s.alert_id)::uuid AS id, s.alert_id AS external_id, s.raw_record_id,
        format('$.%s[%s]', s.source_key, s.source_index) AS raw_locator, s.source_key, s.source_index,
        p.ingestion_run_id, p.source_updated_at, p.retrieved_at,
        a.body ->> 'descricao' AS event, a.body ->> 'severidade' AS severity,
        app.json_texts(a.body -> 'riscos') AS risks, app.json_texts(a.body -> 'instrucoes') AS instructions,
        app.inmet_time(a.body ->> 'inicio') AS valid_from, app.inmet_time(a.body ->> 'fim') AS valid_to,
        a.body ->> 'inicio' AS start_text, a.body ->> 'fim' AS end_text, a.body ->> 'poligono' AS polygon_text,
        coalesce(a.body -> 'encerrado' = 'true', false) AS cancelled, c.ibge_codes
    FROM raw.inmet_sighting s
    JOIN raw.inmet_alert a USING (alert_id, body_md5)
    JOIN app.raw_record p ON p.id = s.raw_record_id
    CROSS JOIN LATERAL (
        SELECT array_agg(DISTINCT t.ibge_code) AS ibge_codes
        FROM regexp_split_to_table(a.body ->> 'geocodes', '[[:space:]]*,[[:space:]]*') AS code
        JOIN app.territory t ON t.ibge_code = btrim(code) AND t.territory_type = 'municipality'
    ) c
    WHERE c.ibge_codes IS NOT NULL
"""

# Com todas as respostas no argumento, reconstrói as tabelas. Vale a coleta mais recente de cada aviso.
LOAD = """
    CREATE FUNCTION app.load_alerts(responses uuid[]) RETURNS bigint LANGUAGE plpgsql AS $$
    DECLARE loaded uuid[];
    BEGIN
        WITH latest AS (
            SELECT DISTINCT ON (external_id) * FROM app.inmet_value
            WHERE raw_record_id = ANY (responses) AND valid_to >= valid_from
            ORDER BY external_id, retrieved_at DESC, source_key DESC, source_index
        ), stored AS (
            INSERT INTO app.weather_alert (id, source_id, external_id, raw_record_id, raw_locator, ingestion_run_id,
                source_updated_at, retrieved_at, evidence_class, event, severity, risks, instructions, valid_from,
                valid_to, geom, cancelled)
            SELECT id, 'inmet', external_id, raw_record_id, raw_locator, ingestion_run_id, source_updated_at,
                retrieved_at, 'alert', event, severity, risks, instructions, valid_from, valid_to,
                app.try_geojson(polygon_text), cancelled
            FROM latest
            ON CONFLICT ON CONSTRAINT weather_alert_key DO UPDATE SET
                raw_record_id = EXCLUDED.raw_record_id, raw_locator = EXCLUDED.raw_locator,
                ingestion_run_id = EXCLUDED.ingestion_run_id, source_updated_at = EXCLUDED.source_updated_at,
                retrieved_at = EXCLUDED.retrieved_at, event = EXCLUDED.event, severity = EXCLUDED.severity,
                risks = EXCLUDED.risks, instructions = EXCLUDED.instructions, valid_from = EXCLUDED.valid_from,
                valid_to = EXCLUDED.valid_to, geom = EXCLUDED.geom, cancelled = EXCLUDED.cancelled,
                updated_at = now()
            RETURNING id
        )
        SELECT array_agg(id) INTO loaded FROM stored;

        DELETE FROM app.alert_territory WHERE alert_id = ANY (loaded);
        INSERT INTO app.alert_territory (alert_id, ibge_code)
        SELECT a.id, unnest(v.ibge_codes) FROM app.weather_alert a
        JOIN app.inmet_value v ON v.raw_record_id = a.raw_record_id AND v.raw_locator = a.raw_locator
        WHERE a.id = ANY (loaded) AND v.raw_record_id = ANY (responses);
        RETURN coalesce(cardinality(loaded), 0);
    END $$;

    CREATE FUNCTION app.rebuild_alerts() RETURNS bigint LANGUAGE plpgsql AS $$
    BEGIN
        TRUNCATE app.weather_alert, app.alert_territory;
        RETURN app.load_alerts(ARRAY(SELECT raw_record_id FROM raw.inmet_response));
    END $$;
"""

ISSUE = """
    CREATE VIEW app.inmet_issue AS
    SELECT raw_record_id, raw_locator, 'invalid_alert' AS rule, 'error' AS severity,
        format('Aviso %s: vigência inválida, de "%s" a "%s"', external_id, start_text, end_text) AS detail
    FROM app.inmet_value WHERE (valid_to >= valid_from) IS NOT TRUE
    UNION ALL
    SELECT raw_record_id, raw_locator, 'invalid_polygon', 'warning',
        format('Aviso %s: polígono ignorado', external_id)
    FROM app.inmet_value WHERE polygon_text <> '' AND app.try_geojson(polygon_text) IS NULL
"""


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("TRUNCATE app.weather_alert, app.alert_territory")
    for statement in (RAW, FUNCTIONS, VALUE, LOAD, ISSUE):
        connection.exec_driver_sql(statement.replace("%", "%%"))


def downgrade() -> None:
    raise NotImplementedError("Restaure um backup para voltar ao modelo anterior")
