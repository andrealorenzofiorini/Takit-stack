#!/usr/bin/env bash
# Mette tra i backup di questo server quello caricato dalla pagina: la console lo passa in TAKIT_FILE, dopo averne
# controllato grandezza e impronta. Qui si controlla che sia fatto come un backup: vedi strumenti/ripristino.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" carica --impianto "$TAKIT_IMPIANTO"
