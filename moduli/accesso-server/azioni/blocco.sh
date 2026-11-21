#!/usr/bin/env bash
# Accende il blocco dei tentativi (fail2ban): chi sbaglia la password troppe volte non puo' piu' provare per un po'.
set -uo pipefail
exec python3 "$(dirname "$0")/accesso.py" blocco
