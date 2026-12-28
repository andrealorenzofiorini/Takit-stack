#!/usr/bin/env bash
# "Aggiungi canali alla voce": una riga con i nomi, separati da una virgola.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"
IFS= read -r nomi
IFS=, read -r -a elenco <<< "$nomi"
argomenti=()
for n in "${elenco[@]}"; do
  n=$(sed 's/^ *//;s/ *$//' <<< "$n")
  [ -n "$n" ] && argomenti+=("--canale=$n")
done
[ ${#argomenti[@]} -gt 0 ] || { echo "== In breve"; echo "ERRORE: nessun nome di canale. Nessuna modifica."; exit 1; }
esito=$(mumble aggiungi "${argomenti[@]}" 2>&1); codice=$?
echo "== In breve"
if [ "$codice" -ne 0 ]; then
  echo "ERRORE: $(tail -n 1 <<< "$esito")."
  sed '$d' <<< "$esito" | sed 's/^/  ✔ /'
  exit 1
fi
sed 's/^/✔ /' <<< "$esito"
