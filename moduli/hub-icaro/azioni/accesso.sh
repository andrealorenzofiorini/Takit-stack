#!/usr/bin/env bash
# Pulsante "Accesso alle immagini di ICARO": riceve due righe (nome utente GitHub e token classic con il solo permesso
# read:packages), prova il token e le immagini, e li salva tra i segreti di questo server. Il token non compare mai.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}" "${TAKIT_DATI:?}"
exec python3 -I "$(cd "$(dirname "$0")" && pwd)/../servizi/registro.py" accesso
