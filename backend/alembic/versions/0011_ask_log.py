"""Registro das perguntas feitas à IA."""

from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE app.ask_log (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            at timestamptz NOT NULL DEFAULT now(),
            user_email text NOT NULL,
            model text NOT NULL,
            question text NOT NULL,
            queries jsonb NOT NULL,
            answer text,
            error text,
            duration_ms integer NOT NULL
        );
        CREATE INDEX ON app.ask_log (at);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE app.ask_log")
