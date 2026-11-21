#!/usr/bin/env bash
# Spegne l'accesso con la password, solo dopo aver visto nel registro un ingresso riuscito con una chiave che c'e'.
set -uo pipefail
exec python3 "$(dirname "$0")/accesso.py" spegni
