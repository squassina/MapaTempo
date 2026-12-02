"""Observações meteorológicas, desastres, danos e prejuízos."""

from alembic import op

from mapatempo.migration_sql import PROVENANCE, value_check

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE app.weather_observation (
            {PROVENANCE},
            ibge_code text NOT NULL REFERENCES app.territory (ibge_code),
            variable text NOT NULL CHECK (variable IN ('precipitation_sum', 'temperature_2m_max',
                'temperature_2m_min', 'wind_speed_10m_max', 'wind_gusts_10m_max')),
            value double precision,
            value_status app.value_status NOT NULL,
            unit text NOT NULL CHECK (unit IN ('mm', '°C', 'km/h')),
            valid_from timestamptz NOT NULL,
            valid_to timestamptz NOT NULL,
            local_date date NOT NULL,
            model text NOT NULL,
            grid_lat double precision NOT NULL,
            grid_lon double precision NOT NULL,
            resolution_km double precision NOT NULL,
            CHECK (valid_to > valid_from),
            {value_check("value", "value_status")},
            CONSTRAINT weather_observation_key UNIQUE (ibge_code, variable, local_date, model, source_id)
        );

        CREATE TABLE app.disaster_record (
            {PROVENANCE},
            ibge_code text NOT NULL REFERENCES app.territory (ibge_code),
            cobrade text NOT NULL,
            typology text NOT NULL,
            disaster_group text NOT NULL,
            started_on date NOT NULL,
            registered_on date NOT NULL,
            ended_on date,
            recognition_status text NOT NULL CHECK (recognition_status IN ('registered', 'recognized')),
            human_description text,
            material_description text,
            environmental_description text,
            public_loss_description text,
            private_loss_description text,
            CHECK (external_id IS NOT NULL),
            CHECK (ended_on >= started_on),
            CHECK ((evidence_class = 'recognized') = (recognition_status = 'recognized')),
            CONSTRAINT disaster_record_key UNIQUE (source_id, external_id)
        );
        CREATE INDEX ON app.disaster_record (ibge_code, started_on);
        CREATE INDEX ON app.disaster_record (started_on, id);

        CREATE TABLE app.damage_record (
            {PROVENANCE},
            disaster_id uuid NOT NULL REFERENCES app.disaster_record,
            category text NOT NULL CHECK (category IN ('human', 'material', 'environmental')),
            item text NOT NULL,
            measure text NOT NULL CHECK (measure IN ('count', 'amount', 'text')),
            quantity numeric(18,2) CHECK (quantity > 0),
            unit text,
            text_value text,
            amount_corrected numeric(18,2),
            price_base date,
            CHECK (external_id IS NOT NULL),
            CHECK (evidence_class = 'declared'),
            CHECK ((measure = 'text') = (quantity IS NULL)),
            CHECK ((measure = 'text') = (text_value IS NOT NULL)),
            CHECK (measure = 'amount' OR amount_corrected IS NULL),
            CHECK ((amount_corrected IS NULL) = (price_base IS NULL)),
            CONSTRAINT damage_record_key UNIQUE (disaster_id, external_id)
        );

        CREATE TABLE app.economic_loss (
            {PROVENANCE},
            disaster_id uuid NOT NULL REFERENCES app.disaster_record,
            sector text NOT NULL,
            loss_type text NOT NULL CHECK (loss_type IN ('public', 'private')),
            amount_nominal numeric(18,2) NOT NULL CHECK (amount_nominal > 0),
            amount_corrected numeric(18,2),
            currency text NOT NULL DEFAULT 'BRL' CHECK (currency = 'BRL'),
            price_base date,
            CHECK (external_id IS NOT NULL),
            CHECK (evidence_class = 'declared'),
            CHECK ((amount_corrected IS NULL) = (price_base IS NULL)),
            CONSTRAINT economic_loss_key UNIQUE (disaster_id, external_id)
        );
    """)


def downgrade() -> None:
    op.execute("DROP TABLE app.economic_loss, app.damage_record, app.disaster_record, app.weather_observation")
