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

# Fa la prova e lascia in ELENCO_ESITO la riga di risposta (vedi prova.py), in ELENCO_SECONDI quanto ci ha
# messo e in ELENCO_MS i millesimi di secondo di un controllo di nome e password rifatto subito dopo il primo
# (vuoto se la prova non l'ha misurato). Restituisce 0 solo se l'elenco e' pronto.
prova_l_elenco() {
  local inizio=$SECONDS codice=0
  _prova_l_elenco || codice=$?
  ELENCO_SECONDI=$((SECONDS - inizio))
  return "$codice"
}
_prova_l_elenco() {
  local p; p=$(password_dell_elenco)
  if [ -z "$p" ]; then ELENCO_ESITO="RIFIUTATO sul server manca il segreto LDAP_SERVIZIO_PASSWORD"; return 1; fi
  local detto
  ELENCO_MS=""
  # il programma passa dall'ingresso, la password dall'ambiente; python e' quello di Authentik
  detto=$(P="$p" "$D" exec -i -e P "$LOGIN" sh -c '
      for p in /ak-root/.venv/bin/python /ak-root/venv/bin/python python3 python; do
        if command -v "$p" >/dev/null 2>&1; then exec "$p" -; fi
      done
      echo "NON-RISPONDE nel contenitore di Authentik non trovo python"; exit 3' < "$QUI_ELENCO/prova.py" 2>/dev/null)
  ELENCO_ESITO=$(printf '%s\n' "$detto" | tail -n 1)
  ELENCO_MS=$(printf '%s\n' "$detto" | sed -n 's/^TEMPO \([0-9]\{1,7\}\)$/\1/p' | tail -n 1)
  case "$ELENCO_ESITO" in
    PRONTO\ *) return 0 ;;
    "") ELENCO_ESITO="NON-RISPONDE il contenitore di Authentik non e' acceso"; return 1 ;;
    *) return 1 ;;
  esac
}

# Fa ripartire il contenitore dell'elenco e controlla che accetti l'utente di servizio. Serve per due motivi:
# l'elenco legge fino in fondo le sue impostazioni solo alla partenza, e tiene in memoria l'esito dei
# controlli di nome e password finche' non riparte, anche un rifiuto dovuto a un guasto momentaneo del login.
# Ripartendo dimentica tutto; la prima domanda dopo la partenza la fa lo stack, da qui. Un rifiuto resta in
# memoria: aspettare non serve, lo si fa ripartire di nuovo (altre due volte al massimo).
# Restituisce 0 se alla fine l'elenco e' pronto; l'esito e' in ELENCO_ESITO come per prova_l_elenco.
riavvia_l_elenco() {
  local riavvii=0
  if ! "$D" restart "$ELENCO" >/dev/null 2>&1; then
    ELENCO_ESITO="NON-RISPONDE non sono riuscito a far ripartire il contenitore dell'elenco"
    return 1
  fi
  sleep "${TAKIT_PAUSA_RIAVVIO:-5}"
  for _ in $(seq 1 "${TAKIT_ATTESA_RIAVVIO:-18}"); do
    if prova_l_elenco; then return 0; fi
    if [ "${ELENCO_ESITO%% *}" = "RIFIUTATO" ] && [ "$riavvii" -lt 2 ]; then
      riavvii=$((riavvii + 1))
      "$D" restart "$ELENCO" >/dev/null 2>&1 || true
      sleep "${TAKIT_PAUSA_RIAVVIO:-5}"
    else
      sleep "${TAKIT_PAUSA_ELENCO:-10}"
    fi
  done
  return 1
}

# Che cosa dice Authentik dei file che lo stack gli fa applicare (successful, error, ...). Serve quando un
# file nuovo non risulta applicato: una riga per file, niente se il login non risponde.
stato_dei_file_di_authentik() {
  CHIAVE=$(sed -n 's/^IDENTITA_TOKEN_GESTIONE=//p' "$TAKIT_SEGRETI" 2>/dev/null | head -n 1) \
  LOGIN_QUI="${TAKIT_LOGIN_QUI:-http://127.0.0.1:9000}" python3 -I -c '
import json, os, urllib.request
domanda = urllib.request.Request(os.environ["LOGIN_QUI"] + "/api/v3/managed/blueprints/?page_size=200",
                                 headers={"Authorization": "Bearer " + os.environ["CHIAVE"], "Accept": "application/json"})
with urllib.request.urlopen(domanda, timeout=20) as risposta:
    for f in json.loads(risposta.read(4000000).decode()).get("results", []):
        if str(f.get("path", "")).startswith("takit/"):
            print("  per Authentik il file %s e\x27 nello stato: %s (applicato l\x27ultima volta: %s)"
                  % (str(f["path"])[:60], str(f.get("status"))[:20], str(f.get("last_applied"))[:19]))
' 2>/dev/null || true
}

# L'indirizzo pubblico del login nelle impostazioni di Authentik ("Base URL"). Dalla 2026.11 Authentik non parte se
# manca; dalla 2026.8 lo riempie da solo, quando e' vuoto, da AUTHENTIK_WEB__BASE_URL o dall'avamposto incorporato.
# Qui lo si legge con la chiave della gestione e, se manca o e' diverso, lo si scrive. Lascia in INDIRIZZO_ESITO:
#   GIUSTO            c'e' quello giusto
#   SCRITTO <prima>   l'ha scritto lo stack adesso (<prima> e' quello che c'era, "-" se era vuoto)
#   ASSENTE           questa versione di Authentik non ha l'impostazione (e' piu' vecchia della 2026.8)
#   NON-SO <perche>   non si e' riusciti a leggerlo o a scriverlo
# Restituisce 0 per le prime tre.
indirizzo_del_login() {
  if [ -z "${TAKIT_DOMINIO:-}" ]; then INDIRIZZO_ESITO="NON-SO manca il dominio"; return 1; fi
  INDIRIZZO_ESITO=$(CHIAVE=$(sed -n 's/^IDENTITA_TOKEN_GESTIONE=//p' "$TAKIT_SEGRETI" 2>/dev/null | head -n 1) \
                    ATTESO="https://authentik.$TAKIT_DOMINIO" LOGIN_QUI="${TAKIT_LOGIN_QUI:-http://127.0.0.1:9000}" python3 -I -c '
import json, os, urllib.error, urllib.request
qui, atteso = os.environ["LOGIN_QUI"] + "/api/v3/admin/settings/", os.environ["ATTESO"]
def chiedi(metodo, corpo=None):
    testa = {"Authorization": "Bearer " + os.environ["CHIAVE"], "Accept": "application/json"}
    dati = None if corpo is None else json.dumps(corpo).encode()
    if dati:
        testa["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(qui, data=dati, method=metodo, headers=testa), timeout=20) as r:
        return json.loads(r.read(1000000).decode())
try:
    adesso = chiedi("GET")
    prima = str(adesso.get("base_url") or "").strip()
    if "base_url" not in adesso:
        print("ASSENTE")
    elif prima.rstrip("/") == atteso:
        print("GIUSTO")
    elif str(chiedi("PATCH", {"base_url": atteso}).get("base_url") or "").rstrip("/") == atteso:
        print("SCRITTO " + (prima[:120] or "-"))
    else:
        print("NON-SO il login non ha preso l\x27indirizzo")
except urllib.error.HTTPError as e:
    print("NON-SO il login ha risposto %d" % e.code)
except Exception:
    print("NON-SO il login non risponde")
' 2>/dev/null) || INDIRIZZO_ESITO="NON-SO il controllo non e' partito"
  [ -n "$INDIRIZZO_ESITO" ] || INDIRIZZO_ESITO="NON-SO il controllo non ha risposto"
  case "$INDIRIZZO_ESITO" in GIUSTO|SCRITTO\ *|ASSENTE) return 0 ;; *) return 1 ;; esac
}

# Dice in parole com'e' l'indirizzo pubblico del login. Non e' mai un errore: Authentik lo prende anche da solo.
racconta_l_indirizzo() {
  local atteso="https://authentik.${TAKIT_DOMINIO:-}"
  case "${INDIRIZZO_ESITO%% *}" in
    GIUSTO) echo "✔ Nelle impostazioni di Authentik c'e' l'indirizzo pubblico giusto del login: $atteso." ;;
    SCRITTO)
      echo "✔ Ho scritto nelle impostazioni di Authentik l'indirizzo pubblico del login, $atteso (prima: ${INDIRIZZO_ESITO#SCRITTO })."
      echo "  Dalla versione 2026.11 Authentik non parte senza." ;;
    ASSENTE) echo "  Questa versione di Authentik non ha ancora l'impostazione dell'indirizzo pubblico: niente da fare." ;;
    *)
      echo "! Non sono riuscito a controllare l'indirizzo pubblico del login nelle impostazioni di Authentik (${INDIRIZZO_ESITO#NON-SO })."
      echo "  Authentik lo prende anche da solo all'avvio; si ricontrolla al prossimo \"Aggiorna l'installazione\" del login." ;;
  esac
}

# In che modo lavora l'elenco: lo dice il login a chi glielo chiede con la chiave della gestione. Lascia in
# MODO_ELENCO una parola e restituisce 0 solo per la prima:
#   MEMORIA   risponde dalla sua memoria ("cached"), per i controlli di nome e password e per le ricerche
#   LENTO     chiede al login a ogni domanda ("direct"): con il TAK Server e il portale accesi il login non regge
#   NON-SO    non si riesce a saperlo (il login non risponde, o il file dell'elenco non e' ancora applicato)
modo_dell_elenco() {
  MODO_ELENCO=$(CHIAVE=$(sed -n 's/^IDENTITA_TOKEN_GESTIONE=//p' "$TAKIT_SEGRETI" 2>/dev/null | head -n 1) \
                LOGIN_QUI="${TAKIT_LOGIN_QUI:-http://127.0.0.1:9000}" python3 -I -c '
import json, os, urllib.request
domanda = urllib.request.Request(os.environ["LOGIN_QUI"] + "/api/v3/providers/ldap/?page_size=50",
                                 headers={"Authorization": "Bearer " + os.environ["CHIAVE"], "Accept": "application/json"})
with urllib.request.urlopen(domanda, timeout=20) as risposta:
    trovati = [p for p in json.loads(risposta.read(2000000).decode()).get("results", []) if p.get("name") == "takit-elenco"]
if not trovati:
    print("NON-SO")
else:
    print("MEMORIA" if (trovati[0].get("bind_mode"), trovati[0].get("search_mode")) == ("cached", "cached") else "LENTO")
' 2>/dev/null) || MODO_ELENCO=NON-SO
  [ "$MODO_ELENCO" = "MEMORIA" ]
}

# La memoria dell'elenco, misurata (9/12/2026). L'impostazione "cached" dice che cosa l'elenco dovrebbe fare, non che
# cosa fa: con Authentik 2026.11 e l'ingresso "senza durata" che lo stack scriveva fino alla 2.3.0, l'elenco aveva
# l'impostazione giusta e la memoria la saltava (nel suo registro: "session cookie has no expiry (session_duration=0),
# skipping bind cache"). Sul server di prova ogni controllo durava da 840 a 1067 millesimi di secondo e il login
# lavorava al 98% di un processore con sei utenti e nessun telefono; il controllo dello stack, che guardava solo
# l'impostazione, diceva "risponde dalla sua memoria". Qui si guarda il tempo che la prova ha misurato (ELENCO_MS):
# dalla memoria un controllo dura pochi millesimi, senza dura quanto un accesso completo dentro Authentik.
# Lascia in MEMORIA_ELENCO: SI | NO | NON-SO (la prova non ha misurato). Restituisce 1 solo per NO.
memoria_dell_elenco() {
  case "${ELENCO_MS:-}" in
    ''|*[!0-9]*) MEMORIA_ELENCO=NON-SO; return 0 ;;
  esac
  if [ "$ELENCO_MS" -le "${TAKIT_ELENCO_MEMORIA_MS:-150}" ]; then MEMORIA_ELENCO=SI; return 0; fi
  MEMORIA_ELENCO=NO
  return 1
}

# Dice in parole in che modo lavora l'elenco. Restituisce 1 se lavora nel modo lento, o se e' impostato per rispondere
# dalla memoria e la prova ha misurato che non lo fa.
racconta_il_modo() {
  case "${MODO_ELENCO:-NON-SO}" in
    MEMORIA)
      memoria_dell_elenco || true
      case "$MEMORIA_ELENCO" in
        SI) echo "✔ L'elenco risponde dalla sua memoria (un controllo rifatto: $ELENCO_MS millesimi di secondo): e' il modo che regge le domande continue del TAK Server." ;;
        NO)
          echo "ERRORE: l'elenco e' impostato per rispondere dalla sua memoria, ma non lo fa: un controllo dell'utente di servizio,"
          echo "  rifatto subito dopo il primo, dura $ELENCO_MS millesimi di secondo (dalla memoria ne bastano pochi). Il TAK Server"
          echo "  ne fa uno a ogni domanda che riceve: con i telefoni e il portale accesi il login va in sovraccarico."
          echo "  Nella pagina del login premi \"Aggiorna l'installazione\": lo stack riscrive il file dell'elenco e lo fa ripartire."
          echo "  Se resta cosi', nella pagina della Console premi \"Prepara un rapporto per l'assistenza\" e manda il file a chi cura lo stack."
          return 1 ;;
        *) echo "✔ L'elenco e' impostato per rispondere dalla sua memoria: e' il modo che regge le domande continue del TAK Server." ;;
      esac ;;
    LENTO)
      echo "ERRORE: l'elenco chiede al login a ogni domanda. Con il TAK Server e il portale accesi il login va in sovraccarico."
      echo "  Nella pagina del login premi \"Aggiorna l'installazione\": Authentik deve applicare il file nuovo dell'elenco."
      return 1 ;;
    *) echo "! Non sono riuscito a sapere dal login in che modo lavora l'elenco. Se il login e' appena ripartito, riprova tra due minuti." ;;
  esac
  return 0
}

# Dice com'e' andata, in parole.
racconta_l_elenco() {
  local parola quanti canali
  read -r parola quanti canali <<< "$ELENCO_ESITO"
  case "${parola:-}" in
    PRONTO)
      echo "✔ L'elenco di utenti e gruppi risponde: ${quanti:-0} utenti."
      if [ "${ELENCO_SECONDI:-0}" -ge "${TAKIT_ELENCO_LENTO:-5}" ]; then
        echo "! Ha risposto in $ELENCO_SECONDI secondi: e' lento. Il TAK Server lo interroga a ogni domanda che riceve."
      fi
      if [ -n "$canali" ]; then
        echo "  Gruppi che il TAK Server usera' come canali: $canali"
      else
        echo "  Non c'e' ancora nessun gruppo che inizi con tak_: sono quelli che il TAK Server usa come canali."
      fi ;;
    SOLO-SE-STESSO)
      echo "ERRORE: l'elenco risponde, ma l'utente di servizio non puo' leggerlo tutto: il TAK Server non vedrebbe i gruppi."
      echo "  Nella pagina del login premi \"Aggiorna l'installazione\"; se resta cosi', manda questa riga a chi cura lo stack." ;;
    RIFIUTATO)
      echo "ERRORE: l'elenco risponde, ma non accetta l'utente di servizio (${ELENCO_ESITO#RIFIUTATO })."
      echo "  Finche' e' cosi' il TAK Server non puo' leggere utenti e gruppi. L'elenco tiene in memoria anche un rifiuto"
      echo "  dato mentre il login era in difficolta', e lo dimentica solo ripartendo: nella pagina del login premi"
      echo "  \"Fai ripartire l'elenco di utenti e gruppi\". Se resta cosi' da dieci minuti lo stack lo preme da solo." ;;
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
