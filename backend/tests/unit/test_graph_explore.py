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
    columns, rows = graph.explore("MATCH (x:Damage) RETURN x.item AS n UNION ALL MATCH ...", 100)
    assert (columns, len(rows), rows[-1]) == (["n"], 100, [99])
