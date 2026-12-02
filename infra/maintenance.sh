#!/bin/sh
# Backup do banco e dos payloads, e expurgo do registro de acesso.
# Uso: infra/maintenance.sh [diretório de backup]
set -eu
umask 077
cd "$(dirname "$0")/.."
dest=${1:-./backups}
keep_days=14
compose="docker compose -f docker-compose.yml"

mkdir -p "$dest/raw"
file="$dest/mapatempo-$(date +%Y%m%d-%H%M%S).dump"
$compose exec -T db pg_dump -U mapatempo_owner -Fc mapatempo > "$file.tmp"
mv "$file.tmp" "$file"

# Os payloads são imutáveis e têm o hash como nome: basta copiar os que faltam.
$compose exec -T api tar -C /data/raw -cf - . | tar -C "$dest/raw" --skip-old-files -xf -

find "$dest" -maxdepth 1 -name 'mapatempo-*.dump' -mtime +$keep_days -delete
$compose exec -T db psql -v ON_ERROR_STOP=1 -U mapatempo_owner -d mapatempo -qc \
    "DELETE FROM app.access_log WHERE at < now() - interval '180 days'; \
     DELETE FROM app.ask_log WHERE at < now() - interval '180 days'"
echo "Backup gravado em $file"
