#!/usr/bin/env bash
# Modulo Collegamento: vedi strumenti/collegamento.py (misura).
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/collegamento.py" misura --impianto "$TAKIT_IMPIANTO"
