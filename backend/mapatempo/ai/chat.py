"""Conversa com um serviço de IA que segue a API de chat da OpenAI e consulta o grafo.

Servem o llama.cpp e os endereços compatíveis do Claude, da OpenAI e do Gemini.
"""

import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx
from psycopg import Connection
from starlette.concurrency import run_in_threadpool

from mapatempo import graph
from mapatempo.ai.cypher import MAX_ROWS, InvalidQuery, edge_ends, labels_used, schema, validate
from mapatempo.config import settings, today

log = logging.getLogger("mapatempo.ai")

MAX_STEPS = 6
MAX_CALLS = 3
TOTAL_SECONDS = 600
RESULT_CHARS = 6000
ANSWER_TOKENS = 4096
# Nestes serviços o raciocínio também conta no limite.
REASONING_TOKENS = 16384
# Serviço sobrecarregado ou modelo ainda carregando. O 529 não é padrão do HTTP: é da API do Claude.
BUSY_STATUS = (503, 529)
RETRY_WAITS = (2, 4, 8, 16, 32)
MAX_RETRY_WAIT = 60
NO_QUOTA = (
    "O limite de uso da IA acabou em todos os modelos configurados. Espere um minuto e pergunte de novo. Se continuar, "
    "peça ao responsável pelo sistema para configurar outro modelo ou provedor, ou aumentar o limite da conta."
)
NO_QUOTA_OWN_KEY = (
    "O limite de uso da sua chave acabou. Espere um minuto e pergunte de novo. Se continuar, confira o plano e o saldo "
    "da sua conta no provedor."
)
REFUSED_OWN_KEY = "O provedor de IA recusou o pedido. Confira se a sua chave é válida e tem acesso ao modelo."

TOOL = {
    "type": "function",
    "function": {
        "name": "consultar_grafo",
        "description": "Executa uma consulta openCypher somente de leitura no grafo e devolve as linhas.",
        "parameters": {
            "type": "object",
            "properties": {"cypher": {"type": "string", "description": "Consulta com MATCH, RETURN e LIMIT"}},
            "required": ["cypher"],
        },
    },
}

# De qual fonte vem cada nó ou relação e com que classe de evidência.
ORIGIN = {
    "Disaster": ("atlas", "declared"),
    "Damage": ("atlas", "declared"),
    "EconomicLoss": ("atlas", "declared"),
    "WeatherObservation": ("open_meteo", "estimated"),
    "WeatherAlert": ("inmet", "alert"),
    "EXPOSED_TO": ("sidra", "observed"),
    "PRODUCES": ("sidra", "observed"),
    "Territory": ("ibge", "observed"),
}

INSTRUCTIONS = """\
Você responde perguntas sobre clima, desastres e exposição nos municípios de São Paulo. Responda no idioma da \
pergunta (português, inglês ou espanhol), em linguagem simples e curta. Os valores do grafo estão em português: não os \
traduza nas consultas.

Use a ferramenta consultar_grafo para obter os dados. Nunca responda números ou nomes de memória: use só as linhas \
devolvidas. Se uma consulta der erro, corrija e tente de novo. Se a pergunta não puder ser respondida com o grafo, diga.

GRAFO (nós e propriedades):
{nodes}

RELAÇÕES (origem -> destino, propriedades):
{edges}

SIGNIFICADO:
- Disaster: registro oficial. started_on é o início, e não há data de término. recognition_status é 'recognized' \
(reconhecido) ou 'registered' (só registrado). Valores de typology: {typologies}.
- Damage: dano declarado. category é 'human', 'material' ou 'environmental'. Em measure 'count', quantity é uma \
quantidade; em 'amount', é um valor em reais nominais. Itens humanos: Mortos, Feridos, Enfermos, Desabrigados, \
Desalojados, Desaparecidos, Outros afetados.
- EconomicLoss: prejuízo declarado em reais. loss_type é 'public' ou 'private'. Para somar anos diferentes, use \
amount_corrected.
- WeatherObservation: estimativa diária de modelo, não medição. Variáveis: precipitation_sum (mm), \
temperature_2m_max e temperature_2m_min (°C), wind_speed_10m_max e wind_gusts_10m_max (km/h).
- Territory: municípios têm territory_type 'municipality'; o estado é 'state'. BORDERS liga municípios vizinhos.
- EXPOSED_TO e PRODUCES têm valores por ano (r.year): filtre sempre um ano. value_added está em mil reais.

COBERTURA DOS DADOS:
{coverage}

REGRAS:
1. Resultado vazio significa "não há registro na fonte", nunca "não ocorreu". Valor ausente não é zero.
2. Registros no mesmo lugar e período têm possível associação. Nunca afirme causa.
3. Nunca some Damage com EconomicLoss: o mesmo valor pode estar nos dois.
4. Presença de atividade ou cultura é exposição, não perda.
5. Danos e prejuízos são declarados, mesmo quando o desastre é reconhecido. Diga isso ao citá-los.
6. Cite o período e a unidade dos números.

CYPHER:
- Datas: d.started_on >= date('2023-01-01'). Retorne propriedades (d.typology), nunca o nó inteiro.
- Use no máximo {max_rows} linhas. Para contagens, agregue com count(DISTINCT d).
- Para achar um município, use o nome exato com acentos: t.name = 'São Sebastião'.
- Ao listar desastres, inclua d.disaster_id para permitir a conferência.
- Coloque o WHERE logo depois do MATCH que ele filtra, antes de qualquer OPTIONAL MATCH.

EXEMPLOS:
Municípios com mais desastres em 2023:
MATCH (d:Disaster)-[:OCCURRED_IN]->(t:Territory)
WHERE d.started_on >= date('2023-01-01') AND d.started_on <= date('2023-12-31')
RETURN t.name AS municipio, count(DISTINCT d) AS desastres ORDER BY desastres DESC LIMIT 10

Mortes declaradas em São Sebastião:
MATCH (d:Disaster)-[:OCCURRED_IN]->(t:Territory) MATCH (d)-[:HAS_DAMAGE]->(x:Damage)
WHERE t.name = 'São Sebastião' AND x.item = 'Mortos'
RETURN d.disaster_id AS disaster_id, d.started_on AS inicio, x.quantity AS mortes ORDER BY inicio DESC LIMIT 20

Vizinhos de Bertioga que produzem banana em 2023:
MATCH (a:Territory)-[:BORDERS]->(b:Territory)-[p:PRODUCES]->(c:Crop)
WHERE a.name = 'Bertioga' AND c.name STARTS WITH 'Banana' AND p.year = 2023
RETURN b.name AS municipio, p.production AS producao, p.production_unit AS unidade LIMIT 20

Hoje é {today}."""


class AiError(Exception):
    """Falha do servidor de IA. A mensagem pode ser mostrada ao usuário."""


def instructions(db: Connection) -> str:
    known, ends = schema(), edge_ends()
    sources = db.execute("SELECT id, name, coverage_start, coverage_end FROM app.source ORDER BY id").fetchall()
    covered = db.execute(
        """SELECT count(*) AS n FROM app.territory t WHERE territory_type = 'municipality'
           AND EXISTS (SELECT FROM app.weather_observation w WHERE w.ibge_code = t.ibge_code)"""
    ).fetchone()["n"]
    lines = []
    for source in sources:
        if source["id"] != "ibge":
            start, end = source["coverage_start"], source["coverage_end"]
            lines.append(f"- {source['name']}: {f'{start} a {end}' if start else 'por ano, ou ainda não coletada'}")
    lines.append(f"- O clima só foi coletado para {covered} de 645 municípios.")
    typologies = [r["typology"] for r in db.execute("SELECT DISTINCT typology FROM app.disaster_record ORDER BY 1")]
    return INSTRUCTIONS.format(
        nodes="\n".join(f"- {label}: {', '.join(properties)}" for label, properties in known["node"].items()),
        edges="\n".join(
            f"- {label}: {ends[label][0]} -> {ends[label][1]}" + (f" ({', '.join(p)})" if p else "")
            for label, p in known["edge"].items()
        ),
        typologies=", ".join(typologies) or "nenhuma carregada",
        coverage="\n".join(lines),
        max_rows=MAX_ROWS,
        today=today().isoformat(),
    )


def host() -> str:
    return httpx.URL(settings().ai_base_url).host


def _connection(own_key: str | None = None) -> dict[str, Any]:
    config = settings()
    key = own_key if config.require_ai_key else config.ai_api_key
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    if host() == "api.anthropic.com":
        headers["anthropic-version"] = "2023-06-01"
    return {"base_url": config.ai_base_url.rstrip("/") + "/", "headers": headers}


def is_up() -> bool:
    try:
        with httpx.Client(**_connection()) as client:
            response = client.get("models", timeout=3)
            # Sem a chave do visitante, o provedor recusa o pedido, mas está no ar.
            return response.is_success or (settings().require_ai_key and response.is_client_error)
    except httpx.HTTPError:
        return False


async def _post(client: httpx.AsyncClient, body: dict[str, Any], models: list[str], seconds: float) -> httpx.Response:
    """Sem cota (429), passa ao modelo seguinte e tira o esgotado de models. Sobrecarregado, espera e repete."""
    deadline = time.monotonic() + seconds
    waits = iter(RETRY_WAITS)
    while True:
        left = max(1.0, deadline - time.monotonic())
        response = await client.post(
            "chat/completions", json=body | {"model": models[0]}, timeout=httpx.Timeout(left, connect=5)
        )
        if response.status_code == 429 and len(models) > 1:
            log.warning("limite de uso de %s: passando para %s", models.pop(0), models[0])
            continue
        wait = next(waits, None) if response.status_code in BUSY_STATUS else None
        if wait is None:
            return response
        asked = response.headers.get("retry-after", "")
        wait = max(wait, int(asked) if asked.isdecimal() else 0)
        if wait > MAX_RETRY_WAIT or time.monotonic() + wait >= deadline:
            return response
        log.warning("servidor de IA ocupado (HTTP %s): nova tentativa em %s s", response.status_code, wait)
        await asyncio.sleep(wait)


async def _complete(
    client: httpx.AsyncClient, models: list[str], messages: list[dict[str, Any]], tools: bool, seconds: float
) -> dict[str, Any]:
    body: dict[str, Any] = {"messages": messages}
    # Os modelos atuais da OpenAI e da Anthropic recusam temperature, e a OpenAI recusa max_tokens.
    if host() in ("api.openai.com", "api.anthropic.com"):
        body["max_completion_tokens"] = REASONING_TOKENS
        if host() == "api.openai.com":
            body["reasoning_effort"] = "none"  # Sem isto, a OpenAI recusa ferramentas nesta API desde o GPT-5.4.
    else:
        body |= {"temperature": 0, "max_tokens": ANSWER_TOKENS}
    if tools:
        body["tools"] = [TOOL]
    try:
        response = await _post(client, body, models, seconds)
        response.raise_for_status()
        message = response.json()["choices"][0]["message"]
    except httpx.TimeoutException as error:
        raise AiError("O servidor de IA demorou demais para responder") from error
    except httpx.HTTPStatusError as error:
        status, own_key = error.response.status_code, settings().require_ai_key
        # O provedor pode repetir a chave no texto do erro, e a do visitante não pode ir para o log.
        log.error("servidor de IA: HTTP %s: %s", status, "(texto omitido)" if own_key else error.response.text[:1000])
        if status == 429:
            raise AiError(NO_QUOTA_OWN_KEY if own_key else NO_QUOTA) from error
        # O Gemini responde 400 a uma chave inválida.
        if own_key and status in (400, 401, 403):
            raise AiError(REFUSED_OWN_KEY) from error
        raise AiError(f"O servidor de IA recusou o pedido (HTTP {status})") from error
    except httpx.HTTPError as error:
        log.error("servidor de IA: %s", error)
        raise AiError("O servidor de IA não respondeu") from error
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise AiError("O servidor de IA devolveu uma resposta inesperada") from error
    return message


def _clean(text: str | None) -> str:
    """Alguns modelos escrevem o raciocínio no próprio texto."""
    return re.sub(r"<think>.*?(</think>|$)", "", text or "", flags=re.DOTALL).strip()


def sources_of(query: str) -> list[dict[str, str]]:
    found = dict.fromkeys(ORIGIN[name] for name in ORIGIN if name in labels_used(query))
    # O território aparece em quase toda consulta; só é a fonte quando é o único dado usado.
    if len(found) > 1:
        found.pop(ORIGIN["Territory"], None)
    return [{"source_id": source, "evidence_class": evidence} for source, evidence in found]


def _query(arguments: Any) -> dict[str, Any]:
    """Executa uma chamada da ferramenta. Erros do modelo viram texto, para que ele corrija."""
    event: dict[str, Any] = {
        "type": "query",
        "cypher": "",
        "columns": [],
        "rows": [],
        "truncated": False,
        "error": None,
    }
    try:
        parsed = json.loads(arguments) if isinstance(arguments, str) else arguments
        event["cypher"] = str(parsed["cypher"])
    except (ValueError, KeyError, TypeError):
        return event | {"error": "Argumentos inválidos. Envie um objeto JSON com o campo cypher.", "sources": []}
    try:
        event["cypher"] = validate(event["cypher"])
        event["columns"], rows = graph.explore(event["cypher"], MAX_ROWS)
        # O navegador recebe as mesmas linhas que o modelo, para que a tabela sustente a resposta.
        size = 0
        for row in rows:
            size += len(json.dumps(row, ensure_ascii=False, default=str)) + 1
            if size > RESULT_CHARS:
                break
            event["rows"].append(row)
        event["truncated"] = len(event["rows"]) < len(rows) or len(rows) >= MAX_ROWS
    except (InvalidQuery, graph.QueryFailed) as error:
        event["error"] = str(error)
    return event | {"sources": sources_of(event["cypher"])}


def _result_text(event: dict[str, Any]) -> str:
    if event["error"]:
        return f"ERRO: {event['error']}"
    if not event["rows"] and not event["truncated"]:
        return (
            "Nenhuma linha. Confira nomes, datas e cobertura. Isso significa que não há registro na fonte, "
            "e não que nada ocorreu."
        )
    lines = [json.dumps(row, ensure_ascii=False, default=str) for row in event["rows"]]
    text = f"Colunas: {json.dumps(event['columns'], ensure_ascii=False)}\n" + "\n".join(lines)
    if event["truncated"]:
        text += f"\n(Resultado cortado: {len(lines)} linhas mostradas. Agregue ou filtre se precisar de todas.)"
    return text


async def converse(
    system: str, question: str, history: list[dict[str, str]], own_key: str | None = None
) -> AsyncIterator[dict[str, Any]]:
    """Gera eventos 'thinking', 'query' e, por fim, 'answer'. Levanta AiError ou graph.GraphUnavailable.

    Assíncrona para que o cancelamento da pergunta feche a conexão e o servidor de IA pare de gerar.
    """
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for turn in history:
        messages += [{"role": "user", "content": turn["question"]}, {"role": "assistant", "content": turn["answer"]}]
    messages.append({"role": "user", "content": question})
    deadline = time.monotonic() + TOTAL_SECONDS
    consulted = False
    models = list(settings().ai_models)
    async with httpx.AsyncClient(**_connection(own_key)) as client:
        for step in range(MAX_STEPS + 1):
            yield {"type": "thinking", "step": step + 1}
            last = step == MAX_STEPS
            if last:
                messages.append(
                    {
                        "role": "user",
                        "content": "Responda agora, no idioma da pergunta, só com os dados já obtidos. "
                        "Diga o que faltou.",
                    }
                )
            message = await _complete(client, models, messages, not last, deadline - time.monotonic())
            calls = [] if last else (message.get("tool_calls") or [])
            if not calls:
                answer = _clean(message.get("content"))
                if not answer:
                    raise AiError("O modelo não produziu uma resposta")
                yield {"type": "answer", "text": answer, "consulted": consulted, "model": models[0]}
                return
            messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": calls})
            for position, call in enumerate(calls):
                if position < MAX_CALLS:
                    event = await run_in_threadpool(_query, call.get("function", {}).get("arguments"))
                    consulted = consulted or not event["error"]
                    yield event
                    content = _result_text(event)
                else:
                    content = "ERRO: consultas demais de uma vez. Envie esta de novo, se ainda precisar."
                messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": content})
