#!/usr/bin/env bash
# Installa, o porta a un'altra versione, la rete radio (la parte server di mesh2tak) dentro lo stack. Il lavoro lo fa
# installa.py, accanto: scarica e controlla rete-meshtastic.sh dalla release di GitHub e lo lancia con --takit-stack.
# Lo lancia il motore, con le variabili TAKIT_... e la versione da installare (RETE_RADIO_VERSIONE).
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}"
exec python3 -I "$(cd "$(dirname "$0")" && pwd)/installa.py"
