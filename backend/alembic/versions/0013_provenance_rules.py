"""Princípios I e II da constituição garantidos pelo banco: original imutável e modelo nunca como observação."""

from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    op.execute("REVOKE UPDATE, DELETE ON app.raw_record FROM app_rw")
    op.execute("""
        ALTER TABLE app.weather_observation
            ADD CONSTRAINT weather_observation_is_estimated CHECK (evidence_class = 'estimated')""")


def downgrade() -> None:
    op.execute("ALTER TABLE app.weather_observation DROP CONSTRAINT weather_observation_is_estimated")
    op.execute("GRANT UPDATE, DELETE ON app.raw_record TO app_rw")
