[English](DEVELOPMENT.md) · [Português (Brasil)](DEVELOPMENT.pt-BR.md)

# Developer Guide

This guide covers the codebase, local development and automated checks. For deployment, data collection, AI configuration, backup and operations, see the [installation and operations manual](MANUAL.md). For public hosting, see the [publishing guide](PUBLICAR.md).

## Architecture

- **Frontend:** React, TypeScript and Vite.
- **API:** Python 3.13 and FastAPI.
- **Relational and spatial data:** PostgreSQL with PostGIS.
- **Graph query layer:** PuppyGraph reads the PostgreSQL tables; the project does not maintain a separate graph copy.
- **Migrations:** Alembic.
- **Local orchestration:** Docker Compose.
- **Data ingestion:** backend ingestion modules collect and normalize public-source data.

The database is the source of truth. SQL implements the rules that interpret source records. The graph layer exposes relationships for graph queries; it does not establish causal relationships between events.

## Repository layout

| Path | Responsibility |
| --- | --- |
| `backend/mapatempo/` | API, data ingestion, graph integration and domain logic |
| `backend/alembic/` | Database migrations |
| `backend/tests/` | Backend tests |
| `frontend/src/` | React application, map, charts and API client |
| `frontend/tests/` | Frontend tests |
| `specs/` | Feature specifications, contracts and implementation plans |
| `infra/` | Infrastructure configuration and operational checks |
| `puppygraph/` | Graph schema and related configuration |
| `docs/MANUAL.md` | Installation and operations manual |
| `docs/PUBLICAR.md` | Public deployment guide |
| `test.sh` | CI-equivalent local checks |

## Requirements

- Docker Engine and Docker Compose
- Node.js and npm (the frontend lockfile is used by CI)
- Python 3.13 for local backend work, or the provided Docker tooling
- AVX2-capable CPU for the documented full stack
- 16 GB RAM and 20 GB disk as the documented baseline

## Start the development stack

```bash
cp .env.example .env
# Set the required database and graph passwords in .env
./quick-start.sh --dev
```

For the initial data collection:

```bash
./full-load-start.sh --dev
```

The full load can take hours and the free Open-Meteo historical data plan may take 9–13 days to complete. See the [manual](MANUAL.md) before running ingestion or changing the environment.

## Run checks

The repository's CI-equivalent test script is:

```bash
./test.sh
```

It checks migration immutability, runs Ruff lint and format checks, runs the backend pytest suite, verifies generated frontend API types, runs frontend lint and tests, and builds the frontend.

Graph integration tests are excluded by default because they require a running PuppyGraph instance. Run them explicitly with:

```bash
./test.sh --graph
```

The graph test suite changes and reloads the graph schema during execution; do not run it against a shared or production instance.

## Contribution principles

- Preserve source provenance and the distinction between observed, estimated, declared, recognized and alert data.
- Never interpret missing records as zero.
- Do not introduce causal edges or causal claims without a separately justified methodology.
- Keep migrations immutable after publication; add a new migration for schema changes.
- Keep ingestion outside the request path of the API.
- Add or update tests for behavioral changes, including data edge cases.
- Treat third-party data, API and graph-service terms separately from the AGPL software license.

Review the feature specifications under `specs/` before changing a defined capability. Report security vulnerabilities through the repository's [private vulnerability reporting](https://github.com/squassina/MapaTempo/security/advisories/new), not a public issue.
