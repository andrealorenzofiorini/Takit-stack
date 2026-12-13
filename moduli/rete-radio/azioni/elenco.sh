#!/usr/bin/env bash
# I gateway registrati, la porta del loro tunnel e se il tunnel e' collegato adesso. Non cambia niente.
set -uo pipefail
PROGRAMMA=/opt/mesh2tak-rete/rete_meshtastic.py
[ -f "$PROGRAMMA" ] || { echo "ERRORE: la rete radio non e' installata su questo server: premere \"Installa\"."; exit 1; }
exec python3 -I "$PROGRAMMA" elenco
