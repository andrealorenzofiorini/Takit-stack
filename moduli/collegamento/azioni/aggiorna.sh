#!/usr/bin/env bash
# Modulo Collegamento: vedi strumenti/collegamento.py (aggiorna). Dal pulsante le regole si rifanno comunque.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
TAKIT_RELAY_COMUNQUE=1 exec python3 "$TAKIT_RADICE/strumenti/collegamento.py" aggiorna --impianto "$TAKIT_IMPIANTO"
