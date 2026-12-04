# Il primo amministratore del login (akadmin). Da solo non fa nulla: lo legge chi lo include con "source".
# Serve a due file: servizi/dopo.sh (dopo l'installazione) e azioni/primo-amministratore.sh (il pulsante).
#
# (4/12/2026) Su un server nuovo Authentik lascia aperta a chiunque la pagina in cui si sceglie la password del primo
# amministratore (/if/flow/initial-setup/), finche' qualcuno non la usa: chi ci arriva per primo diventa
# amministratore di tutto. Prima lo stack non la chiudeva e non diceva nemmeno che andava fatta. Adesso il primo
# amministratore lo crea Authentik stesso al primo avvio, con una password a caso che lo stack gli passa
# (AUTHENTIK_BOOTSTRAP_PASSWORD, "automated install" nella documentazione di Authentik: letta solo al primo avvio, quando prepara il database),
# e quella pagina non si apre piu'. La password sta tra i segreti del server (IDENTITA_PRIMA_PASSWORD) e si scarica
# una volta dal pulsante "Scarica la password del primo amministratore", per entrare e cambiarla.
# Su un server installato prima di questa versione l'amministratore c'e' gia', con la sua password: non cambia niente.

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
