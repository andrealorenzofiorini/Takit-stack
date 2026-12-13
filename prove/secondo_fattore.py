#!/usr/bin/env python3
"""Per il laboratorio automatico (7/12/2026): il codice dal telefono per chi amministra (secondo fattore) e il limite
alle password sbagliate, provati contro il login vero come li prova una persona: si entra dalla pagina del login, si
legge il codice segreto mostrato dal QR, si calcolano i codici a sei cifre come fa l'app del telefono.

    sudo python3 prove/secondo_fattore.py primo      akadmin deve configurare il codice, poi entra solo con il codice;
                                                     un utente che non amministra entra con la sola password; dopo cinque
                                                     password sbagliate quell'utente si ferma, akadmin no
    sudo python3 prove/secondo_fattore.py di-nuovo   dopo "Rimuovi il codice di un utente": akadmin lo riconfigura
    sudo python3 prove/secondo_fattore.py spento     dopo "Spegni" e "Togli": akadmin entra con la sola password
    sudo python3 prove/secondo_fattore.py riacceso   dopo "Riaccendi": il login richiede di nuovo il codice

La password di akadmin e' quella scelta nel laboratorio (/root/akadmin-prova). Esce con 0 se tutto e' come deve
essere. Solo libreria standard di Python.
"""
import argparse
import base64
import hashlib
import hmac
import os
import secrets
import struct
import sys
import time
import urllib.error
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recupero_password import METTI_LA_PASSWORD, Browser, ak, deve  # noqa: E402

FLUSSO = "default-authentication-flow"
AKADMIN, FILE_PASSWORD = "akadmin", "/root/akadmin-prova"
UTENTE = "prova-codice"
FATTO = "xak-flow-redirect"
SETUP, CODICE, FERMO = "ak-stage-authenticator-totp", "ak-stage-authenticator-validate", "ak-stage-access-denied"


def totp(segreto: str, passo: int) -> str:
    """Il codice a sei cifre di un passo di 30 secondi, come lo calcola l'app del telefono (RFC 6238, SHA1)."""
    chiave = base64.b32decode(segreto.upper() + "=" * (-len(segreto) % 8))
    h = hmac.new(chiave, struct.pack(">Q", passo), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    return str((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 1000000).zfill(6)


def passo_nuovo(dopo: int) -> int:
    """Aspetta un passo di 30 secondi mai usato: Authentik non accetta due volte lo stesso codice."""
    while int(time.time() // 30) <= dopo:
        time.sleep(1)
    return int(time.time() // 30)


def entra(login: str, chi: str, password: str):
    """Nome e password, come nella pagina del login. Restituisce il browser e quello che il login chiede dopo."""
    b = Browser(login)
    c = b.flusso(FLUSSO)
    if c.get("component") != "ak-stage-identification":
        raise AssertionError(f"la pagina del login non chiede il nome: {str(c)[:300]}")
    c = b.flusso(FLUSSO, dati={"component": "ak-stage-identification", "uid_field": chi})
    if c.get("component") == "ak-stage-password":
        c = b.flusso(FLUSSO, dati={"component": "ak-stage-password", "password": password})
    return b, c


def aspetta(login: str, chi: str, password: str, componente: str, secondi: int = 120):
    """Come entra(), ma riprova finche' il login non chiede quello che deve: dopo un pulsante della console, Authentik
    applica i file nuovi da solo, in qualche secondo."""
    fine = time.time() + secondi
    while True:
        try:
            b, c = entra(login, chi, password)
        except urllib.error.HTTPError as e:
            # Mentre applica i file nuovi il login puo' rispondere 500 per qualche secondo (visto l'11/12/2026 nel
            # laboratorio automatico, subito dopo "Spegni il codice"): e' ancora "non pronto", si riprova.
            if e.code < 500 or time.time() > fine:
                raise
            time.sleep(5)
            continue
        if c.get("component") == componente or time.time() > fine:
            return b, c
        time.sleep(5)


def configura(b: Browser, c: dict):
    """Il QR del codice: se ne legge il segreto, come fa l'app, e si manda il primo codice. Restituisce il segreto
    e il passo usato."""
    url = c.get("config_url", "")
    segreto = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("secret", [""])[0]
    deve(url.startswith("otpauth://totp/") and len(segreto) >= 16, "il login mostra il QR del codice da mettere nell'app",
         url[:60])
    passo = int(time.time() // 30)
    c = b.flusso(FLUSSO, dati={"component": SETUP, "code": totp(segreto, passo)})
    deve(c.get("component") == FATTO, "con il primo codice dell'app la configurazione finisce e si entra", c)
    return segreto, passo


def azzera_il_conto() -> None:
    ak("""import os
from authentik.policies.reputation.models import Reputation
Reputation.objects.including_expired().filter(identifier__in=[os.environ["U"], "akadmin"]).delete()
print("TAKIT-FATTO")""", U=UTENTE)


def conto(chi: str) -> str:
    return ak("""import os
from authentik.policies.reputation.models import Reputation
print("TAKIT-CONTO %s" % list(Reputation.objects.filter(identifier=os.environ["U"]).values_list("ip", "score")))""", U=chi)


def primo(login: str, password: str) -> None:
    # 1. akadmin amministra e non ha un codice: dopo la password il login glielo fa configurare
    b, c = entra(login, AKADMIN, password)
    deve(c.get("component") == SETUP, "akadmin, dopo la password giusta, deve configurare il codice dal telefono", c)
    segreto, usato = configura(b, c)
    # 2. di nuovo, da un altro browser: ora il login chiede il codice. Uno sbagliato no, quello giusto si'
    b, c = entra(login, AKADMIN, password)
    deve(c.get("component") == CODICE and any(x.get("device_class") == "totp" for x in c.get("device_challenges", [])),
         "akadmin, al secondo accesso, deve dare il codice", c)
    sbagliato = "000000" if totp(segreto, int(time.time() // 30)) != "000000" else "111111"
    c = b.flusso(FLUSSO, dati={"component": CODICE, "code": sbagliato})
    sbagliato_alle = time.time()
    deve(c.get("component") == CODICE and bool(c.get("response_errors")), "un codice sbagliato non fa entrare", c)
    passo_nuovo(usato)
    # (12/12/2026) Dopo un codice sbagliato Authentik non verifica il successivo per un secondo, e lo conta come un
    # altro sbagliato (ThrottlingMixin in authentik/stages/authenticator/models.py: 1, 2, 4... secondi). Nel laboratorio
    # della 2.4.5 il passo nuovo e' cominciato subito dopo il codice sbagliato: "Invalid Token". Si aspetta che il freno
    # sia passato, e il codice si calcola dopo l'attesa (il passo puo' essere cambiato intanto).
    time.sleep(max(0.0, 3 - (time.time() - sbagliato_alle)))
    passo = int(time.time() // 30)
    c = b.flusso(FLUSSO, dati={"component": CODICE, "code": totp(segreto, passo)})
    deve(c.get("component") == FATTO, "con il codice giusto akadmin entra", c)
    # 3. chi non amministra entra con la sola password
    nuova = "Pv-" + secrets.token_urlsafe(16)
    ak(METTI_LA_PASSWORD + """import os
from authentik.core.models import User
u, _ = User.objects.get_or_create(username=os.environ["U"], defaults={"name": "Prova Codice", "email": "prova-codice@prova.test"})
u.is_active = True
metti_la_password(u, os.environ["P"])
print("TAKIT-FATTO")""", U=UTENTE, P=nuova)
    try:
        b, c = entra(login, UTENTE, nuova)
        deve(c.get("component") == FATTO, "chi non amministra entra con la sola password, senza codice", c)
        # 4. cinque password sbagliate per lo stesso nome: il login si ferma, anche con quella giusta. Si parte da un
        # conto pulito: ogni accesso riuscito ridà un punto (quello qui sopra compreso), fino a 5
        azzera_il_conto()
        for volta in range(5):
            b, c = entra(login, UTENTE, "sbagliata-" + secrets.token_hex(4))
            if volta == 0:
                deve(c.get("component") == "ak-stage-password" and bool(c.get("response_errors")),
                     "una password sbagliata viene rifiutata (e contata)", c)
        b, c = entra(login, UTENTE, nuova)
        if c.get("component") != FERMO:
            print("  il conto di " + UTENTE + " dentro Authentik: " + conto(UTENTE))
        deve(c.get("component") == FERMO and "Troppe password sbagliate" in str(c.get("error_message", "")),
             "dopo cinque password sbagliate il login si ferma per quel nome, anche con quella giusta", c)
        # 5. chi amministra no: lo protegge il codice, e nessuno lo chiude fuori sbagliando apposta
        for _ in range(6):
            entra(login, AKADMIN, "sbagliata-" + secrets.token_hex(4))
        b, c = entra(login, AKADMIN, password)
        deve(c.get("component") == CODICE, "akadmin, anche dopo sei password sbagliate col suo nome, arriva al codice", c)
    finally:
        ak("""import os
from authentik.core.models import User
User.objects.filter(username=os.environ["U"]).delete()
print("TAKIT-FATTO")""", U=UTENTE)
        azzera_il_conto()


def main() -> int:
    ap = argparse.ArgumentParser(description="Il codice per chi amministra, provato contro il login vero.")
    ap.add_argument("fase", choices=("primo", "di-nuovo", "spento", "riacceso"))
    ap.add_argument("--login", default="https://authentik.prova.test")
    a = ap.parse_args()
    with open(FILE_PASSWORD, encoding="utf-8") as f:
        password = f.read().strip()
    if a.fase == "primo":
        primo(a.login, password)
    elif a.fase in ("di-nuovo", "riacceso"):
        # (9/12/2026) dopo "Riaccendi" il login puo' metterci piu' di due minuti ad applicare il file: sul laboratorio
        # automatico 56 secondi a mezzogiorno, oltre 120 la sera, due volte di fila. Si aspetta fino a otto minuti e
        # si dice quanto ci ha messo, per capire se e' lentezza o se non lo applica affatto.
        da = time.time()
        b, c = aspetta(a.login, AKADMIN, password, SETUP, secondi=480 if a.fase == "riacceso" else 120)
        print(f"  (il login ha chiesto di configurare il codice dopo {int(time.time() - da)} secondi)")
        deve(c.get("component") == SETUP, "senza codice, akadmin deve configurarne uno nuovo", c)
        configura(b, c)
    else:
        b, c = aspetta(a.login, AKADMIN, password, FATTO)
        deve(c.get("component") == FATTO, "con il codice spento e quello di akadmin tolto, akadmin entra con la password", c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
