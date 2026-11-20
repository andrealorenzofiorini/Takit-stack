#!/usr/bin/env bash
# Aggiunge un server federato (riceve quattro righe: nome, autorita', canali, direzione).
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/federazione.py" aggiungi --impianto "$TAKIT_IMPIANTO"
