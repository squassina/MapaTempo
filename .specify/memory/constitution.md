# MapaTempo Constitution

## Core Principles

### I. Proveniência Obrigatória

- Todo payload externo MUST ser preservado sem alteração antes de qualquer transformação.
- Todo fato MUST guardar fonte, registro bruto, posição no original, horário de coleta e período
  de validade. Identificador original, URL e versão MUST ser guardados quando a fonte os fornece.
- Todo valor exibido MUST permitir consultar sua proveniência e suas transformações.
- Um registro sem proveniência MUST NOT ser publicado.

**Rationale**: conclusões sobre desastres e prejuízos só são defensáveis se puderem ser refeitas a
partir do original.

### II. Separação das Classes de Evidência

- Dados observados, estimados, previstos, alertas, declarados, reconhecidos e não verificados MUST
  ser distintos no armazenamento, na API e na interface.
- Dados de modelo ou reanálise MUST NOT ser apresentados como observação.
- O reconhecimento oficial de um desastre MUST NOT ser estendido aos valores declarados nele.
- Exposição MUST NOT ser apresentada como perda.

**Rationale**: misturar essas classes transforma estimativa ou declaração em fato.

### III. Associação Não É Causalidade

- Coincidência temporal ou espacial MUST ser rotulada como possível associação.
- Relações causais MUST NOT ser criadas automaticamente.
- Uma atribuição causal MUST registrar método, responsável, confiança, evidências e status de
  revisão.

**Rationale**: o produto apoia a investigação e não substitui avaliação técnica ou pericial.

### IV. Ausência Não É Zero

- Dado ausente MUST ser tratado como não informado, nunca como zero ou "não ocorreu".
- Falha de coleta e falta de cobertura MUST ser distinguíveis de ausência de registros.
- Um zero ambíguo na fonte MUST NOT ser interpretado como ausência de dano.
- Valores extremos MUST NOT ser descartados silenciosamente.

**Rationale**: as fontes são incompletas, e uma lacuna lida como normalidade leva a decisões
erradas.

### V. Métricas Contextualizadas e Comparáveis

- Toda métrica MUST exibir período, unidade, cobertura geográfica, fonte e última atualização.
- Valores monetários MUST informar moeda, data-base e se são nominais ou corrigidos.
- Anos de referência diferentes MUST ser sinalizados quando exibidos juntos.
- Medidas sobrepostas MUST NOT ser somadas.
- Municípios MUST usar o código IBGE, e geometrias MUST declarar o sistema de referência.
- Instantes MUST ser armazenados em UTC.
- Dados municipais MUST NOT ser exibidos com precisão espacial maior que a da fonte.

**Rationale**: um número sem contexto não pode ser comparado nem verificado.

### VI. Ingestão Idempotente e Isolada

- Reprocessar a mesma entrada MUST NOT duplicar registros.
- A falha de uma fonte MUST NOT interromper as demais.
- Uma mudança de schema na fonte MUST gerar erro rastreável e preservar os dados anteriores.
- Conectores MUST respeitar licença, termos de uso e limites, e MUST NOT contornar autenticação,
  CAPTCHA ou bloqueios.
- Endpoints e formatos MUST ser validados contra a fonte real antes de ir para produção.

**Rationale**: fontes públicas mudam e falham, e a coleta precisa ser repetível sem corromper o
histórico.

### VII. Simplicidade e Papéis Definidos

- O PuppyGraph MUST ser apenas a camada de consulta em grafo. Ele MUST NOT ser usado para ingestão,
  ETL, armazenamento bruto ou GIS.
- Cada novo serviço ou dependência MUST atender a uma necessidade atual e demonstrada.
- Kafka, Spark e Kubernetes MUST NOT ser introduzidos no MVP sem evidência de necessidade.
- Índices compostos de impacto MUST NOT ser criados no MVP.

**Rationale**: cada componente extra custa operação, e o valor do piloto está na cadeia de
evidências.

## Segurança e Privacidade

- Segredos MUST NOT ser versionados, registrados em log ou expostos ao frontend.
- O dashboard é público e somente de leitura. Acessos e consultas MUST ser registrados sem identificar
  a pessoa, e o site MUST ter proteção contra abuso.
- Chaves de IA dos visitantes MUST NOT ser armazenadas nem registradas em log.
- O frontend MUST NOT acessar o banco ou o PuppyGraph diretamente. Ambos MUST ficar em rede privada.
- Credenciais MUST ter o menor privilégio possível. A do PuppyGraph MUST ser somente de leitura.
- Conexões externas e internas MUST usar TLS. Uma exceção interna exige justificativa no plano.
- Consultas MUST ser parametrizadas e ter limites de período, tamanho e tempo.
- Dados pessoais de relatores MUST NOT ser publicados. Anexos e relatos MUST ter consentimento e
  política de retenção antes de serem coletados.

## Fluxo de Desenvolvimento e Qualidade

- Cada feature MUST passar por especificação, plano e tarefas antes da implementação.
- Conectores, normalização, relações do grafo e endpoints críticos MUST ter testes automatizados.
- Testes automatizados MUST usar fixtures e MUST NOT depender de fontes externas.
- O schema do banco e o do grafo MUST ser versionados no repositório.
- Uma suposição não verificada sobre fonte ou ferramenta MUST estar identificada como tal nos
  documentos da feature.
- Uma mudança MUST NOT ser integrada com testes falhando.

## Governance

Esta constituição prevalece sobre as demais práticas e documentos do projeto.

- **Emendas**: MUST ser propostas por escrito, com motivo e impacto nas features em andamento, e
  aprovadas pelo responsável pelo projeto antes de valer.
- **Versionamento**: MAJOR para remover ou redefinir princípio de forma incompatível; MINOR para
  acrescentar princípio ou seção, ou ampliar regras; PATCH para esclarecimentos sem mudança de
  sentido.
- **Conformidade**: todo plano MUST verificar os princípios antes da pesquisa e depois do design.
  Toda revisão de código MUST conferir os princípios afetados.
- **Exceções**: MUST ser registradas em Complexity Tracking, com a necessidade e a alternativa mais
  simples rejeitada. Uma violação sem justificativa bloqueia o plano.
- **Princípios I a IV**: não admitem exceção. Mudá-los exige emenda.

### Emendas

- **2.0.0 (2026-12-29)**: remove a exigência de login. **Motivo**: o dashboard passa a ser público, sem
  cadastro de usuários. **Impacto**: na feature 001, muda o FR-015 e saem o oauth2-proxy e o OIDC; na
  002, cada visitante usa a própria chave de IA, e o FR-007 deixa de registrar o usuário.

**Version**: 2.0.0 | **Ratified**: 2026-12-02 | **Last Amended**: 2026-12-29
