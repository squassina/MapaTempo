# Contract: grafo PuppyGraph

O arquivo implementado será `puppygraph/schema.json`, no formato 1.x. A senha do catálogo é um placeholder, substituído no carregamento. Cada nó e aresta lê uma view do schema `graph`, sem geometria e com IDs em texto. Toda coluna de ID também aparece em `attribute[]`.

## Nós

| Label | View | ID | Propriedades |
|---|---|---|---|
| `Territory` | `graph.territory` | `ibge_code` | `name`, `territory_type`, `lat`, `lon` |
| `WeatherObservation` | `graph.weather_observation` | `observation_id` | `variable`, `value`, `unit`, `local_date`, `model`, `evidence_class` |
| `WeatherAlert` | `graph.weather_alert` | `alert_id` | `event`, `severity`, `valid_from`, `valid_to` |
| `Disaster` | `graph.disaster` | `disaster_id` | `protocol`, `cobrade`, `typology`, `started_on`, `window_start`, `window_end`, `recognition_status` |
| `Damage` | `graph.damage` | `damage_id` | `category`, `item`, `measure`, `quantity`, `unit`, `evidence_class` |
| `EconomicLoss` | `graph.economic_loss` | `loss_id` | `sector`, `loss_type`, `amount_nominal`, `amount_corrected`, `price_base`, `evidence_class` |
| `EconomicActivity` | `graph.economic_activity` | `activity_id` | `name` |
| `Crop` | `graph.crop` | `crop_id` | `name` |
| `DataSource` | `graph.data_source` | `source_id` | `name`, `url`, `license` |

`window_start` e `window_end` são a janela padrão de associação (−3 e +7 dias), não a duração do evento.

## Arestas

| Relação | Origem → destino | Propriedades |
|---|---|---|
| `CONTAINS` | Territory → Territory | |
| `BORDERS` | Territory → Territory, nos dois sentidos | `shared_km`, na malha simplificada do IBGE |
| `OBSERVED_IN` | WeatherObservation → Territory | |
| `ALERTS_FOR` | WeatherAlert → Territory | |
| `OCCURRED_IN` | Disaster → Territory | |
| `HAS_DAMAGE` | Disaster → Damage | |
| `HAS_LOSS` | Disaster → EconomicLoss | |
| `EXPOSED_TO` | EconomicActivity → Territory | `edge_id` (ID do fato), `year`, `value_added`, `unit` |
| `PRODUCES` | Territory → Crop | `edge_id` (ID do fato), `year`, `harvested_area_ha`, `production`, `production_unit` |
| `SUPPORTED_BY` | WeatherObservation, WeatherAlert, Disaster, Damage ou EconomicLoss → DataSource | `raw_record_id` |

`SUPPORTED_BY` é implementada como cinco arestas: `OBSERVATION_SUPPORTED_BY`, `ALERT_SUPPORTED_BY`, `DISASTER_SUPPORTED_BY`, `DAMAGE_SUPPORTED_BY` e `LOSS_SUPPORTED_BY`. A API apresenta todas como `SUPPORTED_BY`. Um nome comum por type alias não funcionou em S1.

Nenhuma aresta causal existe nesta feature.

## Consultas

As consultas são fixas no backend, parametrizadas e com `LIMIT`. O usuário nunca envia Cypher.

### Desastres e impactos de um município

```cypher
MATCH (d:Disaster)-[:OCCURRED_IN]->(t:Territory)
WHERE t.ibge_code = $ibge_code
  AND d.started_on >= date($start) AND d.started_on <= date($end)
OPTIONAL MATCH (d)-[:HAS_DAMAGE]->(damage:Damage)
WITH d, collect(DISTINCT properties(damage)) AS damages
OPTIONAL MATCH (d)-[:HAS_LOSS]->(loss:EconomicLoss)
RETURN properties(d) AS disaster, damages, collect(DISTINCT properties(loss)) AS losses
ORDER BY d.started_on DESC
LIMIT $limit
```

### Cadeia de evidências

A cadeia é montada por consultas curtas, uma por ramo, para evitar multiplicação de linhas. O ramo de alertas:

```cypher
MATCH (d:Disaster)-[:OCCURRED_IN]->(t:Territory)<-[:ALERTS_FOR]-(a:WeatherAlert)
WHERE d.disaster_id = $disaster_id
  AND a.valid_from < $window_end AND a.valid_to >= $window_start
RETURN properties(a) AS alert, properties(t) AS territory
ORDER BY a.valid_from
LIMIT $limit
```

Os demais ramos são observações na janela, `HAS_DAMAGE`, `HAS_LOSS`, `EXPOSED_TO`, `PRODUCES` e `SUPPORTED_BY`. Os de exposição usam o último ano disponível que não seja posterior ao evento.

### Onda de desastres

Duas consultas, com a busca em largura no backend: os desastres na janela, do mesmo fenômeno por padrão, e as divisas entre os municípios deles. Um município entra se houver um caminho de divisas até a origem em que todos têm registro. Um caminho de tamanho variável em Cypher repetiria as combinações e exigiria um limite fixo de saltos.

## Invariantes testáveis

1. A contagem de cada label é igual à da tabela de origem.
2. Toda aresta tem origem e destino existentes.
3. `puppygraph_ro` não lê o schema `app` nem grava em `graph`.
4. A consulta de um município nunca retorna desastres de outro.
5. O desastre `SP-F-3550704-13214-20230218` chega a `Territory` 3550704, a pelo menos um `Damage`, a um `EconomicLoss` e a `DataSource` `atlas`.
