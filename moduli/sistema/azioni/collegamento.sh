#!/usr/bin/env bash
# Dice come questa macchina e' collegata a internet e se da internet la si raggiunge. Guarda soltanto: non cambia
# niente. E' la prima parte del modulo "Collegamento" (vedi strumenti/collegamento.py).
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/collegamento.py" guarda --impianto "$TAKIT_IMPIANTO"
