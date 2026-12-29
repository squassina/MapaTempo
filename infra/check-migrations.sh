#!/bin/sh
# Falha se uma migração mudou depois de entrar no branch. Exige o histórico completo do Git.
set -eu
cd "$(dirname "$0")/.."
rc=0
for file in $(git ls-files 'backend/alembic/versions/*.py'); do
  # Com --first-parent, uma migração nova pode mudar dentro do seu PR: conta como entrou no merge.
  added=$(git log --first-parent --diff-merges=first-parent --diff-filter=A --no-patch --format=%H -1 -- "$file")
  if [ -n "$added" ] && ! git diff --quiet "$added" -- "$file"; then
    echo "$file mudou depois de publicada. Bancos existentes não a executam de novo: restaure o arquivo e crie uma nova migração." >&2
    rc=1
  fi
done
exit $rc
