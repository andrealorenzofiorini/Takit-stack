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

Uso: impostazioni.py FILE     con DOMINIO, CHIAVE_LOGIN e PASS_P12 nell'ambiente (e PAGINA, se c'e').
Scrive "cambiate" se ha cambiato qualcosa. Esce con 1 se non puo' scrivere.
Solo libreria standard di Python.
"""
import json
import os
import re
import sys

GRUPPO_AMMINISTRATORI = "authentik Admins"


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
