#!/usr/bin/env bash
# Controlla che le schede dei moduli stiano insieme: è lo stesso controllo che gira su GitHub
# a ogni modifica, fatto qui sul server e comprese le estensioni installate.
set -uo pipefail
source "$(dirname "$0")/comune.sh"

echo "== Controllo delle schede"
python3 "$TAKIT_RADICE/strumenti/controlla.py" --senza-note --radice "$TAKIT_RADICE" "${ESTENSIONI[@]}"
codice=$?

echo
echo "== In breve"
if [ "$codice" -eq 0 ]; then
  echo "✔ Le schede stanno insieme: nessun errore."
else
  echo "ERRORE: le schede hanno errori. Finché non si sistemano, i pulsanti della console restano fermi."
fi
exit "$codice"
