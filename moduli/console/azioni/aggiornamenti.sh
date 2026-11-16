#!/usr/bin/env bash
# Controlla se e' uscita una versione nuova di ogni modulo. Non installa nulla.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/aggiornamenti.py" controlla --impianto "$TAKIT_IMPIANTO"
