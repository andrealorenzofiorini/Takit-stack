#!/usr/bin/env bash
# Fa una copia di sicurezza adesso.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" copia --impianto "$TAKIT_IMPIANTO"
