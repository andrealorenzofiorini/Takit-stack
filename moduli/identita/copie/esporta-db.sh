#!/usr/bin/env bash
# Esporta il database di Authentik (utenti, gruppi, applicazioni) nella cartella della copia.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file va lanciato dal programma delle copie}"
"${TAKIT_DOCKER:-docker}" exec takit-identita-db-1 pg_dump -U authentik authentik > "$TAKIT_COPIA_CARTELLA/authentik.sql" \
  || { echo "il database di Authentik non risponde"; rm -f "$TAKIT_COPIA_CARTELLA/authentik.sql"; exit 1; }
[ -s "$TAKIT_COPIA_CARTELLA/authentik.sql" ] || { echo "il database di Authentik ha dato un file vuoto"; exit 1; }
echo "database di Authentik esportato"
