#!/usr/bin/env bash
# Riapre l'ultima copia e controlla che sia completa.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" verifica --impianto "$TAKIT_IMPIANTO"
