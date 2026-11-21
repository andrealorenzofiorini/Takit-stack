#!/usr/bin/env bash
# Controllo del modulo: come si entra nel server dal terminale. Esce con 1 se non si riesce a saperlo, o se dal
# terminale non entrerebbe piu' nessuno (password spenta e nessuna chiave).
set -uo pipefail
exec python3 "$(dirname "$0")/../azioni/accesso.py" stato
