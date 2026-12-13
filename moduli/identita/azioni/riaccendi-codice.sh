#!/usr/bin/env bash
# "Riattiva il codice per gli amministratori". Il lavoro lo fa strumenti/codice.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/codice.py" riaccendi --impianto "$TAKIT_IMPIANTO"
