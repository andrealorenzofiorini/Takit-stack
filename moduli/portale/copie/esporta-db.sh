#!/usr/bin/env bash
# Esporta il database di TAK Portal (agenzie, modelli, richieste di accesso) nella cartella della copia.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file va lanciato dal programma delle copie}"
"${TAKIT_DOCKER:-docker}" exec takit-portale-db-1 pg_dump -U takportal takportal > "$TAKIT_COPIA_CARTELLA/takportal.sql" \
  || { echo "il database del portale non risponde"; rm -f "$TAKIT_COPIA_CARTELLA/takportal.sql"; exit 1; }
[ -s "$TAKIT_COPIA_CARTELLA/takportal.sql" ] || { echo "il database del portale ha dato un file vuoto"; exit 1; }
echo "database del portale esportato"
