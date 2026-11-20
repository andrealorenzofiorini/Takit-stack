#!/usr/bin/env bash
# Controlla il collegamento: nel login, da internet e sull'Hub. Non cambia niente.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/icaro.py" verifica --impianto "$TAKIT_IMPIANTO"
