# Data Model

PostgreSQL com PostGIS. Schema `app` para os dados e `graph` para as views do PuppyGraph. Instantes em `timestamptz` UTC. Decisões citadas como R*n* estão em [research.md](research.md).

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
`id` (PK: `open_meteo`, `ibge`, `sidra`, `atlas`, `inmet`), `name`, `kind`, `url`, `license`, `attribution`, `limitations`, `expected_interval`, `coverage_start`.

### ingestion_run
`id`, `source_id`, `mode` (`incremental`, `backfill`), `requested_from`, `requested_to`, `started_at`, `finished_at`, `status`, `rows_read`, `rows_upserted`, `rows_rejected`, `watermark` (jsonb), `error`.

Estados: `running` → `succeeded`, `partial` ou `failed`.

- `partial`: parte das unidades foi gravada, ou a cota diária acabou. A próxima execução continua do watermark.
- O watermark só avança na mesma transação que grava os fatos.
- Uma execução `running` sem dono do advisory lock vira `failed` no início da execução seguinte.

### raw_record
`id`, `source_id`, `ingestion_run_id`, `url`, `request_params` (jsonb, sem segredos), `sha256`, `storage_path`, `content_type`, `size_bytes`, `release_version`, `source_updated_at`, `retrieved_at`.

Uma linha por resposta ou arquivo. Payloads idênticos compartilham o arquivo em disco. O arquivo é gravado antes da transformação e nunca é alterado. Esta tabela cobre também o papel de `dataset_release`.

### data_quality_issue
`id`, `source_id`, `ingestion_run_id`, `raw_record_id`, `raw_locator`, `rule`, `severity` (`warning`, `error`), `detail`, `created_at`, `resolved_at`.

## Território

### territory (P)
`ibge_code` (text, único), `name`, `territory_type` (`state`, `municipality`), `parent_code`, `geom` (`MultiPolygon, 4674`), `query_point` (`Point, 4674`, de `ST_PointOnSurface`).

- Código com 2 dígitos para estado e 7 para município.
- Geometria válida (`ST_IsValid`). Correções com `ST_MakeValid` geram `warning`.
- Índice GiST em `geom`.

## Meteorologia e alertas

### weather_observation (P)
`ibge_code`, `variable`, `value` (double), `value_status`, `unit`, `valid_from`, `valid_to`, `local_date`, `model`, `grid_lat`, `grid_lon`, `resolution_km`.

- Chave natural: (`source_id`, `ibge_code`, `variable`, `local_date`, `model`).
- `evidence_class = estimated` para reanálise.
- Unidades: mm, °C e km/h. A resposta é rejeitada se a fonte declarar outra unidade.
- Limites físicos: chuva ≥ 0, temperatura entre −30 e 60, vento entre 0 e 400. Fora deles, a linha é mantida como `suspect`.
- Dias nulos no fim da série ainda não foram publicados: não são gravados e não avançam o watermark.
- Índice (`ibge_code`, `variable`, `local_date`). Estimativa: 4,7 milhões de linhas para 4 anos.

### weather_alert (P)
`event`, `severity`, `description`, `risks` (text[]), `instructions` (text[]), `valid_from`, `valid_to`, `geom` (`Geometry, 4326`), `cancelled`.

- Chave natural: (`source_id`, `external_id`), com `external_id` igual ao `id` do INMET. O `codigo` fica no payload.
- `valid_to >= valid_from`.
- Um aviso que deixa de aparecer na fonte não é apagado.

### alert_territory
PK (`alert_id`, `ibge_code`). Preenchida pelos `geocodes` da fonte, não por interseção espacial.

## Desastres e impactos

### disaster_record (P)
`ibge_code`, `cobrade`, `typology`, `disaster_group`, `started_on` (date), `registered_on` (date), `ended_on` (date, nulo no Atlas), `recognition_status` (`registered`, `recognized`), `human_description`, `material_description`, `environmental_description`, `public_loss_description`, `private_loss_description`.

- Chave natural: (`source_id`, `external_id`), com `external_id` igual a `Protocolo_S2iD`.
- `evidence_class`: `Reconhecido` → `recognized` e `Registro` → `declared`.
- `registered_on >= started_on`; caso contrário, `warning`.
- Um protocolo ausente em uma versão nova gera `warning` e não é apagado.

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

## Exposição

### economic_activity
`id` (`agriculture`, `industry`, `services`, `public_admin`), `name`, `sidra_variable`.

### crop
`id` (código do produto no SIDRA), `name`.

### municipal_indicator (P)
`ibge_code`, `indicator` (`population`, `gdp`, `value_added`), `activity_id` (só em `value_added`), `year`, `value` (numeric(20,2)), `value_status`, `unit`.
Chave natural: (`source_id`, `ibge_code`, `indicator`, `activity_id`, `year`), com nulos tratados como iguais.

### agricultural_production (P)
`ibge_code`, `crop_id`, `year`, `planted_area_ha`, `harvested_area_ha`, `production`, `production_unit`, `production_value_brl_thousand`, e um `value_status` por medida.
Chave natural: (`source_id`, `ibge_code`, `crop_id`, `year`).

`evidence_class` é `estimated` para a população da tabela 6579 e `observed` para as demais estatísticas oficiais.

## Auditoria

### access_log
`id`, `at`, `user_email`, `method`, `path`, `query`, `status`, `duration_ms`. Retenção de 180 dias.

## Relacionamentos

```text
source 1─N ingestion_run 1─N raw_record 1─N fatos (P)
territory 1─N territory (parent_code)
territory 1─N weather_observation, disaster_record, municipal_indicator, agricultural_production
weather_alert N─N territory (alert_territory)
disaster_record 1─N damage_record, economic_loss
```
