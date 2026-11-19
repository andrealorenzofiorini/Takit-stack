#!/usr/bin/env bash
# Toglie la posta di servizio da questo server: lo stack smette di mandare email, e nome utente e chiave del
# fornitore vengono tolti dal file dei segreti. Il lavoro lo fa strumenti/posta.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/posta.py" togli --impianto "$TAKIT_IMPIANTO"
