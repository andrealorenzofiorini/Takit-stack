#!/usr/bin/env bash
# Controllo del modulo: l'ultima copia e' riuscita, completa e recente?
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" stato --impianto "$TAKIT_IMPIANTO"
