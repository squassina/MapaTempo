# MapaTempo

Dashboard interno que relaciona clima, exposição e desastres registrados nos 645 municípios de São Paulo. Cada valor leva ao arquivo original da fonte. O sistema aponta possíveis associações e não afirma causa.

- Especificação, plano e contratos: [specs/001-inteligencia-climatica-sp](specs/001-inteligencia-climatica-sp/)
- Princípios do projeto: [constituição](.specify/memory/constitution.md)

## Requisitos

Docker com Compose, CPU com AVX2, 16 GB de RAM (o PuppyGraph pede 8 GB livres) e 20 GB de disco.

## Instalar

```bash
cp .env.example .env     # defina as quatro senhas; "openssl rand -hex 16" serve para cada uma
docker compose up -d --wait db
docker compose run --rm tools alembic upgrade head
docker compose up -d --wait puppygraph api
docker compose run --rm tools python -m mapatempo.graph_schema
```

Em desenvolvimento, abra `http://127.0.0.1:8000`. Não há login, e a porta só aceita conexões da própria máquina.

Repita `python -m mapatempo.graph_schema` sempre que o contêiner do PuppyGraph for **recriado**: ele volta sem schema, e `/api/v1/health` mostra `"graph": "unavailable"` até a carga. O schema sobrevive a um simples reinício.

## Carregar dados

```bash
docker compose run --rm api python -m mapatempo.ingest ibge     # sempre o primeiro
docker compose run --rm api python -m mapatempo.ingest sidra
docker compose run --rm api python -m mapatempo.ingest atlas
docker compose run --rm api python -m mapatempo.ingest inmet
docker compose run --rm api python -m mapatempo.ingest open_meteo
```

> `open_meteo` sem datas carrega o estado inteiro desde 2023, em parcelas de até 8.000 chamadas por dia. Cada execução continua de onde a anterior parou, e uma por dia completa o histórico em 9 a 13 dias. O projeto usa o plano gratuito do Open-Meteo, que é só para uso não comercial.

Para um teste pequeno: `open_meteo --from 2023-02-01 --to 2023-02-28 --municipality 3550704`.

A coleta é sob demanda, sem agendamento. Rode o comando de uma fonte quando quiser atualizá-la; a tela Fontes mostra quais estão desatualizadas. O INMET só publica avisos vigentes e futuros, então os dias sem coleta ficam sem cobertura, e a tela avisa.

## Dados puros e regras

O Atlas é copiado para o schema `raw` com as colunas e os valores da planilha. O que vira desastre, dano ou prejuízo é definido em SQL, em `app.atlas_item` e nas views da migração `0006_atlas_raw.py`. Para mudar uma regra, crie uma migração que altere o mapeamento ou a view e atualize as views materializadas. Não é preciso baixar o arquivo de novo.

O Open-Meteo também é guardado como veio, em `raw.open_meteo_daily`. As variáveis e os limites plausíveis ficam em `app.weather_variable`, e a abertura em dias, na migração `0007_open_meteo_raw.py`. Depois de mudar uma regra, refaça as observações com `docker compose exec db psql -U mapatempo_owner mapatempo -c "SELECT * FROM app.rebuild_weather()"`.

Do INMET, `raw.inmet_alert` guarda os avisos do país inteiro, e a migração `0008_inmet_raw.py` define o que vale para São Paulo. O comando equivalente é `SELECT app.rebuild_alerts()`.

Do SIDRA, `raw.sidra_cell` guarda cada célula com os símbolos do IBGE. O sentido das variáveis e dos símbolos fica em `app.sidra_variable` e `app.sidra_symbol`, na migração `0009_sidra_raw.py`. Depois de mudar uma regra, atualize as views materializadas `crop`, `municipal_indicator` e `agricultural_production`.

Só os nomes e as malhas do IBGE são gravados direto, em `app.territory`.

## Consultar o grafo no PuppyGraph

Em desenvolvimento, a interface do PuppyGraph abre em `http://127.0.0.1:8081`, só nesta máquina. Entre com o usuário `puppygraph` e a senha `PUPPYGRAPH_PASSWORD` do `.env`. Em produção ela fica fechada e com a IA desligada.

- **Query**: consultas em openCypher.
- **Chat**: perguntas em português. Exige uma chave da API da Anthropic, em `AI_API_KEY` no `.env` (depois, `docker compose up -d puppygraph` e a carga do schema). Use o modo **Query**, que não altera o grafo.

O chat envia ao provedor do modelo os nomes das tabelas, amostras de linhas e resultados. O PuppyGraph só lê o schema `graph`, que não contém o registro de acesso nem as descrições livres do Atlas. Cada pergunta é cobrada na conta da chave.

As respostas da IA não passam pelas regras das telas. Confira a consulta gerada, e lembre que danos materiais e prejuízos não podem ser somados, que falta de registro não é zero e que proximidade não é causa.

Mudanças feitas no grafo pela interface se perdem na próxima carga do `puppygraph/schema.json`.

## Produção

1. Preencha a segunda parte do `.env` (domínio e OIDC). No provedor, registre `https://DOMINIO/oauth2/callback`.
2. Suba sem o arquivo de desenvolvimento. O `-f` é obrigatório: sem ele, a API também abriria a porta local sem login.

   ```bash
   docker compose -f docker-compose.yml --profile prod up -d --build
   ```

3. Confira: só o Caddy publica portas (`docker compose ps`), e abrir o endereço sem sessão leva ao login.

Use o mesmo `-f docker-compose.yml` nos demais comandos de produção.

## Backup e restauração

`infra/maintenance.sh DIRETORIO` grava o banco e os payloads, mantém 14 dias de bancos e apaga registros de acesso com mais de 180 dias. Copie o diretório para fora do servidor.

Para restaurar em um ambiente vazio, com o mesmo `.env`:

```bash
docker compose up -d --wait db
docker compose run --rm tools alembic upgrade head     # cria os papéis do banco
docker compose exec -T db pg_restore -U mapatempo_owner -d mapatempo --clean --if-exists --exit-on-error < DIRETORIO/mapatempo-DATA.dump
tar -C DIRETORIO/raw -cf - . | docker compose run --rm -T --no-deps api tar -C /data/raw -xf -
docker compose up -d --wait puppygraph api
docker compose run --rm tools python -m mapatempo.graph_schema
```

## Testes

```bash
docker compose run --rm tools pytest             # usa um banco separado
docker compose run --rm tools pytest -m graph    # usa o PuppyGraph e depois recarrega o schema original
npm --prefix frontend ci && npm --prefix frontend test
docker compose run --rm tools python -m tests.performance.measure     # cerca de 10 minutos
```

Ao mudar o contrato da API, rode `npm --prefix frontend run types`.

## Fontes

| Fonte | Uso | Atribuição |
|---|---|---|
| IBGE e SIDRA | territórios, população, PIB e agricultura | Fonte: IBGE |
| Atlas Digital de Desastres no Brasil | desastres, danos e prejuízos | Sedec/MIDR |
| Open-Meteo | reanálise ERA5 | Dados por [Open-Meteo.com](https://open-meteo.com/), CC BY 4.0 |
| INMET | avisos meteorológicos vigentes | Fonte: INMET |

As licenças do IBGE, do Atlas e do INMET ainda não foram confirmadas, e a tela de origem informa isso.
