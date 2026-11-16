#!/usr/bin/env bash
# Esporta il database di Authentik (utenti, gruppi, applicazioni) nella cartella della copia.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file va lanciato dal programma delle copie}"
docker compose -p takit exec -T identita-db pg_dump -U authentik authentik > "$TAKIT_COPIA_CARTELLA/authentik.sql" \
  || { echo "il database di Authentik non risponde"; rm -f "$TAKIT_COPIA_CARTELLA/authentik.sql"; exit 1; }
[ -s "$TAKIT_COPIA_CARTELLA/authentik.sql" ] || { echo "il database di Authentik ha dato un file vuoto"; exit 1; }
echo "database di Authentik esportato"
