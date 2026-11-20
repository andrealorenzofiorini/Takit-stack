#!/usr/bin/env bash
# Dice se dei nomi utente di ICARO (una riga, separati da virgole) ci sono anche nel login.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/icaro.py" confronta --impianto "$TAKIT_IMPIANTO"
