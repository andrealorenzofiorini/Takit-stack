#!/usr/bin/env bash
# Fa collegare questo server a un server federato (riceve due righe: nome, indirizzo).
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/federazione.py" collegati --impianto "$TAKIT_IMPIANTO"
