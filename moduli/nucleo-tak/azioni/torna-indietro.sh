#!/usr/bin/env bash
# Rimette il TAK Server com'era prima dell'ultimo aggiornamento del pacchetto: la versione di prima, con il database di
# quel momento (prima un backup di com'e' adesso). Riprende anche un aggiornamento interrotto a meta'. Lo fa pacchetto.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/pacchetto.py" torna --impianto "$TAKIT_IMPIANTO"
