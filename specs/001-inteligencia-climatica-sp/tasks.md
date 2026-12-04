---

description: "Tarefas de implementação do piloto São Paulo"
---

# Tasks: Dashboard de Inteligência Climática e Territorial, piloto São Paulo

**Input**: Design documents from `/specs/001-inteligencia-climatica-sp/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: incluídos, pois o critério de aceite 7 do MVP os exige. Escreva cada teste antes da implementação e confirme que ele falha.

**Organization**: tarefas agrupadas por história, para entrega e teste independentes.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: pode rodar em paralelo (arquivos diferentes, sem dependência de tarefa incompleta)
- **[Story]**: história da spec (US1 a US5)
- "Restrições" aponta para a definição canônica em [data-model.md](data-model.md), no formato `Entidade.campo`
- *R*n*, *S*n* e "cenário n" remetem a [research.md](research.md), [plan.md](plan.md#spikes-de-entrada) e [quickstart.md](quickstart.md)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: projeto executável e vazio

- [X] T001 Criar `backend/pyproject.toml` e `backend/uv.lock` com Python 3.13, as dependências de R10 e o grupo dev (pytest, ruff, jsonschema, PyYAML), além do pacote `backend/mapatempo/__init__.py` e do marcador pytest `graph`, que fica fora da execução padrão
- [X] T002 [P] Criar o projeto Vite com React e TypeScript em `frontend/package.json`, com MapLibre GL JS, ECharts, Vitest, Testing Library e um script que gera `frontend/src/api/schema.d.ts` a partir de `specs/001-inteligencia-climatica-sp/contracts/openapi.yaml`
- [X] T003 [P] Criar `.gitignore` e `.env.example` na raiz, com senhas sem valor padrão, e garantir que `.env`, payloads e backups não sejam versionados
- [X] T004 Criar `backend/Dockerfile` com estágio que compila o frontend, alvo `prod` sem dependências de teste e alvo `dev` com elas, executando como usuário não root
- [X] T005 Criar `docker-compose.yml` com `db` (PostGIS sobre PostgreSQL 17), `puppygraph` 1.21.0 (ulimit nofile 65536 e `QUERY_TIMEOUT`) e `api`, com healthchecks, volumes persistentes e nenhuma porta publicada, e `docker-compose.override.yml` com a API em `127.0.0.1:8000` e o alvo `dev`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: spikes, banco completo, ingestão comum, territórios e casca da API

**⚠️ CRITICAL**: nenhuma história começa antes do fim desta fase. Todas as tabelas ficam aqui porque as migrações Alembic são lineares.

### Spikes

- [X] T006 Executar S1 com uma view e uma aresta de teste no PuppyGraph 1.21.0, verificando leitura de views, parâmetros por Bolt, alias em arestas e usuário só de leitura, e registrar o resultado em `specs/001-inteligencia-climatica-sp/research.md` (R5); se falhar, aplicar a alternativa do plano em `contracts/graph.md`. Exige 8 GB de RAM livres
- [ ] T007 [P] Executar S2 no servidor final, com um GET em `avisos/ativos`, guardar a resposta completa, confirmar o fuso e as chaves além de `hoje`, e registrar em `specs/001-inteligencia-climatica-sp/research.md` (R3). Depende de uma pessoa com acesso ao servidor. Não bloqueia as histórias 1 a 4
- [X] T008 [P] Obter do responsável pelo produto a decisão S3 sobre a licença do Open-Meteo e registrá-la em `specs/001-inteligencia-climatica-sp/research.md` (R2). Bloqueia a carga estadual (T038), não o código

### Banco

- [X] T009 Configurar o Alembic em `backend/alembic.ini` e `backend/alembic/env.py`, a configuração por ambiente em `backend/mapatempo/config.py` e o pool psycopg em `backend/mapatempo/db.py`
- [X] T010 Criar em `backend/alembic/versions/0001_base.py` a extensão PostGIS, os schemas `app` e `graph`, os papéis `app_rw` e `puppygraph_ro`, os tipos comuns, as tabelas de ingestão, `territory` e `access_log`, e a carga inicial de `source` com licença, atribuição e limitações. Licença não confirmada fica nula. Restrições em data-model.md: `Tipos comuns.evidence_class`, `Tipos comuns.value_status`, `Tipos comuns.quality_status`, `source.id`, `ingestion_run.mode`, `ingestion_run.status`, `ingestion_run.watermark`, `raw_record.request_params`, `raw_record.sha256`, `data_quality_issue.severity`, `territory.ibge_code`, `territory.territory_type`, `territory.geom`, `territory.query_point`, `access_log.at`; e, para toda tabela (P), `Colunas de proveniência.id`, `Colunas de proveniência.source_id`, `Colunas de proveniência.external_id`, `Colunas de proveniência.raw_record_id`, `Colunas de proveniência.raw_locator`, `Colunas de proveniência.ingestion_run_id`, `Colunas de proveniência.source_updated_at`, `Colunas de proveniência.retrieved_at`, `Colunas de proveniência.evidence_class`, `Colunas de proveniência.quality_status`, `Colunas de proveniência.created_at`, `Colunas de proveniência.updated_at`
- [X] T011 Criar em `backend/alembic/versions/0002_weather_disasters.py` as tabelas `weather_observation`, `disaster_record`, `damage_record` e `economic_loss`, com chaves naturais e índices. Restrições em data-model.md: `weather_observation.ibge_code`, `weather_observation.variable`, `weather_observation.value`, `weather_observation.value_status`, `weather_observation.unit`, `weather_observation.valid_from`, `weather_observation.valid_to`, `weather_observation.local_date`, `weather_observation.model`, `disaster_record.external_id`, `disaster_record.started_on`, `disaster_record.registered_on`, `disaster_record.ended_on`, `disaster_record.recognition_status`, `damage_record.disaster_id`, `damage_record.external_id`, `damage_record.category`, `damage_record.measure`, `damage_record.quantity`, `damage_record.amount_corrected`, `damage_record.price_base`, `economic_loss.disaster_id`, `economic_loss.external_id`, `economic_loss.loss_type`, `economic_loss.amount_nominal`, `economic_loss.amount_corrected`, `economic_loss.currency`, `economic_loss.price_base`
- [X] T012 Criar em `backend/alembic/versions/0003_exposure.py` as tabelas `economic_activity` (com suas quatro linhas), `crop`, `municipal_indicator` e `agricultural_production`. Restrições em data-model.md: `economic_activity.id`, `economic_activity.sidra_variable`, `crop.id`, `municipal_indicator.ibge_code`, `municipal_indicator.indicator`, `municipal_indicator.activity_id`, `municipal_indicator.year`, `municipal_indicator.value`, `municipal_indicator.value_status`, `agricultural_production.ibge_code`, `agricultural_production.crop_id`, `agricultural_production.year`, `agricultural_production.value_status`
- [X] T013 Criar em `backend/alembic/versions/0004_alerts.py` as tabelas `weather_alert` e `alert_territory`. Restrições em data-model.md: `weather_alert.external_id`, `weather_alert.risks`, `weather_alert.instructions`, `weather_alert.valid_from`, `weather_alert.valid_to`, `weather_alert.geom`, `alert_territory.alert_id`, `alert_territory.ibge_code`
- [X] T014 Criar em `backend/tests/conftest.py` um banco de teste separado, migrado do zero, com isolamento por teste e bloqueio de acesso HTTP externo, e em `backend/tests/integration/test_migrations.py` a verificação das chaves naturais e das restrições de nulidade entre valor e status

### Ingestão comum e territórios

- [X] T015 [P] Escrever `backend/tests/unit/test_ingest_common.py` e `backend/tests/integration/test_ingest_run.py` para: timeout, tentativas, `Retry-After`, 4xx sem repetição, aborto após 5 falhas, payload gravado antes da transformação, payload repetido sem novo arquivo, lock ocupado (código 3), execução órfã marcada `failed` e watermark intacto após rollback
- [X] T016 Implementar `backend/mapatempo/ingest/common.py` com cliente HTTP, gravação bruta atômica por SHA-256, ciclo de vida da execução, advisory lock, upsert e problemas de qualidade, conforme `contracts/ingestion-cli.md`. Restrições em data-model.md: `raw_record.storage_path`, `raw_record.sha256`, `ingestion_run.status`, `ingestion_run.watermark`
- [X] T017 Implementar a CLI em `backend/mapatempo/ingest/__main__.py` com argumentos, códigos de saída e JSON final de `contracts/ingestion-cli.md`, e seus testes em `backend/tests/unit/test_ingest_cli.py`
- [X] T018 [P] Salvar recortes reais de municípios e malha em `backend/tests/fixtures/ibge/` e escrever `backend/tests/integration/test_ibge.py` para geometria inválida, campo ausente, hierarquia estado-município e repetição sem duplicar
- [X] T019 Implementar `backend/mapatempo/ingest/ibge.py` (R4), carregando o estado 35 e seus municípios. A carga real só é `succeeded` com 645 municípios e 645 geometrias. Restrições em data-model.md: `territory.ibge_code`, `territory.parent_code`, `territory.geom`, `territory.query_point`

### Casca da aplicação

- [X] T020 [P] Escrever `backend/tests/integration/test_app.py` para `/health` (banco e grafo, inclusive grafo fora do ar), registro de acesso e resposta 401 sem cabeçalho de usuário em modo de produção, e o validador de respostas contra o contrato em `backend/tests/contract.py`
- [X] T021 Implementar `backend/mapatempo/api/__init__.py` com a aplicação, `/api/v1/health`, o middleware de `access_log`, a exigência do cabeçalho do oauth2-proxy em produção, os erros padronizados e a entrega do frontend compilado, e `backend/mapatempo/api/models.py` com `FactRef`, `Coverage`, `Metric` e paginação por cursor
- [X] T022 [P] Criar a casca do frontend em `frontend/src/App.tsx`, o cliente tipado em `frontend/src/api/client.ts` e os componentes `frontend/src/components/EvidenceBadge.tsx` (texto e ícone por classe) e `frontend/src/components/AsyncState.tsx` (carregando, erro, vazio e sem cobertura), com testes em `frontend/tests/components.test.tsx`

**Checkpoint**: `ingest ibge` carrega 645 municípios (cenário 1, sem população e PIB), `/health` responde e os testes passam.

---

## Phase 3: User Story 1 - Investigar um evento em um município (Priority: P1) 🎯 MVP

**Goal**: mapa, série, métricas e desastres de um município e período, com danos e prejuízos.

**Independent Test**: abrir São Sebastião (3550704), fevereiro de 2023, e conferir a série e o desastre de 18/02/2023 com os arquivos de origem (cenários 2, 3 e 4).

### Tests for User Story 1

- [X] T023 [P] [US1] Criar `backend/tests/fixtures/atlas/` com um XLSX reduzido a partir de linhas reais e escrever `backend/tests/integration/test_atlas.py` para: 56 mortes e R$ 600.000,00 / R$ 633.484,78 em `SP-F-3550704-13214-20230218`; zero sem linha de dano; fator zero com corrigido nulo; total sem partes virando `unspecified`; divergência de total; coluna ausente sem gravar fatos; protocolo removido preservado; repetição sem duplicar
- [X] T024 [P] [US1] Criar `backend/tests/fixtures/open_meteo/` e escrever `backend/tests/integration/test_open_meteo.py` para: dia local com limites em UTC, unidade inesperada, nulos finais, valor suspeito, incremental de 10 dias, fim da cota como `partial`, retomada do backfill e repetição sem duplicar
- [X] T025 [P] [US1] Escrever `backend/tests/integration/test_api_territories.py`, `backend/tests/integration/test_api_weather.py` e `backend/tests/integration/test_api_events.py`, validando contrato, filtros, paginação, período excedido (422), município inexistente (404), dias sem dado e período sem cobertura com contagem nula

### Implementation for User Story 1

- [X] T026 [P] [US1] Implementar `backend/mapatempo/ingest/atlas.py` (R1): localizar o XLSX na página, ler valores originais, corrigidos e a data-base da planilha de correção, filtrar SP e mapear danos e prejuízos. Restrições em data-model.md: `disaster_record.external_id`, `disaster_record.registered_on`, `disaster_record.recognition_status`, `disaster_record.evidence_class`, `damage_record.external_id`, `damage_record.quantity`, `damage_record.amount_corrected`, `damage_record.evidence_class`, `economic_loss.external_id`, `economic_loss.sector`, `economic_loss.amount_nominal`, `economic_loss.amount_corrected`, `economic_loss.price_base`, `economic_loss.evidence_class`
- [X] T027 [P] [US1] Implementar `backend/mapatempo/ingest/open_meteo.py` (R2) com `era5_seamless`, lotes de municípios, cálculo conservador de chamadas ponderadas, limites por minuto, hora e dia, incremental e backfill retomável desde 01/01/2023. Restrições em data-model.md: `weather_observation.value`, `weather_observation.unit`, `weather_observation.local_date`, `weather_observation.model`, `weather_observation.evidence_class`, `weather_observation.quality_status`
- [X] T028 [P] [US1] Implementar `/territories` e `/territories/map` em `backend/mapatempo/api/territories.py`, com saída em EPSG:4326
- [X] T029 [P] [US1] Implementar `/weather/series` em `backend/mapatempo/api/weather.py`, com modelo, resolução e limitações da fonte
- [X] T030 [P] [US1] Implementar `/events` e `/events/{id}` em `backend/mapatempo/api/events.py`
- [X] T031 [US1] Implementar `/dashboard/summary` em `backend/mapatempo/api/summary.py`, com testes em `backend/tests/integration/test_api_summary.py` que provem que danos materiais e prejuízos nunca são somados e que ausência não vira zero
- [X] T032 [P] [US1] Implementar os filtros na URL em `frontend/src/filters.ts` e `frontend/src/components/FilterBar.tsx` (município, período e fenômeno), com testes em `frontend/tests/filters.test.ts`
- [X] T033 [P] [US1] Implementar `frontend/src/components/TerritoryMap.tsx` só com as malhas da API, sem tiles externos, com legenda, escala, fonte, data de atualização e seleção de município também por teclado via busca
- [X] T034 [P] [US1] Implementar `frontend/src/components/WeatherChart.tsx` com lacunas visíveis, unidade, modelo, resolução, rótulo "estimado" e aviso de subestimação de extremos
- [X] T035 [P] [US1] Implementar `frontend/src/components/MetricCard.tsx` e `frontend/src/components/EventTable.tsx` com período, unidade, cobertura, fonte e atualização
- [X] T036 [US1] Montar `frontend/src/pages/Dashboard.tsx` com T032 a T035 e testar em `frontend/tests/dashboard.test.tsx` que o fenômeno filtra mapa, métricas e tabela, mas não a série
- [X] T037 [US1] Implementar `frontend/src/pages/EventDetail.tsx` com reconhecimento, danos, prejuízos nominais e corrigidos com data-base, série na janela de −3 a +7 dias e "não informado", com testes em `frontend/tests/event-detail.test.tsx`
- [ ] T038 [US1] Carregar Atlas e São Sebastião, validar os cenários 2, 3 e 4 de `specs/001-inteligencia-climatica-sp/quickstart.md` e, após T008, iniciar o backfill estadual

**Checkpoint**: a história 1 funciona sozinha e pode ser demonstrada.

---

## Phase 4: User Story 2 - Rastrear qualquer valor até a origem (Priority: P1)

**Goal**: proveniência e payload original de qualquer valor em até 2 cliques.

**Independent Test**: escolher um valor de cada fonte carregada e achá-lo no payload original (cenário 5).

### Tests for User Story 2

- [X] T039 [P] [US2] Escrever `backend/tests/integration/test_api_evidence.py` para os oito `fact_type` do contrato, campos não informados, ID inexistente, download com `attachment` e `nosniff`, conteúdo idêntico ao SHA-256 e arquivo ausente no disco sem expor o caminho

### Implementation for User Story 2

- [X] T040 [US2] Implementar `/evidence/{fact_type}/{id}` e `/raw-records/{id}` em `backend/mapatempo/api/evidence.py`, com mapeamento fixo de tipo para tabela e transformações descritas por fonte. Restrições em data-model.md: `Colunas de proveniência.raw_record_id`, `Colunas de proveniência.raw_locator`, `raw_record.storage_path`
- [X] T041 [P] [US2] Implementar `frontend/src/components/ProvenancePanel.tsx`, com foco e fechamento por teclado, link de origem restrito a `http` e `https` e download do original, e testes em `frontend/tests/provenance.test.tsx`
- [X] T042 [US2] Ligar o painel a métricas, pontos da série, mapa, tabela, danos e prejuízos em `frontend/src/pages/Dashboard.tsx` e `frontend/src/pages/EventDetail.tsx`, informando quando a lista de fatos de uma métrica foi cortada
- [X] T043 [US2] Validar o cenário 5 de `specs/001-inteligencia-climatica-sp/quickstart.md` e o limite de 2 cliques de SC-002

**Checkpoint**: histórias 1 e 2 formam a primeira entrega utilizável.

---

## Phase 5: User Story 3 - Ver a exposição do território (Priority: P2)

**Goal**: população, PIB, setores e agricultura, cada um com seu ano.

**Independent Test**: comparar os indicadores de um município com a consulta direta ao SIDRA (cenário 7).

### Tests for User Story 3

- [X] T044 [P] [US3] Criar `backend/tests/fixtures/sidra/` e escrever `backend/tests/integration/test_sidra.py` para os símbolos `-`, `...`, `..` e `X`, último ano com valores por variável, unidade, variável ausente e repetição sem duplicar
- [X] T045 [P] [US3] Escrever `backend/tests/integration/test_api_exposure.py` para contrato, anos diferentes, indisponível diferente de zero e município inexistente

### Implementation for User Story 3

- [X] T046 [US3] Implementar `backend/mapatempo/ingest/sidra.py` com as tabelas 6579, 5938 e 5457 (R4), todas as culturas com produção em SP e consultas divididas se excederem o limite da API. Restrições em data-model.md: `municipal_indicator.value`, `municipal_indicator.value_status`, `municipal_indicator.evidence_class`, `agricultural_production.value_status`, `agricultural_production.evidence_class`, `crop.id`
- [X] T047 [US3] Implementar `/exposure/economy` e `/exposure/agriculture` em `backend/mapatempo/api/exposure.py`
- [X] T048 [US3] Implementar `frontend/src/components/ExposurePanel.tsx` com ano por indicador, aviso de anos diferentes, "não disponível" e proveniência, incluí-lo em `frontend/src/pages/Dashboard.tsx` e testar em `frontend/tests/exposure.test.tsx`
- [X] T049 [US3] Carregar o SIDRA e validar os cenários 1 e 7 de `specs/001-inteligencia-climatica-sp/quickstart.md`

**Checkpoint**: 645 municípios com população e PIB (SC-004).

---

## Phase 6: User Story 4 - Explorar a cadeia de evidências (Priority: P2)

**Goal**: navegar do desastre a município, alertas, exposição, danos, prejuízos e fontes.

**Independent Test**: comparar a cadeia do desastre de 18/02/2023 com os registros normalizados (cenários 6 e 10).

### Tests for User Story 4

- [X] T050 [P] [US4] Escrever `backend/tests/integration/test_graph.py`, com marcador `graph`, para os cinco invariantes de `contracts/graph.md`, um alerta de fixture que cruza a janela e outro fora dela
- [X] T051 [P] [US4] Escrever `backend/tests/integration/test_api_graph.py`, com driver substituído, para contrato, corte informado, limites, rótulo "possível associação", 404, timeout e grafo fora do ar (503)

### Implementation for User Story 4

- [X] T052 [US4] Criar em `backend/alembic/versions/0005_graph_views.py` as views de nós e arestas de `contracts/graph.md`, sem geometria, com IDs em texto e numéricos com precisão, e conceder a `puppygraph_ro` leitura apenas em `graph`. Restrição em data-model.md: `disaster_record.ended_on`; a janela da view não a substitui
- [X] T053 [US4] Criar `puppygraph/schema.json` no formato 1.x com os nove nós e as arestas de `contracts/graph.md`, e `backend/mapatempo/graph_schema.py`, que injeta a senha em memória e envia o schema por `POST /schema` de forma repetível
- [X] T054 [US4] Implementar `backend/mapatempo/graph.py` com driver único, timeout de 10 s e as consultas fixas, parametrizadas e limitadas, uma por ramo, sem aceitar Cypher do usuário
- [X] T055 [US4] Implementar `/graph/evidence-chain/{disaster_id}` e `/graph/neighborhood` em `backend/mapatempo/api/graph_routes.py`
- [X] T056 [US4] Implementar `frontend/src/components/GraphView.tsx` com ECharts e uma lista equivalente acessível, e `frontend/src/pages/Graph.tsx` com janela ajustável, expansão de um salto, aviso de corte, proveniência e indisponibilidade, com testes em `frontend/tests/graph.test.tsx`
- [X] T057 [US4] Ligar `frontend/src/pages/EventDetail.tsx` à tela de grafo e validar os cenários 6 e 10 de `specs/001-inteligencia-climatica-sp/quickstart.md`

**Checkpoint**: critérios 3 e 4 do MVP demonstrados.

---

## Phase 7: User Story 5 - Acompanhar alertas e a saúde das fontes (Priority: P3)

**Goal**: alertas oficiais coletados e estado de cada fonte, sem confundir falha com ausência.

**Independent Test**: simular a falha de uma fonte e conferir as demais e o painel (cenários 8 e 11).

### Tests for User Story 5

- [X] T058 [P] [US5] Criar `backend/tests/fixtures/inmet/` com a resposta de T007 (ou um recorte montado a partir de R3, identificado como tal) e escrever `backend/tests/integration/test_inmet.py` para filtro de geocódigos `35`, conversão de fuso, polígono inválido, aviso que some da fonte e repetição sem duplicar
- [X] T059 [P] [US5] Escrever `backend/tests/integration/test_api_alerts.py` e `backend/tests/integration/test_api_sources.py` para contrato, sobreposição de vigência, "sem cobertura", atraso, último sucesso após falha e erro sem segredos

### Implementation for User Story 5

- [X] T060 [P] [US5] Implementar `backend/mapatempo/ingest/inmet.py` (R3) e gravar `source.coverage_start` no primeiro sucesso, sem contornar bloqueios. Restrições em data-model.md: `weather_alert.external_id`, `weather_alert.valid_from`, `weather_alert.valid_to`, `weather_alert.geom`, `alert_territory.ibge_code`
- [X] T061 [P] [US5] Implementar `/alerts` em `backend/mapatempo/api/alerts.py`
- [X] T062 [P] [US5] Implementar `/data-sources/status` em `backend/mapatempo/api/sources.py`
- [X] T063 [US5] Implementar `frontend/src/components/AlertList.tsx`, incluí-lo em `frontend/src/pages/Dashboard.tsx` e `frontend/src/pages/EventDetail.tsx`, criar `frontend/src/pages/Sources.tsx` e testar em `frontend/tests/sources.test.tsx`
- [X] T064 [US5] Validar os cenários 8 e 11 de `specs/001-inteligencia-climatica-sp/quickstart.md`

**Checkpoint**: todas as histórias funcionam.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: produção e verificação final

- [ ] T065 [P] Criar `infra/Caddyfile` e o perfil `prod` em `docker-compose.yml` com Caddy e oauth2-proxy, cujo cabeçalho de usuário substitui qualquer valor enviado pelo cliente, e verificar no servidor que só o Caddy publica portas e que acesso sem login é negado. Exige domínio e cliente OIDC do responsável
- [X] T066 [P] Criar `infra/maintenance.sh` com backup do banco e dos payloads e expurgo de acessos. Restrição em data-model.md: `access_log.at`
- [X] T067 Testar a restauração do backup em um ambiente vazio e documentar os passos em `README.md`, junto com instalação, operação e atribuição das fontes
- [X] T068 [P] Criar `backend/tests/performance/measure.py`, que gera 4,7 milhões de observações sintéticas em um banco separado e mede o p95 das rotas e das consultas de grafo, e corrigir índices ou consultas até cumprir SC-006
- [X] T069 [P] Revisar os textos de `frontend/src/` para garantir a ausência de linguagem causal (SC-007) e o uso por teclado e em telas estreitas
- [X] T070 Criar `.github/workflows/ci.yml` com lint, testes de backend com PostGIS, testes e compilação do frontend, sem os testes `graph`, que exigem mais memória
- [ ] T071 Executar todos os cenários de `specs/001-inteligencia-climatica-sp/quickstart.md`, inclusive repetição de cargas (SC-003), conciliação do Atlas (SC-005) e o tempo de um analista real (SC-001), e registrar os resultados no mesmo arquivo

---

## Phase 9: Carga pura (R11)

**Purpose**: copiar os dados da fonte sem alteração e interpretar em SQL, para remodelar o grafo sem nova carga

**Independent Test**: os fatos derivados de `raw` são iguais, campo a campo, aos gravados pelo conector anterior

- [X] T072 Criar em `backend/alembic/versions/0006_atlas_raw.py` o schema `raw` do Atlas, o mapeamento `app.atlas_item` e as views materializadas. Restrições em data-model.md: `disaster_record.external_id`, `disaster_record.recognition_status`, `damage_record.quantity`, `damage_record.amount_corrected`, `economic_loss.amount_nominal`, `economic_loss.amount_corrected`
- [X] T073 Reduzir `backend/mapatempo/ingest/atlas.py` à cópia das planilhas e cobrir em `backend/tests/integration/test_atlas.py` a fidelidade de `raw` e a mudança de regra sem recarga
- [X] T074 Comparar os 15.300 registros derivados com os anteriores e registrar o resultado em `specs/001-inteligencia-climatica-sp/research.md`
- [X] T075 Converter o Open-Meteo em `backend/mapatempo/ingest/open_meteo.py` e em uma nova migração, medindo com `backend/tests/performance/measure.py` a atualização com 4,7 milhões de linhas. Fazer antes de T038
- [X] T076 [P] Converter o SIDRA em `backend/mapatempo/ingest/sidra.py` e em uma nova migração, preservando em `raw` os símbolos `-`, `...`, `..` e `X` e todas as culturas
- [X] T077 [P] Converter o INMET em `backend/mapatempo/ingest/inmet.py` e em uma nova migração, preservando em `raw` os avisos de todo o país e os horários sem fuso

---

## Phase 10: Divisas e onda de desastres

**Purpose**: seguir um evento de município em município pelas divisas

- [X] T078 Derivar as divisas em `backend/alembic/versions/0010_borders.py` e criar a aresta `BORDERS` em `puppygraph/schema.json`
- [X] T079 Implementar `/graph/wave/{disaster_id}` em `backend/mapatempo/graph.py` e `backend/mapatempo/api/graph_routes.py`, com testes em `backend/tests/integration/test_api_graph.py` e `backend/tests/integration/test_graph.py`
- [X] T080 Criar a visão "Onda de desastres" em `frontend/src/pages/Graph.tsx`, com testes em `frontend/tests/graph.test.tsx`

---

## Phase 11: Revisão de 2026-12-04

**Purpose**: corrigir o que a auditoria achou fora do plano (research.md, R12 e R13). As duas tarefas são independentes.

- [X] T081 [P] Documentar em `README.md`, na seção de produção, o agendamento diário de `infra/maintenance.sh` no host, com um exemplo de cron (`0 3 * * * /caminho/MapaTempo/infra/maintenance.sh /backups`) e o aviso de copiar `/backups` para fora do servidor (R12). Confirmar antes com o responsável que o R8 não se aplica ao backup
- [X] T082 [P] Mover `ZONE` e `today()` para `backend/mapatempo/config.py` e importá-los em `backend/mapatempo/ingest/open_meteo.py`, `backend/mapatempo/ingest/inmet.py`, `backend/mapatempo/api/alerts.py` e `backend/mapatempo/api/graph_routes.py`, apagando as cópias (R13). `backend/tests/integration/test_api_alerts.py` e `backend/tests/integration/test_open_meteo.py` devem passar sem mudança. Fazer antes de T013 da feature 002, que então só importa `today`

---

## Dependencies & Execution Order

### Phase Dependencies

```text
Setup → Foundational ─┬→ US1 ─┬→ US2
                      │       ├──────┐
                      ├→ US3 ─┴→ US4 │
                      └→ US5 ────────┴→ Polish
```

- **US1**: depende só da fase 2.
- **US2**: a API é testável só com territórios; a integração visual (T042) depende de US1.
- **US3**: a ingestão e a API dependem só da fase 2; T048 edita a página criada em T036.
- **US4**: as views dependem só das tabelas da fase 2; a cadeia completa precisa dos dados de US1 e US3. Alertas são testados com fixture.
- **US5**: a ingestão e a API dependem só da fase 2; T063 edita as páginas de US1.

### Bloqueios externos

| Tarefa | Precisa de | Bloqueia |
|---|---|---|
| T006 | máquina com 8 GB de RAM livres | US4 |
| T007 | acesso ao servidor final | alertas reais de US5 |
| T065 | domínio e provedor OIDC | entrada em produção |

### Within Each User Story

Testes → ingestão → API → componentes → página → validação.

### Parallel Opportunities

- Fase 1: T002 e T003.
- Fase 2: T007 e T008 com o restante; T015, T018, T020 e T022 após suas bases.
- US1: T023 a T025; depois T026 a T030 e T032 a T035.
- US2: T041 com T040. US3: T044 e T045. US4: T050 e T051. US5: T058 e T059; depois T060 a T062.
- Com mais pessoas, o backend de US3 e de US5 pode avançar junto com US1.

---

## Parallel Example: User Story 1

```bash
# Testes
Task: "T023 fixtures e testes do Atlas"
Task: "T024 fixtures e testes do Open-Meteo"
Task: "T025 testes das rotas"

# Depois, conectores, rotas e componentes em arquivos separados
Task: "T026 backend/mapatempo/ingest/atlas.py"
Task: "T027 backend/mapatempo/ingest/open_meteo.py"
Task: "T030 backend/mapatempo/api/events.py"
Task: "T034 frontend/src/components/WeatherChart.tsx"
```

---

## Implementation Strategy

### MVP First

1. Concluir as fases 1 e 2, começando por T006, que pode mudar o design do grafo.
2. Concluir US1, **parar e validar** com São Sebastião.
3. Concluir US2 antes de mostrar a usuários: sem proveniência, os números não são defensáveis.

### Incremental Delivery

1. US1 e US2: investigação rastreável.
2. US3: exposição.
3. US4: cadeia de evidências, que completa os critérios 3 e 4.
4. US5: alertas e saúde das fontes.
5. Fase 8: produção.

Os 7 critérios de aceite do MVP só ficam completos após US4. O uso por outras pessoas exige T065.

---

## Notes

- Testes não acessam fontes externas.
- Fixtures são recortes pequenos. O XLSX completo do Atlas (71 MB) não entra no repositório.
- Faça commit por tarefa ou grupo lógico e pare nos checkpoints.
