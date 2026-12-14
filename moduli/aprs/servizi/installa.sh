#!/usr/bin/env bash
# Installa, o porta a un'altra versione, aprs2tak dentro lo stack (modulo APRS). Il lavoro lo fa installa.py, accanto:
# scarica e controlla aprs2tak.py dalla release di GitHub e lo lancia con --takit-stack.
# Lo lancia il motore, con le variabili TAKIT_... e la versione da installare (APRS_VERSIONE).
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}"
exec python3 -I "$(cd "$(dirname "$0")" && pwd)/installa.py"
