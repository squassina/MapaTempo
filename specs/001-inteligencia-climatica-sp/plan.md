# Implementation Plan: Dashboard de Inteligência Climática e Territorial, piloto São Paulo

**Branch**: `001-inteligencia-climatica-sp` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-inteligencia-climatica-sp/spec.md`, derivada de [docs/ESPECIFICACAO_DASHBOARD_PUPPYGRAPH.md](../../docs/ESPECIFICACAO_DASHBOARD_PUPPYGRAPH.md)

## Summary

Dashboard público que relaciona clima, exposição e desastres registrados nos 645 municípios de São Paulo, com proveniência até o payload original. Conectores Python gravam em PostgreSQL/PostGIS. O PuppyGraph consulta views desse banco. Uma API FastAPI serve os dados e o frontend React.

O cenário de referência é o desastre de 18/02/2023 em São Sebastião, presente no Atlas Digital com danos e prejuízos.

## Technical Context

**Language/Version**: Python 3.13 e TypeScript

**Primary Dependencies**: FastAPI, Pydantic, HTTPX, psycopg 3, Alembic, openpyxl, driver neo4j; React, Vite, MapLibre GL JS, ECharts

**Storage**: PostgreSQL 17 com PostGIS; payloads brutos em volume local endereçado por SHA-256; PuppyGraph 1.21.0 como camada de consulta

**Testing**: pytest, com PostGIS e PuppyGraph reais em contêiner; Vitest

**Target Platform**: um servidor Linux x86-64 com Docker Compose, AVX2 e pelo menos 16 GB de RAM

**Project Type**: aplicação web com ingestão em lote

**Performance Goals**: p95 de 1 s na API sem grafo e de 5 s nas consultas de grafo, para atender a SC-006

**Constraints**: timeout de 10 s no grafo; até 200 vizinhos por expansão; 8.000 chamadas ponderadas por dia ao Open-Meteo; edição Developer do PuppyGraph, de nó único

**Scale/Scope**: 645 municípios, 2.788 desastres, cerca de 4,7 milhões de observações, até 20 usuários simultâneos, 5 fontes e 4 telas

Não restam itens NEEDS CLARIFICATION. Os riscos externos que só o ambiente real resolve estão em [Spikes de entrada](#spikes-de-entrada).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Verificado contra a [constituição](../../.specify/memory/constitution.md) v1.0.0.

| Princípio (constituição v1.0.0) | Antes da pesquisa | Depois do design |
|---|---|---|
| I. Proveniência obrigatória | Passa | Passa: `raw_record` e `raw_locator` obrigatórios; rota e painel de origem |
| II. Separação das classes de evidência | Passa | Passa: `evidence_class`; a reanálise é `estimated` e os valores de dano são sempre `declared` |
| III. Associação não é causalidade | Passa | Passa: sem arestas causais, rótulo fixo na API e na tela |
| IV. Ausência não é zero | Passa | Passa: `value_status`, cobertura por fonte, e zeros do Atlas não geram fatos |
| V. Métricas contextualizadas e comparáveis | Passa | Passa: campos obrigatórios em `Metric`; danos e prejuízos em métricas separadas |
| VI. Ingestão idempotente e isolada | Passa | Passa: chaves naturais, watermark transacional e uma execução por fonte |
| VII. Simplicidade e papéis definidos | Passa | Passa: PuppyGraph só consulta views; sem serviço de objetos nem orquestrador |
| Segurança e privacidade | Passa | Passa com uma exceção justificada: TLS interno |

**Revisão de 2026-12-04, após a auditoria**: os princípios I a VII continuam passando. A regra de backup regular em [Responsabilidades](#responsabilidades) não está cumprida, porque nada executa `infra/maintenance.sh`: a correção é o [R12](research.md#r12-agenda-do-backup-revisão-de-2026-12-04). O [R13](research.md#r13-um-só-fuso-local-no-backend-revisão-de-2026-12-04) reúne o fuso local em `config.py`, pelo princípio VII. Nenhuma mudança de contrato nem de modelo de dados.

A constituição pede TLS também nas conexões internas, salvo justificativa. A exceção está em [Complexity Tracking](#complexity-tracking).

## Project Structure

### Documentation (this feature)

```text
specs/001-inteligencia-climatica-sp/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── openapi.yaml
│   ├── graph.md
│   └── ingestion-cli.md
└── tasks.md             # criado por /speckit-tasks
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml
├── Dockerfile               # também compila e inclui o frontend
├── alembic/versions/        # tabelas, views graph.* e papéis
├── mapatempo/
│   ├── config.py
│   ├── db.py
│   ├── graph.py             # driver e consultas Cypher fixas
│   ├── migration_sql.py     # trechos comuns às migrações
│   ├── graph_schema.py      # envia puppygraph/schema.json
│   ├── api/                 # rotas, modelos e registro de acesso
│   └── ingest/
│       ├── __main__.py      # CLI
│       ├── common.py        # HTTP, payload bruto, execução, lock
│       ├── ibge.py
│       ├── sidra.py
│       ├── atlas.py
│       ├── open_meteo.py
│       └── inmet.py
└── tests/
    ├── fixtures/            # recortes de payloads reais
    ├── unit/
    └── integration/
frontend/
├── src/
│   ├── api/
│   ├── components/          # mapa, série, métrica, proveniência, grafo
│   └── pages/               # Painel, Evento, Grafo, Fontes
└── tests/
puppygraph/schema.json
infra/
├── Caddyfile
└── maintenance.sh       # backup e expurgo do registro de acesso
.github/workflows/ci.yml
README.md
docker-compose.yml
docker-compose.override.yml  # só desenvolvimento: porta local e alvo dev
.env.example
```

**Structure Decision**: aplicação web com `backend/` e `frontend/`. A ingestão e a API ficam no mesmo pacote Python e na mesma imagem porque compartilham configuração, banco e tipos. A árvore do §16 do documento, com um diretório por fonte, seria maior sem benefício para cinco módulos.

## Design

### Fluxo

```text
pessoa → CLI de ingestão → payload em disco → PostgreSQL/PostGIS (raw → app)
                                                   │
                              views graph.* ───────┤
                                    │              │
                               PuppyGraph          │
                                    └── FastAPI ───┘
                                           │
                     Caddy (TLS) → navegador
```

### Carga pura

As quatro fontes de fatos (Atlas, Open-Meteo, INMET e SIDRA) são copiadas sem alteração para `raw`, e as regras são SQL sobre essa cópia (R11 em [research.md](research.md)). A exceção é o IBGE, que só fornece nomes e malhas: elas são gravadas direto em `territory`, com a geometria corrigida se for inválida.

### Responsabilidades

- **SQL** atende mapa, séries, métricas, eventos e proveniência. **PuppyGraph** atende só `/graph/*`. Se ele cair, o restante continua.
- O banco, o PuppyGraph e sua interface ficam na rede interna do Compose. Só o Caddy publica portas.
- Não há login (constituição v2.0.0). A API aceita, por endereço IP, 300 pedidos por minuto e 4 simultâneos; os demais esperam. O endereço fica só na memória. O grafo atende até 5 consultas simultâneas do site. Ela confia no endereço informado pelo Caddy porque, em produção, só ele a alcança.
- Há dois papéis no banco além do dono: `app_rw` para API e ingestão, e `puppygraph_ro` só para `graph`.
- A instalação deve incluir backup regular do banco e do volume de payloads, com restauração testada.

### Telas

1. **Painel**: filtros na URL, mapa, métricas, série, desastres e exposição.
2. **Evento**: desastre, danos, prejuízos, série na janela e alertas.
3. **Grafo**: cadeia de evidências e expansão de um salto.
4. **Fontes**: estado, atraso, cobertura e problemas de qualidade.

O painel lateral de proveniência é comum a todas. As classes de evidência usam texto e ícone, não só cor.

## Spikes de entrada

Executar antes do restante, pois podem mudar o design.

| # | Pergunta | Passa se | Se falhar |
|---|---|---|---|
| S1 | O PuppyGraph 1.21.0 lê views PostgreSQL, aceita parâmetros por Bolt, aplica o alias em arestas e respeita o usuário de leitura? | Os invariantes de [graph.md](contracts/graph.md) passam com dados de teste | Trocar as views por tabelas materializadas; usar cinco nomes de aresta |
| S2 | O servidor final acessa `apiprevmet3.inmet.gov.br`? Qual é o fuso de `inicio` e `fim`? | Resposta 200 e fuso confirmado | Entregar sem alertas ao vivo e pedir acesso ao INMET. Não contornar o bloqueio |
| S3 | O site público, sem cobrança nem anúncios, se enquadra como não comercial no Open-Meteo? | Confirmação do responsável pelo produto | Contratar o plano Professional ou usar ERA5 do Copernicus |

## Ordem de entrega

1. **Base**: S1 a S3, Compose, migrações, módulo comum de ingestão e conector IBGE.
2. **História 1 e 2 (P1)**: Atlas e Open-Meteo, rotas de mapa, série, eventos e proveniência, e telas Painel e Evento.
3. **História 3 (P2)**: SIDRA e exposição.
4. **História 4 (P2)**: views, schema do grafo, rotas `/graph/*` e tela Grafo.
5. **História 5 (P3)**: INMET, estado das fontes e tela Fontes.
6. **Produção**: TLS, backup e cenários do [quickstart](quickstart.md).

## Cobertura dos critérios de aceite do MVP (§14)

| Critério | Atendido por |
|---|---|
| 1. Open-Meteo, IBGE/SIDRA e uma fonte oficial | Etapas 1 a 3; a fonte oficial é o Atlas |
| 2. Dimensão municipal com código e geometria | Etapa 1 |
| 3. Seis nós mínimos | Etapa 4; `WeatherAlert` pode ficar sem dados reais se S2 falhar |
| 4. Consulta que conecta evento, município, exposição e impacto | Etapa 4, cenário 6 |
| 5. Mapa, série, indicadores e proveniência | Etapas 2 e 3 |
| 6. Incremental idempotente e rastreável | Etapas 1 e 2, cenários 5 e 9 |
| 7. Testes automatizados | Todas as etapas |

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Sem TLS entre contêineres (§12 pede TLS interno) | Tráfego restrito à rede privada do Docker em um único servidor | TLS interno exige emitir e renovar certificados para três serviços sem proteger contra quem já controla o servidor. Reavaliar se houver um segundo servidor |
