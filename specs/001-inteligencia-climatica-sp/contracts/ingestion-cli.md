# Contract: CLI de ingestão

```text
python -m mapatempo.ingest <fonte> [--from AAAA-MM-DD] [--to AAAA-MM-DD] [--municipality CODIGO]
```

- `<fonte>`: `ibge`, `sidra`, `atlas`, `open_meteo` ou `inmet`.
- Sem datas, a execução é incremental a partir do watermark. Com datas, é backfill.
- `--from`, `--to` e `--municipality` só valem para `open_meteo`. Em outras fontes, são erro de uso.

| Código | Significado |
|---|---|
| 0 | `succeeded`, ou `partial` por fim da cota diária |
| 1 | `failed`, ou `partial` com erros |
| 2 | erro de uso |
| 3 | outra execução da mesma fonte está ativa |

A última linha de stdout é um JSON com `run_id`, `source`, `status`, `rows_read`, `rows_upserted` e `rows_rejected`. Logs vão para stderr.

## Comportamento comum

1. Obter o advisory lock da fonte.
2. Baixar com timeout de 30 s (300 s para arquivos) e até 4 tentativas com espera exponencial. Respeitar `Retry-After`. Não repetir erros 4xx, exceto 408 e 429.
3. Gravar o payload bruto e `raw_record`.
4. Validar o schema. Coluna ou campo obrigatório ausente encerra a unidade sem gravar fatos.
5. Gravar fatos e watermark na mesma transação, com upsert pela chave natural.
6. Após 5 falhas seguidas de rede, abortar a execução da fonte.

## Coleta sob demanda

Não há agendamento. "Desatualizada", na tela Fontes, indica que passou o prazo sugerido desde o último sucesso.

| Fonte | Prazo sugerido | O que uma execução faz |
|---|---|---|
| `inmet` | no dia em que os avisos importam | guarda os avisos vigentes e futuros. A fonte não tem histórico: dias sem coleta não se recuperam |
| `open_meteo` | 2 dias | refaz os últimos 10 dias e continua o histórico até 8.000 chamadas ponderadas por dia. Recupera dias pulados |
| `atlas` | 9 dias | baixa só se o nome do arquivo publicado mudou |
| `sidra` | 40 dias | baixa só os anos que o IBGE modificou |
| `ibge` | 200 dias | malha e lista completas |

`ibge` é pré-requisito das demais fontes na primeira carga.
