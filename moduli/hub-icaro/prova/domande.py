"""Le domande dello stack alla copia di prova dell'Hub di ICARO. Gira dentro il contenitore del programma della copia
(python3 dell'immagine, solo libreria standard), letto da stdin: lo lancia prova-versione.sh. Chiede tutto
attraverso le pagine della copia (nginx), come arriva chi usa ICARO, e verifica:

  - lo stato (/api/health): risponde, non e' fermo e dichiara la versione provata;
  - il login (/api/auth/oidc/status): attivo, con l'indirizzo del login di questo server;
  - la pagina pubblica sulla privacy (/api/privacy): mostra l'email scelta all'installazione e nessun altro indirizzo;
  - la pagina principale (/): risponde con una pagina;
  - il collegamento continuo (Socket.IO, /socket.io/): la prima risposta passa dalle pagine.

Riceve ATTESA_VERSIONE, ATTESO_LOGIN e ATTESO_CONTATTO. L'ultima riga e' "OK", "NO <motivo>" (la versione non
risponde come serve) o "ASPETTA <motivo>" (la copia non ha potuto rispondere: non si giudica la versione)."""
import json
import os
import re
import urllib.error
import urllib.request

PAGINE = os.environ.get("TAKIT_PAGINE_DELLA_COPIA") or "http://hub-icaro-pagine"
RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


class No(Exception):
    pass


def chiedi(percorso: str):
    """(codice, testo). Alza OSError se le pagine non rispondono."""
    try:
        with urllib.request.urlopen(PAGINE + percorso, timeout=60) as r:
            return r.status, r.read(500_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def domande() -> None:
    versione = os.environ.get("ATTESA_VERSIONE", "")
    codice, testo = chiedi("/api/health")
    if codice != 200:
        raise No(f"lo stato dell'Hub risponde {codice}")
    try:
        stato = json.loads(testo)
    except ValueError:
        raise No("lo stato dell'Hub non è leggibile")
    if not isinstance(stato, dict) or stato.get("ok") is not True:
        raise No("l'Hub dichiara di non funzionare")
    dichiarata = re.sub(r"[^0-9A-Za-z._+-]", "", str(stato.get("version") or ""))[:40]
    if dichiarata != versione:
        raise No(f"l'Hub dichiara la versione \"{dichiarata or 'nessuna'}\" invece della {versione}")

    codice, testo = chiedi("/api/auth/oidc/status")
    try:
        login = json.loads(testo) if codice == 200 else None
    except ValueError:
        login = None
    if not isinstance(login, dict):
        raise No(f"lo stato del login unico non risponde (risposta {codice})")
    if login.get("enabled") is not True:
        raise No("il login unico non è attivo: l'Hub non legge più le impostazioni del login scritte dallo stack")
    atteso = os.environ.get("ATTESO_LOGIN", "").rstrip("/")
    if atteso and str(login.get("issuer") or "").rstrip("/") != atteso:
        raise No("l'Hub non usa il login di questo server")

    codice, testo = chiedi("/api/privacy")
    if codice != 200:
        raise No(f"la pagina pubblica sulla privacy risponde {codice}")
    contatto = os.environ.get("ATTESO_CONTATTO", "").lower()
    trovati = {e.lower() for e in RE_EMAIL.findall(testo)}
    if contatto and contatto not in trovati:
        raise No("la pagina pubblica sulla privacy non mostra l'email scelta all'installazione")
    if contatto and trovati - {contatto}:
        raise No(f"la pagina pubblica sulla privacy mostra anche altri indirizzi email ({len(trovati - {contatto})})")

    codice, testo = chiedi("/")
    if codice != 200:
        raise No(f"la pagina principale di ICARO risponde {codice}")
    if "<html" not in testo.lower():
        raise No("la pagina principale di ICARO non è una pagina web")

    codice, testo = chiedi("/socket.io/?EIO=4&transport=polling")
    if codice != 200 or not testo.startswith("0") or "sid" not in testo:
        raise No(f"il collegamento continuo (Socket.IO) non passa dalle pagine (risposta {codice})")


try:
    domande()
    print("OK")
except No as e:
    print(f"NO {e}")
except OSError as e:
    print(f"ASPETTA le pagine della copia non rispondono ({type(e).__name__})")
