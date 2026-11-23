#!/usr/bin/env bash
# Dopo l'accensione, per l'elenco di utenti e gruppi (LDAP):
#   1. aspetta che Authentik abbia applicato il file dell'elenco (si vede dal modo in cui l'elenco lavora);
#   2. fa ripartire il contenitore dell'elenco, perche' parta con le impostazioni di adesso e la memoria vuota;
#   3. gli fa la prima domanda con l'utente di servizio e controlla che la accetti.
# Al primo avvio Authentik ci mette qualche minuto a prepararsi: se non e' ancora pronto non e' un errore
# dell'installazione, e lo si ricontrolla dopo con il pulsante "Controlla l'elenco di utenti e gruppi".
# E' un errore, invece, se l'elenco resta nel modo lento o se dopo la ripartenza rifiuta l'utente di servizio.
set -uo pipefail
: "${TAKIT_SEGRETI:?manca TAKIT_SEGRETI: questo file lo lancia il motore}"
source "$(cd "$(dirname "$0")" && pwd)/elenco/controlla.sh"

echo "== Elenco di utenti e gruppi"
echo "  aspetto che Authentik applichi il file dell'elenco (al primo avvio servono alcuni minuti)..."
for _ in $(seq 1 "${TAKIT_ATTESA_ELENCO:-36}"); do
  if modo_dell_elenco; then break; fi
  sleep "${TAKIT_PAUSA_ELENCO:-10}"
done
# ora che il login risponde: il suo indirizzo pubblico nelle impostazioni (dalla 2026.11 Authentik non parte senza)
indirizzo_del_login || true
racconta_l_indirizzo | sed 's/^/  /'

case "${MODO_ELENCO:-NON-SO}" in
  MEMORIA)
    racconta_il_modo | sed 's/^/  /'
    echo "  faccio ripartire l'elenco: cosi' parte con le impostazioni di adesso e con la memoria vuota..."
    if riavvia_l_elenco; then
      racconta_l_elenco | sed 's/^/  /'
      exit 0
    fi
    racconta_l_elenco | sed 's/^/  /'
    echo "  Dopo la ripartenza l'elenco non e' pronto. Premi di nuovo \"Aggiorna l'installazione\"; se resta cosi', nella"
    echo "  pagina della Console premi \"Prepara un rapporto per l'assistenza\" e mandami il file."
    exit 1 ;;
  LENTO)
    echo "  ERRORE: Authentik non ha ancora applicato il file nuovo dell'elenco, che lavora ancora nel modo lento"
    echo "  (chiede al login a ogni domanda). Finche' e' cosi' non accendere il portale."
    stato_dei_file_di_authentik
    echo "  Tra cinque minuti premi \"Controlla l'elenco di utenti e gruppi\". Se dice ancora cosi', nella pagina della"
    echo "  Console premi \"Prepara un rapporto per l'assistenza\" e mandami il file."
    exit 1 ;;
esac

# Il login non ha saputo dire in che modo lavora l'elenco: al primo avvio e' normale, si sta ancora preparando.
if prova_l_elenco; then
  racconta_l_elenco | sed 's/^/  /'
  racconta_il_modo | sed 's/^/  /'
  exit 0
fi
echo "! L'elenco non risponde ancora: il login funziona, ma il TAK Server non puo' ancora leggere utenti e gruppi."
echo "    Tra qualche minuto premi \"Controlla l'elenco di utenti e gruppi\" in questa pagina."
exit 0
