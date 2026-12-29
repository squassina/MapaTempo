import threading

import pytest

from mapatempo import graph


class Session:
    def __init__(self, records):
        self.records = records

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def run(self, query):
        records = self.records

        class Result:
            def keys(self):
                return ["n"]

            def __iter__(self):
                return iter(records)

        return Result()


def test_reading_stops_at_the_limit_whatever_the_query(monkeypatch):
    # O LIMIT acrescentado pelo validador não alcança o primeiro ramo de um UNION.
    records = [{"n": n} for n in range(250)]
    monkeypatch.setattr(graph, "driver", lambda: type("Driver", (), {"session": lambda self: Session(records)})())
    monkeypatch.setattr(graph, "is_up", lambda: True)
    columns, rows = graph.explore("MATCH (x:Damage) RETURN x.item AS n UNION ALL MATCH ...", 100)
    assert (columns, len(rows), rows[-1]) == (["n"], 100, [99])


def test_missing_schema_is_not_read_as_missing_records(monkeypatch):
    """Sem schema, o PuppyGraph responde vazio ou zero, e não com erro."""
    monkeypatch.setattr(graph, "run", lambda *_, **__: [])
    monkeypatch.setattr(graph, "driver", lambda: type("Driver", (), {"session": lambda self: Session([{"n": 0}])})())
    with pytest.raises(graph.GraphUnavailable):
        graph.find("Disaster", "x")
    with pytest.raises(graph.GraphUnavailable):
        graph.explore("MATCH (d:Disaster) RETURN count(d) AS n", 100)


def test_too_many_queries_at_once_fail_instead_of_piling_up(monkeypatch):
    monkeypatch.setattr(graph, "_slots", threading.BoundedSemaphore(1))
    monkeypatch.setattr(graph, "WAIT_SECONDS", 0.01)
    monkeypatch.setattr(graph, "driver", lambda: type("Driver", (), {"session": lambda self: Session([])})())
    with graph._session(), pytest.raises(graph.GraphUnavailable):
        graph.run("MATCH (n:Disaster) RETURN n")
    with graph._session():
        pass  # A vaga volta depois do uso.
