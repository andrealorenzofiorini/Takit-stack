#!/usr/bin/env python3
"""Scrive nelle impostazioni di TAK Portal (data/settings.json) i collegamenti con il resto dello stack.

TAK Portal tiene tutte le sue impostazioni in un file solo, che si cambia anche dalla sua pagina "Server
Settings". Qui si toccano soltanto le voci che dipendono dallo stack; tutte le altre (agenzie, nominativi,
email, aspetto) restano come le ha lasciate chi amministra il portale. Se il file non c'e' ancora si scrivono
solo queste: al primo avvio TAK Portal ci aggiunge da solo tutte le altre con i suoi valori di partenza.

Voci scritte sempre (i nomi sono quelli di settings.example.json di TAK Portal):
  AUTHENTIK_URL, AUTHENTIK_TOKEN      il login dentro lo stack e la chiave con cui gestire utenti e gruppi
  AUTHENTIK_PUBLIC_URL                l'indirizzo pubblico del login
  TAK_PORTAL_PUBLIC_URL               l'indirizzo pubblico del portale (finisce nelle email e nei collegamenti): il
                                      nome scelto nella console (PAGINA), se c'e', altrimenti takportal.<dominio>
  TAK_URL                             il TAK Server, con il suo nome pubblico: e' il nome che finisce nei QR
  TAK_API_P12_PATH, TAK_API_P12_PASSPHRASE, TAK_CA_PATH    il certificato del portale e le autorita' del server
  PORTAL_AUTH_ENABLED = "true"        il portale si fida di chi e' entrato dal login. Con "false" chiunque
                                      arrivi alla pagina sarebbe amministratore: qui non si spegne mai.
Voce scritta solo se e' vuota:
  PORTAL_AUTH_REQUIRED_GROUP          il gruppo di chi amministra il portale. Vuota, per TAK Portal vuol dire
                                      "tutti quelli che sono entrati": non la si lascia mai vuota.

La posta (5/12/2026, decisione rimasta in sospeso dal 19/11: "le email del portale: da collegare alla posta dello
stack quando quella sara' provata"). TAK Portal manda email sue (il collegamento di Locate, l'email a un utente
nuovo, gli avvisi sulle richieste di accesso, i promemoria degli accordi) con impostazioni sue, separate da quelle
del login. Quando la posta dello stack e' impostata (POSTA_* nell'ambiente) se ne scrivono le voci di "trasporto":
  EMAIL_PROVIDER, SMTP_HOST, SMTP_PORT, SMTP_SECURE, SMTP_USER, SMTP_PASS, SMTP_FROM   sempre come quelle dello stack
  EMAIL_ENABLED = "true"              solo quando il trasporto cambia (la prima volta, o con una posta nuova): da li'
                                      in poi l'interruttore e' di chi amministra il portale, nella sua pagina
Le altre voci della posta (copie, avvisi sui gruppi, accordi) restano di chi amministra il portale.
Quando la posta dello stack si toglie, si toglie anche dal portale, ma solo se quella che c'e' e' ancora quella messa
dallo stack (stesso server, stesso utente: lo dice un segno che lo stack tiene fuori dalla cartella del portale, il file
SEGNO_POSTA): nome utente e chiave del fornitore non restano sul server. Una posta scritta a mano nella pagina del
portale non si tocca.
Nota: TAK Portal non controlla il certificato del fornitore di posta (services/email.service.js, rejectUnauthorized:
false, scelta sua dichiarata nel codice). Lo stack lo usa cosi' com'e'.

Uso: impostazioni.py FILE     con DOMINIO, CHIAVE_LOGIN e PASS_P12 nell'ambiente (e PAGINA, se c'e'); per la posta
                              POSTA_SERVER, POSTA_PORTA, POSTA_SICUREZZA, POSTA_MITTENTE, POSTA_UTENTE, POSTA_PASSWORD
                              e SEGNO_POSTA.
Scrive "cambiate" se ha cambiato qualcosa e una riga "POSTA ..." su com'e' la posta del portale:
  POSTA STACK | POSTA ACCESA (lo stack l'ha appena accesa) | POSTA SPENTA (dello stack, spenta da chi amministra)
  POSTA PROPRIA (scritta a mano nella pagina del portale) | POSTA TOLTA | POSTA NESSUNA
Esce con 1 se non puo' scrivere. Solo libreria standard di Python.
"""
import json
import os
import re
import sys

GRUPPO_AMMINISTRATORI = "authentik Admins"
ACCESO = ("1", "true", "yes", "on")          # come lo legge TAK Portal (services/env.js, getBool)


def posta_dello_stack(ambiente) -> dict:
    """La posta dello stack dall'ambiente, se c'e' tutta; altrimenti {}."""
    p = {k: str(ambiente.get("POSTA_" + k.upper(), "")).strip()
         for k in ("server", "porta", "sicurezza", "mittente", "utente", "password")}
    if not (p["server"] and p["porta"].isdigit() and p["sicurezza"] in ("starttls", "ssl") and "@" in p["mittente"]
            and p["utente"] and p["password"]):
        return {}
    return p


def trasporto(p: dict) -> dict:
    """Le voci di TAK Portal per mandare con questa posta (settings.example.json, services/email.service.js).
    SMTP_SECURE e' la cifratura da subito (porta 465); con "false" nodemailer la chiede dopo il saluto (587)."""
    return {"EMAIL_PROVIDER": "smtp", "SMTP_HOST": p["server"], "SMTP_PORT": p["porta"],
            "SMTP_SECURE": "true" if p["sicurezza"] == "ssl" else "false",
            "SMTP_USER": p["utente"], "SMTP_PASS": p["password"], "SMTP_FROM": p["mittente"]}


def con_la_posta(attuali: dict, p: dict, segno) -> tuple:
    """Le impostazioni con la posta dello stack messa (o tolta). Restituisce (impostazioni, segno da tenere o None,
    parola per "POSTA ...")."""
    acceso = str(attuali.get("EMAIL_ENABLED", "")).strip().lower() in ACCESO
    if p:
        voluto = trasporto(p)
        nuove = dict(attuali, **voluto)
        if any(str(attuali.get(k, "")) != v for k, v in voluto.items()):
            nuove["EMAIL_ENABLED"] = "true"
            return nuove, {"server": p["server"], "utente": p["utente"]}, "ACCESA"
        return nuove, {"server": p["server"], "utente": p["utente"]}, "STACK" if acceso else "SPENTA"
    if (isinstance(segno, dict) and segno.get("server") and str(attuali.get("SMTP_HOST", "")) == segno["server"]
            and str(attuali.get("SMTP_USER", "")) == segno.get("utente")):
        return dict(attuali, EMAIL_ENABLED="false", SMTP_HOST="", SMTP_USER="", SMTP_PASS=""), None, "TOLTA"
    propria = acceso and str(attuali.get("SMTP_HOST", "")).strip()
    return attuali, None, "PROPRIA" if propria else "NESSUNA"


def sempre(dominio: str, chiave: str, password: str, pagina: str = "") -> dict:
    return {
        "AUTHENTIK_URL": "http://identita-server:9000",
        "AUTHENTIK_TOKEN": chiave,
        "AUTHENTIK_PUBLIC_URL": f"https://authentik.{dominio}",
        "TAK_PORTAL_PUBLIC_URL": f"https://{pagina or 'takportal.' + dominio}",
        "TAK_URL": f"https://takserver.{dominio}:8443/Marti",
        "TAK_API_P12_PATH": "./data/certs/webadmin.p12",
        "TAK_API_P12_PASSPHRASE": password,
        "TAK_CA_PATH": "./data/certs/tak-ca.pem",
        "PORTAL_AUTH_ENABLED": "true",
    }


def main() -> int:
    if len(sys.argv) != 2:
        print("uso: impostazioni.py FILE")
        return 1
    file = sys.argv[1]
    dominio, chiave, password = (os.environ.get(k, "") for k in ("DOMINIO", "CHIAVE_LOGIN", "PASS_P12"))
    if not (dominio and chiave and password):
        print("ERRORE: mancano il dominio, la chiave del login o la password del certificato: non scrivo le impostazioni.")
        return 1
    attuali = {}
    if os.path.exists(file):
        try:
            with open(file, encoding="utf-8") as f:
                attuali = json.load(f)
        except (OSError, ValueError):
            attuali = None
        if not isinstance(attuali, dict):
            print("ERRORE: il file delle impostazioni del portale non si legge: non lo tocco. Va guardato a mano: " + file)
            return 1
    # il nome della pagina del portale, se e' stato cambiato dalla console: deve finire con il dominio
    pagina = os.environ.get("PAGINA", "")
    if not (pagina.endswith("." + dominio) and re.match(r"^[a-z][a-z0-9-]{0,38}[a-z0-9]$", pagina[:-len(dominio) - 1])):
        pagina = ""
    nuove = dict(attuali, **sempre(dominio, chiave, password, pagina))
    if not str(nuove.get("PORTAL_AUTH_REQUIRED_GROUP") or "").strip():
        nuove["PORTAL_AUTH_REQUIRED_GROUP"] = GRUPPO_AMMINISTRATORI
    # la posta: il segno di quella messa dallo stack sta fuori dalla cartella del portale
    file_del_segno = os.environ.get("SEGNO_POSTA", "")
    segno = None
    if file_del_segno and os.path.exists(file_del_segno):
        try:
            with open(file_del_segno, encoding="utf-8") as f:
                segno = json.load(f)
        except (OSError, ValueError):
            segno = None
    nuove, segno_nuovo, com_e = con_la_posta(nuove, posta_dello_stack(os.environ), segno)
    if file_del_segno:
        try:
            if segno_nuovo is None:
                if os.path.exists(file_del_segno):
                    os.unlink(file_del_segno)
            elif segno_nuovo != segno:
                con = os.open(file_del_segno + ".takit", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(con, "w", encoding="utf-8") as f:
                    json.dump(segno_nuovo, f)
                os.replace(file_del_segno + ".takit", file_del_segno)
        except OSError as e:
            print(f"ERRORE: non riesco a tenere il segno della posta del portale: {e.strerror}")
            return 1
    print("POSTA " + com_e)
    if nuove == attuali:
        return 0
    # scritto accanto e poi messo al posto dell'altro, come fa TAK Portal: non resta mai un file a meta'
    provvisorio = file + ".takit"
    try:
        con = os.open(provvisorio, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(con, "w", encoding="utf-8") as f:
            json.dump(nuove, f, indent=2, ensure_ascii=False)
        os.replace(provvisorio, file)
    except OSError as e:
        print(f"ERRORE: non riesco a scrivere le impostazioni del portale: {e.strerror}")
        return 1
    print("cambiate")
    return 0


if __name__ == "__main__":
    sys.exit(main())
