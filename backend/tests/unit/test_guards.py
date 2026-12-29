import asyncio
from typing import get_args

import httpx
import pytest

from mapatempo import graph
from mapatempo.ai.cypher import edge_ends, schema
from mapatempo.api.graph_routes import Label


def test_tests_cannot_reach_the_network():
    async def ask():
        async with httpx.AsyncClient() as client:
            await client.get("http://127.0.0.1:9")

    with pytest.raises(AssertionError, match="acessar a rede"):
        httpx.get("http://127.0.0.1:9")
    with pytest.raises(AssertionError, match="acessar a rede"):
        asyncio.run(ask())


def test_graph_names_match_the_schema_file():
    """Um nome que só existe em um dos lados não dá erro no PuppyGraph: devolve vazio."""
    assert set(graph.KEYS) == set(get_args(Label)) == set(schema()["node"])
    assert all(key in schema()["node"][label] for label, key in graph.KEYS.items())
    assert {name: ends[:2] for name, ends in graph.EDGES.items()} == edge_ends()
