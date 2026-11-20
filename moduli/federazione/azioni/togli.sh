#!/usr/bin/env bash
# Toglie un server federato (riceve una riga: il nome).
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/federazione.py" togli --impianto "$TAKIT_IMPIANTO"
