#!/usr/bin/env bash
# "Rimuovi un canale della voce": una riga con il nome.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"
IFS= read -r nome
esito=$(mumble rimuovi "--canale=$nome" 2>&1); codice=$?
echo "== In breve"
if [ "$codice" -ne 0 ]; then echo "ERRORE: $(tail -n 1 <<< "$esito"). Nessuna modifica."; exit 1; fi
echo "✔ $esito"
