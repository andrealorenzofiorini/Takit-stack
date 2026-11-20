#!/usr/bin/env bash
# Controllo del modulo: la federazione e' accesa nella configurazione del TAK Server e risponde sulla porta 9001?
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/../azioni/federazione.py" stato --impianto "$TAKIT_IMPIANTO"
