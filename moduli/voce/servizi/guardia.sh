#!/usr/bin/env bash
# Controllo in piu' della sorveglianza: dietro la porta c'e' Mumble, il suo certificato vale per il nome del server e il
# controllo degli accessi lavora (se si ferma, Mumble non fa entrare nessuno).
set -uo pipefail
: "${TAKIT_DATI:?}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"
if ! esito=$(mumble certificato 2>&1); then printf '%s\n' "$esito" | tail -n 1; exit 1; fi
accessi=$(stato_degli_accessi) || { sed -n 's/^ERRORE //p' <<< "$accessi" | head -n 1; exit 1; }
problema=$(sed -n 's/^ATTENZIONE //p' <<< "$accessi" | head -n 1)
if [ -n "$problema" ]; then echo "$problema"; exit 1; fi
echo "Mumble risponde ($esito)"
