#!/usr/bin/env bash
# Toglie ICARO dal login: icona, accesso, regola e mappa. I gruppi restano.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/icaro.py" scollega --impianto "$TAKIT_IMPIANTO"
