#!/usr/bin/env bash
# "Cambia il nome di una pagina": il lavoro lo fa indirizzi.py, che legge i due campi (pagina, nome nuovo), uno per riga.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/indirizzi.py" cambia --impianto "$TAKIT_IMPIANTO"
