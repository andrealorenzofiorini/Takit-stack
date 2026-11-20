#!/usr/bin/env bash
# I backup che si possono rimettere: su questo server e nell'archivio fuori dal server, con data e grandezza.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" elenco --impianto "$TAKIT_IMPIANTO"
