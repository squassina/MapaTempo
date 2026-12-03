#!/bin/sh
# Atualiza os dados (schema do grafo e todas as fontes), sem mexer no que já está no ar. Uso: ./update-data.sh [--dev]
# O open_meteo continua de onde parou; o histórico completo leva vários dias de execuções.
set -eu
cd "$(dirname "$0")"
# Sem --dev, usa só docker-compose.yml com o perfil prod, como em produção.
if [ "${1:-}" = --dev ]; then compose="docker compose"; else compose="docker compose -f docker-compose.yml --profile prod"; fi
$compose run --rm --build seed
