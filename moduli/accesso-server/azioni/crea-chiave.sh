#!/usr/bin/env bash
# Crea una chiave per entrare nel server: la parte pubblica entra nel server, la privata si scarica una volta sola. Nome e password arrivano sull'ingresso.
set -uo pipefail
exec python3 "$(dirname "$0")/accesso.py" crea
