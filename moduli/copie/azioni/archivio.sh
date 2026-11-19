#!/usr/bin/env bash
# Imposta l'archivio fuori dal server dove mandare una copia cifrata di ogni backup (Cloudflare R2 o un altro
# archivio S3). Riceve quattro righe: indirizzo, contenitore, identificativo della chiave, chiave segreta. Prima di
# salvare prova davvero l'archivio (manda, riscarica e cancella un file): se la prova non riesce non cambia niente.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/copie.py" archivio --impianto "$TAKIT_IMPIANTO"
