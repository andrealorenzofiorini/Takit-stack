#!/usr/bin/env bash
# Dopo l'accensione: aspetta che l'elenco di utenti e gruppi (LDAP) risponda e dice che cosa contiene.
# Al primo avvio Authentik ci mette qualche minuto a prepararsi: se l'elenco non e' ancora pronto non e' un
# errore dell'installazione, e lo si ricontrolla dopo con il pulsante "Controlla l'elenco di utenti e gruppi".
set -uo pipefail
: "${TAKIT_SEGRETI:?manca TAKIT_SEGRETI: questo file lo lancia il motore}"
source "$(cd "$(dirname "$0")" && pwd)/elenco/controlla.sh"

echo "== Elenco di utenti e gruppi"
echo "  aspetto che risponda (al primo avvio servono alcuni minuti)..."
for _ in $(seq 1 "${TAKIT_ATTESA_ELENCO:-36}"); do
  if prova_l_elenco; then
    racconta_l_elenco | sed 's/^/  /'
    exit 0
  fi
  sleep "${TAKIT_PAUSA_ELENCO:-10}"
done
echo "! L'elenco non risponde ancora: il login funziona, ma il TAK Server non puo' ancora leggere utenti e gruppi."
echo "    Tra qualche minuto premi \"Controlla l'elenco di utenti e gruppi\" in questa pagina."
exit 0
