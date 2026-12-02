# Tasks: Perguntar ao grafo

- [X] T001 Acrescentar `/ask`, `/ask/status` e os eventos em `specs/001-inteligencia-climatica-sp/contracts/openapi.yaml`
- [X] T002 Criar a tabela `ask_log` em `backend/alembic/versions/0011_ask_log.py` e seu expurgo em `infra/maintenance.sh`
- [X] T003 [US1] Escrever os testes do validador em `backend/tests/unit/test_cypher.py` e implementá-lo em `backend/mapatempo/ai/cypher.py`
- [X] T004 [US1] Escrever os testes da conversa em `backend/tests/integration/test_api_ask.py`, com servidor de IA falso, e implementar `backend/mapatempo/ai/chat.py` e `backend/mapatempo/api/ask.py`
- [X] T005 [US1] Criar `frontend/src/pages/Ask.tsx` e seus testes em `frontend/tests/ask.test.tsx`
- [X] T006 [US2] Configurar `AI_BASE_URL`, `AI_MODEL` e `AI_API_KEY` em `docker-compose.yml`, `docker-compose.override.yml` e `.env.example`, e documentar em `README.md`
- [X] T007 Testar de ponta a ponta com um llama.cpp real
- [ ] T008 Medir SC-003 com 10 perguntas reais e o modelo escolhido pelo responsável. Até atingir 8 de 10, manter `AI_BASE_URL` vazio em produção (FR-009)
