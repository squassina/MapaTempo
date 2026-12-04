# Data Model: Perguntar ao grafo

A feature lê o grafo da feature 001 ([data-model](../001-inteligencia-climatica-sp/data-model.md), [grafo](../001-inteligencia-climatica-sp/contracts/graph.md)) e só grava o registro das perguntas. A forma do pedido e dos eventos está no [contrato](../001-inteligencia-climatica-sp/contracts/openapi.yaml), em `/ask` e `AskEvent`.

## `app.ask_log`

Uma linha por pergunta, inclusive as que falham ou são canceladas (FR-007). Migração `backend/alembic/versions/0011_ask_log.py`.

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | bigint | Gerado |
| `at` | timestamptz | Quando a pergunta terminou |
| `user_email` | text | `X-Forwarded-Email`, até 320 caracteres, ou `anônimo` em desenvolvimento |
| `model` | text | Modelo que respondeu. Sem resposta, o primeiro de `AI_MODEL` (FR-010) |
| `question` | text | Até 1.000 caracteres, validado no pedido |
| `queries` | jsonb | Lista de `{cypher, rows, error}`. Guarda a quantidade de linhas, e não as linhas |
| `answer` | text | Nulo quando não houve resposta |
| `error` | text | Mensagem mostrada ao usuário, ou `cancelada`. Nulo quando houve resposta |
| `duration_ms` | integer | Do início ao fim da pergunta |

- **Resultado**: exatamente um destes vale: `answer` preenchido, `error` com a mensagem ou `error = 'cancelada'`.
- **Retenção**: 180 dias, como `app.access_log`. Quem apaga é `infra/maintenance.sh`.
- **Acesso**: só `app_rw` grava. A API não lê esta tabela.

## Limites da conversa

Os valores estão na tabela de [plan.md](plan.md#technical-context). Depois de [R1](research.md#r1-limite-de-linhas-por-consulta-fr-004), o limite de 100 linhas vale para as linhas lidas do resultado, e não só para o `LIMIT` escrito na consulta.
