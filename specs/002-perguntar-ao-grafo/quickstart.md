# Quickstart: validar Perguntar ao grafo

Antes, siga o [quickstart da feature 001](../001-inteligencia-climatica-sp/quickstart.md) até ter os dados carregados e o schema do grafo. Contrato: `/ask` e `/ask/status` em [openapi.yaml](../001-inteligencia-climatica-sp/contracts/openapi.yaml). Registro: [data-model.md](data-model.md).

## Pré-requisitos

- Um serviço de IA no `.env`: `AI_BASE_URL`, `AI_MODEL` e, se ele exigir, `AI_API_KEY`. As opções estão no `docs/MANUAL.md`.
- `docker compose up -d --wait api` depois de mudar o `.env`.

## Testes automáticos

```bash
./test.sh            # inclui tests/unit/test_cypher.py e tests/integration/test_api_ask.py, com servidor de IA falso
./test.sh --graph    # também confere no PuppyGraph o grafo e o papel só de leitura (tests/integration/test_graph.py)
```

Esperado: tudo passa.

## Cenários

| # | Passo | Esperado |
|---|---|---|
| 1 | `AI_BASE_URL` vazio. Abrir **Perguntar** | A tela diz que a IA não está configurada. As outras telas funcionam (US2, FR-008) |
| 2 | IA configurada, mas fora do ar. Abrir **Perguntar** | `GET /api/v1/ask/status` traz `reachable: false`, e a tela avisa (US2) |
| 3 | Perguntar "quais municípios tiveram mais desastres em 2023?" | Andamento, cada consulta com tabela, fonte, classe e cobertura, e por fim a resposta, marcada como de IA e não verificada, com o modelo (US1, FR-002, FR-003, FR-010) |
| 4 | Clicar em um `disaster_id` da tabela | A origem do registro abre (US1-4) |
| 5 | Fazer uma pergunta de acompanhamento | A resposta considera a anterior (US1-5) |
| 6 | Com `REQUIRE_AI_KEY=0`, abrir uma segunda aba e perguntar durante a primeira pergunta | A segunda recebe "Há outras perguntas em andamento" |
| 7 | Cancelar uma pergunta em andamento | A fila é liberada, e `app.ask_log` registra `error = 'cancelada'` |
| 8 | `SELECT model, question, answer, error FROM app.ask_log ORDER BY at DESC LIMIT 5` | Uma linha por pergunta dos cenários 3 a 7 (FR-007) |
| 9 | Com `REQUIRE_AI_KEY=1`, abrir **Perguntar** | A tela pede a chave e diz qual provedor a recebe. Uma chave inválida gera uma mensagem clara (FR-011) |

## Limite de linhas (R1)

Depois de T012, `tests/unit/test_graph_explore.py` confere que `explore` para em 100 linhas, mesmo que o grafo devolva mais (como em `UNION` ou `collect()`). `tests/integration/test_api_ask.py` confere que o navegador recebe só as linhas que o modelo viu. Esperado: os dois passam.

## SC-003, antes de produção (FR-009)

```bash
docker compose run --rm tools python -m tests.performance.accuracy
```

Uma pessoa compara cada resposta com o resultado conhecido. Com menos de 8 acertos em 10, `AI_BASE_URL` fica vazio em produção. Repita para cada modelo de `AI_MODEL` e registre o resultado em [tasks.md](tasks.md), T008.
