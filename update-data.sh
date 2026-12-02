#!/bin/sh
# Atualiza os dados (schema do grafo e todas as fontes), sem mexer no que já está no ar.
# O open_meteo continua de onde parou; o histórico completo leva vários dias de execuções.
set -eu
cd "$(dirname "$0")"
docker compose run --rm seed
