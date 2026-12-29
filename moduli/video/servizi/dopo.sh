#!/usr/bin/env bash
# Dopo l'accensione: il server dei video risponde con le impostazioni di adesso. Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

echo "== Avvio dei video"
if ! aspetta_il_video; then
  echo "ERRORE: il server dei video non risponde."
  registro
  exit 1
fi
echo "  ✔ il server dei video risponde"
echo
echo "== Come si usa"
echo "  - Nel firewall del fornitore del server vanno aperte le porte 1935 e 8554 (TCP) e 8189 (UDP e TCP)."
echo "  - \"Crea l'indirizzo per un drone\" prepara il foglio per il pilota."
echo "  - Per provare senza drone: nel pannello DRONI di ICARO aggiungere un video con il nome del flusso live/prova."
exit 0
