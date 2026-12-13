#!/usr/bin/env bash
# "Rimuovi il codice di un utente": il nome arriva sull'ingresso. Il lavoro lo fa strumenti/codice.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/codice.py" togli --impianto "$TAKIT_IMPIANTO"
