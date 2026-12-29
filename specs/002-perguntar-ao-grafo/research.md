# Research: Perguntar ao grafo

As decisões tomadas na implementação estão em [plan.md](plan.md#decisões) e não se repetem aqui. Este arquivo registra o que a auditoria de 2026-12-04 encontrou depois delas.

## R1. Limite de linhas por consulta (FR-004)

- **Problema**: o validador só acrescenta ou reduz o `LIMIT` no fim da consulta. Em `... RETURN x.item UNION ALL MATCH ... RETURN t.name LIMIT 10`, o primeiro ramo não tem limite, e o validador aceita `UNION` (`backend/tests/unit/test_cypher.py`). `RETURN collect(x.item)` põe todas as linhas em uma só. `graph.explore()` lê o resultado inteiro, e o evento `query` leva todas as linhas ao navegador, enquanto o modelo vê só cerca de 6.000 caracteres. O único limite é o tempo de 10 s do PuppyGraph.
- **Decisão**: o limite passa a valer na leitura, e não no texto da consulta. `explore()` lê no máximo `MAX_ROWS` linhas do resultado (`itertools.islice`). O evento `query` leva ao navegador só as linhas que o modelo recebeu, e `truncated` fica verdadeiro quando alguma linha ficou de fora. O `LIMIT` acrescentado à consulta continua, para o PuppyGraph não calcular linhas que seriam descartadas.
- **Por quê**: o corte na leitura vale para qualquer forma de consulta, inclusive as que o validador ainda não conhece. A tabela da tela fica igual ao que sustenta a resposta (SC-001).
- **Alternativas rejeitadas**:
  - Proibir `UNION`: perde consultas legítimas, e `collect()` continuaria sem limite.
  - Conferir o `LIMIT` de cada ramo: faria o validador analisar a estrutura da consulta, o que expressões regulares não fazem bem.

## R2. Data de hoje nas instruções

- **Problema**: `chat.instructions()` usa `date.today()`, que no contêiner segue UTC. Das 21h à meia-noite de Brasília, o modelo recebe a data do dia seguinte e erra perguntas com "hoje" ou "ontem".
- **Decisão**: usar a data de `America/Sao_Paulo`, como os conectores e as rotas de alertas e do grafo já fazem.
- **Alternativa rejeitada**: definir `TZ` na imagem. Isso mudaria também os registros e o banco, que trabalham em UTC de propósito.

## R3. Uma pergunta por vez

- **Situação**: com Claude, OpenAI ou Gemini, a trava global também vale, embora esses provedores aceitem pedidos simultâneos. Uma pergunta pode levar até 10 minutos.
- **Decisão**: manter a trava. A spec assume uma pergunta por vez para uso interno, e o SC-003 foi medido assim.
- **Quando rever**: se analistas relatarem espera. Nesse caso, basta aplicar a trava só quando o servidor não for um provedor externo, como `chat.host()` já sabe identificar.
- **Revisão de 2026-12-29**: a trava vale só com a chave do operador. Com a do visitante, o limite é de 10 perguntas simultâneas.
