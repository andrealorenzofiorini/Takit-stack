#!/usr/bin/env bash
# "Rimuovi un drone": il nome arriva sull'ingresso. MediaMTX rilegge da solo le impostazioni, ma non scollega chi sta gia'
# trasmettendo: per questo si riavvia.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"
IFS= read -r DRONE || true
errore=$(video rimuovi "${DRONE:-}" 2>&1)
codice=$?
if [ "$codice" -eq 0 ]; then
  "$D" restart "$CONTENITORE" >/dev/null 2>&1 && aspetta_il_video || codice=9
fi
echo "== In breve"
case $codice in
  0) echo "✔ Drone \"$DRONE\" rimosso: il suo indirizzo non vale più." ;;
  3) echo "ERRORE: nessun drone si chiama \"$DRONE\": «Controlla i video» mostra i nomi. Nessuna modifica."; exit 1 ;;
  9) echo "ERRORE: drone \"$DRONE\" rimosso, ma il server dei video non è ripartito: premere \"Riavvia\" in questa pagina."; exit 1 ;;
  *) echo "ERRORE: Impossibile rimuovere il drone: $(tail -n 1 <<< "$errore")."; exit 1 ;;
esac
exit 0
