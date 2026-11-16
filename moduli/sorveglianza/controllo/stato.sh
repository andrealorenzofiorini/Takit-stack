#!/usr/bin/env bash
# Controllo del modulo: l'ultimo giro e' recente?
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/salute.py" fresco --impianto "$TAKIT_IMPIANTO" --minuti 30
