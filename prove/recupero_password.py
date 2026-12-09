#!/usr/bin/env python3
"""Per il laboratorio automatico (5/12/2026): "Password dimenticata?" fatto da un programma, dall'inizio alla fine,
contro il login vero e un fornitore di posta finto (Mailpit, che tiene le email e le fa leggere da un indirizzo web).

Fa quello che fa una persona: chiede il recupero, legge l'email, apre il collegamento (da un altro "browser"), prova
una password debole, ne sceglie una buona. Poi controlla dentro Authentik che la password sia cambiata. Lo rifa' con
l'utente disattivato: la password puo' cambiare, ma l'account deve restare spento (il flusso d'esempio di Authentik
lo riaccenderebbe). E chiede il recupero per un nome che non c'e': la risposta deve essere la stessa, e nessuna email.

    sudo python3 prove/recupero_password.py [--login https://authentik.prova.test] [--posta http://127.0.0.1:8025]

Esce con 0 se tutto e' come deve essere. Solo libreria standard di Python.
"""
import argparse
import http.cookiejar
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.parse
import urllib.request

FLUSSO = "takit-recupero"
UTENTE, EMAIL = "prova-recupero", "prova-recupero@prova.test"
CONTENITORE = "takit-identita-server-1"


# Python da mettere in testa a un pezzo per ak(): scrive la password di un utente di prova. Fino alla 2026.8 lo fa
# l'utente (set_password); dalla 2026.11 la password sta in un oggetto a parte (PasswordDevice) e quello dell'utente
# risponde "Use PasswordDevice.set_password()" (visto nel laboratorio automatico il 9/12/2026).
METTI_LA_PASSWORD = '''
def metti_la_password(u, parola):
    try:
        from authentik.stages.password.models import PasswordDevice
    except ImportError:
        PasswordDevice = None
    if PasswordDevice is None:
        u.set_password(parola)
        u.save()
    else:
        u.save()
        PasswordDevice.set_password(u, parola)
'''


def ak(codice: str, **ambiente) -> str:
    """Un pezzo di Python dentro Authentik (ak shell). I valori passano dall'ambiente, non dalla riga di comando."""
    nomi = sum((["-e", k] for k in ambiente), [])
    r = subprocess.run(["docker", "exec", *nomi, CONTENITORE, "ak", "shell", "-c", codice], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=240, env=dict(os.environ, **ambiente))
    righe = [x for x in r.stdout.splitlines() if x.startswith("TAKIT-")]
    if not righe:
        raise RuntimeError(f"Authentik non ha risposto (codice {r.returncode}): {r.stderr[-400:]}")
    return "\n".join(righe)


class Browser:
    """Un browser che parla con il flusso come la pagina del login: l'indirizzo dell'esecutore dei flussi, i biscotti."""

    def __init__(self, login: str):
        self.login = login.rstrip("/")
        self.apri = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def flusso(self, slug: str, query: str = "", dati=None) -> dict:
        url = f"{self.login}/api/v3/flows/executor/{slug}/?query=" + urllib.parse.quote(query)
        richiesta = urllib.request.Request(url, data=None if dati is None else json.dumps(dati).encode(),
                                           headers={"Content-Type": "application/json", "Accept": "application/json"})
        with self.apri.open(richiesta, timeout=60) as r:
            return json.loads(r.read().decode())


class Posta:
    def __init__(self, indirizzo: str):
        self.indirizzo = indirizzo.rstrip("/")

    def leggi(self, percorso: str) -> dict:
        with urllib.request.urlopen(self.indirizzo + percorso, timeout=20) as r:
            return json.loads(r.read().decode())

    def per(self, a_chi: str) -> list:
        return [m for m in self.leggi("/api/v1/messages?limit=200").get("messages", [])
                if any(t.get("Address", "").lower() == a_chi.lower() for t in m.get("To") or [])]

    def aspetta(self, a_chi: str, gia: int, secondi: int = 240) -> dict:
        # l'email di "Password dimenticata?" la manda il lavoratore del login dalla sua coda: appena acceso, e' occupato
        # per qualche minuto con i suoi lavori di partenza (visto nel laboratorio automatico il 5/12/2026)
        fine = time.time() + secondi
        while time.time() < fine:
            arrivate = self.per(a_chi)
            if len(arrivate) > gia:
                return self.leggi("/api/v1/message/" + arrivate[0]["ID"])      # la piu' recente e' la prima
            time.sleep(2)
        raise AssertionError(f"in {secondi} secondi non e' arrivata nessuna email per {a_chi}")


def deve(condizione: bool, che_cosa: str, dettaglio="") -> None:
    if not condizione:
        print(f"ERRORE: {che_cosa}" + (f"\n  {str(dettaglio)[:600]}" if dettaglio else ""))
        sys.exit(1)
    print(f"✔ {che_cosa}")


def recupero(login: str, posta: Posta, chi: str, nuova: str) -> dict:
    """Il giro intero di una persona che ha dimenticato la password. Restituisce l'email ricevuta."""
    gia = len(posta.per(EMAIL))
    b = Browser(login)
    c = b.flusso(FLUSSO)
    deve(c.get("component") == "ak-stage-identification", "il recupero comincia chiedendo chi sei", c)
    c = b.flusso(FLUSSO, dati={"component": "ak-stage-identification", "uid_field": chi})
    deve(c.get("component") == "ak-stage-email", "dopo il nome dice di guardare la posta", c)
    email = posta.aspetta(EMAIL, gia)
    collegamento = re.search(r"https://\S+?[?&]flow_token=[A-Za-z0-9]+", email.get("Text") or "")
    deve(email.get("Subject") == "Scegli una nuova password" and "Ciao Prova Recupero," in (email.get("Text") or "")
         and collegamento is not None, "l'email arriva, in italiano, con il collegamento", email.get("Text"))
    gettone = urllib.parse.parse_qs(urllib.parse.urlparse(collegamento.group(0)).query)["flow_token"][0]
    deve(collegamento.group(0).startswith(login.rstrip("/") + "/if/flow/" + FLUSSO + "/"),
         "il collegamento porta alla pagina del login, al flusso del recupero", collegamento.group(0))
    # il collegamento si apre da un altro browser (il telefono su cui arriva la posta)
    altro = Browser(login)
    q = f"flow_token={gettone}"
    c = altro.flusso(FLUSSO, q)
    # Authentik (2026.8 e 2026.11, stages/email/flow.py) mette davanti un "Continua": i programmi che aprono da soli i
    # collegamenti delle email (antivirus, anteprime) non lo consumano. Premuto, il collegamento non vale piu'.
    deve(c.get("component") == "ak-stage-consent" and bool(c.get("token")),
         "aprendo il collegamento Authentik chiede di premere \"Continua\"", c)
    c = altro.flusso(FLUSSO, q, {"component": "ak-stage-consent", "token": c["token"]})
    deve(c.get("component") == "ak-stage-prompt" and {f.get("field_key") for f in c.get("fields", [])} == {"password", "password_repeat"},
         "dopo \"Continua\" si sceglie la password nuova, due volte", c)
    c = Browser(login).flusso(FLUSSO, q)
    deve(c.get("component") == "ak-stage-identification",
         "lo stesso collegamento, aperto di nuovo, non vale piu': si ricomincia da capo", c)
    c = altro.flusso(FLUSSO, q, {"component": "ak-stage-prompt", "password": "corta", "password_repeat": "corta"})
    deve(c.get("component") == "ak-stage-prompt" and "Almeno 12 caratteri" in json.dumps(c, ensure_ascii=False),
         "una password debole non passa, e si dice perche'", c)
    c = altro.flusso(FLUSSO, q, {"component": "ak-stage-prompt", "password": nuova, "password_repeat": nuova + "x"})
    deve(c.get("component") == "ak-stage-prompt", "due password diverse non passano", c)
    c = altro.flusso(FLUSSO, q, {"component": "ak-stage-prompt", "password": nuova, "password_repeat": nuova})
    deve(c.get("component") == "xak-flow-redirect", "una password buona chiude il giro (e si esce: si entra con quella nuova)", c)
    return email


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", default="https://authentik.prova.test")
    ap.add_argument("--posta", default="http://127.0.0.1:8025")
    a = ap.parse_args(argomenti)
    posta = Posta(a.posta)
    vecchia, nuova, ancora = (f"Prova-{secrets.token_hex(6)}-Aa1!" for _ in range(3))

    # nella pagina del login c'e' il collegamento
    c = Browser(a.login).flusso("default-authentication-flow")
    deve(FLUSSO in str(c.get("recovery_url") or ""), "nella pagina del login c'e' \"Password dimenticata?\"", c)

    print(ak(METTI_LA_PASSWORD + '''
import os
from authentik.core.models import User
u, _ = User.objects.update_or_create(username="%s", defaults={"name": "Prova Recupero", "email": "%s", "is_active": True})
metti_la_password(u, os.environ["P"])
print("TAKIT-UTENTE pronto")''' % (UTENTE, EMAIL), P=vecchia))

    recupero(a.login, posta, UTENTE, nuova)
    stato = ak('''
import os
from authentik.core.models import User
u = User.objects.get(username="%s")
print("TAKIT-STATO nuova=%%s vecchia=%%s attivo=%%s" %% (u.check_password(os.environ["N"]), u.check_password(os.environ["V"]), u.is_active))
''' % UTENTE, N=nuova, V=vecchia)
    deve(stato == "TAKIT-STATO nuova=True vecchia=False attivo=True", "dentro Authentik la password e' quella nuova", stato)

    # disattivato (come fa TAK Portal: is_active=false): puo' cambiare la password, ma l'account resta spento
    ak('''
from authentik.core.models import User
User.objects.filter(username="%s").update(is_active=False)
print("TAKIT-SPENTO")''' % UTENTE)
    recupero(a.login, posta, EMAIL.upper(), ancora)          # anche con l'indirizzo, scritto in maiuscolo
    stato = ak('''
import os
from authentik.core.models import User
u = User.objects.get(username="%s")
print("TAKIT-STATO nuova=%%s attivo=%%s" %% (u.check_password(os.environ["N"]), u.is_active))
''' % UTENTE, N=ancora)
    deve(stato == "TAKIT-STATO nuova=True attivo=False", "un utente disattivato resta disattivato dopo il recupero", stato)

    # un nome che non c'e': la stessa risposta, e nessuna email
    prima = len(posta.leggi("/api/v1/messages?limit=200").get("messages", []))
    b = Browser(a.login)
    b.flusso(FLUSSO)
    c = b.flusso(FLUSSO, dati={"component": "ak-stage-identification", "uid_field": "nessuno-con-questo-nome"})
    deve(c.get("component") == "ak-stage-email", "a un nome che non c'e' risponde come agli altri", c)
    time.sleep(15)
    dopo = len(posta.leggi("/api/v1/messages?limit=200").get("messages", []))
    deve(dopo == prima, "e non parte nessuna email", f"{prima} -> {dopo}")

    ak('''
from authentik.core.models import User
User.objects.filter(username="%s").delete()
print("TAKIT-TOLTO")''' % UTENTE)
    print("== \"Password dimenticata?\" funziona, e non riaccende chi e' stato disattivato")
    return 0


if __name__ == "__main__":
    sys.exit(main())
