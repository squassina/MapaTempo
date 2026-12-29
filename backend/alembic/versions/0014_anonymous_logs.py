"""Constituição 2.0.0: os registros de acesso e de perguntas não identificam a pessoa."""

from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    op.execute("ALTER TABLE app.access_log DROP COLUMN user_email")
    op.execute("ALTER TABLE app.ask_log DROP COLUMN user_email")


def downgrade() -> None:
    """Recria a coluna, mas os valores antigos não voltam."""
    op.execute("ALTER TABLE app.access_log ADD COLUMN user_email text NOT NULL DEFAULT 'anônimo'")
    op.execute("ALTER TABLE app.ask_log ADD COLUMN user_email text NOT NULL DEFAULT 'anônimo'")
