#!/usr/bin/env bash
# "Controlla la revisione": la pagina risponde? Legge il database del TAK Server? Da quando a quando ci sono
# posizioni, e quanti interventi sono salvati. Non cambia nulla.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/comune.sh"

echo "== In breve"
if ! acceso; then
  echo "ERRORE: la pagina della revisione è spenta: premi \"Riavvia\" in questa pagina."
  exit 1
fi
if ! dici_lo_stato; then
  echo "ERRORE: la revisione non funziona."
  exit 1
fi
occupa=$(du -sm "$CARTELLA/interventi" 2>/dev/null | cut -f1)
echo "  Spazio occupato dagli interventi salvati: ${occupa:-0} MB."
exit 0
