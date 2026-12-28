#!/usr/bin/env bash
# Prima di accendere il server della voce: le cartelle, il certificato pubblico e le impostazioni. Non tocca i canali.
# Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

echo "== Preparazione della voce"
mkdir -p "$DATI_VOCE" "$IMPOSTAZIONI" && chmod 700 "$DATI_VOCE" "$IMPOSTAZIONI" && del_server "$DATI_VOCE" "$IMPOSTAZIONI" \
  || { echo "ERRORE: impossibile creare le cartelle della voce in $TAKIT_DATI/voce."; exit 1; }
TAKIT_ATTESA_CERTIFICATO=${TAKIT_ATTESA_CERTIFICATO:-12}
if ! prendi_il_certificato && [ ! -s "$IMPOSTAZIONI/certificato.pem" ]; then
  echo "ERRORE: manca il certificato pubblico per $NOME_VOCE, lo stesso dell'arruolamento. Verificare che il nome esista"
  echo "  nel DNS e che il TAK Server sia installato, poi ripetere l'installazione. Il motivo è nel registro dell'ingresso."
  exit 1
fi
echo "  ✔ certificato pubblico per $NOME_VOCE, valido fino al $(scadenza "$IMPOSTAZIONI/certificato.pem")"
scrivi_le_impostazioni || { echo "ERRORE: impossibile scrivere le impostazioni della voce."; exit 1; }
echo "  ✔ impostazioni scritte"
exit 0
