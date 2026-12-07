#!/usr/bin/env bash
# "Spegni il codice per chi amministra", per un guasto. Il lavoro lo fa strumenti/codice.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/codice.py" spegni --impianto "$TAKIT_IMPIANTO"
