#!/bin/sh
# Sobe o sistema com os dados que já estão carregados. Uso: ./quick-start.sh [--dev]
set -eu
cd "$(dirname "$0")"
# Sem --dev, usa só docker-compose.yml com o perfil prod, como em produção.
if [ "${1:-}" = --dev ]; then compose="docker compose"; else compose="docker compose -f docker-compose.yml --profile prod"; fi
$compose up -d --build --wait
