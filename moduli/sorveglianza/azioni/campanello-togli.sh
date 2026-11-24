#!/usr/bin/env bash
# Toglie l'allarme da fuori: il server smette di chiamare il servizio e l'indirizzo non resta tra i segreti.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/salute.py" campanello-togli --impianto "$TAKIT_IMPIANTO"
