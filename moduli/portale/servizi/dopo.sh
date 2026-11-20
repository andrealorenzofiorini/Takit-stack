#!/usr/bin/env bash
# Dopo l'accensione: aspetta che il portale risponda, lo fa ripartire se impostazioni o certificati sono
# cambiati mentre era acceso, e prova i suoi due collegamenti (login e TAK Server) da dentro il suo
# contenitore. Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

if [ -e "$DA_RIAVVIARE" ]; then
  echo "== Riavvio del portale"
  echo "  impostazioni o certificati sono cambiati: lo riavvio per farglieli rileggere..."
  "$D" restart "$WEB" "$LAVORATORE" >/dev/null 2>&1 || { echo "ERRORE: non riesco a riavviare il portale. Prova con \"Riavvia\" in questa pagina."; exit 1; }
  rm -f "$DA_RIAVVIARE"
  sleep "${TAKIT_ATTESA_RIAVVIO:-5}"
fi

echo "== Avvio del portale"
echo "  aspetto che risponda (al primo avvio prepara il suo database: servono alcuni minuti)..."
pronto=""
for _ in $(seq 1 "${TAKIT_ATTESA_PORTALE:-60}"); do
  if salute_del_portale; then pronto=si; break; fi
  if ! acceso "$WEB"; then break; fi
  sleep "${TAKIT_PAUSA_PORTALE:-5}"
done
if [ -z "$pronto" ]; then
  if [ "$SALUTE" = "PARTE" ]; then
    echo "ERRORE: il portale risponde, ma il suo database o il suo lavoratore non sono pronti. Ultime righe dei registri:"
  else
    echo "ERRORE: il portale non risponde. Ultime righe dei registri:"
  fi
  "$D" logs --tail 12 "$WEB" 2>&1 | cut -c1-220 | nascondi | sed 's/^/    /' || true
  "$D" logs --tail 6 "$LAVORATORE" 2>&1 | cut -c1-220 | nascondi | sed 's/^/    /' || true
  exit 1
fi
echo "  ✔ il portale risponde, con il suo database e il suo lavoratore"

echo "== Collegamenti del portale"
prova_i_collegamenti || exit 1

echo "== Come si usa"
echo "  - Il portale si apre da https://${TAKIT_PAGINA:-takportal.$TAKIT_DOMINIO}, entrando dal login."
echo "  - Lo amministra chi sta nel gruppo \"authentik Admins\" del login; gli altri utenti vedono solo le loro pagine."
echo "  - Utenti, gruppi e agenzie si creano da li'. I gruppi creati dal portale diventano canali del TAK Server."
echo "  - Quando esce una versione nuova di TAK Portal la console lo segnala: si installa solo premendo \"Aggiorna alla versione nuova\"."
exit 0
