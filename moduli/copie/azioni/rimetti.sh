#!/usr/bin/env bash
# Rimette un backup. Riceve due righe: quale backup ("ultimo" o il suo nome) e la chiave dei backup. Prima controlla che
# si possa, poi fa un backup di com'e' adesso, poi lavora un modulo alla volta: vedi strumenti/ripristino.py.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" rimetti --impianto "$TAKIT_IMPIANTO"
