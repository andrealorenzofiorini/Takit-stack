# Controllo dell'elenco di utenti e gruppi (LDAP). Da solo non fa nulla: lo legge chi lo include con "source".
# Serve a due file: servizi/dopo.sh (dopo l'installazione) e azioni/controlla-elenco.sh (il pulsante).

D=${TAKIT_DOCKER:-docker}
LOGIN=takit-identita-server-1
ELENCO=takit-identita-ldap-1
QUI_ELENCO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

# la password dell'utente di servizio, dal file dei segreti del server
password_dell_elenco() {
  sed -n 's/^LDAP_SERVIZIO_PASSWORD=//p' "$TAKIT_SEGRETI" 2>/dev/null | head -n 1
}

# Fa la prova e lascia in ELENCO_ESITO la riga di risposta (vedi prova.py). Restituisce 0 solo se l'elenco e' pronto.
prova_l_elenco() {
  local p; p=$(password_dell_elenco)
  if [ -z "$p" ]; then ELENCO_ESITO="RIFIUTATO sul server manca il segreto LDAP_SERVIZIO_PASSWORD"; return 1; fi
  # il programma passa dall'ingresso, la password dall'ambiente; python e' quello di Authentik
  ELENCO_ESITO=$(P="$p" "$D" exec -i -e P "$LOGIN" sh -c '
      for p in /ak-root/.venv/bin/python /ak-root/venv/bin/python python3 python; do
        if command -v "$p" >/dev/null 2>&1; then exec "$p" -; fi
      done
      echo "NON-RISPONDE nel contenitore di Authentik non trovo python"; exit 3' < "$QUI_ELENCO/prova.py" 2>/dev/null | tail -n 1)
  case "$ELENCO_ESITO" in
    PRONTO\ *) return 0 ;;
    "") ELENCO_ESITO="NON-RISPONDE il contenitore di Authentik non e' acceso"; return 1 ;;
    *) return 1 ;;
  esac
}

# Dice com'e' andata, in parole.
racconta_l_elenco() {
  local parola quanti canali
  read -r parola quanti canali <<< "$ELENCO_ESITO"
  case "${parola:-}" in
    PRONTO)
      echo "✔ L'elenco di utenti e gruppi risponde: ${quanti:-0} utenti."
      if [ -n "$canali" ]; then
        echo "  Gruppi che il TAK Server usera' come canali: $canali"
      else
        echo "  Non c'e' ancora nessun gruppo che inizi con tak_: sono quelli che il TAK Server usa come canali."
      fi ;;
    SOLO-SE-STESSO)
      echo "ERRORE: l'elenco risponde, ma l'utente di servizio non puo' leggerlo tutto: il TAK Server non vedrebbe i gruppi."
      echo "  Nella pagina del login premi \"Aggiorna l'installazione\"; se resta cosi', mandami questa riga." ;;
    RIFIUTATO)
      echo "ERRORE: l'elenco risponde, ma non accetta l'utente di servizio (${ELENCO_ESITO#RIFIUTATO })."
      echo "  Di solito vuol dire che Authentik non ha ancora applicato il file dell'elenco: riprova tra due minuti." ;;
    *)
      echo "ERRORE: l'elenco di utenti e gruppi non risponde (${ELENCO_ESITO#NON-RISPONDE })."
      if [ "$("$D" inspect -f '{{.State.Running}}' "$ELENCO" 2>/dev/null)" != "true" ]; then
        echo "  Il suo contenitore non e' acceso. Ultime righe del suo registro:"
      else
        echo "  Il suo contenitore e' acceso. Ultime righe del suo registro:"
      fi
      "$D" logs --tail 6 "$ELENCO" 2>&1 | cut -c1-220 | sed 's/^/    /' || true ;;
  esac
}
