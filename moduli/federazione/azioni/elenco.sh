#!/usr/bin/env bash
# Dice quali server federati ci sono, con i loro canali, e chi e' collegato adesso. Non cambia niente.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/federazione.py" elenco --impianto "$TAKIT_IMPIANTO"
