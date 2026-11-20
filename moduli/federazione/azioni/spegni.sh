#!/usr/bin/env bash
# Spegne la federazione: il TAK Server riparte; autorita', canali e collegamenti restano scritti.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/federazione.py" spegni --impianto "$TAKIT_IMPIANTO"
