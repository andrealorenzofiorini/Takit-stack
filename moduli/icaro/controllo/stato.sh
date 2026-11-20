#!/usr/bin/env bash
# Controllo del modulo: il collegamento di ICARO nel login c'e' ancora (fornitore e applicazione)?
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/../azioni/icaro.py" stato --impianto "$TAKIT_IMPIANTO"
