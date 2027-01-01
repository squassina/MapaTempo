# MapaTempo

[English](README.md) · [Português (Brasil)](README.pt-BR.md)

[![CI](https://github.com/squassina/MapaTempo/actions/workflows/ci.yml/badge.svg)](https://github.com/squassina/MapaTempo/actions/workflows/ci.yml)

**Explore clima, desastres e exposição econômica nos 645 municípios de São Paulo — com cada informação rastreável até sua fonte.**

O MapaTempo conecta bases públicas que normalmente estão dispersas entre diferentes órgãos e formatos. Ajuda a investigar o que foi registrado, o que pode ter sido exposto e como eventos se relacionam no tempo e no espaço — sem apresentar associação como causalidade.

[Visão geral do projeto](https://ricardo.squassina.ia.br/en/articles/mapatempo/) · [Manual de instalação e operação](docs/MANUAL.md) · [Guia de publicação](docs/PUBLICAR.md)

![Cadeia de evidências que relaciona o desastre de São Sebastião em fevereiro de 2023 a danos declarados, contexto econômico e bases de origem](docs/images/evidence-chain.png)

*A interface da aplicação é apresentada atualmente em português. A visualização de evidências mantém separados os registros do evento, os impactos declarados e os dados de contexto.*

## Por que importa

Entender um desastre ou um período de clima extremo costuma exigir a combinação de várias fontes públicas. Estimativas de chuva, registros oficiais de desastres, população, indicadores econômicos locais e alertas meteorológicos têm métodos, coberturas e lacunas diferentes.

O MapaTempo reúne esses dados para investigar municípios, percorrer cadeias de evidências e comparar eventos em áreas vizinhas.

## Regras de evidência

O projeto segue quatro regras:

- **Todo valor tem origem.** É possível consultar a fonte de um valor e, quando disponível, acessar o arquivo original.
- **Tipos de evidência permanecem distintos.** Dados observados, estimados, declarados, reconhecidos e alertas não são tratados como equivalentes.
- **Associação não é causalidade.** O grafo não representa relações causais.
- **Ausência não é zero.** A falta de um registro não significa que nada aconteceu.

## O que é possível explorar

- **Painel municipal:** mapa, séries temporais e impactos de desastres declarados.
- **Cadeia de evidências:** relaciona o registro de um desastre a danos e perdas declarados, contexto econômico local, clima e fontes.
- **Onda de desastres:** permite explorar municípios vizinhos com registros do mesmo tipo de desastre em período próximo.
- **Pergunte:** aceita perguntas em português, inglês ou espanhol. Um modelo de IA propõe uma consulta ao grafo; a aplicação valida a consulta conforme o schema. As respostas são apresentadas com seus dados e identificadas como não verificadas de forma independente.

Uma avaliação limitada, realizada em 2 de dezembro de 2026, registrou 10 respostas corretas em 10 perguntas com o modelo `gemini-3.5-flash-lite`. Duas perguntas foram repetidas após um limite de uso. É um teste pequeno de um único modelo, não uma medida geral de precisão nem uma validação independente.

## Dados e arquitetura

![Arquitetura de dados do MapaTempo: fontes públicas alimentam PostgreSQL e PuppyGraph, que atendem à API e à interface](docs/images/architecture.svg)

O projeto integra cinco fontes públicas: IBGE, SIDRA, Atlas Digital de Desastres no Brasil, Open-Meteo e INMET.

PostgreSQL com PostGIS armazena os registros de origem e os dados interpretados. As regras de interpretação são implementadas em SQL. O PuppyGraph lê as mesmas tabelas do banco como um grafo, sem manter uma segunda cópia dos dados. A API utiliza Python e FastAPI; a interface utiliza React.

## Executar

A infraestrutura auto-hospedada requer Docker com Compose, CPU compatível com AVX2, 16 GB de RAM e 20 GB de disco. A carga inicial do histórico pode levar horas; o plano gratuito de dados do Open-Meteo pode levar de 9 a 13 dias para carregar o histórico do estado.

```bash
git clone https://github.com/squassina/MapaTempo.git
cd MapaTempo
cp .env.example .env
# Configure as senhas necessárias em .env
./full-load-start.sh --dev
```

Acesse <http://127.0.0.1:8000>. Consulte o [manual](docs/MANUAL.md) para configuração, carga de dados, provedores de IA, produção e backup.

## Limitações importantes

- **Os dados meteorológicos são estimativas.** Vêm de um modelo de reanálise e podem subestimar significativamente chuvas extremas.
- **Danos e perdas são declarados, não auditados.** O mesmo valor pode aparecer nas duas categorias; não se deve somá-las.
- **Os alertas meteorológicos não têm histórico.** Períodos sem coleta permanecem vazios e são identificados como tal.
- **Respostas de IA não são conclusões verificadas.** Devem ser tratadas como resultados de consulta e conferidas nas evidências subjacentes.
- **A publicação pública tem implicações de licenciamento e segurança.** A API gratuita do Open-Meteo é destinada a uso não comercial, e os termos gratuitos do PuppyGraph podem não cobrir um site público. Consulte a seção de [licenciamento das fontes](docs/MANUAL.md#fontes-de-dados-termos-de-reuso-e-licenciamento) e o [guia de publicação](docs/PUBLICAR.md) antes de publicar.

Os dados são públicos e a aplicação não possui login. Não carregue dados privados. Perguntas, consultas geradas e respostas da tela Pergunte são armazenadas por 180 dias; quando um provedor externo de IA é configurado, o conteúdo das perguntas também é enviado a esse provedor. Consulte a [política de segurança](SECURITY.pt-BR.md).

## Explorar e contribuir

- [Manual de instalação e operação](docs/MANUAL.md)
- [Guia para desenvolvedores](docs/DEVELOPMENT.pt-BR.md)
- [Guia de publicação](docs/PUBLICAR.md)
- [Especificações das funcionalidades](specs/)
- [Política de segurança](SECURITY.pt-BR.md)

As contribuições devem preservar a rastreabilidade das fontes, a distinção entre tipos de evidência e a regra de que dado ausente não é zero. Discuta mudanças substanciais em uma issue antes de abrir um pull request.

## Licença e termos dos dados

O código-fonte é licenciado sob a [GNU Affero General Public License v3.0](LICENSE). Os dados continuam sujeitos aos termos de suas respectivas fontes. A licença do software não concede direitos adicionais sobre bases de terceiros, APIs ou serviços. Consulte os [termos de cada fonte](docs/MANUAL.md#fontes-de-dados-termos-de-reuso-e-licenciamento) antes de reutilizar ou publicar os dados.
