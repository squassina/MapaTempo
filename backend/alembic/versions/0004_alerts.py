"""Alertas meteorológicos."""

from alembic import op

from mapatempo.migration_sql import PROVENANCE

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE app.weather_alert (
            {PROVENANCE},
            event text NOT NULL,
            severity text NOT NULL,
            description text,
            risks text[] NOT NULL DEFAULT '{{}}',
            instructions text[] NOT NULL DEFAULT '{{}}',
            valid_from timestamptz NOT NULL,
            valid_to timestamptz NOT NULL,
            geom geometry(Geometry, 4326),
            cancelled boolean NOT NULL DEFAULT false,
            CHECK (external_id IS NOT NULL),
            CHECK (valid_to >= valid_from),
            CHECK (evidence_class = 'alert'),
            CONSTRAINT weather_alert_key UNIQUE (source_id, external_id)
        );
        CREATE INDEX ON app.weather_alert (valid_from, valid_to);

        CREATE TABLE app.alert_territory (
            alert_id uuid NOT NULL REFERENCES app.weather_alert ON DELETE CASCADE,
            ibge_code text NOT NULL REFERENCES app.territory (ibge_code),
            PRIMARY KEY (alert_id, ibge_code)
        );
        CREATE INDEX ON app.alert_territory (ibge_code);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE app.alert_territory, app.weather_alert")
