#!/usr/bin/env bash
# Controllo in piu' della sorveglianza: dietro la porta c'e' Mumble e il suo certificato vale per il nome del server.
# Non entra nel server, quindi sui telefoni non compare nessuno.
set -uo pipefail
: "${TAKIT_DATI:?}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"
if esito=$(mumble certificato 2>&1); then echo "Mumble risponde ($esito)"; exit 0; fi
printf '%s\n' "$esito" | tail -n 1
exit 1
