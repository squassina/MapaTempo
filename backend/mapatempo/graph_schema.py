"""Envia puppygraph/schema.json ao PuppyGraph. Pode ser repetido: python -m mapatempo.graph_schema"""

import json
import os
import sys
from pathlib import Path
from string import Template

import httpx
from psycopg.conninfo import conninfo_to_dict

from mapatempo.config import settings

# No contêiner, o arquivo fica ao lado de alembic/; no repositório, um nível acima de backend/.
SCHEMA = Path(os.environ.get("GRAPH_SCHEMA", "puppygraph/schema.json"))
if not SCHEMA.exists():
    SCHEMA = Path("..") / SCHEMA


def load() -> None:
    config = settings()
    database = conninfo_to_dict(config.owner_url)
    # A senha só existe em memória; o arquivo versionado tem marcadores.
    document = Template(SCHEMA.read_text()).substitute(
        DB_GRAPH_PASSWORD=os.environ["DB_GRAPH_PASSWORD"],
        DB_HOST=os.environ.get("GRAPH_DB_HOST", database["host"]),
        DB_NAME=database["dbname"],
    )
    try:
        response = httpx.post(
            f"http://{config.puppygraph_host}:8081/schema",
            params={"allowCatalogUpdate": "true"},
            json=json.loads(document),
            auth=("puppygraph", config.puppygraph_password),
            timeout=120,
        )
    except httpx.TransportError as error:
        sys.exit(f"Não foi possível conectar ao PuppyGraph: {error}")
    if response.is_error:
        sys.exit(f"O PuppyGraph recusou o schema (HTTP {response.status_code}): {response.text[:2000]}")


if __name__ == "__main__":
    load()
    print("Schema do grafo carregado")
