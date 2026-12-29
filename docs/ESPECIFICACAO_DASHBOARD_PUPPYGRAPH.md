# Especificação Técnica --- Dashboard de Inteligência Climática e Territorial com PuppyGraph

**Status:** proposta técnica para MVP\
**Idioma:** pt-BR\
**Objetivo:** integrar dados meteorológicos, alertas, estatísticas
territoriais, evidências de campo, estudos científicos e registros
oficiais de desastres para explorar relações entre eventos climáticos,
exposição territorial e impactos.

------------------------------------------------------------------------

## 1. Objetivo e princípios

Construir um dashboard que permita responder:

1.  O que aconteceu meteorologicamente, onde e quando?
2.  O local estava exposto? Quais atividades econômicas, população e
    ativos estavam presentes?
3.  Existem relatos ou registros de danos compatíveis no espaço e no
    tempo?
4.  Há evidência técnica ou científica que ajude a explicar os
    mecanismos envolvidos?
5.  Quais impactos foram registrados e quais prejuízos foram
    quantificados?
6.  Qual é a qualidade e a completude das evidências que sustentam cada
    conclusão?

### Princípios obrigatórios

-   **PuppyGraph é a camada de consulta em grafo**, não o mecanismo de
    ingestão, ETL, armazenamento bruto ou GIS.
-   Preservar dados originais e proveniência. Toda observação deve
    manter fonte, identificador original, URL, data de coleta e versão.
-   Separar fato observado, alerta, estimativa, hipótese causal e dano
    oficialmente reconhecido.
-   Não inferir causalidade apenas por coincidência temporal ou
    espacial.
-   Toda métrica deve exibir período, unidade, cobertura geográfica,
    fonte e horário da última atualização.
-   Tratar ausência de registro como "não informado", nunca como "não
    ocorreu".
-   Usar identificadores territoriais estáveis, preferencialmente código
    IBGE de município e geometrias com referência espacial explícita.

## 2. Escopo funcional

### MVP

-   Seleção de município, região, bacia hidrográfica ou área desenhada
    no mapa.
-   Linha do tempo de precipitação, temperatura, vento e alertas.
-   Contexto territorial: população, PIB/setores, agricultura, turismo e
    indicadores disponíveis.
-   Mapa de eventos, alertas, estações, relatos e registros de danos.
-   Registro de relatos de campo com geolocalização, anexos e estado de
    validação.
-   Consulta de registros S2iD/Atlas quando houver dados acessíveis.
-   Exploração de relações no grafo: evento → área afetada → atividade
    exposta → ocorrência → dano → prejuízo.
-   Painel de qualidade, cobertura e atualização dos dados.
-   Exportação de resultados filtrados em CSV/GeoJSON e relatório
    resumido.

### Fora do MVP

-   Previsão própria de desastres ou risco em tempo real.
-   Atribuição automática e definitiva de causalidade.
-   Cálculo de indenização ou avaliação pericial.
-   Substituição de alertas oficiais.
-   Scraping de portais que proíbam automação ou não ofereçam interface
    estável.
-   Inferência de perdas econômicas quando a fonte não fornecer valores
    observados.

## 3. Arquitetura de referência

``` text
Fontes externas
  ├── Open-Meteo API
  ├── INMET (dados e alertas)
  ├── IBGE / SIDRA
  ├── INPE TerraBrasilis (WFS)
  ├── CONAB (datasets)
  ├── MAPA / ZARC (datasets)
  ├── Ministério do Turismo (datasets)
  ├── S2iD / Atlas Digital
  ├── Estudos científicos / DOI
  └── Relatos de campo
          |
          v
Conectores de ingestão (Python)
  ├── agendamentos e backfill
  ├── validação de schema
  ├── normalização de unidades e datas
  ├── geocodificação / vínculo territorial
  ├── deduplicação e qualidade
  └── proveniência e logs
          |
          v
Armazenamento analítico
  ├── Object Storage: bruto (JSON, CSV, GeoJSON, anexos)
  ├── PostgreSQL + PostGIS: dados normalizados e geometrias
  └── opcional: Iceberg/Parquet para histórico volumoso
          |
          v
PuppyGraph
  ├── catálogo PostgreSQL (e Iceberg, se adotado)
  ├── schema de nós e arestas
  └── consultas openCypher / Gremlin
          |
          v
API de aplicação (backend)
  ├── autenticação e autorização
  ├── consultas parametrizadas
  ├── agregações e cache
  └── API REST para o dashboard
          |
          v
Dashboard web
  ├── mapa
  ├── série temporal
  ├── indicadores e tabelas
  ├── grafo de relações
  └── evidências / proveniência
```

### Decisão de integração com PuppyGraph

PuppyGraph documenta conectores para bancos e lakehouses, incluindo
PostgreSQL, Iceberg, DuckDB, Trino, ClickHouse e outros. As fontes
listadas neste projeto são majoritariamente APIs REST, serviços
geoespaciais e arquivos. Portanto, **não presumir conexão direta do
PuppyGraph a Open-Meteo, INMET, SIDRA, WFS ou CSVs**.

Os conectores próprios devem ingerir e normalizar essas fontes para
PostgreSQL/PostGIS ou tabelas Iceberg. PuppyGraph conecta-se então ao
armazenamento suportado e mapeia tabelas como nós e arestas. O dado
permanece no armazenamento de origem; o grafo é uma representação lógica
de consulta.

Documentação: - PuppyGraph --- fontes suportadas:
https://docs.puppygraph.com/connecting/ - PuppyGraph --- modelagem:
https://docs.puppygraph.com/modeling/ - PuppyGraph --- fontes de dados e
tabelas locais: https://docs.puppygraph.com/modeling/data-sources/ -
PuppyGraph --- tutorial PostgreSQL:
https://docs.puppygraph.com/getting-started/querying-postgresql-data-as-a-graph/ -
PuppyGraph --- UI e dashboard nativo:
https://docs.puppygraph.com/user-interface/puppygraph-web-ui/

O dashboard do produto deve ser uma aplicação própria. A UI nativa do
PuppyGraph é útil para modelar e explorar o grafo, mas não deve ser
confundida com a camada completa de visualização e experiência do
produto.

## 4. Fontes prioritárias e estratégia de ingestão

  ------------------------------------------------------------------------------------------------------------------------------------------------------------------
  Fonte             Endpoint / acesso                                                                                Dados a ingerir          Estratégia
  ----------------- ------------------------------------------------------------------------------------------------ ------------------------ ----------------------
  Open-Meteo        https://archive-api.open-meteo.com/v1/archive                                                    Histórico meteorológico  REST; ingestão por
  Historical                                                                                                         por coordenada e período grade/estações e
                                                                                                                                              backfill

  Open-Meteo        https://api.open-meteo.com/v1/forecast                                                           Previsões e variáveis    REST; atualização
  Forecast                                                                                                           meteorológicas           agendada; guardar
                                                                                                                                              timestamp de emissão e
                                                                                                                                              validade

  INMET --- BDMEP   https://bdmep.inmet.gov.br/                                                                      Observações históricas   Avaliar
                                                                                                                     de estações              interface/exportação
                                                                                                                                              disponível; conector
                                                                                                                                              resiliente

  INMET --- alertas https://apiprevmet3.inmet.gov.br/                                                                Avisos, vigência,        REST quando
                                                                                                                     severidade e área        disponível; validar
                                                                                                                                              contrato e
                                                                                                                                              estabilidade antes de
                                                                                                                                              produção

  IBGE API          https://servicodados.ibge.gov.br/api/v1/                                                         Malha territorial,       REST; sincronização de
                                                                                                                     códigos e indicadores    dimensões territoriais

  SIDRA API         https://apisidra.ibge.gov.br/                                                                    PIB municipal, PAM e     REST; ingestão por
                                                                                                                     tabelas estatísticas     tabela, variável,
                                                                                                                                              período e nível
                                                                                                                                              territorial

  INPE              https://terrabrasilis.dpi.inpe.br/geoserver/ows                                                  Camadas geoespaciais     WFS; filtros
  TerraBrasilis WFS                                                                                                  ambientais               espaciais/temporais;
                                                                                                                                              armazenar geometria e
                                                                                                                                              metadados

  CONAB dados       https://dados.conab.gov.br/                                                                      Safras, área, produção e Dataset/CSV; detectar
  abertos                                                                                                            produtividade            publicação e versionar
                                                                                                                                              arquivos

  MAPA ZARC         https://dados.agricultura.gov.br/dataset/tabua-de-risco-zoneamento-agricola-de-risco-climatico   Calendários e risco      Dataset; versionar
                                                                                                                     agrícola por             publicação e
                                                                                                                     cultura/município/solo   normalizar
                                                                                                                                              cultura/solo

  Ministério do     https://dados.turismo.gov.br/                                                                    Mapa do Turismo e dados  Dataset; atualizar
  Turismo                                                                                                            setoriais disponíveis    conforme calendário de
                                                                                                                                              publicação

  S2iD              https://s2id.mi.gov.br/                                                                          FIDE, reconhecimento,    Verificar acesso,
                                                                                                                     danos e prejuízos        termos e possibilidade
                                                                                                                     disponíveis              de exportação/API; não
                                                                                                                                              assumir API pública

  Atlas Digital de  https://atlasdigital.mdr.gov.br/                                                                 Histórico consolidado de Verificar formatos e
  Desastres                                                                                                          desastres e danos        periodicidade de
                                                                                                                                              download
  ------------------------------------------------------------------------------------------------------------------------------------------------------------------

### Regras de ingestão

1.  Criar um conector isolado por fonte, com timeout, retry exponencial,
    rate limit e circuit breaker.
2.  Implementar `watermark` por fonte (data de atualização, período
    consultado ou identificador).
3.  Suportar backfill por intervalo e execução incremental.
4.  Persistir resposta bruta antes de transformação.
5.  Versionar datasets e registrar checksum do arquivo.
6.  Registrar erros por fonte sem interromper os demais conectores.
7.  Não contornar autenticação, CAPTCHA, limites ou termos de uso.
8.  Validar os endpoints e formatos reais em uma prova de conceito; URLs
    de portal não são necessariamente endpoints de API.
9.  Guardar `source_updated_at`, `retrieved_at` e `valid_time`
    separadamente.
10. Reprocessar dados de forma idempotente.

## 5. Modelo de dados normalizado

PostgreSQL/PostGIS é a base recomendada para o MVP, pois oferece SQL,
integridade referencial e suporte geoespacial. Usar `JSONB` apenas para
payloads específicos da fonte, não como substituto de colunas
normalizadas.

### Tabelas de ingestão e proveniência

-   `source`: cadastro da fonte, tipo, URL, licença/termos, política de
    atualização.
-   `ingestion_run`: execução, início/fim, status, contagens, watermark
    e erro.
-   `raw_record`: payload original, `source_id`, `external_id`,
    checksum, timestamps e versão.
-   `data_quality_issue`: regra, severidade, registro afetado e
    resolução.
-   `dataset_release`: versão/publicação de conjuntos de dados baixados.

### Entidades territoriais

-   `territory`: `id`, `ibge_code`, `name`, `territory_type`,
    `parent_id`, `geom`, `centroid`, `valid_from`, `valid_to`.
-   `weather_station`: código, nome, operador, coordenadas, altitude,
    tipo e período de operação.
-   `economic_activity`: código CNAE/atividade, descrição e setor.
-   `crop`: código, nome, cultivar quando disponível.
-   `tourism_region`: identificador, nome e municípios associados.

### Observações e eventos

-   `weather_observation`: estação/coordenada, variável, valor, unidade,
    `observed_at`, método e qualidade.
-   `weather_forecast`: localização, variável, valor, unidade,
    `issued_at`, `valid_from`, `valid_to`, modelo.
-   `weather_alert`: identificador externo, tipo, severidade, texto,
    geometria/território, `issued_at`, `valid_from`, `valid_to`.
-   `field_report`: autor pseudonimizado, descrição, localização,
    `observed_at`, categoria, status de validação.
-   `evidence_attachment`: arquivo, hash, MIME type, localização segura,
    metadados e consentimento.
-   `scientific_study`: DOI, título, autores, ano, periódico, URL, área
    de estudo, fenômeno, método e limitações.
-   `disaster_record`: identificador oficial, COBRADE, município/área,
    início/fim, status de reconhecimento, fonte.
-   `damage_record`: categoria, quantidade, unidade, descrição,
    severidade, evidência e vínculo ao desastre.
-   `economic_loss`: setor, valor, moeda, ano-base, tipo
    (público/privado), método e status (estimado/declarado/reconhecido).

### Exposição territorial

-   `municipal_indicator`: território, indicador, valor, unidade,
    período, metodologia e fonte.
-   `agricultural_production`: município, cultura, safra, área
    plantada/colhida, produção, produtividade e unidade.
-   `zarc_recommendation`: município, cultura, grupo de solo, ciclo,
    decêndio, nível de risco, safra e versão.
-   `tourism_indicator`: território, indicador, valor, período e fonte.
-   `employment_indicator`: território, setor/CNAE, vínculos, período e
    fonte.

### Campos comuns obrigatórios

Toda tabela de fatos deve incluir, quando aplicável:

-   `id` UUID interno.
-   `source_id`.
-   `external_id`.
-   `source_record_url`.
-   `source_updated_at`.
-   `retrieved_at`.
-   `valid_from` / `valid_to` ou `observed_at`.
-   `ingestion_run_id`.
-   `raw_record_id`.
-   `quality_status`.
-   `created_at` / `updated_at`.

Não misturar horário local e UTC. Persistir timestamps em UTC e guardar
timezone de origem quando relevante.

## 6. Modelo de grafo PuppyGraph

### Nós

  -----------------------------------------------------------------------
  Label                   Chave                   Propriedades principais
  ----------------------- ----------------------- -----------------------
  `Territory`             `ibge_code`             nome, tipo,
                                                  geometria/centroide,
                                                  hierarquia

  `WeatherStation`        `station_id`            nome, operador,
                                                  coordenadas, altitude

  `WeatherObservation`    `observation_id`        variável, valor,
                                                  unidade, observado_em

  `WeatherForecast`       `forecast_id`           variável, valor,
                                                  emissão, validade

  `WeatherAlert`          `alert_id`              tipo, severidade,
                                                  vigência, descrição

  `FieldReport`           `report_id`             categoria,
                                                  observado_em, status

  `ScientificStudy`       `doi`                   título, ano, periódico,
                                                  fenômeno

  `Disaster`              `disaster_id`           COBRADE, início, fim,
                                                  reconhecimento

  `Damage`                `damage_id`             categoria, severidade,
                                                  quantidade

  `EconomicLoss`          `loss_id`               setor, valor, moeda,
                                                  tipo, status

  `EconomicActivity`      `activity_id`           CNAE, descrição, setor

  `Crop`                  `crop_id`               nome, grupo

  `DataSource`            `source_id`             nome, tipo, URL,
                                                  licença
  -----------------------------------------------------------------------

### Arestas

  -----------------------------------------------------------------------
  Relação                 Origem → destino        Significado
  ----------------------- ----------------------- -----------------------
  `CONTAINS`              Territory → Territory   hierarquia territorial

  `HAS_STATION`           Territory →             estação associada ao
                          WeatherStation          território

  `OBSERVED_IN`           WeatherObservation →    local da observação
                          Territory               

  `MEASURED_BY`           WeatherObservation →    estação que mediu
                          WeatherStation          

  `FORECAST_FOR`          WeatherForecast →       previsão para área
                          Territory               

  `ALERTS_FOR`            WeatherAlert →          área abrangida pelo
                          Territory               alerta

  `REPORTED_IN`           FieldReport → Territory local do relato

  `OCCURRED_IN`           Disaster → Territory    área do desastre

  `HAS_DAMAGE`            Disaster → Damage       dano associado ao
                                                  desastre

  `HAS_LOSS`              Disaster → EconomicLoss prejuízo
                                                  declarado/registrado

  `EXPOSED_TO`            EconomicActivity →      atividade econômica
                          Territory               presente

  `PRODUCES`              Territory → Crop        produção agrícola
                                                  territorial

  `HAS_ZARC`              Crop → Territory        recomendação ZARC
                                                  aplicável

  `STUDIES`               ScientificStudy →       estudo relacionado ao
                          WeatherAlert/Disaster   fenômeno/evento

  `SUPPORTED_BY`          qualquer fato →         proveniência da
                          DataSource              informação

  `CORROBORATES`          FieldReport →           evidência de
                          FieldReport/Damage      corroboração

  `AFFECTS`               Disaster →              impacto documentado
                          EconomicActivity        sobre atividade
  -----------------------------------------------------------------------

Arestas de relação causal não devem ser criadas automaticamente. Se
houver avaliação técnica, usar uma relação explícita como
`ATTRIBUTED_TO`, com `assessment_id`, método, responsável, confiança,
evidências e status de revisão.

### Identidade e deduplicação

-   Município: código IBGE como chave natural estável.
-   Estação: código oficial + operador.
-   Estudo: DOI normalizado; se ausente, identificador interno e URL.
-   Alertas/desastres/relatos: ID da fonte + fonte; UUID interno como
    chave técnica.
-   Fatos temporais: chave idempotente composta por fonte, identificador
    externo e instante/versão.
-   Não deduplicar relatos apenas porque possuem texto semelhante ou
    coordenadas próximas.

## 7. Consultas analíticas prioritárias

As consultas abaixo são exemplos conceituais em openCypher. Ajustar
nomes de labels, propriedades e funções à versão instalada do PuppyGraph
e ao schema efetivamente publicado.

### 7.1 Alertas ativos ou ocorridos em um município

``` cypher
MATCH (a:WeatherAlert)-[:ALERTS_FOR]->(t:Territory)
WHERE t.ibge_code = $ibge_code
  AND a.valid_from <= $period_end
  AND a.valid_to >= $period_start
RETURN a, t
ORDER BY a.valid_from DESC
```

### 7.2 Desastres e danos documentados

``` cypher
MATCH (d:Disaster)-[:OCCURRED_IN]->(t:Territory)
OPTIONAL MATCH (d)-[:HAS_DAMAGE]->(damage:Damage)
OPTIONAL MATCH (d)-[:HAS_LOSS]->(loss:EconomicLoss)
WHERE t.ibge_code = $ibge_code
RETURN d, collect(DISTINCT damage), collect(DISTINCT loss)
ORDER BY d.start_date DESC
```

### 7.3 Exposição agrícola de uma área

``` cypher
MATCH (t:Territory)-[:PRODUCES]->(c:Crop)
MATCH (c)-[:HAS_ZARC]->(t)
WHERE t.ibge_code = $ibge_code
RETURN t, c
```

A consulta final deve usar os nós/fatos de produção e ZARC com chaves e
relações adequadas; não assumir que uma recomendação ZARC significa
perda agrícola.

### 7.4 Cadeia de evidências para investigação

``` cypher
MATCH (a:WeatherAlert)-[:ALERTS_FOR]->(t:Territory)
MATCH (d:Disaster)-[:OCCURRED_IN]->(t)
OPTIONAL MATCH (d)-[:HAS_DAMAGE]->(damage:Damage)
OPTIONAL MATCH (r:FieldReport)-[:REPORTED_IN]->(t)
WHERE a.valid_from <= d.end_date
  AND a.valid_to >= d.start_date
RETURN a, t, d, damage, r
```

Esta consulta identifica compatibilidade temporal e territorial, não
prova causalidade. A aplicação deve rotular o resultado como "evidências
relacionadas" ou "possível associação".

## 8. Dashboard --- páginas e componentes

### Página 1 --- Visão executiva

Filtros globais: - Período. - Município/região/bacia. - Fenômeno (chuva
extrema, seca, calor, vento, queimadas etc.). - Setor econômico. -
Status da evidência.

Cards: - Alertas no período. - Desastres registrados. - Municípios com
ocorrências. - Relatos recebidos e validados. - Danos registrados por
categoria. - Prejuízos econômicos documentados. - Percentual de
registros com evidência/proveniência completa.

Gráficos: - Série temporal de precipitação e temperatura. - Ocorrências
por mês e tipo. - Danos por setor. - Evolução dos prejuízos declarados,
com moeda e ano-base.

### Página 2 --- Mapa territorial

Camadas ativáveis: - Limites municipais. - Estações meteorológicas. -
Precipitação acumulada e anomalias. - Alertas e polígonos de
abrangência. - Relatos de campo. - Desastres e danos. - Produção
agrícola e áreas de interesse. - Camadas ambientais do TerraBrasilis.

Requisitos: - Legenda, escala, fonte e data de atualização por camada. -
Filtro temporal. - Clique no elemento abre painel lateral com evidências
e proveniência. - Não representar dado municipal como se tivesse
precisão de parcela ou endereço. - Exibir resolução espacial e método de
interpolação quando houver raster ou superfície estimada.

### Página 3 --- Evento climático

-   Linha do tempo do evento.
-   Observações de estações próximas.
-   Histórico e anomalia frente à climatologia de referência.
-   Previsões arquivadas, quando disponíveis.
-   Alertas oficiais e período de vigência.
-   Estudos relacionados e limites de aplicabilidade.
-   Relatos e registros oficiais associados.

### Página 4 --- Exposição econômica

-   PIB e participação setorial.
-   Empregos por atividade econômica.
-   Produção agrícola, área e produtividade.
-   Culturas e janelas de risco ZARC.
-   Indicadores de turismo.
-   Ativos e serviços relevantes, se houver cadastro confiável.

Exibir sempre o ano de referência. Não combinar indicadores de anos
diferentes sem sinalizar.

### Página 5 --- Impactos e prejuízos

-   Desastres S2iD/Atlas.
-   Danos humanos, materiais, ambientais e econômicos.
-   Prejuízos públicos e privados.
-   Status de reconhecimento.
-   Documentos e evidências.
-   Valores nominais e valores corrigidos, se houver metodologia de
    correção explícita.

Separar claramente: - `observed`: observado/documentado. - `declared`:
declarado por responsável. - `recognized`: reconhecido oficialmente. -
`estimated`: estimado por modelo ou estudo. - `unverified`: não
verificado.

### Página 6 --- Evidências e qualidade

-   Cobertura por fonte e município.
-   Última ingestão e atraso.
-   Registros sem coordenadas ou sem vínculo territorial.
-   Duplicidades e conflitos.
-   Relatos pendentes de validação.
-   Fontes indisponíveis.
-   Proveniência e links originais.
-   Grau de confiança por conclusão, com critérios transparentes.

### Página 7 --- Exploração do grafo

-   Busca por município, evento, cultura ou setor.
-   Visualização de caminhos e vizinhanças.
-   Expansão controlada de nós.
-   Filtros por período, tipo de relação e fonte.
-   Acesso à tabela de origem e ao registro bruto.
-   Exportação do subgrafo filtrado.

## 9. Indicadores e fórmulas

  ---------------------------------------------------------------------------------------
  Indicador               Definição                               Cuidados
  ----------------------- --------------------------------------- -----------------------
  Precipitação acumulada  Soma da precipitação no intervalo       Não somar séries com
                                                                  sobreposição

  Anomalia de             Observado menos climatologia de         Definir período-base e
  precipitação            referência                              método

  Intensidade máxima      Maior valor na janela temporal          Informar duração e
                          escolhida                               resolução

  Dias secos consecutivos Maior sequência abaixo de limiar        Limiar precisa ser
                          definido                                documentado

  Exposição agrícola      Produção/área/valor econômico presente  Exposição não é perda
                          na área                                 

  Exposição turística     Empregos/estabelecimentos/indicadores   Não equivale à receita
                          no território                           perdida

  Danos registrados       Contagem ou soma por categoria          Respeitar unidade e
                                                                  status

  Prejuízo declarado      Soma dos valores declarados             Não chamar de custo
                                                                  final

  Cobertura de evidência  Registros com fonte, tempo, local e     Publicar regra e
                          evidência / total                       denominador
  ---------------------------------------------------------------------------------------

Não criar um "índice de impacto" composto no MVP. Se necessário
posteriormente, publicar fórmula, pesos, normalização, sensibilidade e
limitações.

## 10. API do backend

O frontend não deve conectar diretamente ao PuppyGraph nem conter
credenciais de banco.

Endpoints sugeridos:

-   `GET /api/v1/territories?query=`
-   `GET /api/v1/dashboard/summary`
-   `GET /api/v1/weather/series`
-   `GET /api/v1/alerts`
-   `GET /api/v1/events`
-   `GET /api/v1/impacts`
-   `GET /api/v1/exposure/agriculture`
-   `GET /api/v1/exposure/economy`
-   `GET /api/v1/evidence`
-   `GET /api/v1/graph/neighborhood`
-   `POST /api/v1/field-reports`
-   `GET /api/v1/data-sources/status`

Parâmetros comuns: - `start`, `end` em ISO 8601. - `ibge_code`. - `bbox`
ou geometria validada. - `phenomenon`. - `sector`. - `source`. -
`status`. - `limit` e `cursor`.

Validar limites de período, área geográfica e cardinalidade. Usar
consultas parametrizadas. Impor timeout, paginação e limite máximo de
expansão do grafo.

## 11. Stack sugerida

  -----------------------------------------------------------------------
  Camada                  Tecnologia sugerida     Responsabilidade
  ----------------------- ----------------------- -----------------------
  Ingestão                Python 3.12+, HTTPX,    Conectores e validação
                          Pydantic                

  Orquestração            Prefect ou cron no MVP  Agendamento e retries

  Armazenamento           PostgreSQL + PostGIS    Dados normalizados e
                                                  geometrias

  Arquivo bruto           S3 compatível / MinIO   Payloads e datasets
                                                  originais

  Formato analítico       Parquet / Apache        Histórico volumoso
  futuro                  Iceberg                 

  Grafo                   PuppyGraph              Consulta de relações

  Backend                 FastAPI                 API, autenticação e
                                                  agregações

  Frontend                React + TypeScript      Interface do dashboard

  Mapa                    MapLibre GL JS          Visualização
                                                  geoespacial

  Gráficos                Apache ECharts          Séries temporais e
                                                  indicadores

  Observabilidade         Prometheus + Grafana    Saúde, latência e
                                                  ingestão
  -----------------------------------------------------------------------

A seleção final deve considerar infraestrutura e competências
existentes. Não introduzir Kafka, Spark ou Kubernetes no MVP sem
evidência de necessidade.

## 12. Segurança, privacidade e governança

-   Segredos em variáveis protegidas ou secret manager; nunca no
    repositório.
-   TLS em todas as conexões externas e internas.
-   Autenticação OIDC no dashboard (retirada em 2026-12-29: o dashboard é
    público).
-   RBAC: administrador, analista, operador de campo e leitor.
-   PuppyGraph acessível somente pela rede privada/backend.
-   Aplicar permissões mínimas aos usuários de catálogo.
-   Restringir consultas por território quando houver segregação de
    clientes.
-   Não publicar dados pessoais de relatores.
-   Pseudonimizar autores e remover metadados sensíveis de anexos.
-   Consentimento e política de retenção para fotos e relatos.
-   Validar uploads por MIME type, tamanho, antivírus e armazenamento
    não executável.
-   Auditoria de consultas e alterações em relatos.
-   Respeitar licença, atribuição, termos de uso e limites de cada
    fonte.

## 13. Qualidade e confiabilidade dos dados

Implementar validações:

-   Coordenadas dentro de limites válidos e coerentes com o território.
-   Código IBGE existente e válido.
-   Unidades convertidas para padrão canônico, preservando valor
    original.
-   Datas de observação, emissão e validade coerentes.
-   Valores físicos dentro de limites plausíveis, sem descartar
    silenciosamente extremos reais.
-   Identificadores externos e checksum para idempotência.
-   Geometrias válidas, CRS declarado e transformação explícita para o
    CRS de trabalho.
-   Detecção de lacunas e sobreposição de séries.
-   Comparação entre estações próximas sem substituir automaticamente a
    fonte original.
-   Dados estimados, previstos e observados em categorias distintas.

### Proveniência obrigatória

Cada valor exibido deve permitir consultar: - Fonte e URL original. -
Identificador original. - Horário de coleta. - Período de
validade/observação. - Versão do dataset ou modelo. - Transformações
aplicadas. - Qualidade e limitações conhecidas.

## 14. Testes e critérios de aceite

### Ingestão

-   [ ] Cada conector tem testes unitários com payloads reais
    anonimizados ou fixtures.
-   [ ] Retry, timeout, rate limit e indisponibilidade são testados.
-   [ ] Reexecutar o mesmo período não duplica registros.
-   [ ] Payload bruto e metadados de proveniência são preservados.
-   [ ] Mudança de schema da fonte gera erro rastreável, não corrupção
    silenciosa.
-   [ ] Backfill e ingestão incremental funcionam.

### Dados e geografia

-   [ ] Código IBGE liga corretamente fatos e territórios.
-   [ ] CRS e unidades estão documentados.
-   [ ] Não há conversão silenciosa de ausência para zero.
-   [ ] Indicadores exibem ano/período e fonte.
-   [ ] Agregações respeitam granularidade e unidade.

### PuppyGraph

-   [ ] Catálogo PostgreSQL configurado com credenciais de leitura
    mínima.
-   [ ] Schema JSON versionado no repositório.
-   [ ] Nós e arestas têm chaves estáveis.
-   [ ] Consultas de caminho e vizinhança retornam os registros
    esperados.
-   [ ] Plano/latência de consultas representativas foi medido.
-   [ ] Consultas não autorizadas ou excessivamente amplas são
    bloqueadas pela aplicação.

### Dashboard

-   [ ] Filtros globais atualizam mapa, gráficos e tabelas
    consistentemente.
-   [ ] Clique em evento mostra fontes e evidências.
-   [ ] Dados previstos, observados, estimados e declarados são
    visualmente distintos.
-   [ ] Estados de carregamento, erro e ausência de dados estão
    implementados.
-   [ ] A interface informa atualização e cobertura.
-   [ ] Exportações respeitam filtros e permissões.

### Critérios de aceite do MVP

1.  Ingerir pelo menos Open-Meteo, IBGE/SIDRA e uma fonte oficial de
    alertas ou registros de desastre.
2.  Disponibilizar dimensão territorial municipal com código IBGE e
    geometria.
3.  Expor pelo menos os nós `Territory`, `WeatherObservation`,
    `WeatherAlert`, `Disaster`, `Damage` e `DataSource`.
4.  Demonstrar uma consulta que conecte evento/alerta, município,
    exposição e registro de impacto, sem declarar causalidade
    automática.
5.  Exibir mapa, série temporal, indicadores territoriais e painel de
    proveniência.
6.  Demonstrar atualização incremental idempotente e rastreabilidade até
    o payload original.
7.  Ter testes automatizados para conectores, normalização, relações do
    grafo e endpoints críticos.

## 15. Roadmap sugerido

### P0 --- Fundação

-   Repositório, Docker Compose e configuração por ambiente.
-   PostgreSQL/PostGIS e armazenamento de objetos.
-   Modelo territorial e proveniência.
-   Conectores Open-Meteo e IBGE.
-   Primeira conexão PuppyGraph via PostgreSQL.
-   Schema inicial do grafo e testes.

### P1 --- Eventos e alertas

-   Conector INMET.
-   Alertas e observações.
-   Linha do tempo e mapa.
-   Filtros territoriais e temporais.
-   Monitoramento da ingestão.

### P2 --- Exposição econômica

-   SIDRA/PIB municipal e PAM.
-   CONAB.
-   ZARC.
-   Turismo e emprego quando os datasets estiverem validados.
-   Painel de exposição.

### P3 --- Impactos e evidências

-   S2iD e Atlas, conforme interfaces e permissões disponíveis.
-   Cadastro de relatos e anexos.
-   Estudos científicos com DOI.
-   Painel de danos, prejuízos e validação.

### P4 --- Inteligência territorial

-   Consultas de caminhos no grafo.
-   Comparação entre municípios e eventos.
-   Análise de recorrência e sazonalidade.
-   Relatórios exportáveis.
-   Avaliação de desempenho e escala.

## 16. Estrutura inicial do repositório

``` text
climate-intelligence/
├── apps/
│   ├── api/
│   └── web/
├── ingestion/
│   ├── common/
│   ├── open_meteo/
│   ├── inmet/
│   ├── ibge/
│   ├── terrabrasilis/
│   ├── conab/
│   ├── zarc/
│   ├── turismo/
│   └── s2id/
├── db/
│   ├── migrations/
│   ├── seeds/
│   └── schemas/
├── puppygraph/
│   ├── schema.json
│   └── queries/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── infra/
│   ├── docker/
│   └── monitoring/
├── docs/
├── docker-compose.yml
├── .env.example
└── README.md
```

## 17. Decisões pendentes antes da implementação

1.  **Área inicial:** Brasil inteiro ou piloto em um estado/conjunto de
    municípios?
2.  **Granularidade meteorológica:** estações oficiais, grade regular,
    ou ambas?
3.  **Hospedagem:** cloud, servidor próprio ou ambiente híbrido?
4.  **Público:** uso interno, clientes B2B ou portal público?
5.  **Relatos de campo:** entrada aberta, usuários autenticados ou
    somente equipes autorizadas?
6.  **Atualização:** frequência horária, diária ou conforme publicação
    da fonte?
7.  **Licenças e acesso:** confirmar permissões e formatos de S2iD,
    INMET e cada dataset antes de assumir integração automatizada.

### Recomendação inicial

Começar com um piloto em poucos municípios e três integrações:
Open-Meteo, IBGE/SIDRA e INMET. Adicionar PostGIS e PuppyGraph desde o
início, mas manter o modelo simples. Depois validar a cadeia completa
com um evento histórico documentado, incluindo alertas, exposição, danos
e proveniência. Só então ampliar para CONAB, ZARC, TerraBrasilis,
turismo e S2iD.

------------------------------------------------------------------------

## Referências técnicas

-   PuppyGraph --- documentação: https://docs.puppygraph.com/
-   PuppyGraph --- conectores: https://docs.puppygraph.com/connecting/
-   PuppyGraph --- modelagem do grafo:
    https://docs.puppygraph.com/modeling/
-   PuppyGraph --- data sources e local tables:
    https://docs.puppygraph.com/modeling/data-sources/
-   PuppyGraph --- tutorial PostgreSQL:
    https://docs.puppygraph.com/getting-started/querying-postgresql-data-as-a-graph/
-   PuppyGraph --- interface e dashboard:
    https://docs.puppygraph.com/user-interface/puppygraph-web-ui/
-   Open-Meteo --- Historical Weather API:
    https://open-meteo.com/en/docs/historical-weather-api
-   Open-Meteo --- Forecast API: https://open-meteo.com/en/docs
-   IBGE --- API: https://servicodados.ibge.gov.br/api/docs/
-   SIDRA --- API: https://apisidra.ibge.gov.br/
-   INPE TerraBrasilis --- WFS:
    https://terrabrasilis.dpi.inpe.br/geoserver/ows
-   CONAB --- dados abertos: https://dados.conab.gov.br/
-   MAPA --- ZARC:
    https://dados.agricultura.gov.br/dataset/tabua-de-risco-zoneamento-agricola-de-risco-climatico
-   Ministério do Turismo --- dados abertos:
    https://dados.turismo.gov.br/
-   Defesa Civil --- S2iD: https://s2id.mi.gov.br/
-   Defesa Civil --- Atlas Digital: https://atlasdigital.mdr.gov.br/
