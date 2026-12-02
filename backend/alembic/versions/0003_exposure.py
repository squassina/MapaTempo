"""Exposição: indicadores municipais e produção agrícola."""

from alembic import op

from mapatempo.migration_sql import PROVENANCE, value_check

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE app.economic_activity (
            id text PRIMARY KEY CHECK (id IN ('agriculture', 'industry', 'services', 'public_admin')),
            name text NOT NULL,
            sidra_variable text NOT NULL UNIQUE
        );
        INSERT INTO app.economic_activity VALUES
            ('agriculture', 'Agropecuária', '513'),
            ('industry', 'Indústria', '517'),
            ('services', 'Serviços, exceto administração pública', '6575'),
            ('public_admin', 'Administração, defesa, educação e saúde públicas e seguridade social', '525');

        CREATE TABLE app.crop (id text PRIMARY KEY, name text NOT NULL);

        CREATE TABLE app.municipal_indicator (
            {PROVENANCE},
            ibge_code text NOT NULL REFERENCES app.territory (ibge_code),
            indicator text NOT NULL CHECK (indicator IN ('population', 'gdp', 'value_added')),
            activity_id text REFERENCES app.economic_activity,
            year integer NOT NULL,
            value numeric(20,2),
            value_status app.value_status NOT NULL,
            unit text NOT NULL,
            CHECK ((indicator = 'value_added') = (activity_id IS NOT NULL)),
            {value_check("value", "value_status")},
            CONSTRAINT municipal_indicator_key
                UNIQUE NULLS NOT DISTINCT (ibge_code, indicator, activity_id, year, source_id)
        );

        CREATE TABLE app.agricultural_production (
            {PROVENANCE},
            ibge_code text NOT NULL REFERENCES app.territory (ibge_code),
            crop_id text NOT NULL REFERENCES app.crop,
            year integer NOT NULL,
            planted_area_ha numeric(20,2),
            planted_area_status app.value_status NOT NULL,
            harvested_area_ha numeric(20,2),
            harvested_area_status app.value_status NOT NULL,
            production numeric(20,2),
            production_status app.value_status NOT NULL,
            production_unit text NOT NULL,
            production_value_brl_thousand numeric(20,2),
            production_value_status app.value_status NOT NULL,
            {value_check("planted_area_ha", "planted_area_status")},
            {value_check("harvested_area_ha", "harvested_area_status")},
            {value_check("production", "production_status")},
            {value_check("production_value_brl_thousand", "production_value_status")},
            CONSTRAINT agricultural_production_key UNIQUE (ibge_code, crop_id, year, source_id)
        );
    """)


def downgrade() -> None:
    op.execute("DROP TABLE app.agricultural_production, app.municipal_indicator, app.crop, app.economic_activity")
