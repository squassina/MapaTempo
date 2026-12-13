"""Extensão, papéis, tipos, ingestão, território e registro de acesso."""

import os

from alembic import op

from mapatempo.migration_sql import PROVENANCE, quote

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE SCHEMA app")
    op.execute("CREATE SCHEMA graph")
    for role, variable in (("app_rw", "DB_APP_PASSWORD"), ("puppygraph_ro", "DB_GRAPH_PASSWORD")):
        password = quote(os.environ.get(variable, ""))
        op.execute(f"""
            DO $$ BEGIN
                IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{role}') THEN
                    CREATE ROLE {role} LOGIN;
                END IF;
            END $$""")
        op.execute(f"ALTER ROLE {role} PASSWORD {password}")
    op.execute("ALTER ROLE puppygraph_ro SET default_transaction_read_only = on")
    op.execute("GRANT USAGE ON SCHEMA app TO app_rw")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA app GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_rw")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA app GRANT USAGE ON SEQUENCES TO app_rw")

    op.execute("""
        CREATE TYPE app.evidence_class AS ENUM
            ('observed', 'estimated', 'forecast', 'alert', 'declared', 'recognized', 'unverified');
        CREATE TYPE app.value_status AS ENUM ('reported', 'not_available', 'not_applicable', 'suppressed');
        CREATE TYPE app.quality_status AS ENUM ('ok', 'suspect');

        CREATE TABLE app.source (
            id text PRIMARY KEY,
            name text NOT NULL,
            kind text NOT NULL,
            url text NOT NULL,
            license text,
            attribution text,
            limitations text NOT NULL,
            expected_interval interval NOT NULL,
            coverage_start date,
            coverage_end date
        );

        CREATE TABLE app.ingestion_run (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            source_id text NOT NULL REFERENCES app.source,
            mode text NOT NULL CHECK (mode IN ('incremental', 'backfill')),
            requested_from date,
            requested_to date,
            started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            finished_at timestamptz,
            status text NOT NULL DEFAULT 'running'
                CHECK (status IN ('running', 'succeeded', 'partial', 'failed')),
            rows_read integer NOT NULL DEFAULT 0,
            rows_upserted integer NOT NULL DEFAULT 0,
            rows_rejected integer NOT NULL DEFAULT 0,
            watermark jsonb,
            error text,
            CHECK ((status = 'running') = (finished_at IS NULL))
        );
        CREATE INDEX ON app.ingestion_run (source_id, started_at DESC);

        CREATE TABLE app.raw_record (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            source_id text NOT NULL REFERENCES app.source,
            ingestion_run_id uuid NOT NULL REFERENCES app.ingestion_run,
            url text NOT NULL,
            request_params jsonb NOT NULL DEFAULT '{}',
            sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
            storage_path text NOT NULL,
            content_type text NOT NULL,
            size_bytes bigint NOT NULL,
            release_version text,
            source_updated_at timestamptz,
            retrieved_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE INDEX ON app.raw_record (source_id, retrieved_at);

        CREATE TABLE app.data_quality_issue (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            source_id text NOT NULL REFERENCES app.source,
            ingestion_run_id uuid NOT NULL REFERENCES app.ingestion_run,
            raw_record_id uuid REFERENCES app.raw_record,
            raw_locator text,
            rule text NOT NULL,
            severity text NOT NULL CHECK (severity IN ('warning', 'error')),
            detail text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            resolved_at timestamptz
        );
        CREATE UNIQUE INDEX data_quality_issue_open ON app.data_quality_issue
            (source_id, rule, raw_locator, md5(detail)) NULLS NOT DISTINCT WHERE resolved_at IS NULL;
    """)
    op.execute(f"""
        CREATE TABLE app.territory (
            {PROVENANCE},
            ibge_code text NOT NULL UNIQUE,
            name text NOT NULL,
            territory_type text NOT NULL CHECK (territory_type IN ('state', 'municipality')),
            parent_code text REFERENCES app.territory (ibge_code),
            geom geometry(MultiPolygon, 4674) NOT NULL CHECK (ST_IsValid(geom)),
            query_point geometry(Point, 4674) NOT NULL,
            CHECK (ibge_code ~ CASE territory_type WHEN 'state' THEN '^[0-9]{{2}}$' ELSE '^[0-9]{{7}}$' END),
            CHECK ((territory_type = 'state') = (parent_code IS NULL))
        )""")
    op.execute("CREATE INDEX ON app.territory USING gist (geom)")
    op.execute("""
        CREATE TABLE app.access_log (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            at timestamptz NOT NULL DEFAULT now(),
            user_email text NOT NULL,
            method text NOT NULL,
            path text NOT NULL,
            query text NOT NULL,
            status integer NOT NULL,
            duration_ms integer NOT NULL
        );
        CREATE INDEX ON app.access_log (at);

        INSERT INTO app.source
            (id, name, kind, url, license, attribution, limitations, expected_interval)
        VALUES
        ('ibge', 'IBGE: localidades e malhas', 'api', 'https://servicodados.ibge.gov.br/api/docs/',
         'Instituto Brasileiro de Geografia e Estatística (IBGE). Disponibilização regida pela LAI, pelo Decreto nº 8.777/2016 e pela Lei nº 5.534/1968.',
         'Instituto Brasileiro de Geografia e Estatística (IBGE)',
         'Malha de qualidade intermediária, adequada a mapas estaduais e não a limites de precisão.', '200 days'),
        ('sidra', 'IBGE: SIDRA', 'api', 'https://apisidra.ibge.gov.br/',
         'Não há licença nominal anexada. Disponibilização regida pela Lei nº 12.527/2011, pelo Decreto nº 8.777/2016 e pela Lei nº 5.534/1968.',
         'Instituto Brasileiro de Geografia e Estatística (IBGE) — SIDRA',
         'Cada indicador tem seu próprio ano de referência. Valores municipais não descrevem áreas menores.',
         '40 days'),
        ('atlas', 'Atlas Digital de Desastres no Brasil', 'dataset',
         'https://atlasdigital.mdr.gov.br/paginas/institucional.xhtml',
         'É permitida a reprodução total ou parcial dos dados desta plataforma, desde que citada a fonte.',
         'Atlas Digital de Desastres no Brasil — SEDEC/MIDR e CEPED/UFSC.',
         'Registros preenchidos pelos entes federados e sujeitos a erro. Desastres cobrem 1991–2025; danos e prejuízos monetários cobrem 1995–2022. '
         'A fonte não informa a data de término, e zero não distingue ausência de dano de valor não informado.', '9 days'),
        ('open_meteo', 'Open-Meteo: reanálise ERA5', 'api', 'https://open-meteo.com/en/docs/historical-weather-api',
         'CC BY 4.0', 'Dados meteorológicos por Open-Meteo.com, com base em Copernicus ERA5',
         'Estimativa de modelo em grade, para um ponto do município. Não é medição de estação e pode subestimar '
         'muito os extremos locais de chuva e vento.', '2 days'),
        ('inmet', 'INMET: dados meteorológicos e avisos', 'api', 'https://portal.inmet.gov.br/',
         'Não há licença nominal anexada. Publicação integrada ao Plano de Dados Abertos do MAPA sob o Decreto nº 8.777/2016.',
         'Instituto Nacional de Meteorologia (INMET) / Ministério da Agricultura e Pecuária (MAPA)',
         'Estações automáticas fornecem dados brutos sem consistência ou validação. Registros seguem horário UTC. '
         'A fonte só publica avisos vigentes. Não há histórico anterior ao início da coleta, e avisos emitidos '
         'durante falhas de coleta podem faltar.', '3 hours');
    """)


def downgrade() -> None:
    op.execute("DROP SCHEMA graph CASCADE")
    op.execute("DROP SCHEMA app CASCADE")
