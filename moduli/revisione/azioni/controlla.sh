#!/usr/bin/env bash
# "Controlla la revisione": la pagina risponde con la versione installata, e si apre? Legge il database del TAK
# Server? Da quando a quando ci sono posizioni, e quanti interventi sono salvati. Non cambia nulla.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/comune.sh"

echo "== In breve"
if ! acceso; then
  echo "ERRORE: la pagina della revisione è spenta: premere \"Riavvia\" in questa pagina."
  exit 1
fi
dici_lo_stato
case $? in
  0) ;;
  1) echo "ERRORE: la revisione non legge il database del TAK Server."; exit 1 ;;
  2) echo "ERRORE: la pagina della revisione è accesa ma non risponde: premere \"Riavvia\" in questa pagina."; exit 1 ;;
  4|5) echo "ERRORE: la pagina della revisione usa ancora il programma precedente: premere \"Riavvia\" in questa pagina."; exit 1 ;;
  *) echo "ERRORE: la pagina della revisione risponde in modo strano: serve un rapporto per l'assistenza."; exit 1 ;;
esac
kb=$(du -sk "$CARTELLA/interventi" 2>/dev/null | cut -f1)
if [ "${kb:-0}" -lt 1024 ]; then occupa="meno di 1 MB"; else occupa="$(( kb / 1024 )) MB"; fi
echo "  Spazio occupato dagli interventi salvati: $occupa."
exit 0
