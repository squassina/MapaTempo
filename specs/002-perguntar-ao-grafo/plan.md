# Implementation Plan: Perguntar ao grafo

**Branch**: `001-inteligencia-climatica-sp` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

## Summary

A API recebe a pergunta, conversa com um servidor llama.cpp e oferece a ele uma única ferramenta: consultar o grafo em Cypher. O backend valida e executa cada consulta no PuppyGraph e transmite o andamento à tela.

## Technical Context

Mesma base da feature 001, sem dependência nova: HTTPX fala com `/v1/chat/completions`. O contrato fica em [openapi.yaml](../001-inteligencia-climatica-sp/contracts/openapi.yaml), nas rotas `/ask` e `/ask/status`.

| Limite | Valor |
|---|---|
| Consultas por pergunta | 6 |
| Linhas por consulta | 100 |
| Tempo por consulta | 10 s |
| Tempo por pergunta | 10 min |
| Saltos em caminho variável | 5 |
| Perguntas simultâneas | 1 |
| Perguntas anteriores consideradas | 4 |

## Decisões

- **Servidor próprio**: `AI_BASE_URL`, `AI_MODEL` e `AI_API_KEY` no `.env`. Sem `AI_BASE_URL`, o recurso fica desligado. As mesmas variáveis configuram o chat do próprio PuppyGraph em desenvolvimento.
- **Cypher escrito pelo modelo**: permite perguntas que ninguém previu. Como modelos locais erram nomes, o backend confere labels, relações e propriedades com o `puppygraph/schema.json` e devolve o erro ao modelo. Sem essa conferência, o PuppyGraph responderia vazio, o que pareceria ausência de dados.
- **Direção das relações**: o validador confere também o sentido das setas. No teste com um modelo real, uma seta invertida voltou vazia e gerou a resposta falsa "nenhum registro". Com a conferência, o modelo recebeu o motivo, corrigiu e acertou.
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

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Consultas do modelo não são parametrizadas | O modelo escreve a consulta inteira | Um conjunto fixo de consultas não responde perguntas imprevistas. A validação, os limites e o papel de leitura contêm o risco |
| `AI_BASE_URL` pode usar HTTP | O llama.cpp costuma atender sem TLS na rede local | Exigir TLS impediria o uso direto. Em rede não confiável, use um proxy com HTTPS e `AI_API_KEY` |
