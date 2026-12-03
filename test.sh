#!/bin/sh
# Roda os testes do backend e do frontend, só em desenvolvimento. Uso: ./test.sh [--graph]
# --graph inclui os testes do PuppyGraph, que trocam o schema do grafo durante a execução e depois o recarregam.
set -eu
cd "$(dirname "$0")"
docker compose run --rm --build tools pytest
if [ "${1:-}" = --graph ]; then
  docker compose up -d --wait puppygraph
  docker compose run --rm tools pytest -m graph
fi
npm --prefix frontend ci --no-audit --no-fund
npm --prefix frontend test
