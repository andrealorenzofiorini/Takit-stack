#!/usr/bin/env bash
# Sospende per due ore gli avvisi per posta: si usa prima di un lavoro che ferma dei moduli apposta.
# La sorveglianza continua a misurare e a riparare; alla fine della pausa, se qualcosa non va ancora, arriva
# una email sola. L'idea e' la "quiet window" del Guard Dog di infra-TAK (gd-quiet.sh), riscritta.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/salute.py" pausa --durata 120 --impianto "$TAKIT_IMPIANTO"
