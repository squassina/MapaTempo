# Quickstart: validação ponta a ponta

Guia para validar a feature depois de implementada. Contratos: [API](contracts/openapi.yaml), [grafo](contracts/graph.md), [CLI](contracts/ingestion-cli.md). Regras de dados: [data-model.md](data-model.md).

## Pré-requisitos

- Docker com Compose, CPU com AVX2 e `ulimit -Hn` de pelo menos 65536.
- 16 GB de RAM, com **8 GB livres** para o PuppyGraph.
- 20 GB de disco livres.
- Saída HTTPS para IBGE, SIDRA, Open-Meteo e Atlas.

## Subir

```bash
cp .env.example .env        # definir as senhas
docker compose up -d --wait db puppygraph api
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m mapatempo.graph_schema
```

Em desenvolvimento, a API e o frontend ficam em `http://127.0.0.1:8000`, sem login. Essa porta e o alvo de desenvolvimento da imagem vêm de `docker-compose.override.yml`, carregado automaticamente. Em produção, `docker compose -f docker-compose.yml --profile prod up -d` ignora esse arquivo e acrescenta Caddy e oauth2-proxy. Assim, a API não publica porta.

## Carregar o cenário de referência

```bash
docker compose run --rm api python -m mapatempo.ingest ibge
docker compose run --rm api python -m mapatempo.ingest sidra
docker compose run --rm api python -m mapatempo.ingest atlas
docker compose run --rm api python -m mapatempo.ingest open_meteo \
  --from 2023-02-01 --to 2023-02-28 --municipality 3550704
```

## Cenários

| # | Verificação | Resultado esperado |
|---|---|---|
| 1 | Contar municípios | 645, todos com geometria, população e PIB |
| 2 | Contar desastres do Atlas, versão `v1.1_2026.08.06` | 2.788 carregados ou rejeitados com motivo |
| 3 | Abrir São Sebastião, fevereiro de 2023 | Mapa, série, indicadores e tabela coerentes. A chuva aparece como "estimado", com o aviso de subestimação |
| 4 | Abrir `SP-F-3550704-13214-20230218` | Reconhecido, 56 mortes, obras de infraestrutura: R$ 600.000,00 nominal e R$ 633.484,78 corrigido, base dezembro de 2024 |
| 5 | Pedir a proveniência do valor anterior e baixar o original | A planilha e a célula indicadas contêm 600000 |
| 6 | Abrir a cadeia de evidências do desastre | Município, danos, prejuízos, exposição e fontes, sob "possível associação" |
| 7 | Ver a exposição do município | PIB de 2023 e setores de 2021, com a diferença de anos sinalizada |
| 8 | Consultar alertas de fevereiro de 2023 | "Sem cobertura", e não "nenhum alerta" |
| 9 | Repetir as quatro cargas | Contagens iguais, sem duplicação |
| 10 | `docker compose stop puppygraph` e navegar | Só a exploração do grafo mostra indisponibilidade. `/api/v1/health` responde 200 com `graph: unavailable` |
| 11 | Rodar `ingest inmet` em rede sem acesso | Execução `failed` no painel de fontes. As demais continuam normais |

## Testes automatizados

```bash
docker compose run --rm api pytest                  # unitários e integração com PostGIS
docker compose run --rm api pytest -m graph         # invariantes do grafo com PuppyGraph
npm --prefix frontend test
```

Os testes usam fixtures e não acessam fontes externas.
