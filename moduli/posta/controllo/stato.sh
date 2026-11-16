#!/usr/bin/env bash
# Controllo del modulo: l'ultima email e' stata consegnata?
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/posta.py" stato --impianto "$TAKIT_IMPIANTO"
