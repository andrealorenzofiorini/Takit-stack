#!/usr/bin/env bash
# Passa il TAK Server al pacchetto caricato nella console (o, con lo stesso pacchetto in uso, ne rifa' le immagini con gli
# ultimi aggiornamenti di sicurezza), tenendo certificati, utenti, configurazione e database. Prima un backup; se la
# versione nuova non riparte come deve, rimette da sola quella di prima. Il lavoro lo fa pacchetto.py, qui accanto.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$(dirname "$0")/pacchetto.py" aggiorna --impianto "$TAKIT_IMPIANTO"
