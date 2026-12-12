#!/usr/bin/env bash
# Dopo l'accensione: aspetta che la pagina risponda, controlla che risponda il programma appena installato e che la
# pagina si apra (se no fa ripartire il contenitore, una volta), che legga davvero il database del TAK Server (e' la
# prova che l'utente di sola lettura entra dalla rete dello stack) e dice come si usa. Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

echo "== Avvio della pagina della revisione"
echo "  aspetto che risponda..."
if ! aspetta; then
  echo "ERRORE: la pagina della revisione non risponde."
  registro
  exit 1
fi
# Deve rispondere il programma appena installato, e la pagina si deve aprire. Se no, il contenitore sta usando ancora
# il programma di prima (laboratorio, 12/12/2026): lo si fa ripartire una volta, e cosi' rifà anche il montaggio della
# cartella del programma.
if ! esito=$(pronta); then
  echo "  $esito"
  echo "  La faccio ripartire perché usi il programma installato..."
  if ! "$D" restart "$CONTENITORE" >/dev/null 2>&1; then
    echo "ERRORE: non riesco a far ripartire la pagina della revisione."
    exit 1
  fi
  if ! aspetta; then
    echo "ERRORE: dopo la ripartenza la pagina della revisione non risponde."
    registro
    exit 1
  fi
  if ! esito=$(pronta); then
    echo "ERRORE: anche dopo la ripartenza: $esito"
    registro
    exit 1
  fi
fi
echo "  $esito"
dici_lo_stato
case $? in
  0) ;;
  1) echo "ERRORE: la pagina è accesa ma non legge il database del TAK Server: il motivo è qui sopra."; exit 1 ;;
  4|5) echo "ERRORE: la pagina della revisione non funziona come dovrebbe: il motivo è qui sopra."; exit 1 ;;
  *) echo "ERRORE: la pagina è accesa ma non dà il suo stato: il motivo è qui sopra."; exit 1 ;;
esac
echo
echo "== Come si usa"
echo "  - La pagina è su https://${TAKIT_PAGINA:-revisione.$TAKIT_DOMINIO}, dopo il login, solo per gli amministratori."
echo "  - Scegli giorno, orario e canali, poi \"Carica\": mappa, linea del tempo e chat scorrono insieme."
echo "  - Il TAK Server cancella posizioni e chat dopo i giorni della conservazione dei dati: quello che vuoi tenere"
echo "    va salvato dalla pagina con \"Salva questo intervento\". Gli interventi salvati entrano nei backup."
exit 0
