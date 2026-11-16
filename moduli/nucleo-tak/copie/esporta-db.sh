#!/usr/bin/env bash
# Esporta il database del TAK Server (missioni, pacchetti dati, storico) nella cartella della copia.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file va lanciato dal programma delle copie}"
D=${TAKIT_DOCKER:-docker}
"$D" exec takit-nucleo-tak-db-1 pg_dump cot > "$TAKIT_COPIA_CARTELLA/cot.sql" \
  || { echo "il database del TAK Server non risponde"; rm -f "$TAKIT_COPIA_CARTELLA/cot.sql"; exit 1; }
[ -s "$TAKIT_COPIA_CARTELLA/cot.sql" ] || { echo "il database del TAK Server ha dato un file vuoto"; exit 1; }
echo "database del TAK Server esportato"
