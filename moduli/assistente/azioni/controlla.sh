#!/usr/bin/env bash
# Modulo Assistente: vedi assistente.py, accanto.
set -uo pipefail
exec python3 -I "$(dirname "$0")/assistente.py" controlla
