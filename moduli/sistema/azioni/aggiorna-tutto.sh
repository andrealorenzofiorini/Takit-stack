#!/usr/bin/env bash
# "Aggiorna tutto" (4/12/2026): backup, stack, moduli con una versione nuova compatibile, collaudo, riepilogo.
# Mette in coda i pulsanti che si premerebbero a mano, uno alla volta: vedi strumenti/aggiorna_tutto.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/aggiorna_tutto.py" --impianto "$TAKIT_IMPIANTO"
