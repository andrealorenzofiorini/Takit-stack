#!/usr/bin/env bash
# Accende i backup automatici di ogni notte. Il lavoro lo fa strumenti/copie.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" attiva --impianto "$TAKIT_IMPIANTO"
