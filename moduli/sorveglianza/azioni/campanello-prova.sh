#!/usr/bin/env bash
# Chiama adesso il servizio dell'allarme da fuori e dice se ha risposto.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/salute.py" campanello-prova --impianto "$TAKIT_IMPIANTO"
