#!/usr/bin/env bash
# Il pulsante "Controlla l'elenco di utenti e gruppi": fa all'elenco (LDAP) le stesse domande che gli fa il
# TAK Server, con lo stesso utente di servizio, e dice che cosa ha trovato. Non cambia nulla.
set -uo pipefail
: "${TAKIT_SEGRETI:?manca TAKIT_SEGRETI: questo file lo lancia la console}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/elenco/controlla.sh"

echo "== In breve"
if prova_l_elenco; then
  racconta_l_elenco
  exit 0
fi
racconta_l_elenco
exit 1
