# Implementation Plan: Perguntar ao grafo

**Branch**: `001-inteligencia-climatica-sp` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

## Summary

A API recebe a pergunta, conversa com o serviço de IA configurado e oferece a ele uma única ferramenta: consultar o grafo em Cypher. O backend valida e executa cada consulta no PuppyGraph e transmite o andamento à tela.

## Technical Context

Mesma base da feature 001, sem dependência nova: HTTPX fala com `/v1/chat/completions`. O contrato fica em [openapi.yaml](../001-inteligencia-climatica-sp/contracts/openapi.yaml), nas rotas `/ask` e `/ask/status`. Pesquisa: [research.md](research.md). Registro: [data-model.md](data-model.md). Validação: [quickstart.md](quickstart.md).

| Limite | Valor |
|---|---|
| Consultas por pergunta | 6 |
| Linhas por consulta | 100, contadas na leitura do resultado ([R1](research.md#r1-limite-de-linhas-por-consulta-fr-004)) |
| Tempo por consulta | 10 s |
| Tempo por pergunta | 10 min |
| Saltos em caminho variável | 5 |
| Perguntas simultâneas | 1 com a chave do operador; 10 com a do visitante, e até 2 por endereço IP |
| Perguntas anteriores consideradas | 4 |

## Decisões

- **Serviço de IA à escolha do operador**: `AI_BASE_URL`, `AI_MODEL` e `AI_API_KEY` no `.env` apontam para um servidor próprio, Claude, OpenAI ou Gemini. Todos oferecem a API de chat da OpenAI, então há um só cliente, com pequenos ajustes por endereço. Sem `AI_BASE_URL`, o recurso fica desligado. As mesmas variáveis configuram o chat do próprio PuppyGraph em desenvolvimento, salvo se `PUPPYGRAPH_AI_*` indicar outro provedor (Claude, OpenAI ou Gemini). A tela Perguntar não usa as variáveis `PUPPYGRAPH_AI_*`.
- **Chave do visitante** (2026-12-29): com `REQUIRE_AI_KEY=1`, padrão em produção, a chave vem no cabeçalho `X-AI-Key` de cada pergunta, e `AI_API_KEY` é ignorada. O navegador a guarda só na memória da página. O texto dos erros do provedor não vai para o log, porque pode repetir a chave. O provedor e o modelo continuam fixos: um endereço escolhido pelo visitante daria acesso à rede interna.
- **Novas tentativas**: HTTP 503 e 529 são repetidos após 2, 4, 8, 16 e 32 s, ou após o `Retry-After`, se for maior e de até 60 s. Nunca além do tempo da pergunta. HTTP 429 não espera: passa ao modelo seguinte de `AI_MODEL` ou, sem outro, orienta o usuário.
- **Cypher escrito pelo modelo**: permite perguntas que ninguém previu. Como modelos locais erram nomes, o backend confere labels, relações e propriedades com o `puppygraph/schema.json` e devolve o erro ao modelo. Sem essa conferência, o PuppyGraph responderia vazio, o que pareceria ausência de dados.
- **Direção das relações**: o validador confere também o sentido das setas. No teste com um modelo real, uma seta invertida voltou vazia e gerou a resposta falsa "nenhum registro". Com a conferência, o modelo recebeu o motivo, corrigiu e acertou.
- **Dono de cada propriedade**: o validador confere se a propriedade pertence ao nó ou à relação da própria variável. No teste, `year` usado no nó, e não na relação, voltou vazio e gerou a resposta falsa "não há registros".
- **Cancelamento**: a conversa é assíncrona. Quando a pessoa cancela ou fecha a tela, a conexão é encerrada, o llama.cpp para de gerar e a fila é liberada.
- **Somente leitura em duas camadas**: a validação recusa comandos de escrita e `CALL`, e o PuppyGraph usa um papel do banco que só lê o schema `graph`.
- **Transmissão por SSE**: um modelo local pode levar minutos.
- **Proveniência**: cada consulta mostra fontes, classes e cobertura, deduzidas dos nós e relações usados. Colunas com identificadores abrem a origem do registro.

## Constitution Check

Verificado contra a [constituição](../../.specify/memory/constitution.md) v1.0.0, antes e depois do design.

| Princípio | Resultado |
|---|---|
| I. Proveniência | Passa: o texto é acompanhado da consulta reproduzível, dos dados, das fontes e dos links de origem |
| II. Classes de evidência | Passa: cada consulta mostra as classes, e a resposta é "não verificada" |
| III. Associação não é causa | Passa: regra nas instruções e aviso fixo na tela |
| IV. Ausência não é zero | Passa: resultado vazio vai ao modelo com esse aviso, e a cobertura é exibida |
| V e VI | Não se aplicam mudanças |
| VII. Simplicidade | Passa: sem serviço nem dependência nova |
| Segurança | Passa com as duas exceções abaixo |

Revisão de 2026-12-04, após a auditoria: o FR-004 não passava, porque `UNION` e `collect()` escapavam do limite de linhas. Passa desde T012, que corta as linhas na leitura, com testes. R2 corrige a data de hoje nas instruções. R3 mantém uma pergunta por vez. Os demais resultados não mudam.

Revisão de 2026-12-29, constituição v2.0.0: passa. O texto da chave do visitante não é armazenado nem registrado (FR-012), com testes.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Consultas do modelo não são parametrizadas | O modelo escreve a consulta inteira | Um conjunto fixo de consultas não responde perguntas imprevistas. A validação, os limites e o papel de leitura contêm o risco |
| `AI_BASE_URL` pode usar HTTP | O llama.cpp costuma atender sem TLS na rede local | Exigir TLS impediria o uso direto. Em rede não confiável, use um proxy com HTTPS e `AI_API_KEY` |
