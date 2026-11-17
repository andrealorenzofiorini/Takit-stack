"""Crea o cambia un utente del login e lo mette nel gruppo di un canale (tak_<canale>).

Gira dentro Authentik, nel suo ambiente di gestione ("ak shell"), cosi' non serve nessuna chiave e non si
passa dalle sue pagine: lo lancia azioni/utente.sh. Nome, password e canale arrivano dall'ambiente (U, P, C),
non dalla riga di comando. Authentik segna da solo, tra i suoi eventi, che cosa e' stato creato o cambiato.

Non tocca chi non e' una persona qualunque: amministratori del login, utenti di servizio, utenti di sistema.

Stampa una riga che comincia con TAKIT-ESITO:
  CREATO | CAMBIATO, poi GRUPPO-NUOVO | GRUPPO-ESISTENTE
  PROTETTO             l'utente esiste e non e' di quelli che si cambiano da qui
  GRUPPO-PROTETTO      il gruppo esiste e da' i poteri di amministratore: non ci si mette nessuno da qui
  ERRORE <che cosa>
"""
import os


def lavora() -> str:
    from authentik.core.models import Group, User

    nome, parola, canale = os.environ["U"], os.environ["P"], os.environ["C"]
    utente = User.objects.filter(username=nome).first()
    if utente is not None and (utente.type != "internal" or utente.is_superuser):
        return "PROTETTO"
    gruppo = Group.objects.filter(name="tak_" + canale).first()
    if gruppo is not None and gruppo.is_superuser:
        return "GRUPPO-PROTETTO"
    creato = utente is None
    if creato:
        utente = User(username=nome, name=nome)
    utente.is_active = True
    utente.set_password(parola)
    utente.save()
    gruppo_nuovo = gruppo is None
    if gruppo_nuovo:
        gruppo = Group.objects.create(name="tak_" + canale)
    # il legame tra utenti e gruppi ha cambiato nome tra una versione e l'altra di Authentik
    (utente.ak_groups if hasattr(utente, "ak_groups") else utente.groups).add(gruppo)
    return ("CREATO" if creato else "CAMBIATO") + " " + ("GRUPPO-NUOVO" if gruppo_nuovo else "GRUPPO-ESISTENTE")


try:
    print("TAKIT-ESITO " + lavora())
except Exception as e:      # qualunque cosa vada storta, una riga sola e senza la password
    print("TAKIT-ESITO ERRORE " + type(e).__name__)
