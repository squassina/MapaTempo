# Research: piloto São Paulo

**Data**: 2026-12-02. "Verificado" significa testado nesta data contra a fonte real. O que não foi testado está marcado como **não verificado** e tem um spike em [plan.md](plan.md#spikes-de-entrada).

## R1. Fonte de desastres: Atlas Digital em XLSX

- **Decision**: ingerir o XLSX consolidado publicado em `https://atlasdigital.mdr.gov.br/paginas/downloads.xhtml`. O link muda a cada versão, então o conector lê a página e localiza `BD_Atlas_*_Consolidado.xlsx`.
- **Rationale**: verificado. A versão `1991_2025_v1.1_2026.08.06` tem 76.190 registros e 70 colunas. São Paulo tem 2.788 registros em 517 municípios, dos quais 577 reconhecidos. `Protocolo_S2iD` é único. O XLSX traz valores originais e corrigidos, e o CSV traz só os corrigidos.
- **Armadilhas verificadas**:
  - Não há data de término. `Data_Evento` é o início e `Data_Registro` é o registro.
  - Células numéricas sem informação vêm como `0`. Em São Paulo, 529 registros têm todos os totais zerados. Zero não prova ausência de dano.
  - A página diz que a correção é para dezembro de 2022, mas a planilha `Cálculo Correção` diz **dezembro de 2024**. Vale a planilha, lida a cada versão.
  - O fator de correção é `0` de 1991 a 1994. Nesses anos, o valor corrigido é nulo.
  - O mesmo montante pode aparecer em `DM_*` e `PEPL_*` (São Sebastião, 19/08/2023: R$ 31.674.239,13 em ensino nos dois grupos). Os grupos não podem ser somados.
  - O CSV é `cp1252` com separador `;`, o que importa se ele for usado como conferência.
- **Alternatives considered**: CSV (perde o valor nominal); S2iD (aplicação web sem API pública identificada).

## R2. Meteorologia: Open-Meteo com `era5_seamless`

- **Decision**: usar `archive-api.open-meteo.com` com `models=era5_seamless`, dados diários e `timezone=America/Sao_Paulo`. O ponto de consulta é `ST_PointOnSurface` de cada município. Variáveis: `precipitation_sum`, `temperature_2m_max`, `temperature_2m_min`, `wind_speed_10m_max` e `wind_gusts_10m_max`.
- **Rationale**: verificado. O `best_match` escolhe o modelo por conta própria e pode misturar modelos na série. O `era5_land` isolado retornou precipitação nula nesse ponto. O dia local coincide com a data do Atlas. Os limites do dia são gravados em UTC.
- **Limitação crítica**: em São Sebastião, nos dias 18 e 19/02/2023, o `era5_seamless` soma 183 mm e o `best_match` soma 81 mm. O Cemaden registrou [626 mm em 24 horas](https://global-flood.emergency.copernicus.eu/news/131-glofas-bulletin-article-march-2023/). A reanálise é classificada como `estimated`, nunca `observed`, e a tela exibe o aviso. Estações devem ser a próxima fonte adicionada.
- **Cota**: o [plano gratuito](https://open-meteo.com/en/pricing) permite 600 chamadas por minuto, 5.000 por hora e 10.000 por dia, e cobra fração por período acima de 14 dias. A estimativa é de 17 a 25 mil chamadas por ano de dados para 645 municípios. A carga desde 2023 leva de 9 a 13 dias com orçamento de 8.000 por dia.
- **Licença**: o plano gratuito é só para uso **não comercial**. Dados históricos em uso comercial exigem o plano Professional. Ver spike S3.
- **Alternatives considered**: grade regular própria (mais trabalho e sem ganho para dados municipais); ERA5 direto do Copernicus (alternativa se a licença impedir o uso).

## R3. Alertas: INMET `avisos/ativos`

- **Decision**: usar `https://apiprevmet3.inmet.gov.br/avisos/ativos` (JSON), a cada hora, filtrando geocódigos que começam com `35`. Descartar o RSS.
- **Rationale**: o JSON tem `geocodes` com códigos IBGE, `poligono` em GeoJSON, `severidade`, `inicio`, `fim` e `codigo`. O RSS só tem nomes de regiões.
- **Riscos**:
  - A partir desta máquina, todos os hosts `*.inmet.gov.br` testados encerram a conexão (`Connection reset by peer`). A partir de outra rede, a URL respondeu 200. O acesso pelo servidor final é **não verificado** (S2). Bloqueios não serão contornados.
  - O endpoint só traz avisos vigentes. Não há histórico, então o evento de 2023 não terá alerta.
  - `inicio` e `fim` não têm fuso. Assume-se `America/Sao_Paulo`, **não verificado**.
  - A estrutura além da chave `hoje` não foi lida por completo.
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
- **Design**: um schema PostgreSQL `graph` com views só de colunas escalares. O usuário `puppygraph_ro` lê apenas esse schema. A documentação sugere views para colunas não suportadas. O funcionamento com nossas views é **não verificado** (S1).
- **Alternatives considered**: ler as tabelas diretamente (falha com geometria e expõe colunas demais); Apache AGE ou SQL recursivo (contraria a decisão do documento de origem).

## R6. Correções às consultas do documento de origem

- **Decision**: reescrever as consultas 7.2 e 7.4 em [contracts/graph.md](contracts/graph.md).
- **Rationale**: em 7.2 e 7.4, o `WHERE` vem depois de `OPTIONAL MATCH` e só filtra a parte opcional. A 7.2 retornaria desastres de todos os municípios. A 7.4 também usa `d.end_date`, que o Atlas não tem, e multiplica linhas entre danos e relatos.
- **Janela de associação**: de 3 dias antes a 7 dias depois do início do desastre, ajustável e exibida na tela. É uma escolha analítica, não a duração do evento.

## R7. Armazenamento bruto: sistema de arquivos

- **Decision**: gravar payloads em um volume local endereçado por SHA-256, com metadados em `raw_record`.
- **Rationale**: um servidor único e uma API que é o único leitor não precisam de um serviço S3. O hash garante deduplicação e integridade.
- **Alternatives considered**: MinIO (mais um serviço para operar, sem ganho aqui); `bytea` no PostgreSQL (o XLSX de 71 MB incha os backups). Migrar para S3 quando houver mais de um servidor.

## R8. Orquestração: cron

- **Decision**: CLI `python -m mapatempo.ingest <fonte>` chamada pelo cron do servidor. Um advisory lock por fonte impede execuções simultâneas.
- **Rationale**: são 4 fontes independentes. `ingestion_run` já guarda estado, watermark e erro.
- **Alternatives considered**: Prefect (um servidor a mais; reavaliar quando houver dependências entre coletas).

## R9. Autenticação e TLS

- **Decision**: Caddy (TLS) → oauth2-proxy (OIDC) → FastAPI, que também serve o frontend compilado. A API registra usuário, rota e parâmetros de cada acesso.
- **Rationale**: todas as rotas são de leitura e o público é interno, portanto não há papéis a diferenciar. Nenhum código de login é escrito.
- **Alternatives considered**: OIDC na aplicação (mais código sensível); RBAC de 4 papéis (só faz sentido quando houver escrita, com relatos de campo).
- **Pendência operacional**: o emissor OIDC, o cliente e o domínio são configuração do ambiente.

## R10. Aplicação

- **Decision**: Python 3.13, FastAPI, Pydantic, HTTPX, psycopg 3, Alembic com SQL explícito, openpyxl e driver neo4j. Frontend em React, TypeScript, Vite, MapLibre GL JS e ECharts. PostgreSQL 17 com PostGIS 3.5 ou superior.
- **Rationale**: segue o §11 do documento. O ECharts também desenha o grafo, sem biblioteca extra. Versões exatas ficam nos lockfiles.
- **Alternatives considered**: ORM (as consultas são analíticas e espaciais; SQL direto é mais claro); Prometheus e Grafana (o painel de fontes e `/health` bastam no piloto).
