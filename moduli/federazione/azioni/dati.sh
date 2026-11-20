#!/usr/bin/env bash
# Prepara, da scaricare, il file con i dati di questo server per la federazione (non contiene segreti).
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/federazione.py" dati --impianto "$TAKIT_IMPIANTO"
