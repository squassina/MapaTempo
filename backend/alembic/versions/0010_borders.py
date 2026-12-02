"""Divisas entre municípios, derivadas das malhas do IBGE, para o grafo."""

from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    # Só conta quem divide um trecho de limite; encostar em um ponto não é divisa. Cada par aparece nos dois sentidos.
    op.execute("""
        CREATE MATERIALIZED VIEW app.territory_border AS
        SELECT * FROM (
            SELECT a.ibge_code || '-' || b.ibge_code AS id, a.ibge_code AS from_code, b.ibge_code AS to_code,
                round((public.ST_Length(public.ST_CollectionExtract(public.ST_Intersection(a.geom, b.geom), 2)
                    ::public.geography) / 1000)::numeric, 1)::double precision AS shared_km
            FROM app.territory a JOIN app.territory b
                ON a.ibge_code <> b.ibge_code AND public.ST_Intersects(a.geom, b.geom)
            WHERE a.territory_type = 'municipality' AND b.territory_type = 'municipality'
        ) pair WHERE shared_km > 0
    """)
    op.execute("CREATE UNIQUE INDEX ON app.territory_border (id)")
    op.execute("CREATE INDEX ON app.territory_border (from_code)")
    op.execute("GRANT SELECT, MAINTAIN ON app.territory_border TO app_rw")
    op.execute("""
        CREATE VIEW graph.borders AS
        SELECT id AS edge_id, from_code, to_code, shared_km FROM app.territory_border""")
    op.execute("GRANT SELECT ON graph.borders TO puppygraph_ro")


def downgrade() -> None:
    op.execute("DROP VIEW graph.borders")
    op.execute("DROP MATERIALIZED VIEW app.territory_border")
