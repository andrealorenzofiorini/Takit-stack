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
source "$(cd "$(dirname "$0")" && pwd)/primo-amministratore.sh"
source "$(cd "$(dirname "$0")" && pwd)/posta.sh"

# Chi entra per primo, e come: si dice subito, prima dell'elenco, che puo' finire in piu' modi.
primo_amministratore_detto() {
  local i tenta=${TAKIT_ATTESA_PRIMO:-36}
  echo "== Primo amministratore del login"
  for ((i = 0; i < tenta; i++)); do
    stato_del_primo_amministratore
    # al primo avvio Authentik ci mette qualche minuto a prepararsi, e akadmin lo crea per ultimo: finche' non risponde,
    # o risponde che non c'e' ancora nessun amministratore, si aspetta. Se akadmin non c'e' ma c'e' un altro
    # amministratore, e' un server dove e' stato tolto o rinominato: non c'e' niente da aspettare.
    [ "$PRIMO_AMMINISTRATORE" = "NON-SO" ] || [ "$PRIMO_AMMINISTRATORE" = "PRESTO" ] || break
    sleep "${TAKIT_PAUSA_PRIMO:-5}"
  done
  case "$PRIMO_AMMINISTRATORE" in
    FABBRICA)
      # la password scelta nella guida della prima installazione, se e' gia' arrivata, si mette adesso
      applica_la_password_scelta
      if [ "$SCELTA_APPLICATA" = "FATTO" ]; then
        echo "  ✔ c'è: si chiama akadmin e ha la password che hai scelto"
      else
        echo "  ✔ c'è: si chiama akadmin, con una password provvisoria che nessuno conosce: l'indirizzo del login non"
        echo "    lascia scegliere la password al primo che passa"
        echo "  ! Scegli la sua password dal Riepilogo della console, nella carta \"Prima installazione\"."
      fi ;;
    CAMBIATA)
      echo "  ✔ c'è (akadmin), con una password sua" ;;
    SENZA)
      applica_la_password_scelta
      if [ "$SCELTA_APPLICATA" = "FATTO" ]; then
        echo "  ✔ c'è: si chiama akadmin e ha la password che hai scelto"
        return 0
      fi
      echo "  ! akadmin non ha ancora una password: la pagina della prima impostazione del login è aperta a chiunque."
      echo "    Aprila tu adesso e scegline una: ${TAKIT_PAGINA:-https://authentik.${TAKIT_DOMINIO:-}}" ;;
    MANCA)
      echo "  ✔ nel login non c'è un utente akadmin: gli amministratori sono quelli che avete creato voi" ;;
    PRESTO)
      echo "  ! il login non ha ancora creato il primo amministratore: la sua password si sceglie dal Riepilogo della"
      echo "    console, e viene messa appena akadmin c'è." ;;
    *)
      echo "  ! il login non ha ancora detto com'è messo il primo amministratore: la sua password si sceglie dal"
      echo "    Riepilogo della console, e viene messa appena il login risponde." ;;
  esac
}
primo_amministratore_detto
# la posta del login e "Password dimenticata?" (5/12/2026): dice com'e', non fa fallire l'installazione
posta_del_login
# il codice dal telefono per chi amministra e il limite alle password sbagliate (7/12/2026): come la posta, dice
# com'e' e non fa fallire l'installazione
if [ -n "${TAKIT_IMPIANTO:-}" ] && [ -n "${TAKIT_RADICE:-}" ]; then
  python3 "$TAKIT_RADICE/strumenti/codice.py" racconta --impianto "$TAKIT_IMPIANTO" || true
fi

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
    echo "  ✔ Authentik ha applicato il file dell'elenco"
    echo "  faccio ripartire l'elenco: cosi' parte con le impostazioni di adesso e con la memoria vuota..."
    if riavvia_l_elenco; then
      # (9/12/2026) L'impostazione non basta: si guarda se dalla memoria risponde davvero, col tempo misurato dalla
      # prova. Authentik applica il file nuovo dell'elenco da solo, qualche secondo dopo che lo stack lo ha scritto:
      # se la memoria non risponde ancora, prima di dirlo si riprova per un paio di minuti.
      for _ in $(seq 1 "${TAKIT_ATTESA_MEMORIA:-12}"); do
        memoria_dell_elenco && break
        sleep "${TAKIT_PAUSA_ELENCO:-10}"
        prova_l_elenco || break
      done
    fi
    racconta_l_elenco | sed 's/^/  /'
    if [ "${ELENCO_ESITO%% *}" = "PRONTO" ]; then
      # una memoria che non risponde e' un errore dell'installazione: con i telefoni accesi il login non regge
      codice=0
      detto=$(racconta_il_modo) || codice=1
      printf '%s\n' "$detto" | sed 's/^/  /'
      exit "$codice"
    fi
    echo "  Dopo la ripartenza l'elenco non e' pronto. Premi di nuovo \"Aggiorna l'installazione\"; se resta cosi', nella"
    echo "  pagina della Console premi \"Prepara un rapporto per l'assistenza\" e manda il file a chi cura lo stack."
    exit 1 ;;
  LENTO)
    echo "  ERRORE: Authentik non ha ancora applicato il file nuovo dell'elenco, che lavora ancora nel modo lento"
    echo "  (chiede al login a ogni domanda). Finche' e' cosi' non accendere il portale."
    stato_dei_file_di_authentik
    echo "  Tra cinque minuti premi \"Controlla l'elenco di utenti e gruppi\". Se dice ancora cosi', nella pagina della"
    echo "  Console premi \"Prepara un rapporto per l'assistenza\" e manda il file a chi cura lo stack."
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
