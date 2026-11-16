#!/usr/bin/env python3
"""Posta di servizio: gli avvisi dello stack mandati direttamente al fornitore di posta.

Non passa da nessun altro programma del server: apre un collegamento cifrato con il fornitore scritto nel
file dell'impianto (voce "posta") e consegna l'email. Nome utente e password stanno tra i segreti
(POSTA_UTENTE, POSTA_PASSWORD), non nel file dell'impianto.

Uso
  posta.py prova --impianto FILE    manda un'email di prova
  posta.py stato --impianto FILE    dice com'e' andato l'ultimo invio

Solo libreria standard di Python.
"""
import argparse
import smtplib
import ssl
import sys
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Dict, Optional, Tuple

from impianto import Impianto, leggi_impianto, leggi_json, leggi_segreti, scrivi_json

ULTIMO = ("posta.json",)


def manda(imp: Impianto, oggetto: str, testo: str, segreti: Optional[Dict[str, str]] = None) -> Tuple[bool, str]:
    """Manda un'email ai destinatari dell'impianto. Restituisce (riuscito, che cosa e' successo)."""
    esito = _manda(imp, oggetto, testo, leggi_segreti(imp) if segreti is None else segreti)
    try:
        scrivi_json(imp.p(*ULTIMO), {"quando": int(time.time()), "riuscito": esito[0], "esito": esito[1],
                                     "oggetto": oggetto[:120]}, 0o600)
    except OSError:
        pass
    return esito


def _manda(imp: Impianto, oggetto: str, testo: str, segreti: Dict[str, str]) -> Tuple[bool, str]:
    c = imp.posta
    if not c:
        return False, "nel file dell'impianto manca la voce 'posta'"
    utente, parola = segreti.get("POSTA_UTENTE"), segreti.get("POSTA_PASSWORD")
    if c["sicurezza"] != "nessuna" and not (utente and parola):
        return False, "tra i segreti mancano POSTA_UTENTE e POSTA_PASSWORD"
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = c["mittente"], ", ".join(c["destinatari"]), oggetto
    msg["Date"], msg["Message-ID"] = formatdate(localtime=True), make_msgid(domain=c["mittente"].split("@")[1])
    msg.set_content(testo)
    try:
        if c["sicurezza"] == "ssl":
            k = smtplib.SMTP_SSL(c["server"], c["porta"], timeout=20, context=ssl.create_default_context())
        else:
            k = smtplib.SMTP(c["server"], c["porta"], timeout=20)
        with k:
            if c["sicurezza"] == "starttls":
                k.starttls(context=ssl.create_default_context())
            if utente and parola:
                k.login(utente, parola)
            rifiutati = k.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        return False, f"{c['server']} non accetta nome utente e password"
    except (OSError, smtplib.SMTPException) as e:
        return False, f"consegna a {c['server']} non riuscita: {str(e)[:200]}"
    if rifiutati:
        return False, f"{c['server']} ha rifiutato {len(rifiutati)} destinatari"
    return True, f"consegnata a {c['server']} per {len(c['destinatari'])} destinatari"


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Posta di servizio dello stack.")
    ap.add_argument("comando", choices=("prova", "stato"))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    if a.comando == "prova":
        print("== Email di prova")
        riuscito, esito = manda(imp, "takit: email di prova", "Questa è un'email di prova mandata dalla console takit.\n"
                                "Se la leggi, gli avvisi dello stack arrivano.\n")
        print(f"✔ {esito}" if riuscito else f"ERRORE: {esito}")
        return 0 if riuscito else 1
    ultimo = leggi_json(imp.p(*ULTIMO))
    if not imp.posta:
        print("non impostata: nel file dell'impianto manca la voce 'posta'")
        return 1
    if not isinstance(ultimo, dict):
        print("impostata, nessuna email mandata finora")
        return 0
    print(("ultima email consegnata" if ultimo.get("riuscito") else "ultima email non consegnata") + ": "
          + str(ultimo.get("esito"))[:200])
    return 0 if ultimo.get("riuscito") else 1


if __name__ == "__main__":
    sys.exit(main())
