#!/usr/bin/env bash
# Controllo in piu' della sorveglianza: dietro la porta c'e' il server dei video, e ICARO tiene chiusi i video a chi non
# e' entrato (una versione nuova dell'Hub potrebbe cambiarlo). Un Hub spento o senza pannello non e' un guasto dei video.
set -uo pipefail
: "${TAKIT_DATI:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"
video stato >/dev/null 2>&1 || { echo "il server dei video non risponde"; exit 1; }
controlla_il_permesso
[ $? -ne 1 ] || { echo "$PERCHE"; exit 1; }
echo "il server dei video risponde"
