"""Views lidas pelo PuppyGraph. Sem geometria, sem enum e com IDs em texto."""

from alembic import op

revision = "0005"
down_revision = "0004"

VIEWS = {
    "territory": """
        SELECT ibge_code, name, territory_type, ST_Y(query_point) AS lat, ST_X(query_point) AS lon
        FROM app.territory""",
    "contains": """
        SELECT ibge_code AS edge_id, parent_code, ibge_code FROM app.territory WHERE parent_code IS NOT NULL""",
    "weather_observation": """
        SELECT id::text AS observation_id, ibge_code, source_id, raw_record_id::text AS raw_record_id, variable,
            value, unit, local_date, model, evidence_class::text AS evidence_class
        FROM app.weather_observation""",
    "weather_alert": """
        SELECT id::text AS alert_id, source_id, raw_record_id::text AS raw_record_id, event, severity,
            valid_from, valid_to, evidence_class::text AS evidence_class
        FROM app.weather_alert""",
    "alert_territory": """
        SELECT alert_id::text || ':' || ibge_code AS edge_id, alert_id::text AS alert_id, ibge_code
        FROM app.alert_territory""",
    # A janela é uma escolha analítica de associação, e não a duração do desastre.
    "disaster": """
        SELECT id::text AS disaster_id, ibge_code, source_id, raw_record_id::text AS raw_record_id,
            external_id AS protocol, cobrade, typology, started_on, started_on - 3 AS window_start,
            started_on + 7 AS window_end, recognition_status, evidence_class::text AS evidence_class
        FROM app.disaster_record""",
    "damage": """
        SELECT id::text AS damage_id, disaster_id::text AS disaster_id, source_id,
            raw_record_id::text AS raw_record_id, category, item, measure, quantity::double precision AS quantity,
            unit, text_value, evidence_class::text AS evidence_class
        FROM app.damage_record""",
    "economic_loss": """
        SELECT id::text AS loss_id, disaster_id::text AS disaster_id, source_id,
            raw_record_id::text AS raw_record_id, sector, loss_type,
            amount_nominal::double precision AS amount_nominal,
            amount_corrected::double precision AS amount_corrected, price_base,
            evidence_class::text AS evidence_class
        FROM app.economic_loss""",
    "economic_activity": "SELECT id AS activity_id, name FROM app.economic_activity",
    "crop": "SELECT id AS crop_id, name FROM app.crop",
    "data_source": "SELECT id AS source_id, name, url, license FROM app.source",
    "exposed_to": """
        SELECT id::text AS edge_id, activity_id, ibge_code, year, value::double precision AS value_added, unit
        FROM app.municipal_indicator WHERE indicator = 'value_added' AND value_status = 'reported'""",
    "produces": """
        SELECT id::text AS edge_id, ibge_code, crop_id, year,
            harvested_area_ha::double precision AS harvested_area_ha,
            production::double precision AS production, production_unit
        FROM app.agricultural_production""",
}


def upgrade() -> None:
    op.execute("GRANT USAGE ON SCHEMA graph TO puppygraph_ro")
    for name, query in VIEWS.items():
        op.execute(f"CREATE VIEW graph.{name} AS {query}")
        op.execute(f"GRANT SELECT ON graph.{name} TO puppygraph_ro")
    # As views expõem o ID como texto; sem este índice, cada busca por nó leria a tabela inteira.
    op.execute("CREATE INDEX weather_observation_id_text ON app.weather_observation ((id::text))")


def downgrade() -> None:
    op.execute("DROP INDEX app.weather_observation_id_text")
    for name in VIEWS:
        op.execute(f"DROP VIEW graph.{name}")
