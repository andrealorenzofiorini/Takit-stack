#!/usr/bin/env bash
# Dopo l'accensione: aspetta che Node-RED risponda e dice come si usa. Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

echo "== Avvio di Node-RED"
echo "  aspetto che risponda..."
pronto=""
for _ in $(seq 1 "${TAKIT_ATTESA_FLUSSI:-60}"); do
  if risponde; then pronto=si; break; fi
  acceso || break
  sleep "${TAKIT_PAUSA_FLUSSI:-3}"
done
if [ -z "$pronto" ]; then
  echo "ERRORE: Node-RED non risponde. Ultime righe del suo registro:"
  "$D" logs --tail 15 "$CONTENITORE" 2>&1 | cut -c1-220 | sed 's/^/    /' || true
  exit 1
fi
echo "  ✔ Node-RED $VERSIONE_NODE_RED risponde: $FLUSSI_NODE_RED"
echo
echo "== Come si usa"
echo "  - L'editor è su https://${TAKIT_PAGINA:-flussi.$TAKIT_DOMINIO}, dopo il login, solo per gli amministratori."
echo "  - Per mandare o leggere dati del TAK Server: \"Dai a Node-RED il certificato di un programma\", qui in questa"
echo "    pagina. Poi, nei nodi: indirizzo $NOME_TAK, porta 8089, con i file di quel certificato."
exit 0
