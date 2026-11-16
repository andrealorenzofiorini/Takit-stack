#!/usr/bin/env bash
# Un giro di sorveglianza: misura i moduli e avvisa se qualcosa e' cambiato.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
python3 "$TAKIT_RADICE/strumenti/salute.py" giro --impianto "$TAKIT_IMPIANTO"
codice=$?
# 1 vuol dire "giro fatto, qualcosa da guardare": il pulsante ha fatto il suo lavoro
[ "$codice" -eq 1 ] && exit 0
exit "$codice"
