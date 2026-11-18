#!/usr/bin/env bash
# Il pulsante "Controlla l'elenco di utenti e gruppi": fa all'elenco (LDAP) le stesse domande che gli fa il
# TAK Server, con lo stesso utente di servizio, e dice che cosa ha trovato. Non cambia nulla.
set -uo pipefail
: "${TAKIT_SEGRETI:?manca TAKIT_SEGRETI: questo file lo lancia la console}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/elenco/controlla.sh"

echo "== In breve"
codice=0
prova_l_elenco || codice=1
racconta_l_elenco
if [ "$codice" -eq 0 ] || [ "${ELENCO_ESITO%% *}" = "RIFIUTATO" ]; then
  # il modo in cui lavora si puo' chiedere al login anche quando l'elenco rifiuta: e' proprio il modo lento a farlo rifiutare
  modo_dell_elenco || true
  racconta_il_modo || codice=1
  [ "$MODO_ELENCO" = "MEMORIA" ] || stato_dei_file_di_authentik
fi
exit "$codice"
