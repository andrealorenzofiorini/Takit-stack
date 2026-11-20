#!/usr/bin/env bash
# Prepara di nuovo, da scaricare una volta sola, i codici per l'Hub di ICARO.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/icaro.py" codici --impianto "$TAKIT_IMPIANTO"
