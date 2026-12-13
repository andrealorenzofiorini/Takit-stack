#!/usr/bin/env bash
# Modifica i canali di un server federato (riceve tre righe: nome, canali, direzione).
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/federazione.py" canali --impianto "$TAKIT_IMPIANTO"
