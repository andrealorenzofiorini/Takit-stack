#!/usr/bin/env bash
# Dopo l'accensione: aspetta che la pagina risponda, controlla che legga davvero il database del TAK Server (e' la
# prova che l'utente di sola lettura entra dalla rete dello stack) e dice come si usa. Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

echo "== Avvio della pagina della revisione"
echo "  aspetto che risponda..."
pronto=""
for _ in $(seq 1 "${TAKIT_ATTESA_REVISIONE:-40}"); do
  if risponde; then pronto=si; break; fi
  acceso || break
  sleep "${TAKIT_PAUSA_REVISIONE:-3}"
done
if [ -z "$pronto" ]; then
  echo "ERRORE: la pagina della revisione non risponde. Ultime righe del suo registro:"
  "$D" logs --tail 15 "$CONTENITORE" 2>&1 | cut -c1-220 | sed 's/^/    /' || true
  exit 1
fi
dici_lo_stato
case $? in
  0) ;;
  1) echo "ERRORE: la pagina è accesa ma non legge il database del TAK Server: il motivo è qui sopra."; exit 1 ;;
  *) echo "ERRORE: la pagina è accesa ma non dà il suo stato: il motivo è qui sopra."; exit 1 ;;
esac
echo
echo "== Come si usa"
echo "  - La pagina è su https://${TAKIT_PAGINA:-revisione.$TAKIT_DOMINIO}, dopo il login, solo per gli amministratori."
echo "  - Scegli giorno, orario e canali, poi \"Carica\": mappa, linea del tempo e chat scorrono insieme."
echo "  - Il TAK Server cancella posizioni e chat dopo i giorni della conservazione dei dati: quello che vuoi tenere"
echo "    va salvato dalla pagina con \"Salva questo intervento\". Gli interventi salvati entrano nei backup."
exit 0
