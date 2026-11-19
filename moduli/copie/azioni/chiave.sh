#!/usr/bin/env bash
# Prepara da scaricare, una volta sola, la chiave che cifra i backup, con le istruzioni per riaprirli a mano.
# Senza questa chiave, se si perde il server, i backup non si riaprono: nemmeno quelli fuori dal server.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" chiave --impianto "$TAKIT_IMPIANTO"
