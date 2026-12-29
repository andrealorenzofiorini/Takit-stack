#!/usr/bin/env bash
# Prima di accendere il server della voce: le cartelle, il certificato pubblico, quello che serve per riconoscere i
# certificati TAK, le impostazioni e l'immagine del controllo degli accessi.
# Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

echo "== Preparazione della voce"
mkdir -p "$DATI_VOCE" "$IMPOSTAZIONI" "$DAL_TAK" "$STATO_VOCE" \
  && chmod 700 "$DATI_VOCE" "$IMPOSTAZIONI" "$DAL_TAK" "$STATO_VOCE" \
  && del_server "$DATI_VOCE" "$IMPOSTAZIONI" && di "$UTENTE_ACCESSI" "$DAL_TAK" "$STATO_VOCE" \
  || { echo "ERRORE: impossibile creare le cartelle della voce in $TAKIT_DATI/voce."; exit 1; }
TAKIT_ATTESA_CERTIFICATO=${TAKIT_ATTESA_CERTIFICATO:-12}
if ! prendi_il_certificato && [ ! -s "$IMPOSTAZIONI/certificato.pem" ]; then
  echo "ERRORE: manca il certificato pubblico per $NOME_VOCE, lo stesso dell'arruolamento. Verificare che il nome esista"
  echo "  nel DNS e che il TAK Server sia installato, poi ripetere l'installazione. Il motivo è nel registro dell'ingresso."
  exit 1
fi
echo "  ✔ certificato pubblico per $NOME_VOCE, valido fino al $(scadenza "$IMPOSTAZIONI/certificato.pem")"
if ! prendi_dal_tak; then
  echo "ERRORE: manca il certificato con cui i moduli parlano con il TAK Server. Aprire la pagina del TAK Server, premere"
  echo "  \"Aggiorna l'installazione\" e poi ripetere questa installazione."
  exit 1
fi
echo "  ✔ autorità dei certificati TAK personali"
costruisci_gli_accessi || { echo "ERRORE: costruzione del controllo degli accessi non riuscita. Verificare la connessione del server e riprovare."; exit 1; }
echo "  ✔ controllo degli accessi pronto"
scrivi_le_impostazioni || { echo "ERRORE: impossibile scrivere le impostazioni della voce."; exit 1; }
echo "  ✔ impostazioni scritte"
exit 0
