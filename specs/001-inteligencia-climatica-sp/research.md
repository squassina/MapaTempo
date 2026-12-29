# Research: piloto São Paulo

**Data**: 2026-12-02. "Verificado" significa testado nesta data contra a fonte real. O que não foi testado está marcado como **não verificado** e tem um spike em [plan.md](plan.md#spikes-de-entrada).

## R1. Fonte de desastres: Atlas Digital em XLSX

- **Decision**: ingerir o XLSX consolidado publicado em `https://atlasdigital.mdr.gov.br/paginas/downloads.xhtml`. O link muda a cada versão, então o conector lê a página e localiza `BD_Atlas_*_Consolidado.xlsx`.
- **Rationale**: verificado. A versão `1991_2025_v1.1_2026.08.06` tem 76.190 registros e 70 colunas. São Paulo tem 2.788 registros em 517 municípios, dos quais 577 reconhecidos. `Protocolo_S2iD` é único. O XLSX traz valores originais e corrigidos, e o CSV traz só os corrigidos.
- **Armadilhas verificadas**:
  - Não há data de término. `Data_Evento` é o início e `Data_Registro` é o registro.
  - Células numéricas sem informação vêm como `0`. Em São Paulo, 529 registros têm todos os totais zerados. Zero não prova ausência de dano.
  - A data-base da correção é **dezembro de 2025**, embora a página diga dezembro de 2022 e o cabeçalho da planilha `Cálculo Correção` diga dezembro de 2024. Os fatores mostram a base real: valem 1 em 12/2025 e 0,988 em 12/2024, e os valores corrigidos de SP usam exatamente esses fatores. O conector deriva a base da linha com fator 1 e registra um `warning` quando o cabeçalho diverge.
  - O fator usado é o do ano de `Data_Evento`, não o de `Data_Registro`.
  - O fator de correção é `0` de 1991 a 1994. Nesses anos, o valor corrigido é nulo.
  - O mesmo montante pode aparecer em `DM_*` e `PEPL_*` (São Sebastião, 19/08/2023: R$ 31.674.239,13 em ensino nos dois grupos). Os grupos não podem ser somados.
  - O CSV é `cp1252` com separador `;`, o que importa se ele for usado como conferência.
- **Alternatives considered**: CSV (perde o valor nominal); S2iD (aplicação web sem API pública identificada).

## R2. Meteorologia: Open-Meteo com `era5_seamless`

- **Decision**: usar `archive-api.open-meteo.com` com `models=era5_seamless`, dados diários e `timezone=America/Sao_Paulo`. O ponto de consulta é `ST_PointOnSurface` de cada município. Variáveis: `precipitation_sum`, `temperature_2m_max`, `temperature_2m_min`, `wind_speed_10m_max` e `wind_gusts_10m_max`.
- **Rationale**: verificado. O `best_match` escolhe o modelo por conta própria e pode misturar modelos na série. O `era5_land` isolado retornou precipitação nula nesse ponto. O dia local coincide com a data do Atlas. Os limites do dia são gravados em UTC.
- **Limitação crítica**: em São Sebastião, nos dias 18 e 19/02/2023, o `era5_seamless` soma 183 mm em um ponto da costa e 271 mm no ponto de consulta do município, e o `best_match` soma 81 mm na costa. O Cemaden registrou [626 mm em 24 horas](https://global-flood.emergency.copernicus.eu/news/131-glofas-bulletin-article-march-2023/). A reanálise é classificada como `estimated`, nunca `observed`, e a tela exibe o aviso. Estações devem ser a próxima fonte adicionada.
- **Cota**: o [plano gratuito](https://open-meteo.com/en/pricing) permite 600 chamadas por minuto, 5.000 por hora e 10.000 por dia, e cobra fração por período acima de 14 dias. A estimativa é de 17 a 25 mil chamadas por ano de dados para 645 municípios. A carga desde 2023 leva de 9 a 13 dias com orçamento de 8.000 por dia.
- **Licença (S3, resolvido em 2026-12-02)**: o responsável confirmou que o projeto é **não comercial**, o que permite o plano gratuito, com atribuição (CC BY 4.0). Se isso mudar, dados históricos em uso comercial exigem o plano Professional.
- **Alternatives considered**: grade regular própria (mais trabalho e sem ganho para dados municipais); ERA5 direto do Copernicus (alternativa se a licença impedir o uso).

## R3. Alertas: INMET `avisos/ativos`

- **Decision**: usar `https://apiprevmet3.inmet.gov.br/avisos/ativos` (JSON), sob demanda, filtrando os municípios de São Paulo em SQL. Descartar o RSS.
- **Rationale**: o JSON tem `geocodes` com códigos IBGE, `poligono` em GeoJSON, `severidade`, `inicio`, `fim` e `codigo`. O RSS só tem nomes de regiões.
- **Riscos**:
  - O servidor do INMET encerra a conexão do `curl` (`Connection reset by peer`), mas responde 200 ao cliente da aplicação, que se identifica como `mapatempo/0.1`. Os dois testes foram feitos em 2026-12-02, da máquina de desenvolvimento. O acesso pelo servidor final ainda é **não verificado** (S2). Bloqueios não serão contornados.
  - O endpoint só traz avisos vigentes e futuros. Não há histórico, então o evento de 2023 não terá alerta.
  - A resposta completa tem as chaves `hoje` e `futuro`, com 5 e 3 avisos na coleta de teste.
  - `inicio` e `fim` não têm fuso. Os avisos futuros vão de 00:00 a 23:59, o que é compatível com horário local. Assume-se `America/Sao_Paulo`, ainda **não confirmado** pelo INMET.
- **Consequência**: o Atlas atende à exigência de uma fonte oficial do critério 1. A entrega não depende do INMET: o nó `WeatherAlert` e o conector são testados com fixture.

## R4. Territórios e indicadores: IBGE e SIDRA

- **Decision**: municípios por `/api/v1/localidades/estados/35/municipios`, malha por `/api/v3/malhas/estados/35?intrarregiao=municipio&qualidade=intermediaria`, e indicadores pelo SIDRA com `n6/in n3 35`.
- **Rationale**: verificado. São 645 municípios e 645 geometrias em 272 KB, e cada tabela vem em uma chamada.

| Dado | Tabela | Variáveis | Situação em SP |
|---|---|---|---|
| População estimada | 6579 | 9324 | 2026, 645 de 645 |
| PIB | 5938 | 37 | 2023, 645 de 645 |
| Valor adicionado por setor | 5938 | 513, 517, 6575, 525 | **2021** é o último ano com valores; 2022 e 2023 vêm como `...` |
| Produção agrícola | 5457 | 8331, 216, 214, 215 | 2025 |

- **Regra**: buscar, por variável, o último ano com valores. Os símbolos do IBGE são traduzidos para `value_status`: `-` é zero real, `...` é não disponível, `..` é não se aplica e `X` é sigiloso.
- **CRS**: as malhas são tratadas como SIRGAS 2000 (EPSG:4674) e transformadas para EPSG:4326 na saída.

## R5. PuppyGraph

- **Decision**: fixar `puppygraph/puppygraph:1.21.0`, edição Developer. Carregar o schema por `POST /schema` e consultar por Bolt com o driver `neo4j` e parâmetros.
- **Rationale**: a [documentação](https://docs.puppygraph.com/llms.txt) recomenda tags `X.Y.Z` e o formato 1.x (`catalog`, `node`, `edge`). A edição [Developer](https://puppygraph.com/pricing) é gratuita, de nó único, com até 2 fontes. O projeto usa uma.
- **Restrições documentadas**:
  - Mínimo de 8 GB de RAM e 10 GB de disco, e limite de arquivos abertos de pelo menos 65.536. Para produção, a documentação recomenda cluster com 16 vCPUs e 64 GB por nó.
  - Geometrias não estão entre os tipos mapeados. `numeric` precisa de precisão declarada. `uuid` e `jsonb` viram texto.
  - Colunas de ID só são propriedades se também estiverem em `attribute[]`.
  - Cada aresta tem um único tipo de origem e de destino. `SUPPORTED_BY` exige uma aresta por tipo de origem, unidas por type alias.
- **Design**: um schema PostgreSQL `graph` com views só de colunas escalares. O usuário `puppygraph_ro` lê apenas esse schema. A documentação sugere views para colunas não suportadas. O funcionamento com nossas views foi verificado (S1, abaixo).
- **Resultado de S1 (2026-12-02, versão 1.21.0)**: passou, em um contêiner limitado a 5 GB, com uso de 2,2 GB e poucos dados.
  - Lê as views com `puppygraph_ro`, e o envio do schema pode ser repetido.
  - Parâmetros por Bolt funcionam, inclusive em `date($start)`.
  - Nenhuma das chaves tentadas para type alias no JSON foi aceita (`typeAlias`, `typeAliases`, `cypherTypeAlias`, `alias`). As cinco arestas de proveniência usam nomes distintos, e a API as apresenta como `SUPPORTED_BY`.
  - Um nó retornado inteiro chega vazio em `record.data()`. As consultas retornam `properties(n)`.
  - `startNode()` não é suportada. A vizinhança usa uma consulta por direção.
- **Alternatives considered**: ler as tabelas diretamente (falha com geometria e expõe colunas demais); Apache AGE ou SQL recursivo (contraria a decisão do documento de origem).

## R6. Correções às consultas do documento de origem

- **Decision**: reescrever as consultas 7.2 e 7.4 em [contracts/graph.md](contracts/graph.md).
- **Rationale**: em 7.2 e 7.4, o `WHERE` vem depois de `OPTIONAL MATCH` e só filtra a parte opcional. A 7.2 retornaria desastres de todos os municípios. A 7.4 também usa `d.end_date`, que o Atlas não tem, e multiplica linhas entre danos e relatos.
- **Janela de associação**: de 3 dias antes a 7 dias depois do início do desastre, ajustável e exibida na tela. É uma escolha analítica, não a duração do evento.

## R7. Armazenamento bruto: sistema de arquivos

- **Decision**: gravar payloads em um volume local endereçado por SHA-256, com metadados em `raw_record`.
- **Rationale**: um servidor único e uma API que é o único leitor não precisam de um serviço S3. O hash garante deduplicação e integridade.
- **Alternatives considered**: MinIO (mais um serviço para operar, sem ganho aqui); `bytea` no PostgreSQL (o XLSX de 71 MB incha os backups). Migrar para S3 quando houver mais de um servidor.

## R8. Orquestração: sob demanda

- **Decision**: CLI `python -m mapatempo.ingest <fonte>`, executada por uma pessoa quando precisa dos dados. Não há agendamento (decisão do responsável em 2026-12-02). Um advisory lock por fonte impede execuções simultâneas.
- **Rationale**: são 4 fontes independentes, e `ingestion_run` guarda estado, watermark e erro.
- **Consequências**: Atlas, SIDRA, IBGE e Open-Meteo têm histórico, e uma coleta tardia recupera o que faltou. O INMET não tem: avisos publicados entre duas coletas se perdem. A API informa em quantos dias do período houve coleta, e a tela não trata os demais como "nenhum alerta".
- **Alternatives considered**: cron (descartado pelo responsável); Prefect (um servidor a mais, sem necessidade).

## R9. Autenticação e TLS

- **Revisão de 2026-12-29**: sem login. Caddy (TLS) → FastAPI, com limite de pedidos por endereço na API e registros sem usuário. O texto abaixo é o histórico da decisão anterior.
- **Decision**: Caddy (TLS) → oauth2-proxy (OIDC) → FastAPI, que também serve o frontend compilado. A API registra usuário, rota e parâmetros de cada acesso.
- **Rationale**: todas as rotas são de leitura e o público é interno, portanto não há papéis a diferenciar. Nenhum código de login é escrito.
- **Alternatives considered**: OIDC na aplicação (mais código sensível); RBAC de 4 papéis (só faz sentido quando houver escrita, com relatos de campo).
- **Pendência operacional**: o emissor OIDC, o cliente e o domínio são configuração do ambiente.

## R10. Aplicação

- **Decision**: Python 3.13, FastAPI, Pydantic, HTTPX, psycopg 3, Alembic com SQL explícito, openpyxl e driver neo4j. Frontend em React, TypeScript, Vite, MapLibre GL JS e ECharts. PostgreSQL 17 com PostGIS 3.5 ou superior.
- **Rationale**: segue o §11 do documento. O ECharts também desenha o grafo, sem biblioteca extra. Versões exatas ficam nos lockfiles.
- **Alternatives considered**: ORM (as consultas são analíticas e espaciais; SQL direto é mais claro); Prometheus e Grafana (o painel de fontes e `/health` bastam no piloto).

## R11. Carga pura e interpretação em SQL

- **Decision**: os conectores passam a copiar os dados da fonte como estão para o schema `raw`. As regras de interpretação ficam em SQL sobre `raw`, e o PuppyGraph lê o resultado. Atlas, Open-Meteo, INMET e SIDRA foram convertidos em 2026-12-02. Nomes e malhas do IBGE continuam gravados direto em `territory`.
- **Rationale**: é a intenção do responsável ao escolher o PuppyGraph: montar e remodelar o grafo sem ajustar a carga. Mudar uma regra ou criar um nó vira mudança de SQL e de `schema.json`, sem baixar nada de novo.
- **Limites**: o PuppyGraph não lê API, JSON nem XLSX diretamente e não transforma colunas como `DH_MORTOS` em nós. As views SQL fazem isso.
- **Views materializadas**: desastres, danos e prejuízos são atualizados no fim de cada carga, na mesma transação. Views comuns refariam a separação das 70 colunas a cada consulta.
- **IDs**: derivados da chave da fonte (`md5` do protocolo e da coluna), para que não mudem entre atualizações.
- **Verificação**: os 2.788 desastres, 9.232 danos e 3.280 prejuízos derivados são iguais, campo a campo, aos que o conector antigo gravava. A única diferença intencional é a limpeza de `_x000D_` e de quebras de linha nas pontas dos textos.
- **Custo**: `raw` ocupa 184 MB por versão do Atlas, com as 76.190 linhas do Brasil nas duas planilhas, e a carga leva cerca de 1,5 minuto.
- **Open-Meteo**: `weather_observation` é uma tabela preenchida só por SQL, um lote por vez, e não uma view materializada. Com 4 anos do estado sintéticos (67.725 respostas e 4,74 milhões de observações), `raw` ocupa 109 MB, a tabela derivada ocupa 2,2 GB e refazer tudo leva 5,6 minutos, o que é aceitável para uma mudança de regra e não para uma atualização diária. Os 140 valores reais já coletados ficaram idênticos.
- **INMET**: coletas próximas repetem os avisos, então `raw` guarda cada versão distinta uma vez e registra onde ela apareceu. Em 4 coletas, 32 aparições ocuparam 8 versões (296 kB). Os 5 avisos já gravados foram recuperados dos arquivos e ficaram iguais, inclusive polígonos e municípios.
- **SIDRA**: `raw` guarda 906.644 itens (208 MB), contando todas as culturas, até as combinações vazias. Os 18.060 indicadores e 26.099 registros agrícolas derivados têm os mesmos valores de antes. A coleta completa leva 2 minutos, e só a verificação, 13 segundos. Uma revisão do IBGE acrescenta uma cópia do ano revisado.
- **JIT**: desligado para `app_rw`. A compilação custava 0,9 s por lote, contra 0,02 s de execução.
- **Alternatives considered**: PuppyGraph direto sobre as tabelas `raw` (não separa colunas em nós e não filtra zeros); DuckDB sobre arquivos (segunda fonte de dados, sem PostGIS).

## R12. Agenda do backup (revisão de 2026-12-04)

- **Problema**: o plano pede "backup regular do banco e do volume de payloads", e `infra/maintenance.sh` faz o backup e o expurgo de 180 dias de `access_log` e `ask_log`. Nada, porém, executa o script. Sem uma pessoa lembrando, não há backup, e a retenção prometida no `README.md` não vale.
- **Decision**: agendar `infra/maintenance.sh` no servidor, uma vez por dia, com um timer do systemd ou o cron do próprio host. A linha de exemplo fica no `README.md`, na seção de produção. O destino do backup deve ficar fora do servidor ou ser copiado para fora dele.
- **Rationale**: o R8 descartou o agendamento da **coleta**, que gasta cota e depende de uma decisão de quando atualizar. O backup não tem essa decisão: ele só protege o que já existe. O agendamento fica no host porque o script chama `docker compose`, o que um contêiner não deve fazer.
- **Alternatives considered**: um contêiner com cron no Compose (precisaria do socket do Docker, o que dá a ele controle total do host); manter manual (é o estado atual, que a auditoria apontou).
- **Confirmado** pelo responsável em 2026-12-04: o R8 vale só para a coleta.

## R13. Um só fuso local no backend (revisão de 2026-12-04)

- **Problema**: `ZoneInfo("America/Sao_Paulo")` aparece em `ingest/open_meteo.py`, `ingest/inmet.py`, `api/alerts.py` e `api/graph_routes.py`. `today()` existe em `open_meteo.py` e `alerts.py`. A cópia que faltou em `ai/chat.py` causou o erro R2 da feature 002.
- **Decision**: `ZONE` e `today()` ficam em `backend/mapatempo/config.py`, e os módulos os importam. Os testes continuam substituindo `today` no módulo que o usa, como em `test_api_alerts.py` e `test_open_meteo.py`.
- **Limite**: o fuso continua escrito no SQL das migrações e em `api/alerts.py`, porque o SQL não importa Python. Isso é aceito: o SQL não calcula "hoje".
- **Alternatives considered**: definir `TZ` na imagem (mudaria logs e conversões que são UTC de propósito); deixar como está (a próxima regra de data pode errar o fuso de novo).

