#!/usr/bin/env bash
# Dice con quali chiavi si entra nel server dal terminale, quando e' stata usata ognuna e come si entra adesso. Non cambia niente.
set -uo pipefail
exec python3 "$(dirname "$0")/accesso.py" mostra
