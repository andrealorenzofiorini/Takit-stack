#!/usr/bin/env bash
# Il controllo in piu' del login (scheda, "controllo.in_piu"): la pagina di Authentik puo' rispondere mentre
# l'elenco di utenti e gruppi (LDAP) rifiuta l'utente di servizio o non risponde, e allora il TAK Server non
# legge piu' utenti e gruppi. Lo lancia la sorveglianza ogni cinque minuti, e la console quando rifa' lo stato.
# Esce con 0 se l'elenco e' pronto; l'ultima riga dice com'e' andata. Non cambia nulla: il rimedio e' un altro
# file (azioni/riavvia-elenco.sh), e lo preme la guardia della console.
set -uo pipefail
: "${TAKIT_SEGRETI:?manca TAKIT_SEGRETI: questo file lo lancia la sorveglianza}"
source "$(cd "$(dirname "$0")" && pwd)/controlla.sh"

if prova_l_elenco; then
  read -r _ quanti _ <<< "$ELENCO_ESITO"
  echo "elenco di utenti e gruppi pronto (${quanti:-0} utenti)"
  exit 0
fi
case "${ELENCO_ESITO%% *}" in
  RIFIUTATO) echo "l'elenco di utenti e gruppi non accetta l'utente di servizio: il TAK Server non legge utenti e gruppi" ;;
  *)         echo "l'elenco di utenti e gruppi non risponde: il TAK Server non legge utenti e gruppi" ;;
esac
exit 1
