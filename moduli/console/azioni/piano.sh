#!/usr/bin/env bash
# Mostra il piano del profilo di questo server: in che ordine partono i moduli, quali indirizzi
# e porte servono, quali segreti e quali dati. Non cambia nulla: legge soltanto.
set -uo pipefail
source "$(dirname "$0")/comune.sh"

exec python3 "$TAKIT_RADICE/strumenti/piano.py" "$TAKIT_PROFILO" --radice "$TAKIT_RADICE" "${ESTENSIONI[@]}"
