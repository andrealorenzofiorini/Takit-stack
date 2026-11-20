#!/usr/bin/env bash
# Cambia il segreto con cui l'Hub entra nel login e prepara i codici nuovi.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/icaro.py" segreto --impianto "$TAKIT_IMPIANTO"
