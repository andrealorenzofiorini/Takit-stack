# La posta del login (5/12/2026). Da sola non fa nulla: la legge chi la include con "source".
# Serve a due file: servizi/dopo.sh (dopo l'installazione) e azioni/prova-posta.sh (il pulsante).
#
# Il login usa la posta dello stack (pagina "Posta di servizio") per le email di "Password dimenticata?". Le
# impostazioni arrivano ad Authentik dal file dei servizi (AUTHENTIK_EMAIL__*), il collegamento nella pagina del
# login dal file che scrive il motore (takit-recupero.yaml). Qui si controlla che tutte e due le cose ci siano.

D=${TAKIT_DOCKER:-docker}
LOGIN_POSTA=takit-identita-server-1
LAVORATORE_POSTA=takit-identita-worker-1

# Il perche' di un errore della posta, in una parola (quelle di posta_del_login_in_parole): un pezzo di Python che si
# mette davanti a quello che gira dentro il login. Dell'errore si dice solo il tipo: il testo di un fornitore puo'
# contenere il nome utente.
PERCHE_IN_PYTHON='
import smtplib, socket, ssl
def perche(e):
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return "RIFIUTATA"
    if isinstance(e, smtplib.SMTPSenderRefused):
        return "MITTENTE"
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return "DESTINATARIO"
    if isinstance(e, ssl.SSLCertVerificationError):
        c = getattr(e, "verify_code", 0)      # i numeri di OpenSSL (X509_V_ERR_...)
        return "CERTIFICATO " + ("NOME" if c in (62, 64) else "SCADUTO" if c == 10
                                 else "AUTORITA" if c in (2, 18, 19, 20, 21) else "ALTRO")
    if isinstance(e, socket.gaierror):
        return "NOME"
    if isinstance(e, (smtplib.SMTPException, ssl.SSLError)):
        return "ALTRO " + type(e).__name__
    if isinstance(e, OSError):
        return "NON-RISPONDE"
    return "ALTRO " + type(e).__name__
'

# Chiede ad Authentik, con le sue impostazioni "globali" (quelle che usa il passo dell'email), di aprire il
# collegamento con il fornitore e di presentarsi con nome utente e chiave: nessuna email parte. Dice anche dove porta
# il collegamento "Password dimenticata?" della pagina del login. Lascia in:
#   POSTA_DEL_LOGIN  PRONTA | RIFIUTATA | CERTIFICATO <NOME|SCADUTO|AUTORITA|ALTRO> | NOME | NON-RISPONDE | ALTRO <tipo>
#                    | NON-SO
#   RECUPERO         il flusso a cui porta il collegamento, "-" se non c'e', "" se non si sa
controlla_la_posta_del_login() {
  local righe
  righe=$("$D" exec "$LOGIN_POSTA" ak shell -c "$PERCHE_IN_PYTHON"'
from authentik.stages.email.models import EmailStage
from authentik.stages.identification.models import IdentificationStage
try:
    b = EmailStage(use_global_settings=True).backend
    b.fail_silently = False
    b.open()
    b.close()
    print("TAKIT-POSTA PRONTA")
except Exception as e:
    print("TAKIT-POSTA " + perche(e))
s = IdentificationStage.objects.filter(name="default-authentication-identification").first()
print("TAKIT-RECUPERO " + (s.recovery_flow.slug if s is not None and s.recovery_flow is not None else "-"))' \
    </dev/null 2>/dev/null)
  POSTA_DEL_LOGIN=$(printf '%s\n' "$righe" | sed -n 's/^TAKIT-POSTA //p' | tail -n 1)
  RECUPERO=$(printf '%s\n' "$righe" | sed -n 's/^TAKIT-RECUPERO //p' | tail -n 1)
  case "$POSTA_DEL_LOGIN" in PRONTA|RIFIUTATA|MITTENTE|DESTINATARIO|CERTIFICATO\ *|NOME|NON-RISPONDE|ALTRO\ *) ;;
    *) POSTA_DEL_LOGIN=NON-SO ;; esac
  case "$RECUPERO" in -|[a-z]*) ;; *) RECUPERO="" ;; esac
}

# Quello che si dice di un problema della posta, una riga sola (con due spazi davanti, come le altre).
posta_del_login_in_parole() {
  case "$1" in
    RIFIUTATA) echo "il fornitore di posta non accetta nome utente e chiave della pagina \"Posta di servizio\"" ;;
    MITTENTE) echo "il fornitore di posta rifiuta l'indirizzo che manda (${TAKIT_POSTA_MITTENTE:-?})" ;;
    DESTINATARIO) echo "il fornitore di posta rifiuta l'indirizzo a cui mandare" ;;
    "CERTIFICATO NOME") echo "il certificato del fornitore di posta non è intestato a ${TAKIT_POSTA_SERVER:-?}, il nome scritto nella pagina \"Posta di servizio\"" ;;
    "CERTIFICATO SCADUTO") echo "il certificato del fornitore di posta (${TAKIT_POSTA_SERVER:-?}) è scaduto" ;;
    "CERTIFICATO AUTORITA") echo "il login non riconosce chi ha firmato il certificato del fornitore di posta (${TAKIT_POSTA_SERVER:-?})" ;;
    CERTIFICATO*) echo "il login non accetta il certificato del fornitore di posta (${TAKIT_POSTA_SERVER:-?})" ;;
    NOME) echo "da dentro il login il nome del fornitore di posta (${TAKIT_POSTA_SERVER:-?}) non porta da nessuna parte" ;;
    NON-RISPONDE) echo "il fornitore di posta non risponde sulla porta ${TAKIT_POSTA_PORTA:-?}" ;;
    ALTRO*) echo "il collegamento con il fornitore di posta non riesce (${1#ALTRO })" ;;
    *) echo "il login non ha ancora risposto" ;;
  esac
}

# Manda davvero un'email di prova a $1, dal lavoratore del login (il contenitore che manda le email di "Password
# dimenticata?"), con le stesse impostazioni e lo stesso modello dell'email di prova di Authentik (comando
# "test_email"). Non passa dalla coda dei lavori: "ak test_email" aspetta la risposta solo 10 secondi, e un lavoratore
# appena acceso e' spesso ancora occupato (visto nel laboratorio automatico il 5/12/2026): direbbe "non partita" di
# un'email che parte un minuto dopo. Lascia in INVIO: MANDATA, una parola come POSTA_DEL_LOGIN, o NON-SO.
manda_la_prova_dal_login() {
  local righe
  righe=$(TAKIT_A_CHI="$1" "$D" exec -e TAKIT_A_CHI "$LAVORATORE_POSTA" ak shell -c "$PERCHE_IN_PYTHON"'
import os
from authentik.stages.email.models import EmailStage
from authentik.stages.email.utils import TemplateEmailMessage
try:
    m = TemplateEmailMessage(subject="authentik Test-Email", to=[("", os.environ["TAKIT_A_CHI"])],
                             template_name="email/setup.html", template_context={})
    try:                                      # il logo, come lo aggiunge il lavoratore (stages/email/tasks.py)
        from authentik.stages.email.tasks import get_email_body
        from authentik.stages.email.utils import logo_data
        if "cid:logo" in get_email_body(m):
            m.attach(logo_data())
    except Exception:
        pass                                  # senza il logo parte lo stesso
    b = EmailStage(use_global_settings=True).backend
    b.fail_silently = False
    print("TAKIT-INVIO " + ("MANDATA" if b.send_messages([m]) else "ALTRO nessuna email accettata"))
except Exception as e:
    print("TAKIT-INVIO " + perche(e))' </dev/null 2>/dev/null)
  INVIO=$(printf '%s\n' "$righe" | sed -n 's/^TAKIT-INVIO //p' | tail -n 1)
  case "$INVIO" in MANDATA|RIFIUTATA|MITTENTE|DESTINATARIO|CERTIFICATO\ *|NOME|NON-RISPONDE|ALTRO\ *) ;; *) INVIO=NON-SO ;; esac
}

# La parte "Posta del login" del risultato dell'installazione. Non fa fallire l'installazione: senza posta il login
# funziona lo stesso, e un fornitore che non risponde un momento non e' un guasto del login.
posta_del_login() {
  local i voluto
  echo "== Posta del login"
  if [ -n "${TAKIT_POSTA_SERVER:-}" ]; then voluto="takit-recupero"; else voluto="-"; fi
  # Il collegamento lo mette (o lo toglie) Authentik da solo, appena legge il file del motore: alla prima accensione
  # puo' volerci qualche minuto. Si aspetta finche' la pagina del login e' come deve essere.
  for ((i = 0; i < ${TAKIT_ATTESA_POSTA:-12}; i++)); do
    controlla_la_posta_del_login
    [ "$RECUPERO" != "$voluto" ] || break
    sleep "${TAKIT_PAUSA_POSTA:-10}"
  done
  if [ "$voluto" = "-" ]; then
    echo "  ! la posta dello stack non è impostata: il login non manda email, e nella sua pagina non c'è"
    echo "    \"Password dimenticata?\". Si imposta dalla pagina \"Posta di servizio\": il login la prende da solo."
    if [ "$RECUPERO" != "-" ]; then
      echo "  ! nella pagina del login il collegamento \"Password dimenticata?\" c'è ancora: Authentik lo toglie da solo"
      echo "    entro un'ora. Chi lo prova non riceve niente."
    fi
    return 0
  fi
  if [ "$POSTA_DEL_LOGIN" = "PRONTA" ]; then
    echo "  ✔ il login manda le email con ${TAKIT_POSTA_SERVER}, da ${TAKIT_POSTA_MITTENTE:-?}: il fornitore accetta nome utente e chiave"
  else
    echo "  ! $(posta_del_login_in_parole "$POSTA_DEL_LOGIN"): le email di \"Password dimenticata?\" non partono."
    echo "    Controlla la pagina \"Posta di servizio\" (\"Manda un'email di prova\"); poi qui \"Manda un'email di prova dal login\"."
  fi
  case "$RECUPERO" in
    takit-recupero)
      echo "  ✔ nella pagina del login c'è \"Password dimenticata?\": chi l'ha scordata ne sceglie una nuova da un'email" ;;
    -|"")
      echo "  ! nella pagina del login \"Password dimenticata?\" non c'è ancora: Authentik lo mette da solo appena legge il"
      echo "    file del motore (al più entro un'ora). Se poi manca ancora, qui premi \"Aggiorna l'installazione\"." ;;
    *)
      echo "  ! nella pagina del login \"Password dimenticata?\" porta a un flusso scelto a mano ($RECUPERO): lo stack lo"
      echo "    sostituisce con il suo appena Authentik rilegge il file del motore." ;;
  esac
  return 0
}
