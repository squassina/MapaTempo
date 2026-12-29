#!/bin/sh
# Roda as mesmas verificações do CI, só em desenvolvimento. Uso: ./test.sh [--graph]
# --graph inclui os testes do PuppyGraph, que trocam o schema do grafo durante a execução e depois o recarregam.
set -eu
cd "$(dirname "$0")"
types=$(mktemp)
trap 'rm -f "$types"' EXIT
infra/check-migrations.sh
docker compose run --rm --build tools sh -c "ruff check --no-cache . && ruff format --no-cache --check . && pytest"
if [ "${1:-}" = --graph ]; then
  docker compose up -d --wait puppygraph
  docker compose run --rm tools pytest -m graph
fi
npm --prefix frontend ci --no-audit --no-fund
cp frontend/src/api/schema.d.ts "$types"
npm --prefix frontend run types
diff "$types" frontend/src/api/schema.d.ts
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
