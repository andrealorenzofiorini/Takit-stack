#!/usr/bin/env bash
# Il controllo in piu' della sorveglianza (controllo.in_piu): esce con 0 se aprs2tak funziona, altrimenti l'ultima
# riga dice perche' (APRS-IS o TAK Server non collegati da 15 minuti, certificato mancante o scaduto). Lo lancia la
# sorveglianza solo quando la pagina risponde.
set -uo pipefail
PROGRAMMA=${TAKIT_PROVA_APRS:-/opt/aprs2tak/aprs2tak.py}
[ -f "$PROGRAMMA" ] || { echo "ERRORE: aprs2tak non è installato su questo server"; exit 1; }
exec python3 -I "$PROGRAMMA" controlla
