#!/usr/bin/env bash
# Collega ICARO al login (riceve due righe: indirizzo dell'Hub, ruolo degli utenti) e lascia i codici per l'Hub.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/icaro.py" collega --impianto "$TAKIT_IMPIANTO"
