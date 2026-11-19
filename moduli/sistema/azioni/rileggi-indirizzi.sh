#!/usr/bin/env bash
# Riscrive gli indirizzi dell'ingresso e le pagine del login per i moduli installati, e fa ripartire l'ingresso. Lo
# chiede la rete radio (mesh2tak) quando cambia l'elenco dei gateway: ogni gateway ha la sua pagina, dietro al login.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/motore.py" indirizzi --impianto "$TAKIT_IMPIANTO"
