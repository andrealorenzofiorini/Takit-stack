# Pezzo comune ai file del portale (prepara.sh, dopo.sh e il pulsante dei collegamenti). Da solo non fa nulla:
# lo legge chi lo include con "source", dopo aver controllato che TAKIT_DATI e TAKIT_SEGRETI ci siano.
#
# Il portale e' TAK Portal (github.com/ValleyTacticalSolutions/TAK-Portal, licenza AGPL-3.0), usato cosi'
# com'e': lo stack ne scarica il codice ufficiale a una versione precisa, costruisce l'immagine con il suo
# file di costruzione e gli scrive le impostazioni. Del suo codice qui non c'e' nulla.

D=${TAKIT_DOCKER:-docker}
CARTELLA="$TAKIT_DATI/portale"
DATI_PORTALE="$CARTELLA/dati"            # e' la cartella "data" di TAK Portal: impostazioni e certificati
SORGENTE="$CARTELLA/sorgente"            # il codice ufficiale, una cartella per versione
REGISTRI="$CARTELLA/costruzione"
DA_RIAVVIARE="$CARTELLA/da-riavviare"    # lo lascia prepara.sh se cambia impostazioni o certificati a portale acceso
PROGETTO=${TAKIT_PORTALE_PROGETTO:-https://github.com/ValleyTacticalSolutions/TAK-Portal.git}
WEB=takit-portale-web-1
LAVORATORE=takit-portale-lavoratore-1
DB=takit-portale-db-1
PORTA=${TAKIT_PORTA_DEL_PORTALE:-19330}
# Dove gli altri moduli lasciano quello che serve al portale (vedi moduli/interfacce.json):
#   "tak-api": il certificato di amministratore per i moduli e le autorita' del TAK Server
PER_I_SERVIZI="$TAKIT_DATI/nucleo-tak/per-i-servizi"
#   "identita-gestione": il login, su questo server, e l'utente di servizio a cui appartiene la chiave
LOGIN_QUI=${TAKIT_LOGIN_QUI:-http://127.0.0.1:9000}
UTENTE_GESTIONE=adm_takit-gestione

segreto() { sed -n "s/^$1=//p" "$TAKIT_SEGRETI" | head -n 1; }
PASS_DB=$(segreto PORTALE_DB_PASSWORD)
CHIAVE_LOGIN=$(segreto IDENTITA_TOKEN_GESTIONE)
PASS_P12=$(segreto TAK_SERVIZI_PASSWORD)
# la chiave del fornitore di posta dello stack: il portale la usa per le sue email (5/12/2026)
PASS_POSTA=$(segreto POSTA_PASSWORD)
# il segno della posta che lo stack ha messo nel portale (vedi impostazioni.py): fuori dalla cartella del portale
SEGNO_POSTA="$CARTELLA/posta-del-portale.json"
# quello che finisce sullo schermo non deve mai contenere un segreto
nascondi() {
  local s=() p
  [ -z "$PASS_DB" ] || s+=(-e "s/$PASS_DB/•••/g")
  [ -z "$CHIAVE_LOGIN" ] || s+=(-e "s/$CHIAVE_LOGIN/•••/g")
  [ -z "$PASS_P12" ] || s+=(-e "s/$PASS_P12/•••/g")
  # la chiave della posta la sceglie il fornitore: puo' avere segni che per sed vogliono dire altro (. / * [ ...)
  if [ -n "$PASS_POSTA" ]; then
    p=$(printf '%s' "$PASS_POSTA" | sed 's/[][\/.*^$]/\\&/g')
    s+=(-e "s/$p/•••/g")
  fi
  if [ "${#s[@]}" -gt 0 ]; then sed "${s[@]}"; else cat; fi
}

# Com'e' la posta del portale, dalla riga "POSTA ..." di impostazioni.py (5/12/2026). Le email del portale: il
# collegamento di Locate, l'email a un utente nuovo, gli avvisi sulle richieste di accesso.
racconta_la_posta_del_portale() {
  case "$1" in
    ACCESA) echo "  ✔ posta: il portale manda le sue email con quella dello stack (${TAKIT_POSTA_SERVER:-?}); accese adesso. Si"
            echo "    spengono dalla sua pagina \"Impostazioni\", voce Email: lo stack non le riaccende finche' la posta non cambia." ;;
    STACK) echo "  ✔ posta: il portale manda le sue email con quella dello stack (${TAKIT_POSTA_SERVER:-?})" ;;
    SPENTA) echo "  ! posta: quella dello stack e' scritta nel portale, ma le sue email sono spente dalla sua pagina \"Impostazioni\"." ;;
    TOLTA) echo "  ✔ posta: tolta anche dal portale, come dallo stack: le sue email non partono piu'" ;;
    PROPRIA) echo "  ✔ posta: il portale manda le email con le impostazioni scritte nella sua pagina (lo stack non le tocca)" ;;
    *) echo "  ! posta: lo stack non ha la posta impostata, e il portale non manda email (Locate per email, l'email ai nuovi"
       echo "    utenti, gli avvisi sulle richieste di accesso). Si imposta dalla pagina \"Posta di servizio\": il portale la prende da solo." ;;
  esac
}

# La versione di TAK Portal da installare: la dice il motore (quella scelta con un aggiornamento autorizzato
# dalla console, altrimenti quella provata con lo stack).
versione_da_installare() {
  local v=${PORTALE_VERSIONE:-}
  [ -n "$v" ] || v=$(sed -n 's/^PORTALE_VERSIONE=//p' "${TAKIT_MOTORE:-/nessuna}/ambiente.env" 2>/dev/null | head -n 1)
  if ! [[ $v =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "ERRORE: non so quale versione di TAK Portal installare (\"$v\" non e' un numero di versione)." >&2
    return 1
  fi
  printf '%s' "$v"
}

acceso() { [ "$("$D" inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = "true" ]; }

# Chiede al portale come sta (la sua pagina /api/system/health). Lascia in SALUTE una parola:
#   SANO | PARTE (risponde ma database o lavoratore non sono ancora pronti) | SPENTO (non risponde)
salute_del_portale() {
  SALUTE=$(PORTA="$PORTA" python3 - <<'PY' 2>/dev/null || echo SPENTO
import json, os, urllib.error, urllib.request
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{os.environ['PORTA']}/api/system/health", timeout=8) as r:
        print("SANO" if r.status == 200 and json.loads(r.read(20000).decode()).get("ok") is True else "PARTE")
except urllib.error.HTTPError:
    print("PARTE")
except Exception:
    print("SPENTO")
PY
)
  [ "$SALUTE" = "SANO" ]
}

# Chiede al login se accetta la chiave del portale, e se e' una chiave di amministratore. Lascia in ESITO_LOGIN:
#   PRONTO | NON-AMMINISTRATORE <utente> | RIFIUTATO <codice> | NON-RISPONDE
prova_la_chiave_del_login() {
  ESITO_LOGIN=$(CHIAVE="$CHIAVE_LOGIN" LOGIN="$LOGIN_QUI" python3 - <<'PY' 2>/dev/null || echo NON-RISPONDE
import json, os, urllib.error, urllib.request
r = urllib.request.Request(os.environ["LOGIN"] + "/api/v3/core/users/me/",
                           headers={"Authorization": "Bearer " + os.environ["CHIAVE"], "Accept": "application/json"})
try:
    with urllib.request.urlopen(r, timeout=10) as risposta:
        utente = (json.loads(risposta.read(200000).decode()).get("user") or {})
    nome = "".join(c for c in str(utente.get("username", "?")) if c.isalnum() or c in "._-")[:60]
    print("PRONTO" if utente.get("is_superuser") is True else f"NON-AMMINISTRATORE {nome}")
except urllib.error.HTTPError as e:
    print(f"RIFIUTATO {e.code}")
except Exception:
    print("NON-RISPONDE")
PY
)
  [ "$ESITO_LOGIN" = "PRONTO" ]
}

# Chiede al login in che modo lavora l'elenco di utenti e gruppi (interfaccia "ldap"). Il portale fa domande
# al TAK Server in continuazione, e il TAK Server per ognuna interroga l'elenco: se l'elenco chiede al login
# ogni volta ("direct") invece di rispondere dalla sua memoria ("cached"), il login va in sovraccarico e il
# TAK Server smette di rispondere (visto il 18/11/2026). Lascia in MODO_ELENCO: MEMORIA | LENTO | NON-SO.
modo_dell_elenco() {
  MODO_ELENCO=$(CHIAVE="$CHIAVE_LOGIN" LOGIN="$LOGIN_QUI" python3 -I -c '
import json, os, urllib.request
domanda = urllib.request.Request(os.environ["LOGIN"] + "/api/v3/providers/ldap/?page_size=50",
                                 headers={"Authorization": "Bearer " + os.environ["CHIAVE"], "Accept": "application/json"})
with urllib.request.urlopen(domanda, timeout=20) as risposta:
    trovati = [p for p in json.loads(risposta.read(2000000).decode()).get("results", []) if p.get("name") == "takit-elenco"]
if not trovati:
    print("NON-SO")
else:
    print("MEMORIA" if (trovati[0].get("bind_mode"), trovati[0].get("search_mode")) == ("cached", "cached") else "LENTO")
' 2>/dev/null) || MODO_ELENCO=NON-SO
  [ "$MODO_ELENCO" != "LENTO" ]
}

# Fa fare al portale, da dentro il suo contenitore, le due cose da cui dipende tutto il resto: parlare con il
# login con la sua chiave e con il TAK Server con il suo certificato (servizi/prova-collegamenti.js).
# Scrive sullo schermo com'e' andata; restituisce 0 solo se tutte e due le cose funzionano.
QUI_COMUNE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
prova_i_collegamenti() {
  local righe riga parola resto quanti dove bene=0
  if ! acceso "$WEB"; then
    echo "ERRORE: il portale non e' acceso: non posso provare i suoi collegamenti."
    return 1
  fi
  righe=$("$D" exec -i "$WEB" node - < "$QUI_COMUNE/prova-collegamenti.js" 2>/dev/null | nascondi) || true
  if [ -z "$righe" ]; then
    echo "ERRORE: dentro il contenitore del portale la prova dei collegamenti non e' partita."
    return 1
  fi
  while IFS= read -r riga; do
    read -r parola resto <<< "$riga"
    case "$parola $resto" in
      "LOGIN PRONTO"*)
        echo "  ✔ login: il portale gestisce utenti e gruppi con la sua chiave" ;;
      "LOGIN NON-AMMINISTRATORE"*)
        bene=1; echo "ERRORE: il login accetta la chiave del portale, ma non e' una chiave di amministratore: non potrebbe creare utenti."
        echo "    Nella pagina del login premi \"Aggiorna l'installazione\", aspetta due minuti e riprova." ;;
      "LOGIN RIFIUTATO"*)
        bene=1; echo "ERRORE: il login non accetta la chiave del portale (risposta ${resto#RIFIUTATO })."
        echo "    Nella pagina del login premi \"Aggiorna l'installazione\", aspetta due minuti e riprova." ;;
      "LOGIN "*)
        bene=1; echo "ERRORE: dal portale il login non risponde (${resto#NON-RISPONDE })." ;;
      "TAK PRONTO"*)
        echo "  ✔ TAK Server: il portale ci entra con il suo certificato (versione ${resto#PRONTO })" ;;
      "TAK MUTO"*)
        bene=1; read -r _ quanti dove <<< "$resto"
        echo "ERRORE: il TAK Server riconosce il portale, ma la risposta non e' arrivata in ${quanti:-?} secondi (il portale lo ha chiamato all'indirizzo ${dove:-?})."
        echo "    Subito dopo un riavvio del TAK Server puo' succedere: riprova tra due minuti con \"Controlla i collegamenti del portale\"."
        echo "    Se resta cosi', nella pagina del TAK Server premi \"Aggiorna l'installazione\" e manda i due testi a chi cura lo stack." ;;
      "TEMPO "*)
        echo "    (la prima risposta e' arrivata dopo $resto secondi: dopo un riavvio del TAK Server e' normale)" ;;
      "TAK RIFIUTATO"*)
        bene=1; echo "ERRORE: il TAK Server non accetta il certificato del portale (risposta ${resto#RIFIUTATO })."
        echo "    Nella pagina del TAK Server premi \"Aggiorna l'installazione\", poi qui \"Aggiorna l'installazione\"." ;;
      "TAK "*)
        bene=1; echo "ERRORE: dal portale il TAK Server non si raggiunge (${resto#NON-RISPONDE })."
        case "$resto" in
          # il nome porta al TAK Server ma la porta e' chiusa: e' la sua parte web a non essere accesa (20/11/2026: non era
          # partita), e rifare l'installazione del portale non serve
          *ECONNREFUSED*|*ECONNRESET*)
            echo "    La parte web del TAK Server (porta 8443) non è accesa: nella pagina del TAK Server c'è il motivo. Quando la"
            echo "    sua pagina dice che risponde, qui premi \"Controlla i collegamenti del portale\"." ;;
          *)
            echo "    Se il TAK Server e' acceso, nella sua pagina premi \"Aggiorna l'installazione\": deve prendere il nome con cui il portale lo chiama." ;;
        esac ;;
      "AMMINISTRATORE SI"*)
        echo "  ✔ TAK Server: il certificato del portale e' di un amministratore (certificati e revoche)" ;;
      "AMMINISTRATORE NO"*)
        bene=1; echo "ERRORE: il TAK Server riconosce il certificato del portale, ma non come amministratore (risposta ${resto#NO })."
        echo "    Nella pagina del TAK Server premi \"Aggiorna l'installazione\"." ;;
      "CANALI SI"*)
        echo "  ✔ TAK Server: tiene in memoria i canali di chi e' collegato (serve al portale per accenderli e spegnerli)" ;;
      "CANALI NO"*)
        echo "! Il TAK Server non tiene in memoria i canali di chi e' collegato: il portale non potra' accenderli e spegnerli."
        echo "    Nella pagina del TAK Server premi \"Aggiorna l'installazione\"." ;;
      # la posta del portale (5/12/2026): dice com'e', non fa fallire la prova (il portale funziona anche senza)
      "POSTA PRONTA"*)
        echo "  ✔ posta: il portale si presenta al fornitore (${resto#PRONTA }) e lui accetta nome utente e chiave" ;;
      "POSTA SPENTA"*)
        if [ -n "${TAKIT_POSTA_SERVER:-}" ]; then
          echo "! Posta: le email del portale sono spente dalla sua pagina \"Impostazioni\" (voce Email): Locate per email, l'email"
          echo "    ai nuovi utenti e gli avvisi sulle richieste di accesso non partono."
        fi ;;
      "POSTA INCOMPLETA"*)
        echo "! Posta: le email del portale sono accese, ma nelle sue impostazioni mancano il server o l'indirizzo che manda." ;;
      "POSTA RIFIUTATA"*)
        echo "! Posta: il fornitore non accetta nome utente e chiave del portale: le sue email non partono."
        echo "    Se sono quelli dello stack, controlla la pagina \"Posta di servizio\" (\"Manda un'email di prova\")." ;;
      "POSTA NON-RISPONDE"*)
        echo "! Posta: dal portale il fornitore di posta non risponde (${resto#NON-RISPONDE }): le sue email non partono." ;;
      *) : ;;   # una riga che non conosco: non e' un guasto
    esac
  done <<< "$righe"
  return $bene
}
