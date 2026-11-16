#!/usr/bin/env bash
# Manda un'email di prova ai destinatari degli avvisi.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/posta.py" prova --impianto "$TAKIT_IMPIANTO"
