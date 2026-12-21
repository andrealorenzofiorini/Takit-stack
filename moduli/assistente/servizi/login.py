#!/usr/bin/env python3
"""Il connettore per Claude e il login unico: crea in Authentik il fornitore OpenID e l'applicazione con cui il
connettore fa entrare gli amministratori, e scrive per il connettore il file con i suoi codici. Lo lanciano
servizi/installa.sh (collega) e servizi/togli.sh (scollega), da amministratore del server.

Che cosa crea (o rimette a posto, rilanciandolo):
  - il fornitore OpenID "takit: connettore per Claude", riservato, con un solo indirizzo di ritorno
    (https://<pagina del connettore>/callback), PKCE, rinnovo dei gettoni (offline_access);
  - l'applicazione "takit-assistente", nascosta dalla pagina iniziale del login, legata al gruppo degli
    amministratori ("authentik Admins"): chi non ne fa parte non passa nemmeno dal login;
  - <lavoro>/assistente/login.json, che legge solo il connettore (root:takit-assistente, 0640): indirizzi del login,
    identificativo e segreto del fornitore, gruppi ammessi. Non va mai su uno schermo.

Uso:  login.py collega  --impianto FILE --base https://mcp.<dominio>
      login.py scollega --impianto FILE
"""
import argparse
import grp
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import List, Optional

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "..", "..", "strumenti"))
import impianto as attrezzi  # noqa: E402
import motore  # noqa: E402

# Solo per le prove: Authentik a un altro indirizzo, e un altro gruppo per il file dei codici.
AK_URL = "http://" + os.environ.get("TAKIT_PROVA_AUTHENTIK", "127.0.0.1:9000")
GRUPPO_DEL_SERVIZIO = os.environ.get("TAKIT_PROVA_GRUPPO", "takit-assistente")

SLUG = "takit-assistente"
NOME = "takit: connettore per Claude"
GRUPPO_AMMINISTRATORI = motore.GRUPPO_AMMINISTRATORI
AMBITI = ("openid", "profile", "email", "offline_access")


class Errore(Exception):
    pass


class ErroreAK(Errore):
    def __init__(self, codice: int, messaggio: str):
        super().__init__(messaggio)
        self.codice = codice


class Authentik:
    def __init__(self, url: str, token: str):
        self.url, self.token = url, token
        self._apri = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def chiama(self, metodo: str, percorso: str, corpo=None):
        dati = json.dumps(corpo).encode() if corpo is not None else None
        rq = urllib.request.Request(f"{self.url}/api/v3/{percorso}", data=dati, method=metodo, headers={
            "Authorization": f"Bearer {self.token}", "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with self._apri.open(rq, timeout=30) as r:
                testo = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            testo = e.read(600).decode("utf-8", "replace")
            raise ErroreAK(e.code, f"il login risponde {e.code} a {metodo} {percorso.split('?')[0]}: {testo[:300]}")
        except (urllib.error.URLError, OSError) as e:
            raise Errore(f"il login (Authentik) non risponde su questo server ({e})")
        return json.loads(testo) if testo.strip() else None

    def tutti(self, percorso: str) -> List[dict]:
        sep = "&" if "?" in percorso else "?"
        risultati, pagina = [], 1
        while pagina < 50:
            d = self.chiama("GET", f"{percorso}{sep}page_size=100&page={pagina}") or {}
            risultati += d.get("results", [])
            if not (d.get("pagination") or {}).get("next"):
                break
            pagina += 1
        return risultati

    def flussi(self):
        aut = self.tutti("flows/instances/?designation=authorization&ordering=slug")
        inv = self.tutti("flows/instances/?designation=invalidation&ordering=slug")
        # la conferma la chiede il connettore, con il nome del programma che si collega: qui il flusso senza conferma
        a = next((f["pk"] for f in aut if "implicit" in f.get("slug", "")), aut[0]["pk"] if aut else None)
        i = next((f["pk"] for f in inv if "provider" not in f.get("slug", "")), inv[0]["pk"] if inv else None)
        if not a or not i:
            raise Errore("il login non ha i flussi di autorizzazione e di uscita predefiniti")
        return a, i

    def chiave_firma(self) -> Optional[str]:
        certi = self.tutti("crypto/certificatekeypairs/?has_key=true&ordering=name")
        scelta = next((c for c in certi if "authentik" in (c.get("name") or "").lower()), certi[0] if certi else None)
        return scelta["pk"] if scelta else None

    def ambiti(self) -> List[str]:
        mappe = self.tutti("propertymappings/provider/scope/?ordering=scope_name")
        mappe.sort(key=lambda m: 0 if str(m.get("managed") or "").startswith("goauthentik.io/") else 1)
        trovati = {}
        for m in mappe:
            if m.get("scope_name") in AMBITI and m["scope_name"] not in trovati:
                trovati[m["scope_name"]] = m["pk"]
        mancanti = [a for a in AMBITI if a not in trovati]
        if mancanti:
            raise Errore(f"nel login mancano gli ambiti {', '.join(mancanti)}")
        return [trovati[a] for a in AMBITI]

    def trova_provider(self) -> Optional[dict]:
        for p in self.tutti(f"providers/oauth2/?search={urllib.parse.quote(NOME)}"):
            if p.get("name") == NOME:
                return self.chiama("GET", f"providers/oauth2/{p['pk']}/")
        return None

    def provider(self, ritorno: str) -> dict:
        a, i = self.flussi()
        dati = {"authorization_flow": a, "invalidation_flow": i, "client_type": "confidential",
                "redirect_uris": [{"matching_mode": "strict", "url": ritorno}],
                "grant_types": ["authorization_code", "refresh_token"],
                "property_mappings": self.ambiti(), "sub_mode": "hashed_user_id",
                "include_claims_in_id_token": True, "access_token_validity": "minutes=10",
                "refresh_token_validity": "days=30"}
        chiave = self.chiave_firma()
        if chiave:
            dati["signing_key"] = chiave
        esistente = self.trova_provider()
        if esistente:
            self.chiama("PATCH", f"providers/oauth2/{esistente['pk']}/", dati)
            return self.chiama("GET", f"providers/oauth2/{esistente['pk']}/")
        nuovo = self.chiama("POST", "providers/oauth2/", dict(dati, name=NOME))
        return self.chiama("GET", f"providers/oauth2/{nuovo['pk']}/")

    def applicazione(self, provider: int) -> dict:
        # "blank://blank": l'applicazione non compare nella pagina iniziale del login (non si apre da li')
        dati = {"name": "Claude (connettore)", "slug": SLUG, "provider": provider, "meta_launch_url": "blank://blank",
                "meta_publisher": "takit-stack", "meta_description": "Connettore per Claude, in sola lettura"}
        try:
            self.chiama("GET", f"core/applications/{SLUG}/")
        except ErroreAK as e:
            if e.codice != 404:
                raise
            return self.chiama("POST", "core/applications/", dati)
        return self.chiama("PATCH", f"core/applications/{SLUG}/", {k: v for k, v in dati.items() if k != "slug"})

    def solo_amministratori(self, app_pk: str) -> None:
        gruppo = next((g for g in self.tutti(f"core/groups/?search={urllib.parse.quote(GRUPPO_AMMINISTRATORI)}")
                       if g.get("name") == GRUPPO_AMMINISTRATORI), None)
        if gruppo is None:
            raise Errore(f"nel login manca il gruppo \"{GRUPPO_AMMINISTRATORI}\"")
        legami = self.tutti(f"policies/bindings/?target={app_pk}")
        if not any(str(b.get("group")) == str(gruppo["pk"]) for b in legami):
            self.chiama("POST", "policies/bindings/", {"target": app_pk, "group": gruppo["pk"], "order": 0,
                                                       "negate": False, "enabled": True, "timeout": 30})
        altri = [b for b in legami if str(b.get("group")) != str(gruppo["pk"])]
        if altri:
            print(f"  ! l'applicazione ha anche altri {len(altri)} legami, aggiunti manualmente nel login: invariati")

    def togli(self) -> None:
        try:
            self.chiama("DELETE", f"core/applications/{SLUG}/")
            print("  ✔ applicazione del connettore rimossa dal login")
        except ErroreAK as e:
            if e.codice != 404:
                raise
            print("  ✔ applicazione del connettore già assente dal login")
        p = self.trova_provider()
        if p:
            self.chiama("DELETE", f"providers/oauth2/{p['pk']}/")
            print("  ✔ fornitore OpenID del connettore rimosso: il suo segreto non è più valido")


def file_dei_codici(imp) -> str:
    return imp.p("assistente", "login.json")


def scrivi_i_codici(imp, dati: dict) -> None:
    """Il file dei codici: root lo scrive, il connettore (gruppo takit-assistente) lo legge."""
    percorso = file_dei_codici(imp)
    try:
        gid = grp.getgrnam(GRUPPO_DEL_SERVIZIO).gr_gid
    except KeyError:
        raise Errore(f"manca il gruppo di sistema {GRUPPO_DEL_SERVIZIO}")
    tmp = f"{percorso}.{os.getpid()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        if os.geteuid() == 0:
            os.fchown(fd, 0, gid)
        os.fchmod(fd, 0o640)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dati, f, ensure_ascii=False)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    os.replace(tmp, percorso)


def chiave_della_gestione(imp) -> str:
    chiave = attrezzi.leggi_segreti(imp).get("IDENTITA_TOKEN_GESTIONE", "")
    if not chiave:
        raise Errore("tra i segreti manca IDENTITA_TOKEN_GESTIONE: nella pagina del login premere "
                     "\"Aggiorna l'installazione\"")
    return chiave


def collega(imp, base: str) -> int:
    s = attrezzi.carica_stack(imp)
    pubblico = motore.indirizzo_del_login(s, imp)
    if not pubblico:
        raise Errore("in questo stack non c'è il modulo del login unico")
    if "identita" not in attrezzi.leggi_installati(imp):
        raise Errore("prima va installato il login unico (Authentik)")
    ak = Authentik(AK_URL, chiave_della_gestione(imp))
    p = ak.provider(base.rstrip("/") + "/callback")
    app = ak.applicazione(p["pk"])
    ak.solo_amministratori(app["pk"])
    if not p.get("client_id") or not p.get("client_secret"):
        raise Errore("il login non ha restituito identificativo e segreto del fornitore")
    radice = pubblico.rstrip("/") + "/application/o"
    scrivi_i_codici(imp, {"formato": 1, "autorizza": radice + "/authorize/", "gettone": radice + "/token/",
                          "utente": radice + "/userinfo/", "client_id": p["client_id"],
                          "client_secret": p["client_secret"], "gruppi": [GRUPPO_AMMINISTRATORI]})
    print(f"  ✔ login unico: fornitore e applicazione del connettore, riservati al gruppo \"{GRUPPO_AMMINISTRATORI}\"")
    return 0


def scollega(imp) -> int:
    try:
        chiave = chiave_della_gestione(imp)
    except Errore:
        chiave = ""
    if chiave:
        Authentik(AK_URL, chiave).togli()
    else:
        print("  ! chiave del login non disponibile: fornitore e applicazione del connettore restano nel login")
    try:
        os.unlink(file_dei_codici(imp))
    except OSError:
        pass
    return 0


def main(argomenti=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("comando", choices=("collega", "scollega"))
    a.add_argument("--impianto", required=True)
    a.add_argument("--base", default="")
    x = a.parse_args(argomenti)
    try:
        imp = attrezzi.leggi_impianto(x.impianto)
        if x.comando == "collega":
            if not x.base.startswith("https://") and not os.environ.get("TAKIT_PROVA_AUTHENTIK"):
                raise Errore("indirizzo del connettore non valido")
            return collega(imp, x.base)
        return scollega(imp)
    except (Errore, ValueError) as e:
        print(f"ERRORE: {e}.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
