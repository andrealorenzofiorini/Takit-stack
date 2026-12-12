# Il primo amministratore del login (akadmin). Da solo non fa nulla: lo legge chi lo include con "source".
# Serve a due file: servizi/dopo.sh (dopo l'installazione) e servizi/applica-password.sh (lo lancia la console
# quando chi amministra sceglie la password dalla guida della prima installazione).
#
# (4/12/2026) Su un server nuovo Authentik, a chiunque apra l'indirizzo del login, fa scegliere la password del primo
# amministratore (la "prima impostazione": / rimanda a /setup e da li' al flusso initial-setup), finche' qualcuno non lo
# fa: chi arriva per primo diventa amministratore di tutto. Prima lo stack non la chiudeva e non diceva nemmeno che
# andava fatta. Adesso lo stack passa ad Authentik una password a caso (AUTHENTIK_BOOTSTRAP_PASSWORD, "automated
# install" nella sua documentazione). Letto sul sorgente della 2026.8.7 (authentik/core/setup/signals.py,
# blueprints/system/bootstrap.yaml) e visto nel laboratorio automatico:
#   - a ogni avvio, se il server non risulta ancora impostato, Authentik applica il suo file "bootstrap": crea akadmin
#     con quella password SOLO SE akadmin non c'e' (state: created: un utente che c'e' non viene toccato), e segna il
#     server come impostato; da li' /setup rimanda al login e il flusso della prima impostazione rifiuta;
#   - su un server gia' impostato (prima impostazione fatta a mano, o aggiornato da una versione precedente) non fa
#     niente: akadmin resta con la sua password.
# Quella password a caso (IDENTITA_PRIMA_PASSWORD, tra i segreti del server) e' provvisoria e non la vede nessuno.
#
# (4/12/2026, Andrea: "la prima password per akadmin deve essere scelta durante il processo di installazione") La
# password vera la sceglie chi amministra, nella guida della prima installazione della console. Della password scelta
# al server arriva solo l'impronta (nel formato di Django, lo stesso con cui Authentik le conserva): la calcola il
# servizio web della console, la password in chiaro non viene scritta da nessuna parte. L'impronta aspetta in
# $FILE_DELLA_SCELTA (lo legge solo l'amministratore del server) finche' akadmin c'e'; applicata, il file si toglie.
# Si applica solo se akadmin ha ancora la password provvisoria (o nessuna): una password gia' sua non si tocca.

D=${TAKIT_DOCKER:-docker}
LOGIN_PRIMO=takit-identita-server-1

password_di_fabbrica() {
  sed -n 's/^IDENTITA_PRIMA_PASSWORD=//p' "$TAKIT_SEGRETI" 2>/dev/null | head -n 1
}

# Lascia in PRIMO_AMMINISTRATORE una parola: FABBRICA (akadmin ha ancora la password di fabbrica), CAMBIATA (ne ha
# un'altra: l'ha cambiata, o e' stato creato a mano prima di questa versione), SENZA (c'e' ma non ha password: la
# pagina della prima impostazione e' ancora aperta), MANCA (non c'e', e c'e' un altro amministratore: e' stato tolto
# o rinominato), PRESTO (non c'e' e non c'e' nessun altro amministratore: Authentik non l'ha ancora creato), NON-SO
# (il login non ha risposto).
# (4/12/2026, visto nel laboratorio automatico) Al primo avvio il database risponde un paio di minuti prima che
# akadmin ci sia: Authentik lo crea quando applica i suoi file di impostazione, non mentre prepara il database.
# "Non c'e'" detto subito dopo l'accensione non vuol dire che non ci sara'.
stato_del_primo_amministratore() {
  local p; p=$(password_di_fabbrica)
  PRIMO_AMMINISTRATORE=$(P="$p" "$D" exec -e P "$LOGIN_PRIMO" ak shell -c '
import os
from authentik.core.models import User
u = User.objects.filter(username="akadmin").first()
p = os.environ.get("P", "")
def altri():
    try:
        return any(x.is_superuser for x in User.objects.exclude(username="akadmin").order_by("pk")[:300])
    except Exception:
        return False
print("TAKIT-PRIMO " + (("MANCA" if altri() else "PRESTO") if u is None else "SENZA" if not u.has_usable_password()
                        else "FABBRICA" if p and u.check_password(p) else "CAMBIATA"))' </dev/null 2>/dev/null \
    | sed -n 's/^TAKIT-PRIMO //p' | tail -n 1)
  case "$PRIMO_AMMINISTRATORE" in FABBRICA|CAMBIATA|SENZA|MANCA|PRESTO) ;; *) PRIMO_AMMINISTRATORE=NON-SO ;; esac
}

FILE_DELLA_SCELTA="$(dirname "$TAKIT_SEGRETI")/primo-amministratore.impronta"

# Mette ad akadmin la password scelta (la sua impronta, dal file). Lascia in SCELTA_APPLICATA una parola: FATTO,
# NIENTE (non c'e' nessuna scelta in attesa), CAMBIATA (akadmin ha gia' una password sua: non si tocca, e la scelta si
# butta), MANCA, PRESTO, NON-SO (come sopra: la scelta resta in attesa), NO (Authentik non l'ha presa).
applica_la_password_scelta() {
  local h p
  SCELTA_APPLICATA=NIENTE
  [ -s "$FILE_DELLA_SCELTA" ] || return 0
  h=$(head -n 1 "$FILE_DELLA_SCELTA")
  if ! printf '%s' "$h" | grep -Eq '^pbkdf2_sha256\$[0-9]{5,8}\$[A-Za-z0-9]{12,32}\$[A-Za-z0-9+/]{43}=$'; then
    rm -f "$FILE_DELLA_SCELTA"; SCELTA_APPLICATA=NO; return 0
  fi
  p=$(password_di_fabbrica)
  SCELTA_APPLICATA=$(H="$h" P="$p" "$D" exec -e H -e P "$LOGIN_PRIMO" ak shell -c '
import os
from authentik.core.models import User
u = User.objects.filter(username="akadmin").first()
h, p = os.environ["H"], os.environ.get("P", "")
def altri():
    try:
        return any(x.is_superuser for x in User.objects.exclude(username="akadmin").order_by("pk")[:300])
    except Exception:
        return False
if u is None:
    print("TAKIT-SCELTA " + ("MANCA" if altri() else "PRESTO"))
elif u.has_usable_password() and not (p and u.check_password(p)):
    print("TAKIT-SCELTA CAMBIATA")
else:
    try:
        from authentik.stages.password.models import PasswordDevice
    except ImportError:
        PasswordDevice = None
    if PasswordDevice is not None:
        PasswordDevice.set_password_from_hash(u, h)
    elif hasattr(u, "set_password_from_hash"):
        u.set_password_from_hash(h)
    else:
        from django.utils.timezone import now
        u.password, u.password_change_date = h, now()
    u.save()
    print("TAKIT-SCELTA " + ("FATTO" if User.objects.get(pk=u.pk).password == h else "NO"))' </dev/null 2>/dev/null \
    | sed -n 's/^TAKIT-SCELTA //p' | tail -n 1)
  case "$SCELTA_APPLICATA" in
    FATTO|CAMBIATA|NO) rm -f "$FILE_DELLA_SCELTA" ;;
    MANCA|PRESTO) ;;
    *) SCELTA_APPLICATA=NON-SO ;;
  esac
}
