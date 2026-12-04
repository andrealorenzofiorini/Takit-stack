#!/usr/bin/env bash
# Modulo Collegamento: vedi strumenti/collegamento.py (collega).
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/collegamento.py" collega --impianto "$TAKIT_IMPIANTO"
