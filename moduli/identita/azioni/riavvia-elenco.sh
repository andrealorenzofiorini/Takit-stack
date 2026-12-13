#!/usr/bin/env bash
# Fa ripartire l'elenco di utenti e gruppi (LDAP) e controlla che accetti l'utente di servizio.
# E' il rimedio a "l'elenco non accetta l'utente di servizio": l'elenco tiene in memoria l'esito dei controlli di
# nome e password, anche un rifiuto dato mentre il login era in difficolta', e lo dimentica solo ripartendo.
# Lo preme l'amministratore, e lo stack da solo quando il controllo dell'elenco non va da due giri di
# sorveglianza (scheda, "controllo.rimedio"). Per qualche secondo il TAK Server non legge utenti e gruppi.
set -uo pipefail
: "${TAKIT_SEGRETI:?manca TAKIT_SEGRETI: questo file lo lancia la console}"
source "$(cd "$(dirname "$0")/.." && pwd)/servizi/elenco/controlla.sh"

echo "== Elenco di utenti e gruppi"
if ! "$D" inspect "$LOGIN" >/dev/null 2>&1; then
  echo
  echo "== In breve"
  echo "ERRORE: il login non e' acceso: prima va acceso lui (pagina del login, \"Riaccendi\")."
  exit 1
fi
echo "  riavvio dell'elenco: azzera lo stato e rilegge le sue impostazioni..."
codice=0
riavvia_l_elenco || codice=1
echo
echo "== In breve"
racconta_l_elenco
if [ "$codice" -ne 0 ]; then
  echo "  Dopo il riavvio l'elenco non e' pronto. Se la situazione non cambia, nella pagina Sistema premere"
  echo "  \"Prepara un rapporto per l'assistenza\" e inviare il file ai manutentori dello stack."
fi
exit "$codice"
