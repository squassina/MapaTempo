# MapaTempo

[English](README.md) · [Português (Brasil)](README.pt-BR.md)

[![CI](https://github.com/squassina/MapaTempo/actions/workflows/ci.yml/badge.svg)](https://github.com/squassina/MapaTempo/actions/workflows/ci.yml)

**Explore weather, disasters and economic exposure across the 645 municipalities of São Paulo, Brazil—with every figure traceable to its source.**

MapaTempo connects public datasets that are usually spread across different agencies and formats. It helps people explore what was recorded, what may have been exposed and how events relate in time and place—without presenting association as causation.

[Project overview](https://ricardo.squassina.ia.br/en/articles/mapatempo/) · [Installation and operations manual](docs/MANUAL.md) · [Publishing guide](docs/PUBLICAR.md)

![Evidence chain connecting the São Sebastião disaster in February 2023 to declared damage, economic context and source datasets](docs/images/evidence-chain.png)

*The application interface is currently shown in Portuguese. Its evidence view keeps event records, declared impacts and contextual data distinct.*

## Why it matters

Understanding a disaster or a period of extreme weather often requires combining several public sources. Rainfall estimates, official disaster records, population, local economic indicators and weather alerts each have different methods, coverage and gaps.

MapaTempo brings these datasets together so users can investigate a municipality, follow an evidence chain and compare events across neighbouring areas.

## Evidence rules

The project is built around four rules:

- **Every value has a source.** Open the origin of a value and, where available, access the original source file.
- **Evidence types remain distinct.** Observed, estimated, declared, recognized and alert data are not treated as interchangeable.
- **Association is not causation.** The graph does not encode causal relationships.
- **Missing is not zero.** An absent record is not interpreted as proof that nothing happened.

## Explore the data

- **Municipal dashboard:** map, time series and declared disaster impacts.
- **Evidence chain:** connect a disaster record with declared damage and losses, local economic context, weather and source records.
- **Disaster wave:** explore neighbouring municipalities with records of the same disaster type around the same period.
- **Ask:** ask questions in Portuguese, English or Spanish. An AI model drafts a graph query; the application checks it against the graph schema. Answers are presented with their data and marked as not independently verified.

A limited evaluation on 2 December 2026 recorded 10 correct answers out of 10 questions using `gemini-3.5-flash-lite`. Two questions were repeated after a usage limit. This is a small test of one model, not a general accuracy measure or independent validation.

## Data and architecture

![MapaTempo data architecture: public sources flow through PostgreSQL and PuppyGraph to the API and user interface](docs/images/architecture.svg)

The project combines five public data sources: IBGE, SIDRA, the Digital Atlas of Disasters in Brazil, Open-Meteo and INMET.

PostgreSQL with PostGIS stores the source records and interpreted data. Interpretation rules are implemented in SQL. PuppyGraph reads the same database tables as a graph, avoiding a separate graph copy. The API is built with Python and FastAPI; the interface uses React.

## Run it

The self-hosted stack requires Docker with Compose, an AVX2-capable CPU, 16 GB RAM and 20 GB of disk. The initial historical data load can take hours; the free Open-Meteo data plan may take 9–13 days to load the state's history.

```bash
git clone https://github.com/squassina/MapaTempo.git
cd MapaTempo
cp .env.example .env
# Set the required passwords in .env
./full-load-start.sh --dev
```

Open <http://127.0.0.1:8000>. Follow the [manual](docs/MANUAL.md) for configuration, data loading, AI providers, production and backup.

## Important limitations

- **Weather values are estimates.** They come from a reanalysis model and can substantially underestimate extreme rainfall.
- **Damage and loss values are declared, not audited.** The same amount may appear in both categories; they must not be added together.
- **Weather alerts have no historical archive.** Periods without collection remain empty and are identified as such.
- **AI answers are not verified conclusions.** Treat them as query results to inspect against the underlying evidence.
- **Public deployment has licensing and security implications.** Open-Meteo's free API is for non-commercial use, and PuppyGraph's free terms may not cover a public site. Review the [data licensing section](docs/MANUAL.md#fontes-de-dados-termos-de-reuso-e-licenciamento) and [publishing guide](docs/PUBLICAR.md) before publishing.

The dataset is public and the application has no user login. Do not load private data. Questions, generated queries and answers from Ask are stored for 180 days; when an external AI provider is configured, question content is also sent to that provider. See the [security policy](SECURITY.md).

## Explore and contribute

- [Installation and operations manual](docs/MANUAL.md)
- [Developer guide](docs/DEVELOPMENT.md)
- [Publishing guide](docs/PUBLICAR.md)
- [Feature specifications](specs/)
- [Security policy](SECURITY.md)

Contributions should preserve source traceability, evidence distinctions and the rule that missing data is not zero. Discuss substantial changes in an issue before opening a pull request.

## License and data terms

The source code is licensed under the [GNU Affero General Public License v3.0](LICENSE). Data remains subject to the terms of its respective source. The software license does not grant additional rights to third-party datasets, APIs or services. Review the [source-by-source terms](docs/MANUAL.md#fontes-de-dados-termos-de-reuso-e-licenciamento) before reuse or publication.
