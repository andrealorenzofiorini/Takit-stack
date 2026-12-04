#!/usr/bin/env bash
# Controllo del modulo: il tunnel verso il relay e' vivo? (ultimo scambio da meno di tre minuti)
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/collegamento.py" stato --impianto "$TAKIT_IMPIANTO"
