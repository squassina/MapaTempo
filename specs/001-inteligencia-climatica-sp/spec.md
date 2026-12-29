# Feature Specification: Dashboard de Inteligência Climática e Territorial, piloto São Paulo

**Feature Branch**: `001-inteligencia-climatica-sp`

**Created**: 2026-12-02

**Status**: Draft

**Input**: [docs/ESPECIFICACAO_DASHBOARD_PUPPYGRAPH.md](../../docs/ESPECIFICACAO_DASHBOARD_PUPPYGRAPH.md), restrito aos 7 critérios de aceite do MVP (§14)

## Clarifications

### Session 2026-12-02

- Q: Área inicial? → A: Estado de São Paulo (645 municípios).
- Q: Escopo? → A: Os 7 critérios de aceite do MVP (§14).
- Q: Público? → A: Uso interno.
- Q: Hospedagem? → A: Servidor único.
- Q: Uso comercial? → A: Não. O projeto é não comercial.
- Q: Frequência de coleta? → A: Sob demanda, sem agendamento.

### Session 2026-12-29

- Q: Público? → A: Aberto a qualquer pessoa, sem login. Substitui a resposta "Uso interno". O projeto continua não comercial.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Investigar um evento em um município (Priority: P1)

O analista escolhe um município de São Paulo e um período. Vê o município no mapa, a série de chuva, temperatura e vento, e os desastres registrados com seus danos e prejuízos.

**Why this priority**: É a pergunta central do produto: o que aconteceu, onde, quando e com qual impacto registrado.

**Independent Test**: Abrir São Sebastião (3550704), fevereiro de 2023, e conferir a série e o desastre de 18/02/2023 contra os arquivos de origem.

**Acceptance Scenarios**:

1. **Given** dados carregados, **When** o analista seleciona São Sebastião de 01/02/2023 a 28/02/2023, **Then** mapa, série, indicadores e tabela refletem o mesmo município e período.
2. **Given** o desastre `SP-F-3550704-13214-20230218`, **When** o analista o abre, **Then** vê o reconhecimento oficial, 56 mortes declaradas e os valores nominais e corrigidos com a data-base.
3. **Given** uma série de reanálise, **When** ela é exibida, **Then** aparece como "estimado", com resolução espacial e aviso de que extremos locais podem ser subestimados.
4. **Given** um desastre sem valores de dano na fonte, **When** ele é exibido, **Then** aparece "não informado", nunca zero ou "sem danos".
5. **Given** um município e um período selecionados, **When** o analista filtra por um fenômeno, **Then** mapa, métricas e tabela de desastres mostram só esse fenômeno, e a série meteorológica permanece a do período.

---

### User Story 2 - Rastrear qualquer valor até a origem (Priority: P1)

O analista clica em um valor e vê fonte, identificador original, URL, horário de coleta, período, versão, transformações e limitações. Pode abrir o payload original.

**Why this priority**: Sem proveniência, as conclusões não são defensáveis.

**Independent Test**: Escolher um valor de cada fonte e localizar o mesmo valor no payload original.

**Acceptance Scenarios**:

1. **Given** qualquer valor exibido, **When** o analista pede a proveniência, **Then** todos os campos acima aparecem ou são marcados como não informados pela fonte.
2. **Given** um dano do Atlas, **When** o analista abre o original, **Then** o sistema indica o arquivo, a planilha, a linha e a coluna.

---

### User Story 3 - Ver a exposição do território (Priority: P2)

O analista vê população, PIB, valor adicionado por setor e produção agrícola do município, cada um com seu ano de referência.

**Why this priority**: Contextualiza o impacto possível sem inferir perda.

**Independent Test**: Comparar os indicadores de um município com a consulta direta ao IBGE.

**Acceptance Scenarios**:

1. **Given** indicadores de anos diferentes, **When** são exibidos juntos, **Then** cada um mostra seu ano e a tela sinaliza a diferença.
2. **Given** um valor que o IBGE marca como indisponível, **When** ele é exibido, **Then** aparece "não disponível" e não zero.

---

### User Story 4 - Explorar a cadeia de evidências (Priority: P2)

O analista parte de um desastre e navega por município, alertas compatíveis, exposição, danos, prejuízos e fontes.

**Why this priority**: Demonstra o valor da consulta em grafo e conecta as outras histórias.

**Independent Test**: Abrir a cadeia do desastre de 18/02/2023 e comparar seus nós com os registros normalizados.

**Acceptance Scenarios**:

1. **Given** um desastre, **When** o analista abre a cadeia, **Then** vê os registros relacionados sob o rótulo "possível associação", sem afirmação de causa.
2. **Given** um nó com muitos vizinhos, **When** ele é expandido, **Then** o resultado é limitado e a tela informa o corte.
3. **Given** o serviço de grafo indisponível, **When** o analista usa as demais telas, **Then** elas continuam funcionando.

---

### User Story 5 - Acompanhar alertas e a saúde das fontes (Priority: P3)

O analista vê os alertas oficiais coletados e o estado de cada fonte: última coleta, atraso, cobertura e erro.

**Why this priority**: Evita interpretar falha de coleta como ausência de evento.

**Independent Test**: Simular a falha de uma fonte e conferir que as demais são atualizadas e que o painel mostra a falha.

**Acceptance Scenarios**:

1. **Given** uma fonte fora do ar, **When** a coleta roda, **Then** as outras terminam e o painel mostra a falha e o último sucesso.
2. **Given** um período anterior ao início da coleta de alertas, **When** o analista o consulta, **Then** vê "sem cobertura", e não "nenhum alerta".
3. **Given** qualquer pessoa, **When** ela consulta dados, **Then** não precisa de login, e o acesso fica registrado com data e consulta, sem identificá-la.

### Edge Cases

- A fonte publica um arquivo com colunas alteradas: a carga falha de forma rastreável e os dados anteriores permanecem.
- A mesma coleta é repetida: nenhum registro é duplicado.
- O desastre não tem data de término: a associação temporal usa uma janela explícita e visível, que não é tratada como duração do evento.
- O mesmo prejuízo aparece como dano material e prejuízo econômico: os dois totais nunca são somados.
- Os valores são corrigidos com um fator ausente ou zero: o valor corrigido fica "não disponível".
- Uma carga retroativa é interrompida: a execução seguinte continua de onde parou, sem lacunas nem duplicação.
- O período pedido excede o limite: o sistema recusa e informa o máximo permitido.
- O município não tem registro de desastre: a tela mostra "nenhum registro na fonte", com a cobertura da fonte.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O sistema MUST manter os 645 municípios de São Paulo com código IBGE e geometria.
- **FR-002**: O sistema MUST coletar séries meteorológicas diárias, indicadores territoriais e registros oficiais de desastre.
- **FR-003**: O sistema MUST coletar alertas oficiais vigentes quando a fonte estiver acessível, e informar desde quando há cobertura.
- **FR-004**: O sistema MUST preservar o payload original de cada coleta antes de transformá-lo.
- **FR-005**: O sistema MUST permitir carga retroativa e incremental, retomáveis e sem duplicação.
- **FR-006**: A falha de uma fonte MUST NOT interromper as demais.
- **FR-007**: Todo valor MUST ter proveniência consultável até o registro original.
- **FR-008**: O sistema MUST distinguir visualmente observado, estimado, previsto, alerta, declarado, reconhecido e não verificado.
- **FR-009**: Valores ausentes MUST NOT ser convertidos em zero nem em "não ocorreu".
- **FR-010**: Toda métrica MUST exibir período, unidade, cobertura, fonte e última atualização.
- **FR-011**: Filtros de município, período e fenômeno MUST atualizar mapa, gráficos, indicadores e tabelas de modo consistente.
- **FR-012**: O sistema MUST relacionar evento ou alerta, município, exposição e impacto, sem declarar causalidade.
- **FR-013**: Valores monetários MUST exibir moeda, data-base e se são nominais ou corrigidos.
- **FR-014**: Expansões do grafo e consultas por período MUST ter limites, e cortes MUST ser informados.
- **FR-015**: O dashboard MUST ser acessível sem login, com proteção contra abuso, e os acessos MUST ser registrados sem identificar a pessoa.
- **FR-016**: O painel de fontes MUST mostrar última coleta, atraso, cobertura e falhas.
- **FR-017**: As telas MUST tratar carregamento, erro e ausência de dados.

### Key Entities

- **Território**: estado ou município, com código IBGE e geometria.
- **Observação meteorológica**: valor de uma variável em um local e dia, com modelo ou método.
- **Alerta**: aviso oficial com severidade, vigência e municípios abrangidos.
- **Desastre**: registro oficial com tipologia COBRADE, data e reconhecimento.
- **Dano** e **Prejuízo**: impactos declarados em um desastre.
- **Exposição**: população, atividade econômica e produção agrícola por ano.
- **Fonte**, **Coleta** e **Registro bruto**: proveniência de tudo acima.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Um analista responde "o que ocorreu, onde e com qual impacto registrado" para o evento de 18/02/2023 em menos de 3 minutos.
- **SC-002**: 100% dos valores exibidos levam ao payload original em até 2 cliques.
- **SC-003**: Repetir uma coleta completa altera em zero a quantidade de registros.
- **SC-004**: 645 de 645 municípios têm código, geometria, população e PIB.
- **SC-005**: 100% dos registros de desastre de São Paulo no arquivo de origem estão carregados ou listados com o motivo da rejeição.
- **SC-006**: 95% das telas sem grafo exibem resultado em até 2 segundos, e 95% das consultas de grafo em até 5 segundos.
- **SC-007**: Nenhuma tela usa linguagem causal para associações temporais ou territoriais.

## Assumptions

- A equipe é pequena, com até 20 usuários simultâneos, e já possui ou escolherá um provedor de identidade.
- A carga meteorológica começa em 01/01/2023.
- A coleta é sob demanda: uma pessoa a executa quando precisa, sem agendamento (decisão de 2026-12-02). Os alertas não têm histórico na fonte, então os dias sem coleta ficam sem cobertura, e a tela informa isso.
- Climatologia e anomalias exigem histórico de 30 anos e ficam fora desta feature.
- **Fora do escopo**: relatos de campo e anexos, estudos científicos, previsão meteorológica, estações, CONAB, ZARC, turismo, emprego, TerraBrasilis, consulta direta ao S2iD, bacias, área desenhada, exportação e relatórios. São features posteriores.
