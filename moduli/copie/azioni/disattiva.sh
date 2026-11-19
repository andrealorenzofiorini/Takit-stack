#!/usr/bin/env bash
# Spegne i backup automatici di ogni notte: le copie gia' fatte e le impostazioni restano. Il lavoro lo fa
# strumenti/copie.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" disattiva --impianto "$TAKIT_IMPIANTO"
