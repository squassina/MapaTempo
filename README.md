# MapaTempo

[![CI](https://github.com/squassina/MapaTempo/actions/workflows/ci.yml/badge.svg)](https://github.com/squassina/MapaTempo/actions/workflows/ci.yml)

**Weather, disasters and economic exposure for the 645 municipalities of São Paulo, Brazil, with every number traced to its original file.**

[How it was built](https://ricardo.squassina.ia.br/en/articles/mapatempo/) · [Manual em português](docs/MANUAL.md) · Personal, non-commercial project

![Evidence chain for the São Sebastião disaster of February 2023, linking the event to declared damage, losses, the local economy and data sources](docs/images/evidence-chain.png)

*The real screen, in Portuguese. The notice says that sharing a place and a period does not prove a cause.*

## The problem

In February 2023, extreme rain hit São Sebastião. The official record lists 56 deaths. The rain estimates, the local economy and the records of neighbouring towns exist too, but each one is in a different public source, with its own format and gaps.

MapaTempo connects five of these sources, so you can ask what was declared, what was exposed, and which neighbours were hit in the same days.

## Four rules without exception

- **Every value has an origin.** You can open the source of a number and download the original file.
- **Kinds of evidence stay apart.** Observed, estimated, declared, recognized and alert data have different labels.
- **Association is not cause.** The graph has no causal links.
- **Missing is not zero.** "No record" never appears as "nothing happened".

## What it does

- **Dashboard:** a map, time series and declared damage for each municipality.
- **Evidence chain:** one disaster with its damage, losses, local economy, weather and sources.
- **Disaster wave:** neighbouring municipalities that recorded the same kind of disaster at about the same time.
- **Ask:** questions in Portuguese, English or Spanish. An AI model writes the query, the code checks it against the graph's schema, and the answer appears with its data, marked as not verified.

On 2 December 2026, `gemini-3.5-flash-lite` answered 10 of 10 test questions correctly. Two of them were asked again after a usage limit. This is one model and ten questions, not a general accuracy rate.

## How it is built

![Data flows from five sources through PostgreSQL and PuppyGraph to the screens](docs/images/architecture.svg)

PostgreSQL with PostGIS keeps the original rows, and the rules that interpret them are in SQL. PuppyGraph reads the same tables as a graph, with no second copy of the data. The API uses Python and FastAPI, and the interface uses React.

## Run it

You need Docker with Compose, a CPU with AVX2, 16 GB of memory and 20 GB of disk.

```bash
git clone https://github.com/squassina/MapaTempo.git
cd MapaTempo
cp .env.example .env          # set the four passwords
./full-load-start.sh --dev    # the first data load takes hours
```

Open <http://127.0.0.1:8000>. The [manual](docs/MANUAL.md) covers data loads, AI providers, production and backup.

## Limits

- **Weather is estimated.** It comes from a reanalysis model that can badly underestimate extreme rain. The free data plan takes 9 to 13 days to load the state's history.
- **Damage and losses are declared, not audited.** The same amount can appear in both, so they are never added together.
- **Weather alerts have no history.** Days without a collection stay empty, and the screen says so.
- **PuppyGraph's free terms may not cover a public site.** Read the [publishing guide](docs/PUBLICAR.md) first.

## Data sources

| Source | Used for | Terms |
| --- | --- | --- |
| IBGE and SIDRA | Territories, population, GDP, crops | Public, cite IBGE |
| Digital Atlas of Disasters in Brazil (Sedec/MIDR, CEPED/UFSC) | Disasters, damage, losses | Reproduction allowed, cite the source |
| [Open-Meteo](https://open-meteo.com/) (ERA5) | Rain, temperature, wind | CC BY 4.0. The free API is for non-commercial use |
| INMET | Current weather alerts | Public, cite INMET |

The [manual](docs/MANUAL.md#fontes-de-dados-termos-de-reuso-e-licenciamento) has the official links and the review of each source's terms.

## Develop

```bash
./test.sh    # backend against a real PostGIS, and frontend
```

The project was specified before it was coded. The [specifications](specs/) record each decision and what is still unknown.

## License

Copyright (C) 2026 Ricardo Squassina Lee. The code is under the [GNU AGPL v3](LICENSE): if you change it and offer it to others over a network, you must share your source code too. The data keeps the terms of each source above.
