"""Acesso ao PuppyGraph: um driver e só consultas fixas, parametrizadas e limitadas."""

from datetime import UTC
from functools import cache
from typing import Any

from neo4j import Driver, GraphDatabase, Query
from neo4j.exceptions import DriverError, Neo4jError
from neo4j.time import Date, DateTime

from mapatempo.config import settings

TIMEOUT_SECONDS = 10


class GraphUnavailable(Exception):
    pass


@cache
def driver() -> Driver:
    config = settings()
    return GraphDatabase.driver(
        f"bolt://{config.puppygraph_host}:7687",
        auth=("puppygraph", config.puppygraph_password),
        connection_timeout=2,
        connection_acquisition_timeout=3,
        max_transaction_retry_time=0,
    )


def run(text: str, **parameters: Any) -> list[dict[str, Any]]:
    try:
        with driver().session() as session:
            return [record.data() for record in session.run(Query(text, timeout=TIMEOUT_SECONDS), parameters)]
    except (DriverError, Neo4jError, OSError) as error:
        raise GraphUnavailable(str(error)) from error


def is_up() -> bool:
    """Conectado e com o schema carregado: um contêiner recriado volta vazio."""
    try:
        rows = run("MATCH (s:DataSource) RETURN count(s) AS n")
    except GraphUnavailable:
        return False
    return bool(rows and rows[0]["n"])


# Nós: label e coluna de identificação.
KEYS = {
    "Territory": "ibge_code",
    "WeatherObservation": "observation_id",
    "WeatherAlert": "alert_id",
    "Disaster": "disaster_id",
    "Damage": "damage_id",
    "EconomicLoss": "loss_id",
    "EconomicActivity": "activity_id",
    "Crop": "crop_id",
    "DataSource": "source_id",
}
# Tipo no PuppyGraph: origem, destino e nome apresentado.
EDGES = {
    "OCCURRED_IN": ("Disaster", "Territory", "OCCURRED_IN"),
    "HAS_DAMAGE": ("Disaster", "Damage", "HAS_DAMAGE"),
    "HAS_LOSS": ("Disaster", "EconomicLoss", "HAS_LOSS"),
    "ALERTS_FOR": ("WeatherAlert", "Territory", "ALERTS_FOR"),
    "EXPOSED_TO": ("EconomicActivity", "Territory", "EXPOSED_TO"),
    "PRODUCES": ("Territory", "Crop", "PRODUCES"),
    "CONTAINS": ("Territory", "Territory", "CONTAINS"),
    "DISASTER_SUPPORTED_BY": ("Disaster", "DataSource", "SUPPORTED_BY"),
    "DAMAGE_SUPPORTED_BY": ("Damage", "DataSource", "SUPPORTED_BY"),
    "LOSS_SUPPORTED_BY": ("EconomicLoss", "DataSource", "SUPPORTED_BY"),
    "ALERT_SUPPORTED_BY": ("WeatherAlert", "DataSource", "SUPPORTED_BY"),
    "OBSERVATION_SUPPORTED_BY": ("WeatherObservation", "DataSource", "SUPPORTED_BY"),
    "OBSERVED_IN": ("WeatherObservation", "Territory", "OBSERVED_IN"),
}
# Restrição de tempo do vizinho. O instante `$end` é exclusivo.
PERIOD = {
    "Disaster": "x.started_on >= date($start_day) AND x.started_on <= date($end_day)",
    "WeatherObservation": "x.local_date >= date($start_day) AND x.local_date <= date($end_day)",
    "WeatherAlert": "x.valid_from < datetime($end) AND x.valid_to >= datetime($start)",
}
ORDER = {"Disaster": "x.started_on DESC", "WeatherObservation": "x.local_date", "WeatherAlert": "x.valid_from"}
YEARLY = ("EXPOSED_TO", "PRODUCES")
MAX_NODES = 200


def _plain(value: Any) -> Any:
    """Datas do driver viram ISO 8601, e instantes ficam em UTC sem frações de segundo."""
    if isinstance(value, DateTime):
        return value.to_native().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return value.iso_format() if isinstance(value, Date) else value


class Subgraph:
    def __init__(self, limit: int):
        self.limit, self.truncated = limit, False
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: dict[tuple[str, str, str], dict[str, Any]] = {}

    def add_node(self, label: str, properties: dict[str, Any]) -> str | None:
        node_id = f"{label}:{properties[KEYS[label]]}"
        if node_id not in self.nodes:
            if len(self.nodes) >= self.limit:
                self.truncated = True
                return None
            self.nodes[node_id] = {
                "id": node_id,
                "label": label,
                "properties": {k: _plain(v) for k, v in properties.items()},
            }
        return node_id

    def add_edge(self, source: str, target: str, kind: str, properties: dict[str, Any]) -> None:
        self.edges[source, target, kind] = {
            "from": source,
            "to": target,
            "type": kind,
            "properties": {k: _plain(v) for k, v in properties.items()},
        }

    def expand(self, label: str, key: str, relation: str, outgoing: bool, window: dict[str, Any]) -> list[str]:
        """Um salto por um tipo de relação. Relações anuais ficam só com o último ano até o fim do período."""
        source, target, kind = EDGES[relation]
        other = target if outgoing else source
        pattern = (
            f"(n:{source})-[r:{relation}]->(x:{target})" if outgoing else f"(x:{source})-[r:{relation}]->(n:{target})"
        )
        conditions = [f"n.{KEYS[label]} = $key"]
        if other in PERIOD:
            conditions.append(PERIOD[other])
        order = ORDER.get(other, f"x.{KEYS[other]}")
        if relation in YEARLY:
            conditions.append("r.year <= $year")
            order = f"r.year DESC, {order}"
        rows = run(
            f"MATCH {pattern} WHERE {' AND '.join(conditions)} "
            f"RETURN properties(x) AS node, properties(r) AS edge ORDER BY {order} LIMIT $limit",
            key=key,
            limit=self.limit + 1,
            **window,
        )
        if relation in YEARLY and rows:
            latest = rows[0]["edge"]["year"]
            rows = [r for r in rows if r["edge"]["year"] == latest]
        elif len(rows) > self.limit:
            self.truncated = True
        added = []
        me = f"{label}:{key}"
        for row in rows[: self.limit]:
            if node_id := self.add_node(other, row["node"]):
                self.add_edge(*((me, node_id) if outgoing else (node_id, me)), kind, row["edge"])
                added.append(node_id)
        return added


def find(label: str, key: str) -> dict[str, Any] | None:
    rows = run(f"MATCH (n:{label}) WHERE n.{KEYS[label]} = $key RETURN properties(n) AS node LIMIT 1", key=key)
    return rows[0]["node"] if rows else None


def neighborhood(label: str, key: str, window: dict[str, Any], limit: int) -> Subgraph | None:
    node = find(label, key)
    if not node:
        return None
    graph = Subgraph(limit + 1)
    graph.add_node(label, node)
    for relation, (source, target, _) in EDGES.items():
        for outgoing, end in ((True, source), (False, target)):
            if end == label:
                graph.expand(label, key, relation, outgoing, window)
    return graph


def evidence_chain(disaster: dict[str, Any], window: dict[str, Any]) -> Subgraph:
    """Um ramo por consulta, para que danos e prejuízos não se multipliquem."""
    key = disaster["disaster_id"]
    graph = Subgraph(MAX_NODES)
    me = graph.add_node("Disaster", disaster)
    [territory] = graph.expand("Disaster", key, "OCCURRED_IN", True, window)
    place = territory.partition(":")[2]
    branches = {
        "DISASTER_SUPPORTED_BY": [me],
        "DAMAGE_SUPPORTED_BY": graph.expand("Disaster", key, "HAS_DAMAGE", True, window),
        "LOSS_SUPPORTED_BY": graph.expand("Disaster", key, "HAS_LOSS", True, window),
        "ALERT_SUPPORTED_BY": graph.expand("Territory", place, "ALERTS_FOR", False, window),
    }
    graph.expand("Territory", place, "EXPOSED_TO", False, window)
    graph.expand("Territory", place, "PRODUCES", True, window)
    branches["OBSERVATION_SUPPORTED_BY"] = graph.expand("Territory", place, "OBSERVED_IN", False, window)
    for relation, nodes in branches.items():
        if not nodes:
            continue
        label = EDGES[relation][0]
        rows = run(
            f"MATCH (n:{label})-[r:{relation}]->(x:DataSource) WHERE n.{KEYS[label]} IN $keys "
            f"RETURN n.{KEYS[label]} AS key, properties(x) AS node, properties(r) AS edge LIMIT {MAX_NODES}",
            keys=[n.partition(":")[2] for n in nodes],
        )
        for row in rows:
            if source := graph.add_node("DataSource", row["node"]):
                graph.add_edge(f"{label}:{row['key']}", source, "SUPPORTED_BY", row["edge"])
    return graph
