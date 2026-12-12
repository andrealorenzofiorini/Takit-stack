#!/usr/bin/env bash
# Dopo l'accensione: aspetta che l'Hub risponda e controlla che usi il login di questo server. Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

echo "== Avvio dell'Hub"
echo "  aspetto che risponda (al primo avvio prepara il suo database: puo' volerci qualche minuto)..."
pronto=""
for _ in $(seq 1 "${TAKIT_ATTESA_HUB:-60}"); do
  if salute_dell_hub; then pronto=si; break; fi
  sleep "${TAKIT_PAUSA_HUB:-5}"
done
if [ -z "$pronto" ]; then
  echo "ERRORE: l'Hub di ICARO non risponde. Ultime righe dei registri:"
  "$D" logs --tail 14 "$API" 2>&1 | cut -c1-220 | nascondi | sed 's/^/    /' || true
  "$D" logs --tail 4 "$PAGINE" 2>&1 | cut -c1-220 | nascondi | sed 's/^/    /' || true
  exit 1
fi
echo "  ✔ l'Hub risponde${VERSIONE_HUB:+ (versione $VERSIONE_HUB)}"
if login_dell_hub; then
  echo "  ✔ usa il login di questo server"
else
  echo "ERRORE: l'Hub risponde ma non usa il login di questo server ($LOGIN_HUB). Premi \"Aggiorna l'installazione\"."
  exit 1
fi

echo "== Come si usa"
echo "  - ICARO si apre da https://$NOME_PUBBLICO e dall'icona nella pagina iniziale del login."
echo "  - Entrano gli utenti del portale che hanno almeno un canale; nessun altro modo di entrare e' acceso."
echo "  - Nelle app di ICARO l'indirizzo dell'Hub e' https://$NOME_PUBBLICO."
echo "  - Carte e altimetria non arrivano da sole: vanno portate in $CARTELLA/carte o importate dall'Hub."
echo "  - ICARO usa il TAK Server di questo stack (takserver.$TAKIT_DOMINIO) per arruolare chi usa ICARO Web."
echo "  - La pagina pubblica sulla privacy (https://$NOME_PUBBLICO/privacy) mostra come contatto l'email data all'installazione."
echo "  - Le versioni nuove di ICARO le annuncia il controllo degli aggiornamenti dello stack; quando lo stack le conosce,"
echo "    nella pagina del modulo compare \"Aggiorna alla ...\"."
echo "  - ICARO fa anche i suoi backup (pagina Backup della sua gestione) in $CARTELLA/backup-icaro: restano su questo"
echo "    server e non entrano nei backup dello stack, che il database e i dati dell'Hub li hanno gia'."
exit 0
