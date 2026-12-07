"""Un piccolo repository finto per le prove: schede, profili ed estensioni in cartelle temporanee."""
import json
import os
import tempfile

# Un modulo che si installa per la prima volta chiede a GitHub qual e' l'ultima versione (4/12/2026). Le prove non
# devono dipendere da quello che esce nel mondo: parte da quella scritta nella scheda. Le prove di quella scelta
# tolgono questa variabile e usano un GitHub finto.
os.environ.setdefault("TAKIT_SENZA_ULTIME", "1")
# Dopo l'installazione il login aspetta fino a tre minuti che Authentik abbia creato il primo amministratore (4/12/2026):
# con un Docker finto non arriva mai, e le prove non devono aspettarlo.
os.environ.setdefault("TAKIT_ATTESA_PRIMO", "1")
os.environ.setdefault("TAKIT_PAUSA_PRIMO", "0")
# lo stesso per il controllo della posta del login (5/12/2026)
os.environ.setdefault("TAKIT_ATTESA_POSTA", "1")
os.environ.setdefault("TAKIT_PAUSA_POSTA", "0")
os.environ.setdefault("TAKIT_ATTESA_LOGIN", "1")      # strumenti/codice.py, "racconta": niente attese nelle prove
os.environ.setdefault("TAKIT_PAUSA_LOGIN", "0")

INTERFACCE = {
    "formato": 1,
    "interfacce": [
        {"id": "https", "nome": "HTTPS", "descrizione": "Pubblica una pagina."},
        {"id": "ldap", "nome": "LDAP", "descrizione": "Elenco utenti."},
        {"id": "posta", "nome": "Posta", "descrizione": "Email."},
        {"id": "archivio-s3", "nome": "Archivio", "descrizione": "Fuori dal server.", "esterna": True},
    ],
}


def modulo(mid, **cambi):
    base = {
        "formato": 1, "id": mid, "nome": mid.capitalize(), "descrizione": "Fa una cosa.",
        "tipo": "servizio", "stato": "previsto",
        "oggi": {"fornitore": "nessuno", "nota": "Non c'e'."},
        "origine": {"progetto": "prova", "indirizzo": "", "licenza": "GPL-3.0", "uso": "da-scrivere"},
        "richiede": [], "offre": [], "usa": [], "usa_se_presente": [],
        "indirizzi": [], "segreti": [], "dati": [],
        "controllo": {"tipo": "nessuno"},
    }
    base.update(cambi)
    return base


def profilo(pid, moduli, **cambi):
    base = {"formato": 1, "id": pid, "nome": pid, "descrizione": "Un profilo.", "stato": "bozza",
            "moduli": moduli, "esterni": []}
    base.update(cambi)
    return base


def stack_buono():
    """Tre moduli e un profilo che stanno insieme senza errori."""
    return {
        "moduli": {
            "ingresso": modulo("ingresso", offre=["https"],
                               indirizzi=[{"tipo": "porta", "valore": 443, "accesso": "pubblico"}]),
            "identita": modulo("identita", richiede=["ingresso"], offre=["ldap"], usa=["https"],
                               usa_se_presente=["posta"]),
            "copie": modulo("copie", tipo="strumento", usa=["archivio-s3"]),
        },
        "profili": {"centrale": profilo("centrale", ["ingresso", "identita", "copie"], esterni=["archivio-s3"])},
    }


def scrivi_cartella(radice, stack, interfacce=None, grezzi=None):
    """Scrive moduli, profili e (se date) interfacce dentro una cartella che esiste gia'."""
    os.makedirs(os.path.join(radice, "moduli"), exist_ok=True)
    os.makedirs(os.path.join(radice, "profili"), exist_ok=True)
    if interfacce is not None:
        with open(os.path.join(radice, "moduli", "interfacce.json"), "w", encoding="utf-8") as f:
            json.dump(interfacce, f)
    for mid, dati in stack.get("moduli", {}).items():
        os.makedirs(os.path.join(radice, "moduli", mid))
        with open(os.path.join(radice, "moduli", mid, "modulo.json"), "w", encoding="utf-8") as f:
            json.dump(dati, f)
    for pid, dati in stack.get("profili", {}).items():
        with open(os.path.join(radice, "profili", pid + ".json"), "w", encoding="utf-8") as f:
            json.dump(dati, f)
    for percorso, testo in (grezzi or {}).items():
        pieno = os.path.join(radice, percorso)
        os.makedirs(os.path.dirname(pieno), exist_ok=True)
        with open(pieno, "w", encoding="utf-8") as f:
            f.write(testo)
    return radice


def cartella_temporanea(prova):
    cartella = tempfile.TemporaryDirectory()
    prova.addCleanup(cartella.cleanup)
    return cartella.name


def scrivi_repository(prova, stack, interfacce=None, grezzi=None):
    """Un repository finto completo, cancellato a fine prova."""
    return scrivi_cartella(cartella_temporanea(prova), stack,
                           interfacce if interfacce is not None else INTERFACCE, grezzi)


def scrivi_estensione(prova, nome, stack, interfacce=None):
    """Un'estensione finta in una cartella con quel nome, cancellata a fine prova."""
    radice = os.path.join(cartella_temporanea(prova), nome)
    os.makedirs(radice)
    return scrivi_cartella(radice, stack, interfacce)


# ---- Un server cifrato finto (dalla alfa.30): fa la parte della porta 8443 del TAK Server per le prove che chiedono
# solo se comincia un collegamento cifrato (servizi/risponde.py). Il certificato si fa una volta, con openssl.
_CERTIFICATO = {}


def _certificato_di_prova():
    if not _CERTIFICATO:
        import subprocess
        cartella = tempfile.mkdtemp(prefix="takit-tls-")
        cert, chiave = os.path.join(cartella, "cert.pem"), os.path.join(cartella, "chiave.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                        "-keyout", chiave, "-out", cert, "-days", "2", "-subj", "/CN=takserver.prova"],
                       check=True, capture_output=True)
        _CERTIFICATO.update(cert=cert, chiave=chiave)
    return _CERTIFICATO["cert"], _CERTIFICATO["chiave"]


def server_tls(prova, vuole_un_certificato=False, chiude_subito=False):
    """Un server su 127.0.0.1, a una porta qualunque, chiuso a fine prova. Restituisce la porta.
    vuole_un_certificato: come il TAK Server sulla 8443, rifiuta chi non presenta un certificato (un avviso del
    protocollo: chi chiede capisce lo stesso che e' acceso). chiude_subito: come il proxy di Docker quando nel
    contenitore nessuno ascolta, accetta il collegamento e lo chiude."""
    import socket
    import ssl
    import threading
    contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contesto.load_cert_chain(*_certificato_di_prova())
    if vuole_un_certificato:
        contesto.maximum_version = ssl.TLSVersion.TLSv1_2      # cosi' il rifiuto arriva durante l'inizio
        contesto.verify_mode = ssl.CERT_REQUIRED
        contesto.load_verify_locations(_certificato_di_prova()[0])
    ascolto = socket.socket()
    ascolto.bind(("127.0.0.1", 0))
    ascolto.listen(16)

    def servi():
        while True:
            try:
                c, _ = ascolto.accept()
            except OSError:
                return
            if chiude_subito:
                c.close()
                continue
            try:
                c.settimeout(5)
                with contesto.wrap_socket(c, server_side=True) as t:
                    t.recv(1)
            except (OSError, ValueError):
                pass
            finally:
                c.close()
    threading.Thread(target=servi, daemon=True).start()
    prova.addCleanup(ascolto.close)
    return ascolto.getsockname()[1]
