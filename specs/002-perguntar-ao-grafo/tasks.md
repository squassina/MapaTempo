# Tasks: Perguntar ao grafo

- [X] T001 Acrescentar `/ask`, `/ask/status` e os eventos em `specs/001-inteligencia-climatica-sp/contracts/openapi.yaml`
- [X] T002 Criar a tabela `ask_log` (colunas e regras em data-model.md, `app.ask_log`) em `backend/alembic/versions/0011_ask_log.py` e seu expurgo em `infra/maintenance.sh`
- [X] T003 [US1] Escrever os testes do validador em `backend/tests/unit/test_cypher.py` e implementá-lo em `backend/mapatempo/ai/cypher.py`
- [X] T004 [US1] Escrever os testes da conversa em `backend/tests/integration/test_api_ask.py`, com servidor de IA falso, e implementar `backend/mapatempo/ai/chat.py` e `backend/mapatempo/api/ask.py`
- [X] T005 [US1] Criar `frontend/src/pages/Ask.tsx` e seus testes em `frontend/tests/ask.test.tsx`
- [X] T006 [US2] Configurar `AI_BASE_URL`, `AI_MODEL` e `AI_API_KEY` em `docker-compose.yml`, `docker-compose.override.yml` e `.env.example`, e documentar em `README.md`
- [X] T007 Testar de ponta a ponta com um llama.cpp real
- [X] T008 Medir SC-003 com 10 perguntas reais e o modelo escolhido pelo responsável. Até atingir 8 de 10, manter `AI_BASE_URL` vazio em produção (FR-009). As perguntas e os resultados conhecidos estão em `backend/tests/performance/accuracy.py`. Resultado em 2026-12-02: `gemini-3.5-flash-lite` acertou 10 de 10, com as perguntas 6 e 7 repetidas após HTTP 429. `gemini-3.1-flash-lite`, usado como reserva, ainda não foi medido nas 10 e errou a pergunta 7, que passou a acertar depois de T011. Cada outro modelo precisa da sua própria medição
- [X] T009 Permitir Claude, OpenAI ou Gemini no chat do próprio PuppyGraph, só em desenvolvimento, com `PUPPYGRAPH_AI_*` em `docker-compose.override.yml`, `.env.example` e `README.md`
- [X] T010 [US1] Aceitar Claude, OpenAI e Gemini na tela Perguntar, repetir pedidos com HTTP 503 e 529, passar ao modelo seguinte com HTTP 429 e informar o modelo de cada resposta, em `backend/mapatempo/ai/chat.py`, com testes em `backend/tests/integration/test_api_ask.py`
- [X] T011 [US1] Recusar propriedade usada no nó ou na relação errada em `backend/mapatempo/ai/cypher.py`, com testes em `backend/tests/unit/test_cypher.py`

## Revisão de 2026-12-04 (research.md)

T012, T013 e T014 são independentes e podem ser feitas em paralelo. T012 e T013 escrevem o teste antes da correção, e o teste deve falhar antes dela.

- [X] T012 [P] [US1] Limitar as linhas na leitura (research.md, R1). Em `backend/tests/unit/test_graph_explore.py`, substituir `graph.driver` por um falso cuja sessão devolve 250 registros e conferir que `graph.explore(text, limit=100)` devolve 100 linhas. Em `backend/tests/integration/test_api_ask.py`, fazer o `graph.explore` falso devolver 100 linhas de cerca de 200 caracteres cada e conferir que o evento `query` traz só as linhas que couberam em `RESULT_CHARS`, com `truncated: true`. Depois, em `backend/mapatempo/graph.py`, dar a `explore` o parâmetro `limit` e ler o resultado com `itertools.islice(result, limit)`. Em `backend/mapatempo/ai/chat.py`, passar `MAX_ROWS` em `_query` e fazer `_result_text` cortar `event["rows"]` e marcar `truncated` quando alguma linha ficar de fora. Não mudar `validate` nem o contrato `AskEvent`
- [X] T013 [P] [US1] Usar a data de São Paulo nas instruções (research.md, R2). Em `backend/tests/integration/test_api_ask.py`, ou no teste que já confere `chat.instructions`, fixar o relógio às 23:30 de 2026-12-04 em `America/Sao_Paulo` (02:30 UTC de 2026-12-05) e conferir `Hoje é 2026-12-04`. Depois, em `backend/mapatempo/ai/chat.py`, trocar `date.today()` pelo `today()` de `backend/mapatempo/config.py`, criado em T082 da feature 001 (sem T082, usar `datetime.now(ZoneInfo("America/Sao_Paulo")).date()`)
- [X] T014 [P] **Descartada em 2026-12-04**: exigiria uma função a mais para poupar uma leitura de arquivo que já fica em cache. Em `backend/mapatempo/ai/cypher.py`, fazer `edge_ends()` reutilizar o documento lido por `schema()`, em vez de ler e interpretar `SCHEMA` de novo. `backend/tests/unit/test_cypher.py` deve passar sem mudança
- [ ] T015 Rodar `./test.sh` (backend: 184 testes passaram em 2026-12-04) e os cenários de `specs/002-perguntar-ao-grafo/quickstart.md`. Depois, na revisão de 2026-12-04 em `specs/002-perguntar-ao-grafo/plan.md`, marcar o FR-004 como aprovado

## Dashboard público (2026-12-29)

- [X] T016 [US1] Exigir a chave de IA do visitante com `REQUIRE_AI_KEY` (FR-011, FR-012), em `backend/mapatempo/ai/chat.py`, `backend/mapatempo/api/ask.py` e `frontend/src/pages/Ask.tsx`, com testes
- [ ] T017 Retirar o oauth2-proxy e o usuário dos registros, e limitar as requisições por IP (constituição v2.0.0, FR-015 da feature 001)
