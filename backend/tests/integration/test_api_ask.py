import asyncio
import json
import threading
from datetime import UTC, datetime
from functools import partial

import httpx
import pytest
from jsonschema import Draft202012Validator

from mapatempo import config, graph
from mapatempo.ai import chat
from mapatempo.api import ask
from tests.contract import assert_matches, contract

QUERY = "MATCH (d:Disaster)-[:OCCURRED_IN]->(t:Territory) RETURN t.name AS municipio, count(d) AS n LIMIT 5"


def call(cypher):
    function = {"name": "consultar_grafo", "arguments": json.dumps({"cypher": cypher})}
    return {"content": None, "tool_calls": [{"id": "c1", "type": "function", "function": function}]}


@pytest.fixture
def server(monkeypatch):
    """Servidor de IA falso: devolve as mensagens da fila e guarda os pedidos."""
    monkeypatch.setenv("AI_BASE_URL", "http://ia.test:8080/v1")
    monkeypatch.setenv("AI_MODEL", "modelo-teste")
    monkeypatch.setenv("AI_API_KEY", "chave-secreta")
    queue, requests = [], []

    def handler(request):
        requests.append(request)
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": []})
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, httpx.Response):
            return reply
        return httpx.Response(200, json={"choices": [{"message": reply}]})

    transport = httpx.MockTransport(handler)
    for name in ("Client", "AsyncClient"):
        original = getattr(httpx, name)
        monkeypatch.setattr(chat.httpx, name, partial(original, transport=transport))
    monkeypatch.setattr(graph, "explore", lambda text, limit: (["municipio", "n"], [["Valinhos", 17]]))
    return queue, requests


def stream(client, question="Quais municípios?", key=None, **body):
    headers = {"X-AI-Key": key} if key else {}
    response = client.post("/api/v1/ask", json={"question": question, **body}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line.removeprefix("data: ")) for line in response.text.split("\n\n") if line]
    validator = Draft202012Validator({"$ref": "#/components/schemas/AskEvent", "components": contract()["components"]})
    for event in events:
        validator.validate(event)
    return events


def sent(requests, index=-1):
    return json.loads(requests[index].content)


def test_answer_comes_with_query_data_sources_and_is_logged(client, loaded, server):
    queue, requests = server
    queue += [call(QUERY), {"content": "<think>hmm</think>Valinhos, com 17."}]
    events = stream(client)
    assert [e["type"] for e in events] == ["thinking", "query", "thinking", "answer"]
    query = events[1]
    assert (query["columns"], query["rows"], query["error"]) == (["municipio", "n"], [["Valinhos", 17]], None)
    assert query["sources"][0]["source_id"] == "atlas"
    assert query["sources"][0]["coverage"]["to"] == "2025-12-31"
    assert events[-1] == {"type": "answer", "text": "Valinhos, com 17.", "consulted": True, "model": "modelo-teste"}
    first = sent(requests, 0)
    assert (first["model"], requests[0].headers["authorization"]) == ("modelo-teste", "Bearer chave-secreta")
    system = first["messages"][0]["content"]
    assert "Chuvas Intensas" in system and "Nunca some Damage com EconomicLoss" in system and "2025-12-31" in system
    assert "Valinhos" in sent(requests)["messages"][-1]["content"]

    row = loaded.execute("SELECT * FROM app.ask_log").fetchone()
    assert (row["question"], row["answer"], row["error"]) == ("Quais municípios?", "Valinhos, com 17.", None)
    assert row["queries"][0]["rows"] == 1


def test_bad_query_is_explained_to_the_model_and_never_runs(client, loaded, server, monkeypatch):
    queue, requests = server
    ran = []
    monkeypatch.setattr(graph, "explore", lambda text, limit: ran.append(text) or (["n"], []))
    queue += [call("MATCH (d:Disaster) DELETE d RETURN 1"), call(QUERY), {"content": "Não há registro."}]
    events = [e for e in stream(client) if e["type"] == "query"]
    assert "DELETE" in events[0]["error"]
    assert len(ran) == 1
    assert "ERRO: DELETE" in sent(requests, 1)["messages"][-1]["content"]
    # Um resultado vazio não pode ser lido como "não ocorreu".
    assert "não que nada ocorreu" in sent(requests, 2)["messages"][-1]["content"]


@pytest.mark.parametrize(
    "rows,shown",
    [
        ([["x" * 200]] * chat.MAX_ROWS, chat.RESULT_CHARS // 205),
        # Uma linha só, como a de collect(), maior que o espaço do modelo.
        ([["x" * (chat.RESULT_CHARS + 1)]], 0),
    ],
)
def test_browser_gets_only_the_rows_the_model_saw(client, loaded, server, monkeypatch, rows, shown):
    queue, requests = server
    monkeypatch.setattr(graph, "explore", lambda text, limit: (["v"], rows[:limit]))
    queue += [call(QUERY), {"content": "Resumo."}]
    query = next(e for e in stream(client) if e["type"] == "query")
    assert (len(query["rows"]), query["truncated"]) == (shown, True)
    told = sent(requests)["messages"][-1]["content"]
    assert f"{shown} linhas mostradas" in told and "Nenhuma linha" not in told


def test_today_is_the_date_in_sao_paulo(client, loaded, server, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2030, 1, 1, 2, 30, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(config, "datetime", Clock)
    queue, requests = server
    queue.append({"content": "Sim."})
    stream(client)
    assert "Hoje é 2029-12-31." in sent(requests, 0)["messages"][0]["content"]


def test_answer_without_data_is_marked(client, loaded, server):
    server[0].append({"content": "Acho que foi Campinas."})
    assert stream(client)[-1]["consulted"] is False


def test_stops_after_the_query_limit_and_asks_for_an_answer(client, loaded, server):
    queue, requests = server
    queue += [call(QUERY)] * chat.MAX_STEPS + [{"content": "Com o que obtive, Valinhos."}]
    events = stream(client)
    assert sum(e["type"] == "query" for e in events) == chat.MAX_STEPS
    assert events[-1]["type"] == "answer"
    assert "tools" not in sent(requests)


def test_history_is_sent_and_bounded(client, loaded, server):
    queue, requests = server
    queue.append({"content": "Sim."})
    stream(client, "E em 2022?", history=[{"question": "Quantos em 2023?", "answer": "129."}])
    assert [m["role"] for m in sent(requests)["messages"]] == ["system", "user", "assistant", "user"]
    turn = {"question": "a", "answer": "b"}
    assert client.post("/api/v1/ask", json={"question": "x", "history": [turn] * 5}).status_code == 422
    assert client.post("/api/v1/ask", json={"question": "  "}).status_code == 422
    assert client.post("/api/v1/ask", json={"question": "x" * 1001}).status_code == 422


@pytest.mark.parametrize(
    "failure,message",
    [
        (httpx.ConnectError("10.0.0.5 recusou"), "não respondeu"),
        (httpx.ReadTimeout("lento"), "demorou demais"),
        (httpx.Response(500, text="tools param requires --jinja flag"), "HTTP 500"),
        (httpx.Response(200, json={"erro": 1}), "inesperada"),
        ({"content": ""}, "não produziu"),
    ],
)
def test_server_failures_are_clear_hide_the_address_and_release_the_lock(client, loaded, server, failure, message):
    server[0].append(failure)
    for _ in range(2):
        last = stream(client)[-1]
        assert last["type"] == "error"
        assert message in last["message"] and "10.0.0.5" not in last["message"]
    assert loaded.execute("SELECT count(error) AS n FROM app.ask_log").fetchone()["n"] == 2


@pytest.fixture
def waits(monkeypatch):
    waited = []

    async def sleep(seconds):
        waited.append(seconds)

    monkeypatch.setattr(chat.asyncio, "sleep", sleep)
    return waited


def test_busy_server_is_retried(client, loaded, server, waits):
    queue, requests = server
    queue += [httpx.Response(503), httpx.Response(529, headers={"retry-after": "20"}), {"content": "Sim."}]
    assert stream(client)[-1]["text"] == "Sim."
    assert waits == [2, 20]
    assert len(requests) == 3


@pytest.mark.parametrize(
    "reply,expected",
    [
        (httpx.Response(503), list(chat.RETRY_WAITS)),
        (httpx.Response(503, headers={"retry-after": "3600"}), []),
        (httpx.Response(401), []),
    ],
)
def test_retries_end(client, loaded, server, waits, reply, expected):
    server[0].append(reply)
    assert f"HTTP {reply.status_code}" in stream(client)[-1]["message"]
    assert waits == expected


def test_without_quota_the_next_model_takes_over(client, loaded, server, waits, monkeypatch):
    queue, requests = server
    monkeypatch.setenv("AI_MODEL", "primeiro, segundo")
    assert client.get("/api/v1/ask/status").json()["model"] == "primeiro"
    requests.clear()
    queue += [call(QUERY), httpx.Response(429), call(QUERY), {"content": "Valinhos."}]
    assert stream(client)[-1]["model"] == "segundo"
    # O modelo esgotado não é tentado de novo na mesma pergunta.
    assert [sent(requests, i)["model"] for i in range(4)] == ["primeiro", "primeiro", "segundo", "segundo"]
    assert waits == []
    assert loaded.execute("SELECT model FROM app.ask_log").fetchone()["model"] == "segundo"


def test_without_quota_in_any_model_the_user_is_told_what_to_do(client, loaded, server, waits, monkeypatch):
    queue, requests = server
    monkeypatch.setenv("AI_MODEL", "primeiro,segundo")
    queue.append(httpx.Response(429))
    assert stream(client)[-1] == {"type": "error", "message": chat.NO_QUOTA}
    assert len(requests) == 2
    assert waits == []


def test_no_retry_past_the_deadline(client, loaded, server, waits, monkeypatch):
    monkeypatch.setattr(chat, "TOTAL_SECONDS", 1)
    server[0].append(httpx.Response(503))
    assert "HTTP 503" in stream(client)[-1]["message"]
    assert waits == []


@pytest.mark.parametrize(
    "url,hosted",
    [
        ("https://api.anthropic.com/v1/", True),
        ("https://api.openai.com/v1", True),
        ("https://generativelanguage.googleapis.com/v1beta/openai/", False),
        ("http://llama:8080/v1", False),
    ],
)
def test_request_fits_each_provider(client, loaded, server, monkeypatch, url, hosted):
    queue, requests = server
    monkeypatch.setenv("AI_BASE_URL", url)
    queue.append({"content": "Sim."})
    stream(client)
    assert str(requests[0].url) == url.rstrip("/") + "/chat/completions"
    body = sent(requests)
    assert ("max_completion_tokens" in body, "temperature" in body, "max_tokens" in body) == (
        hosted,
        not hosted,
        not hosted,
    )
    assert body.get("reasoning_effort") == ("none" if "openai.com" in url else None)
    assert ("anthropic-version" in requests[0].headers) == ("anthropic" in url)


def test_graph_failure_and_concurrent_question(client, loaded, server, monkeypatch):
    server[0].append(call(QUERY))

    def down(*_):
        raise graph.GraphUnavailable("host interno")

    monkeypatch.setattr(graph, "explore", down)
    assert "grafo está indisponível" in stream(client)[-1]["message"]
    with ask._busy:
        assert "em andamento" in stream(client)[-1]["message"]


def test_status_and_disabled(client, loaded, server, monkeypatch):
    body = assert_matches(client.get("/api/v1/ask/status"), "/ask/status")
    assert body == {"enabled": True, "reachable": True, "model": "modelo-teste", "key_host": None}
    monkeypatch.delenv("AI_BASE_URL")
    disabled = {"enabled": False, "reachable": False, "model": None, "key_host": None}
    assert client.get("/api/v1/ask/status").json() == disabled
    assert client.post("/api/v1/ask", json={"question": "x"}).status_code == 503


def test_cancelling_stops_the_model_and_frees_the_queue(client, loaded, server, monkeypatch):
    stopped = threading.Event()

    async def endless(*_):
        try:
            await asyncio.sleep(60)
        finally:
            stopped.set()

    monkeypatch.setattr(chat, "_complete", endless)

    async def ask_and_give_up():
        events = ask._events(ask.Ask(question="x"), "203.0.113.1")
        assert (await anext(events))["type"] == "thinking"
        task = asyncio.ensure_future(anext(events))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(ask_and_give_up())
    assert stopped.is_set()
    assert not ask._busy.locked()
    assert not ask._asking
    assert loaded.execute("SELECT error FROM app.ask_log").fetchone()["error"] == "cancelada"


@pytest.fixture
def own_key(client, monkeypatch):
    monkeypatch.delenv("REQUIRE_AI_KEY")  # Exigir a chave do visitante é o padrão.


def test_visitor_key_is_used_instead_of_the_operators(client, loaded, server, own_key):
    queue, requests = server
    assert client.post("/api/v1/ask", json={"question": "x"}).json() == {"detail": "Informe a sua chave de IA"}
    assert client.post("/api/v1/ask", json={"question": "x"}).status_code == 401
    assert client.post("/api/v1/ask", json={"question": "x"}, headers={"X-AI-Key": "a b"}).status_code == 422
    assert requests == []
    queue.append({"content": "Sim."})
    assert stream(client, key="chave-visitante")[-1]["text"] == "Sim."
    assert requests[-1].headers["authorization"] == "Bearer chave-visitante"
    status = assert_matches(client.get("/api/v1/ask/status"), "/ask/status")
    assert status["key_host"] == "ia.test"
    assert "authorization" not in requests[-1].headers


def test_visitor_question_does_not_wait_for_another(client, loaded, server, own_key, monkeypatch):
    server[0].append({"content": "Sim."})
    with ask._busy:
        assert stream(client, key="k")[-1]["text"] == "Sim."
    monkeypatch.setattr(ask, "_slots", threading.BoundedSemaphore(1))
    with ask._slots:
        assert "em andamento" in stream(client, key="k")[-1]["message"]
    assert stream(client, key="k")[-1]["text"] == "Sim."


def test_one_person_cannot_take_every_place(client, loaded, server, own_key, monkeypatch):
    async def endless(*_):
        await asyncio.sleep(60)

    monkeypatch.setattr(chat, "_complete", endless)

    async def scenario():
        def begin(address):
            return ask._events(ask.Ask(question="x"), address, "k")

        open_questions = [begin("a"), begin("a"), begin("b")]
        assert [(await anext(e))["type"] for e in open_questions] == ["thinking"] * 3
        refused = await anext(begin("a"))
        assert refused["type"] == "error" and "já tem perguntas" in refused["message"]
        await open_questions[0].aclose()
        another = begin("a")
        assert (await anext(another))["type"] == "thinking"
        for events in (another, *open_questions[1:]):
            await events.aclose()

    asyncio.run(scenario())
    assert not ask._asking


@pytest.mark.parametrize(
    "status,message",
    [(400, chat.REFUSED_OWN_KEY), (401, chat.REFUSED_OWN_KEY), (429, chat.NO_QUOTA_OWN_KEY)],
)
def test_visitor_key_is_never_stored_or_logged(client, loaded, server, own_key, caplog, status, message):
    caplog.set_level("DEBUG")
    server[0].append(httpx.Response(status, text="Incorrect API key: chave-visitante"))
    assert stream(client, key="chave-visitante")[-1]["message"] == message
    assert f"HTTP {status}" in caplog.text
    assert "chave-visitante" not in caplog.text
    for table in ("ask_log", "access_log"):
        rows = loaded.execute(f"SELECT * FROM app.{table}").fetchall()
        assert rows and "chave-visitante" not in str(rows)
