#!/bin/sh
# Sobe o sistema e depois atualiza os dados, para a interface já funcionar durante a coleta.
set -eu
cd "$(dirname "$0")"
./quick-start.sh
./update-data.sh
