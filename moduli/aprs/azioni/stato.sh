#!/usr/bin/env bash
# "Controlla APRS": le organizzazioni con i loro nominativi, poi lo stato dei collegamenti con APRS-IS e con il TAK
# Server, che chiude con il riepilogo. Non modifica nulla.
set -uo pipefail
PROGRAMMA=${TAKIT_PROVA_APRS:-/opt/aprs2tak/aprs2tak.py}
if [ ! -f "$PROGRAMMA" ]; then
  echo "== In breve"
  echo "ERRORE: Controllo non riuscito: aprs2tak non è installato su questo server. Installare il modulo APRS dalla console."
  exit 1
fi
python3 -I "$PROGRAMMA" elenco
echo
exec python3 -I "$PROGRAMMA" stato
