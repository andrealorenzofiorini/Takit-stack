#!/usr/bin/env bash
# Toglie una chiave creata dalla console: da adesso il server la rifiuta. Il nome arriva sull'ingresso.
set -uo pipefail
exec python3 "$(dirname "$0")/accesso.py" togli
