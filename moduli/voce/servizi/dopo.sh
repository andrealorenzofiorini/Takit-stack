#!/usr/bin/env bash
# Dopo l'accensione: il server della voce risponde, i permessi sono quelli dello stack e c'e' almeno un canale.
# Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

echo "== Avvio della voce"
# Docker Compose non riavvia un contenitore se cambiano solo i file che legge (impostazioni, certificato)
"$D" restart "$CONTENITORE" >/dev/null 2>&1
if ! aspetta_la_voce; then
  echo "ERRORE: il server della voce non risponde. Ultime righe del suo registro:"
  "$D" logs --tail 15 "$CONTENITORE" 2>&1 | cut -c1-220 | sed 's/^/    /' || true
  exit 1
fi
if ! errore=$(mumble prepara --canale "Squadra 1" 2>&1 >/dev/null); then
  echo "ERRORE: impossibile preparare canali e permessi della voce: $errore."
  exit 1
fi
echo "  ✔ Mumble risponde, permessi e canali pronti"
echo
echo "== Come si usa"
echo "  - Nel firewall del fornitore del server va aperta la porta 64738, in TCP e in UDP."
echo "  - \"Scarica i dati per i telefoni\" prepara indirizzo, porta e password per le app."
echo "  - Il primo canale è \"Squadra 1\"; gli altri si creano con \"Aggiungi canali alla voce\"."
exit 0
