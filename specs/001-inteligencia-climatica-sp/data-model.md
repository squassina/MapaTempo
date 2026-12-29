# Data Model

PostgreSQL com PostGIS. Schema `raw` para dados da fonte sem alteração, `app` para os dados interpretados e `graph` para as views do PuppyGraph. Instantes em `timestamptz` UTC. Decisões citadas como R*n* estão em [research.md](research.md).

## Tipos comuns

- `evidence_class`: `observed`, `estimated`, `forecast`, `alert`, `declared`, `recognized`, `unverified`.
- `value_status`: `reported`, `not_available`, `not_applicable`, `suppressed`. O valor é nulo se, e somente se, o status for diferente de `reported`.
- `quality_status`: `ok`, `suspect`. Linhas inválidas não entram nos fatos; vão para `data_quality_issue`.

**Colunas de proveniência**, presentes em todas as tabelas marcadas com (P):

| Campo | Tipo | Regra |
|---|---|---|
| `id` | uuid | chave técnica; preservada no upsert |
| `source_id` | text | FK `source` |
| `external_id` | text | identificador na fonte; nulo se ela não fornece |
| `raw_record_id` | uuid | FK `raw_record`, obrigatório |
| `raw_locator` | text | posição no payload, como `Atlas Valores Originais!A123` ou `$[0].daily` |
| `ingestion_run_id` | uuid | FK `ingestion_run` |
| `source_updated_at` | timestamptz | nulo se não informado |
| `retrieved_at` | timestamptz | obrigatório |
| `evidence_class`, `quality_status` | enum | obrigatórios |
| `created_at`, `updated_at` | timestamptz | obrigatórios |

A URL de origem vem de `raw_record.url`.

## Ingestão

### source
`id` (PK: `open_meteo`, `ibge`, `sidra`, `atlas`, `inmet`), `name`, `kind`, `url`, `license`, `attribution`, `limitations`, `expected_interval`, `coverage_start`, `coverage_end`.

### ingestion_run
`id`, `source_id`, `mode` (`incremental`, `backfill`), `requested_from`, `requested_to`, `started_at`, `finished_at`, `status`, `rows_read`, `rows_upserted`, `rows_rejected`, `watermark` (jsonb), `error`.

Estados: `running` → `succeeded`, `partial` ou `failed`.

- `partial`: parte das unidades foi gravada, ou a cota diária acabou. A próxima execução continua do watermark.
- O watermark só avança na mesma transação que grava os fatos.
- Uma execução `running` sem dono do advisory lock vira `failed` no início da execução seguinte.

### raw_record
`id`, `source_id`, `ingestion_run_id`, `url`, `request_params` (jsonb, sem segredos), `sha256`, `storage_path`, `content_type`, `size_bytes`, `release_version`, `source_updated_at`, `retrieved_at`.

Uma linha por resposta ou arquivo. Payloads idênticos compartilham o arquivo em disco. O arquivo é gravado antes da transformação e nunca é alterado. O papel `app_rw` não pode alterar nem apagar linhas (migração 0013). Esta tabela cobre também o papel de `dataset_release`.

### data_quality_issue
`id`, `source_id`, `ingestion_run_id`, `raw_record_id`, `raw_locator`, `rule`, `severity` (`warning`, `error`), `detail`, `created_at`, `resolved_at`.

## Território

### territory (P)
`ibge_code` (text, único), `name`, `territory_type` (`state`, `municipality`), `parent_code`, `geom` (`MultiPolygon, 4674`), `query_point` (`Point, 4674`, de `ST_PointOnSurface`).

- Código com 2 dígitos para estado e 7 para município.
- Geometria válida (`ST_IsValid`). Correções com `ST_MakeValid` geram `warning`.
- Índice GiST em `geom`.

### territory_border
View materializada com os municípios que fazem divisa: `id`, `from_code`, `to_code`, `shared_km`. Cada par aparece nos dois sentidos. Derivada das malhas e atualizada na carga do IBGE. Encostar em um ponto não conta. Ilhabela não tem divisa.

## Meteorologia e alertas

### raw.open_meteo_daily
`raw_record_id`, `location_index`, `ibge_code` e `requested_on` (dados do pedido), `is_list`, `body` (jsonb). PK (`raw_record_id`, `location_index`).

Uma linha por município e bloco de até 14 dias, com o trecho da resposta sem alteração. Toda coleta é mantida, inclusive a dos mesmos dias. O conector só confere se a resposta corresponde ao pedido: locais, datas, variáveis e unidades.

### weather_variable
`name` (PK), `position`, `unit`, `resolution_km`, `min_value`, `max_value`. Define as variáveis pedidas, as unidades aceitas e os limites plausíveis.

### weather_observation (P)
`ibge_code`, `variable`, `value` (double), `value_status`, `unit`, `valid_from`, `valid_to`, `local_date`, `model`, `grid_lat`, `grid_lon`, `resolution_km`.

Derivada de `raw.open_meteo_daily` pela view `app.open_meteo_value`. É uma tabela, e não uma view materializada, para que cada lote atualize só os seus dias: a função `app.load_weather` é a única que grava nela. Para aplicar uma regra nova ao que já foi coletado, o dono do banco executa `SELECT app.rebuild_weather()`, que refaz a tabela inteira a partir de `raw`.

- Chave natural: (`source_id`, `ibge_code`, `variable`, `local_date`, `model`). O `id` é derivado dela. Vale a coleta mais recente.
- `evidence_class = estimated` para reanálise, garantido por `CHECK`.
- Unidades: mm, °C e km/h. A resposta é rejeitada se a fonte declarar outra unidade.
- Limites físicos, em `weather_variable`: chuva de 0 a 2.000 mm, temperatura de −30 a 60 °C e vento de 0 a 400 km/h. Fora deles, a linha é mantida como `suspect`, e `app.open_meteo_issue` gera um `warning`.
- Nulos no fim da série, nos 10 dias anteriores ao pedido, ainda não foram publicados: não são gravados. Os demais nulos são `not_available`.
- Índice (`ibge_code`, `variable`, `local_date`). Estimativa: 4,7 milhões de linhas para 4 anos.

### raw.inmet_response, raw.inmet_alert e raw.inmet_sighting
Avisos do país inteiro, sem alteração.

- `raw.inmet_alert`: `alert_id`, `body_md5`, `body` (jsonb). Cada versão distinta de um aviso entra uma vez.
- `raw.inmet_sighting`: em qual resposta, chave (`hoje`, `futuro`) e posição cada versão apareceu.
- `raw.inmet_response`: respostas já lidas. As que faltam são lidas do arquivo na coleta seguinte, porque a fonte não tem histórico. Uma resposta ilegível gera `warning` e não é tentada de novo.

### weather_alert (P)
`event`, `severity`, `description`, `risks` (text[]), `instructions` (text[]), `valid_from`, `valid_to`, `geom` (`Geometry, 4326`), `cancelled`.

Derivada de `raw` pela view `app.inmet_value` e gravada só pela função `app.load_alerts`. `SELECT app.rebuild_alerts()` refaz as duas tabelas depois de uma mudança de regra.

- Chave natural: (`source_id`, `external_id`), com `external_id` igual ao `id` do INMET. O `id` interno é derivado dela. Vale a coleta mais recente.
- Entram só os avisos que citam algum município de `territory`.
- `valid_to >= valid_from`. Um aviso com vigência inválida é rejeitado e vira problema de qualidade.
- Um polígono inválido é ignorado, com `warning`, e o aviso é mantido.
- Um aviso que deixa de aparecer na fonte não é apagado.

### alert_territory
PK (`alert_id`, `ibge_code`). Preenchida pelos `geocodes` da fonte, não por interseção espacial.

## Atlas: dados puros

Schema `raw`. Os nomes das colunas e os valores são os da planilha, em texto, inclusive zeros, totais e vazios, para o Brasil inteiro. Nada é alterado depois da carga, e cada versão publicada acrescenta linhas.

- `raw.atlas_release`: `raw_record_id` (PK), `sha256` (único: o mesmo arquivo não entra duas vezes), `column_letters` (letra de cada coluna).
- `raw.atlas_original` e `raw.atlas_corrected`: `raw_record_id`, `row_number` e as 70 colunas da fonte. PK (`raw_record_id`, `row_number`); único (`raw_record_id`, `Protocolo_S2iD`).
- `raw.atlas_correction`: `raw_record_id`, `row_number` e as colunas `A` a `E` da planilha de fatores.

Uma coluna ausente impede a carga. Uma coluna nova gera `warning` e não é copiada, mas continua no arquivo original.

## Atlas: interpretação

As regras são SQL, na migração `0006_atlas_raw.py`.

| Objeto | Papel |
|---|---|
| `app.atlas_item` | Tabela de mapeamento: qual coluna vira dano ou prejuízo, com categoria, item, medida, unidade e total |
| `app.atlas_factor` | Fator de correção por ano do evento e data-base |
| `app.atlas_sp_row`, `app.atlas_source_row` | Filtro de São Paulo, validade e versão utilizável mais recente de cada protocolo |
| `app.atlas_value` | Uma linha por desastre e coluna mapeada |
| `app.atlas_issue` | Problemas de qualidade, copiados para `data_quality_issue` a cada carga |

Para mudar uma regra, altere `app.atlas_item` ou a view em uma nova migração e execute `REFRESH MATERIALIZED VIEW` em `disaster_record`, `damage_record` e `economic_loss`, nesta ordem. Não é preciso recarregar o Atlas.

## Desastres e impactos

As três são **views materializadas** derivadas do Atlas, com as colunas de proveniência, exceto `created_at` e `updated_at`.

### disaster_record (P)
`ibge_code`, `cobrade`, `typology`, `disaster_group`, `started_on` (date), `registered_on` (date), `ended_on` (date, nulo no Atlas), `recognition_status` (`registered`, `recognized`), `human_description`, `material_description`, `environmental_description`, `public_loss_description`, `private_loss_description`.

- Chave natural: (`source_id`, `external_id`), com `external_id` igual a `Protocolo_S2iD`.
- `evidence_class`: `Reconhecido` → `recognized` e `Registro` → `declared`.
- `registered_on >= started_on`; caso contrário, `warning`.
- Um protocolo ausente em uma versão nova, ou inválido nela, mantém a última versão utilizável e gera um problema de qualidade.

### damage_record (P)
`disaster_id`, `category` (`human`, `material`, `environmental`), `item`, `measure` (`count`, `amount`, `text`), `quantity` (numeric(18,2)), `unit`, `text_value`, `amount_corrected` (numeric(18,2)), `price_base` (date).

### economic_loss (P)
`disaster_id`, `sector`, `loss_type` (`public`, `private`), `amount_nominal` (numeric(18,2)), `amount_corrected` (numeric(18,2)), `currency` (`BRL`), `price_base` (date).

Regras para dano e prejuízo:

- Chave natural: (`disaster_id`, `external_id`), com `external_id` igual ao nome da coluna de origem.
- `evidence_class` é sempre `declared`. O reconhecimento é do desastre, não do valor.
- Zero ou vazio na fonte não gera linha. A tela mostra "não informado".
- Colunas de total (`DH_total_*`, `DM_total_*`, `PEPL_total_*`, `PEPR_total_*`, `PE_PLePR`) não viram linhas. Elas só conferem a soma das partes, com `warning` se houver divergência maior que R$ 1.
- Se o total for positivo e nenhuma parte for informada, grava-se uma linha com item ou setor `unspecified`.
- `amount_corrected` é nulo se o fator de correção for zero ou ausente.
- Danos materiais e prejuízos nunca são somados entre si.

## SIDRA: dados puros

- `raw.sidra_response`: `raw_record_id` (PK), `table_id`, `year`.
- `raw.sidra_cell`: `raw_record_id`, `item_index` e as chaves da fonte (`NC`, `NN`, `MC`, `MN`, `V`, `D1C` a `D4N`), em texto. Um item da resposta por linha, com os símbolos originais. O item 0 é o cabeçalho. Inclui todas as culturas, até a categoria de total e as combinações vazias.

As respostas de uma tabela e ano entram juntas, na mesma transação. Uma revisão do IBGE acrescenta uma coleta nova e não apaga a anterior. Uma variável ou dimensão ausente impede a carga daquela tabela, e as outras continuam.

## SIDRA: interpretação

As regras são SQL, na migração `0009_sidra_raw.py`.

| Objeto | Papel |
|---|---|
| `app.sidra_variable` | O que cada variável significa, de qual tabela vem e sua classe de evidência |
| `app.sidra_symbol` | `-` é zero, `...` é não disponível, `..` é não se aplica e `X` é sigiloso |
| `app.sidra_current` | A coleta mais recente de cada tabela e ano |
| `app.sidra_value` | Uma linha por célula, já com valor e status |
| `app.sidra_issue` | Valores que não são número nem símbolo conhecido, e municípios desconhecidos |

Para mudar uma regra, altere a tabela ou a view em uma nova migração e execute `REFRESH MATERIALIZED VIEW` em `crop`, `municipal_indicator` e `agricultural_production`.

## Exposição

### economic_activity
`id` (`agriculture`, `industry`, `services`, `public_admin`), `name`. A variável do SIDRA fica em `app.sidra_variable`.

As três seguintes são **views materializadas** derivadas do SIDRA. As duas (P) têm as colunas de proveniência, exceto `created_at` e `updated_at`.

### crop
`id` (código do produto no SIDRA), `name`.

### municipal_indicator (P)
`ibge_code`, `indicator` (`population`, `gdp`, `value_added`), `activity_id` (só em `value_added`), `year`, `value` (numeric(20,2)), `value_status`, `unit`.

- O `id` é derivado da variável, do município e do ano.
- Uma variável sem nenhum valor em um ano ainda não foi publicada, e o ano não conta para ela.

### agricultural_production (P)
`ibge_code`, `crop_id`, `year`, `planted_area_ha`, `harvested_area_ha`, `production`, `production_unit`, `production_value_brl_thousand`, e um `value_status` por medida.

- O `id` é derivado do município, da cultura e do ano. As quatro medidas vêm da mesma resposta.
- Só entram culturas com alguma medida positiva. As demais ficam em `raw`.

`evidence_class` é `estimated` para a população da tabela 6579 e `observed` para as demais estatísticas oficiais.

## Auditoria

### access_log
`id`, `at`, `user_email`, `method`, `path`, `query`, `status`, `duration_ms`. Retenção de 180 dias.

### ask_log
`id`, `at`, `user_email`, `model`, `question`, `queries` (jsonb), `answer`, `error`, `duration_ms`. Retenção de 180 dias.

## Relacionamentos

```text
source 1─N ingestion_run 1─N raw_record 1─N fatos (P)
territory 1─N territory (parent_code)
territory 1─N weather_observation, disaster_record, municipal_indicator, agricultural_production
weather_alert N─N territory (alert_territory)
disaster_record 1─N damage_record, economic_loss
```
