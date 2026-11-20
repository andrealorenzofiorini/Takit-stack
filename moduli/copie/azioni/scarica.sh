#!/usr/bin/env bash
# Prepara da scaricare un backup. Riceve una riga: quale backup ("ultimo" o il suo nome). Lo prende da questo server,
# da quello caricato dalla console o dall'archivio fuori dal server: vedi strumenti/ripristino.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" scarica --impianto "$TAKIT_IMPIANTO"
