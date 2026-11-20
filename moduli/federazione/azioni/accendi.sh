#!/usr/bin/env bash
# Accende la federazione del TAK Server (versione 2, porta 9001): il TAK Server riparte una volta.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/federazione.py" accendi --impianto "$TAKIT_IMPIANTO"
