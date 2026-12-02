#!/bin/sh
# Sobe o sistema com os dados que já estão carregados.
set -eu
cd "$(dirname "$0")"
docker compose up -d --wait
echo "Pronto: http://127.0.0.1:8000 (interface do PuppyGraph: http://127.0.0.1:8081)"
