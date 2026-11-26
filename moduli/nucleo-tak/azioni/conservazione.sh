#!/usr/bin/env bash
# Imposta per quanto tempo il TAK Server tiene posizioni e chat (due righe dall'ingresso: giorni, giorni).
# Il lavoro lo fa conservazione.py, con lo strumento ufficiale del TAK Server (Data Retention): lo stack non cancella.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/conservazione.py" imposta --impianto "$TAKIT_IMPIANTO"
