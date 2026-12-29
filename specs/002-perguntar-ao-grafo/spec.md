# Feature Specification: Perguntar ao grafo

**Feature Branch**: `001-inteligencia-climatica-sp` (continua na mesma branch)

**Created**: 2026-12-02

**Status**: Draft

**Input**: "expor o chat na aplicação e usar o PuppyGraph por trás, fazendo as consultas", com um modelo próprio em llama.cpp

## Clarifications

### Session 2026-12-02

- Q: Qual serviço de IA? → A: O operador escolhe: um servidor próprio, como o llama.cpp, ou Claude, OpenAI ou Gemini, para quem não tem IA local. Com um provedor externo, perguntas e dados consultados são enviados a ele.
- Q: Usar o chat do PuppyGraph? → A: Não. O chat é da aplicação, e o PuppyGraph executa as consultas.
- Q: O que uma resposta precisa acertar para contar como correta no SC-003? → A: Os nomes e números do texto coincidem com o resultado conhecido, e o texto não viola nenhuma regra do FR-005.
- Q: Se o modelo acertar menos de 8 das 10 perguntas, a tela continua disponível aos analistas? → A: Não. O recurso fica desligado em produção até que um modelo alcance 8 de 10.

### Session 2026-12-29

- Q: Sem login, quem paga o uso da IA? → A: Cada visitante, com a própria chave do provedor configurado pelo operador. Não há limite de perguntas por pessoa.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Perguntar em português (Priority: P1)

O analista escreve uma pergunta, como "quais municípios tiveram mais desastres em 2023?". O sistema consulta o grafo e responde, mostrando cada consulta e os dados usados.

**Why this priority**: permite explorar relações que as telas prontas não cobrem.

**Independent Test**: fazer uma pergunta com resposta conhecida e comparar a resposta com a tabela de dados exibida.

**Acceptance Scenarios**:

1. **Given** a IA configurada, **When** o analista pergunta, **Then** vê o andamento, cada consulta com seu resultado e, no fim, a resposta.
2. **Given** uma resposta, **When** o analista a lê, **Then** ela está marcada como gerada por IA e não verificada, e os dados consultados aparecem em tabela, com fonte, classe de evidência e cobertura.
3. **Given** uma resposta sem nenhuma consulta bem-sucedida, **When** ela é exibida, **Then** a tela avisa que ela não se baseia nos dados.
4. **Given** uma linha que traz o identificador de um registro, **When** o analista clica nele, **Then** vê a origem do registro.
5. **Given** uma pergunta de acompanhamento, **When** ela é enviada, **Then** as perguntas anteriores da conversa são consideradas.

### User Story 2 - Saber se a IA está disponível (Priority: P2)

O analista vê qual modelo está em uso e se o servidor responde.

**Independent Test**: desligar o servidor de IA e abrir a tela.

**Acceptance Scenarios**:

1. **Given** nenhum servidor configurado, **When** a tela abre, **Then** explica que a IA não está configurada, e o restante da aplicação funciona.
2. **Given** o servidor fora do ar, **When** a tela abre ou uma pergunta é enviada, **Then** o analista vê uma mensagem clara.

### Edge Cases

- O modelo escreve uma consulta inválida, com nome inexistente ou que altera dados: ela é recusada, e o modelo recebe o motivo para corrigir.
- A consulta volta vazia: a resposta não pode afirmar que o evento não ocorreu.
- O resultado é grande: é cortado, e a tela informa o corte.
- O serviço de IA está sobrecarregado: o sistema espera e tenta de novo, dentro do tempo da pergunta.
- O limite de uso de um modelo acaba: o próximo modelo configurado continua a pergunta. Sem outro modelo, o analista vê o que pode fazer.
- O modelo não chega a uma resposta: há um limite de consultas e de tempo.
- O máximo de perguntas simultâneas foi atingido: o sistema avisa que está ocupado.
- A chave do visitante é recusada ou fica sem limite de uso: a tela explica o que conferir.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O sistema MUST responder perguntas em português, inglês ou espanhol, no idioma da pergunta, com base em consultas ao grafo.
- **FR-002**: Toda consulta executada MUST ser exibida com seus dados, fontes, classes de evidência e cobertura.
- **FR-003**: As respostas MUST ser marcadas como geradas por IA e não verificadas.
- **FR-004**: As consultas geradas MUST ser somente de leitura, com limite de linhas e de tempo.
- **FR-005**: O modelo MUST receber as regras do projeto: ausência não é zero, associação não é causa, danos e prejuízos não se somam, e exposição não é perda.
- **FR-006**: Dados e perguntas MUST ser enviados apenas ao servidor configurado pelo operador. O usuário MUST NOT poder alterá-lo.
- **FR-007**: Perguntas, consultas e respostas MUST ser registradas com a data, sem identificar a pessoa, com a mesma retenção do registro de acesso.
- **FR-008**: A falta ou a falha da IA MUST NOT afetar as demais telas.
- **FR-009**: O recurso MUST ficar desligado em produção até que o modelo configurado atinja o SC-003. Se houver vários modelos, a regra vale para cada um.
- **FR-010**: Cada resposta MUST informar o modelo que a escreveu.
- **FR-011**: Em produção, cada visitante MUST usar a própria chave de IA, salvo se o operador decidir pagar o uso de todos. A tela MUST informar qual provedor recebe a chave.
- **FR-012**: A chave do visitante MUST NOT ser armazenada, registrada em log nem usada em outra pergunta que não a dele.

## Success Criteria *(mandatory)*

- **SC-001**: 100% das respostas com dados mostram a consulta e a tabela que as sustentam.
- **SC-002**: 100% das consultas que tentam alterar dados são recusadas.
- **SC-003**: Em um conjunto de 10 perguntas reais com resposta conhecida, pelo menos 8 respostas são corretas: os nomes e números do texto coincidem com o resultado conhecido, e o texto não viola nenhuma regra do FR-005. Uma tabela certa com texto errado não conta. Depende do modelo escolhido e deve ser medido com ele.

## Assumptions

- O servidor de IA aceita a interface de chat da OpenAI com chamada de ferramentas, como o llama.cpp.
- Um servidor próprio fica em rede de confiança do responsável. Um provedor externo é acessado por HTTPS.
- Com a chave do operador, uma pergunta é processada por vez. Com a do visitante, até 10, para proteger o servidor e o grafo.
- **Fora do escopo**: trocar o modelo pela tela, guardar conversas entre sessões e deixar a IA alterar o grafo.
