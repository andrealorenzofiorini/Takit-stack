#!/usr/bin/env python3
"""ICARO e il login dello stack: l'Hub di ICARO entra con il login unico (Authentik) come un'applicazione.

L'Hub e i client di ICARO sono di un altro gestore e girano altrove: lo stack tiene solo il collegamento. Che cosa
crea in Authentik (o rimette a posto, rilanciandolo):
  - il fornitore OpenID "ICARO" e l'applicazione "icaro", con l'icona di ICARO presa dall'Hub;
  - la regola "Allow ICARO": entra chi entra nel TAK Server (ha almeno un canale, cioe' un gruppo tak_) e chi
    amministra TAK Portal. Vale da sola anche per le agenzie create in futuro;
  - la mappa "ICARO: ruoli di TAK Portal" (ambito "icaro"): dice a ICARO chi amministra TAK Portal, con due segni
    fissi che valgono anche per le agenzie future, e gli passa tutti gli attributi che TAK Portal ha scritto
    sull'utente (agenzia, numero radio, ruolo, telefono...), nel campo "tak_portal".
Non crea gruppi: usa quelli di TAK Portal. Amministratore globale di TAK Portal -> admin di ICARO, amministratore di
agenzia (gruppi authentik-...-AgencyAdmin) -> superuser, tutti gli altri -> il ruolo scelto (predefinito user).

I codici per l'Hub (indirizzo del login, identificativo e segreto, ruoli) non finiscono mai in un risultato della
console: si scaricano una volta sola (TAKIT_CONSEGNA). Il segreto sta solo in Authentik.

Uso (lo lanciano i pulsanti della pagina ICARO; i campi arrivano da standard input, uno per riga):
  icaro.py collega   --impianto FILE    indirizzo dell'Hub, ruolo degli utenti: crea o aggiorna, prepara i codici
  icaro.py codici    --impianto FILE    prepara di nuovo i codici per l'Hub
  icaro.py segreto   --impianto FILE    cambia il segreto e prepara i codici nuovi
  icaro.py verifica  --impianto FILE    l'Hub usa il login di questo server? (chiede all'Hub com'e' impostato)
  icaro.py confronta --impianto FILE    nomi utente di ICARO separati da virgole: ci sono anche qui?
  icaro.py scollega  --impianto FILE    toglie applicazione, icona, regola e mappa (i gruppi restano)
  icaro.py stato     --impianto FILE    il controllo del modulo: il collegamento c'e' ancora?

Preso da collega-icaro.sh 1.6.0 di Takit-admin (stesso autore, GPL-3.0), provato il 15-16/11/2026 sull'Authentik vero
del server takit; qui legge l'impianto dello stack invece della configurazione di infra-TAK, e i codici si scaricano.
"""
import argparse
import datetime
import json
import os
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import List, Optional, Tuple

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "..", "..", "strumenti"))
import impianto as attrezzi  # noqa: E402
import motore  # noqa: E402

# Solo per le prove: Authentik a un altro indirizzo, niente richieste verso internet.
AK_URL = "http://" + os.environ.get("TAKIT_PROVA_AUTHENTIK", "127.0.0.1:9000")
SENZA_INTERNET = bool(os.environ.get("TAKIT_PROVA_SENZA_INTERNET"))

SLUG = "icaro"
NOME = "ICARO"
POLITICA = "Allow ICARO"
MAPPA = "ICARO: ruoli di TAK Portal"
AMBITO_RUOLI = "icaro"
# Nomi che la mappa aggiunge all'elenco dei gruppi mandato a ICARO. Non sono gruppi di Authentik: servono perche'
# ICARO riconosce i gruppi solo per nome esatto, e le agenzie future hanno nomi nuovi.
SEGNO_ADMIN_GLOBALE = "takit-global-admin"
SEGNO_ADMIN_AGENZIA = "takit-agency-admin"
CAMPO_ATTRIBUTI = "tak_portal"     # il campo con cui ICARO riceve gli attributi che TAK Portal scrive sull'utente
PREFISSO_CANALI = "tak_"           # come il groupprefix del TAK Server: questi gruppi sono i canali
PREFISSO_RUOLI_TAK = "tak_ROLE_"   # gruppi di servizio di infra-TAK, non di agenzia: non fanno entrare
GRUPPO_ADMIN_PREDEFINITO = "authentik Admins"   # PORTAL_AUTH_REQUIRED_GROUP come lo scrive lo stack se e' vuoto
RUOLO_ADMIN_GLOBALE = "admin"
RUOLO_ADMIN_AGENZIA = "superuser"
AGENZIA_RE = re.compile(r"^authentik-.+-agencyadmin$", re.I)
AMBITI = ("openid", "profile", "email", "offline_access")
FILE_ENV_HUB = "/home/pi/icaro-server/data/oidc-icaro.env"
ICONA = "/img/icaro-app-icon-192.png"
AVVIO = "/api/auth/oidc/start"
RITORNO = "/api/auth/oidc/callback"
RE_NOME_UTENTE = re.compile(r"^[A-Za-z0-9._@-]{1,80}$")


class Errore(Exception):
    pass


class ErroreAK(Errore):
    def __init__(self, codice: int, messaggio: str):
        super().__init__(messaggio)
        self.codice = codice


AVVISI: List[str] = []      # ripetuti alla fine, nella parte "In breve"


def ok(testo: str) -> None:
    print(f"  ✔ {testo}", flush=True)


def avviso(testo: str) -> None:
    print(f"  ! {testo}", flush=True)
    AVVISI.append(testo)


def passo(testo: str) -> None:
    print(f"\n== {testo}", flush=True)


def in_breve(*righe: str) -> None:
    print("\n== In breve")
    for r in righe:
        print(r)
    for a in AVVISI:
        print(f"! {a[:1].upper()}{a[1:]}")


def pulisci(nome: str) -> str:
    """Il nome utente come lo salva ICARO (auth/oidc.py, username_from_claims)."""
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in nome.strip())[:80].lower()


# --------------------------------------------------------------------------------------------------------------------
# Lo stack

def admin_di_tak_portal(imp) -> Tuple[List[str], str]:
    """I gruppi che in TAK Portal fanno l'amministratore globale (in minuscolo) e da dove li ho letti."""
    impostazioni = attrezzi.leggi_json(os.path.join(imp.dati, "portale", "dati", "settings.json"))
    valore = str((impostazioni or {}).get("PORTAL_AUTH_REQUIRED_GROUP") or "") if isinstance(impostazioni, dict) else ""
    gruppi = [g.strip().lower() for g in valore.split(",") if g.strip()]
    if gruppi:
        return gruppi, "impostazioni di TAK Portal"
    return [GRUPPO_ADMIN_PREDEFINITO.lower()], "valore che lo stack scrive in TAK Portal"


def login_pubblico(imp) -> str:
    s = attrezzi.carica_stack(imp)
    indirizzo = motore.indirizzo_del_login(s, imp)
    if not indirizzo:
        raise Errore("in questo stack non trovo il modulo del login unico")
    return indirizzo


def controlla_i_moduli(imp) -> None:
    installati = attrezzi.leggi_installati(imp)
    mancano = [n for mid, n in (("identita", "il login unico (Authentik)"), ("portale", "TAK Portal")) if mid not in installati]
    if mancano:
        raise Errore("prima vanno installati " + " e ".join(mancano) + ": ICARO usa gli utenti e i gruppi di TAK Portal")


def chiave_della_gestione(imp) -> str:
    chiave = attrezzi.leggi_segreti(imp).get("IDENTITA_TOKEN_GESTIONE", "")
    if not chiave:
        raise Errore("tra i segreti manca IDENTITA_TOKEN_GESTIONE, la chiave con cui lo stack gestisce il login: "
                     "nella pagina del login premi \"Aggiorna l'installazione\"")
    return chiave


def scrivi_la_voce(percorso: str, voce: Optional[dict]) -> None:
    """Scrive (o toglie) la voce "icaro" del file dell'impianto, solo dopo aver controllato che il file nuovo si legge."""
    with open(percorso, encoding="utf-8") as f:
        dati = json.load(f)
    if voce is None:
        dati.pop("icaro", None)
    else:
        dati["icaro"] = voce
    prova = f"{percorso}.prova-{os.getpid()}.json"
    attrezzi.scrivi(prova, json.dumps(dati, ensure_ascii=False, indent=2) + "\n", 0o600)
    try:
        attrezzi.leggi_impianto(prova)
    finally:
        attrezzi.togli(prova)
    attrezzi.riscrivi(percorso, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")


# --------------------------------------------------------------------------------------------------------------------
# Le regole scritte in Authentik

LEGGI_GRUPPI = (
    "try:\n"
    "    nomi = [g.name for g in request.user.all_groups()]\n"
    "except Exception:\n"
    "    nomi = [g.name for g in request.user.ak_groups.all()]\n"
)


def espressione_politica(globali: List[str]) -> str:
    return ("# Scritta dallo stack takit (modulo ICARO). In ICARO entra chi entra nel TAK Server (almeno un gruppo\n"
            "# tak_) e chi amministra TAK Portal. Vale da sola anche per le agenzie create in futuro.\n"
            f"globali = {json.dumps(sorted(globali), ensure_ascii=False)}\n"
            + LEGGI_GRUPPI +
            "for n in nomi:\n"
            "    m = n.lower()\n"
            f"    if n.startswith({PREFISSO_CANALI!r}) and not n.startswith({PREFISSO_RUOLI_TAK!r}):\n"
            "        return True\n"
            "    if m in globali or (m.startswith('authentik-') and m.endswith('-agencyadmin')):\n"
            "        return True\n"
            "return False\n")


def espressione_mappa(globali: List[str]) -> str:
    return ("# Scritta dallo stack takit (modulo ICARO). Manda a ICARO i gruppi dell'utente e in piu' un segno fisso per\n"
            "# chi amministra TAK Portal, cosi' ICARO riconosce anche gli amministratori delle agenzie future.\n"
            f"globali = {json.dumps(sorted(globali), ensure_ascii=False)}\n"
            + LEGGI_GRUPPI +
            "segni = set()\n"
            "for n in nomi:\n"
            "    m = n.lower()\n"
            "    if m in globali:\n"
            f"        segni.add({SEGNO_ADMIN_GLOBALE!r})\n"
            "    elif m.startswith('authentik-') and m.endswith('-agencyadmin'):\n"
            f"        segni.add({SEGNO_ADMIN_AGENZIA!r})\n"
            "dati = {'groups': nomi + sorted(segni)}\n"
            "# Tutti gli attributi che TAK Portal ha scritto sull'utente, compresi quelli che aggiungera' in\n"
            "# futuro; restano fuori solo le impostazioni interne di Authentik.\n"
            "try:\n"
            "    attributi = {str(k): v for k, v in (request.user.attributes or {}).items()\n"
            "                 if not str(k).startswith('goauthentik.io/')}\n"
            f"    dati[{CAMPO_ATTRIBUTI!r}] = dict(attributi, username=request.user.username, name=request.user.name)\n"
            "except Exception:\n"
            "    pass\n"
            "return dati\n")


# --------------------------------------------------------------------------------------------------------------------
# Authentik

class Authentik:
    def __init__(self, url: str, token: str):
        self.url = url
        self.token = token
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
            raise Errore(f"il login (Authentik) non risponde su questo server ({e}): è acceso?")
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

    def flussi(self) -> Tuple[str, str]:
        aut = self.tutti("flows/instances/?designation=authorization&ordering=slug")
        inv = self.tutti("flows/instances/?designation=invalidation&ordering=slug")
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
        # prima le mappe di Authentik, poi le altre con lo stesso nome
        mappe.sort(key=lambda m: 0 if str(m.get("managed") or "").startswith("goauthentik.io/") else 1)
        trovati = {}
        for m in mappe:
            nome = m.get("scope_name")
            if nome in AMBITI and nome not in trovati:
                trovati[nome] = m["pk"]
        mancanti = [a for a in AMBITI if a not in trovati]
        if any(a in mancanti for a in ("openid", "profile", "email")):
            raise Errore(f"nel login mancano gli ambiti {', '.join(mancanti)}")
        if "offline_access" in mancanti:
            avviso("manca l'ambito offline_access: il rinnovo con Face ID sull'iPad non funzionerà")
        return [trovati[a] for a in AMBITI if a in trovati]

    def mappa(self, espressione: str) -> str:
        dati = {"name": MAPPA, "scope_name": AMBITO_RUOLI, "expression": espressione,
                "description": "Ruolo in ICARO e attributi dell'utente (da TAK Portal)"}
        for m in self.tutti(f"propertymappings/provider/scope/?search={urllib.parse.quote(MAPPA)}"):
            if m.get("name") == MAPPA:
                if any(m.get(k) != v for k, v in dati.items()):
                    self.chiama("PATCH", f"propertymappings/provider/scope/{m['pk']}/", dati)
                return m["pk"]
        return self.chiama("POST", "propertymappings/provider/scope/", dati)["pk"]

    def gruppi(self) -> dict:
        return {g.get("name", ""): g["pk"] for g in self.tutti("core/groups/?include_users=false") if g.get("name")}

    def trova_provider(self) -> Optional[dict]:
        for p in self.tutti(f"providers/oauth2/?search={urllib.parse.quote(NOME)}"):
            if p.get("name") == NOME:
                return self.chiama("GET", f"providers/oauth2/{p['pk']}/")
        return None

    def provider(self, callback: str, flussi: Tuple[str, str], chiave: Optional[str], ambiti: List[str]) -> dict:
        dati = {"authorization_flow": flussi[0], "invalidation_flow": flussi[1], "client_type": "confidential",
                "redirect_uris": [{"matching_mode": "strict", "url": callback}],
                # Authentik 2026: senza grant_types espliciti l'autorizzazione fallisce (invalid_request)
                "grant_types": ["authorization_code", "refresh_token"],
                "property_mappings": ambiti, "sub_mode": "hashed_user_id",
                "include_claims_in_id_token": True, "refresh_token_validity": "days=30"}
        if chiave:
            dati["signing_key"] = chiave
        esistente = self.trova_provider()
        if esistente:
            self.chiama("PATCH", f"providers/oauth2/{esistente['pk']}/", dati)
            return self.chiama("GET", f"providers/oauth2/{esistente['pk']}/")
        nuovo = self.chiama("POST", "providers/oauth2/", dict(dati, name=NOME))
        return self.chiama("GET", f"providers/oauth2/{nuovo['pk']}/")

    def applicazione(self, provider: int, avvio: str, icona: str) -> dict:
        dati = {"name": NOME, "slug": SLUG, "provider": provider, "meta_launch_url": avvio, "open_in_new_tab": True,
                "meta_publisher": "ICARO", "meta_description": "Cartografia, meteo e pianificazione per gli interventi"}
        try:
            app = self.chiama("GET", f"core/applications/{SLUG}/")
        except ErroreAK as e:
            if e.codice != 404:
                raise
            app = self.chiama("POST", "core/applications/", dati)
        else:
            app = self.chiama("PATCH", f"core/applications/{SLUG}/", {k: v for k, v in dati.items() if k != "slug"})
        if icona not in str(app.get("meta_icon") or "") + str(app.get("meta_icon_url") or ""):
            self._icona(icona)
        return app

    def _icona(self, url: str) -> None:
        # Authentik 2025.12+: meta_icon accetta un indirizzo; prima si passava da set_icon_url
        try:
            app = self.chiama("PATCH", f"core/applications/{SLUG}/", {"meta_icon": url})
            if url in str(app.get("meta_icon") or "") + str(app.get("meta_icon_url") or ""):
                return
        except ErroreAK:
            pass
        try:
            self.chiama("POST", f"core/applications/{SLUG}/set_icon_url/", {"url": url})
        except Errore as e:
            avviso(f"icona non impostata ({e}): nella pagina iniziale del login resta l'iniziale del nome")

    def politica(self, espressione: str) -> str:
        for p in self.tutti(f"policies/expression/?search={urllib.parse.quote(POLITICA)}"):
            if p.get("name") == POLITICA:
                if p.get("expression") != espressione:
                    self.chiama("PATCH", f"policies/expression/{p['pk']}/", {"expression": espressione})
                return p["pk"]
        return self.chiama("POST", "policies/expression/", {"name": POLITICA, "expression": espressione,
                                                            "execution_logging": False})["pk"]

    def lega(self, app_pk: str, politica_pk: str) -> None:
        legami = self.tutti(f"policies/bindings/?target={app_pk}")
        altri = [b for b in legami if str(b.get("policy")) != str(politica_pk)]
        if not any(str(b.get("policy")) == str(politica_pk) for b in legami):
            self.chiama("POST", "policies/bindings/", {"target": app_pk, "policy": politica_pk, "order": 0,
                                                       "negate": False, "enabled": True, "timeout": 30})
        if altri:
            avviso(f"l'applicazione ha anche altri {len(altri)} legami (messi a mano nel login): li lascio come sono")

    def utente(self, nome: str) -> Optional[dict]:
        cercato = pulisci(nome)
        for u in self.tutti(f"core/users/?search={urllib.parse.quote(nome.strip())}"):
            if pulisci(u.get("username") or "") == cercato:
                return u
        return None

    def nuovo_segreto(self, provider_pk: int) -> None:
        self.chiama("PATCH", f"providers/oauth2/{provider_pk}/", {"client_secret": secrets.token_hex(64)})

    def togli(self) -> None:
        try:
            self.chiama("DELETE", f"core/applications/{SLUG}/")
            ok("applicazione 'icaro' tolta (e con lei l'icona)")
        except ErroreAK as e:
            if e.codice != 404:
                raise
            ok("applicazione 'icaro' già assente")
        p = self.trova_provider()
        if p:
            self.chiama("DELETE", f"providers/oauth2/{p['pk']}/")
            ok("fornitore 'ICARO' tolto: il segreto non vale più")
        for pol in self.tutti(f"policies/expression/?search={urllib.parse.quote(POLITICA)}"):
            if pol.get("name") == POLITICA:
                self.chiama("DELETE", f"policies/expression/{pol['pk']}/")
                ok(f"regola '{POLITICA}' tolta")
        for m in self.tutti(f"propertymappings/provider/scope/?search={urllib.parse.quote(MAPPA)}"):
            if m.get("name") == MAPPA:
                self.chiama("DELETE", f"propertymappings/provider/scope/{m['pk']}/")
                ok(f"mappa '{MAPPA}' tolta")


# --------------------------------------------------------------------------------------------------------------------
# Controlli da internet (non nelle prove)

def scarica(url: str, limite: int = 200000) -> Tuple[int, bytes]:
    rq = urllib.request.Request(url, headers={"User-Agent": "takit-stack-icaro"})
    try:
        with urllib.request.urlopen(rq, timeout=20) as r:
            return r.status, r.read(limite)
    except urllib.error.HTTPError as e:
        return e.code, b""


def controlla_da_fuori(issuer: str, icona: str) -> None:
    if SENZA_INTERNET:
        ok("(prova: controlli da internet saltati)")
        return
    try:
        stato, corpo = scarica(issuer + ".well-known/openid-configuration")
        letto = json.loads(corpo.decode() or "{}").get("issuer", "") if stato == 200 else ""
        if letto.rstrip("/") == issuer.rstrip("/"):
            ok(f"da internet il login risponde come {issuer}")
        else:
            avviso(f"da internet {issuer} risponde {stato} {letto!r}: l'Hub non riuscirebbe a entrare")
    except Exception as e:  # noqa: BLE001 - rete, certificato, risposta strana
        avviso(f"non riesco a leggere {issuer} da internet ({str(e)[:120]})")
    try:
        stato, corpo = scarica(icona)
        if stato == 200 and corpo[:8] == b"\x89PNG\r\n\x1a\n":
            ok("l'icona si scarica dall'Hub")
        else:
            avviso(f"l'icona {icona} non si scarica ({stato}): nella pagina iniziale del login resta l'iniziale del nome")
    except Exception as e:  # noqa: BLE001
        avviso(f"l'icona {icona} non si scarica ({str(e)[:120]})")


# --------------------------------------------------------------------------------------------------------------------
# I codici per l'Hub

def mappa_ruoli(ak: Authentik, imp) -> Tuple[List[Tuple[str, str]], List[str], str]:
    """(nome mandato dal login -> ruolo di ICARO, gruppi di TAK Portal che non esistono nel login, da dove li ho letti).
    Prima i gruppi che esistono oggi, per nome; in fondo i due segni fissi della mappa, che valgono anche per le
    agenzie future. I due modi dicono la stessa cosa: se uno manca, l'altro basta."""
    presenti = ak.gruppi()
    per_minuscolo = {n.lower(): n for n in presenti}
    globali, fonte = admin_di_tak_portal(imp)
    mappa = [(per_minuscolo[g], RUOLO_ADMIN_GLOBALE) for g in globali if g in per_minuscolo]
    mancanti = [g for g in globali if g not in per_minuscolo]
    gia = {g for g, _ in mappa}
    mappa += [(n, RUOLO_ADMIN_AGENZIA) for n in sorted(presenti) if AGENZIA_RE.match(n) and n not in gia]
    strani = [g for g, _ in mappa if "," in g or ":" in g]      # ICARO separa le voci con la virgola e i due punti
    for g in strani:
        avviso(f"il gruppo '{g}' ha una virgola o i due punti nel nome: ICARO non lo può leggere, lo salto")
    mappa = [(g, r) for g, r in mappa if g not in strani]
    mappa += [(SEGNO_ADMIN_GLOBALE, RUOLO_ADMIN_GLOBALE), (SEGNO_ADMIN_AGENZIA, RUOLO_ADMIN_AGENZIA)]
    return mappa, mancanti, fonte


def righe_hub(issuer: str, provider: dict, hub: str, mappa: List[Tuple[str, str]], ruolo_utenti: str, dominio: str) -> str:
    ruoli = ",".join(f"{g}:{r}" for g, r in mappa)
    return "\n".join([
        f"# ICARO: login con il login unico di {dominio} (stack takit, {datetime.date.today().isoformat()})",
        f"# Prende il posto di tutte le righe ICARO_OIDC_* in {FILE_ENV_HUB}, poi: sudo systemctl restart icaro",
        "# Contiene un segreto: passalo solo in un messaggio privato e cancellalo dopo l'uso.",
        f"ICARO_OIDC_ISSUER={issuer}",
        f"ICARO_OIDC_CLIENT_ID={provider.get('client_id', '')}",
        f"ICARO_OIDC_CLIENT_SECRET={provider.get('client_secret', '')}",
        f"ICARO_OIDC_REDIRECT_URI={hub}{RITORNO}",
        f"ICARO_OIDC_SCOPES=openid profile email offline_access {AMBITO_RUOLI}",
        f"ICARO_OIDC_DEFAULT_ROLE={ruolo_utenti}",
        # tra virgolette: i nomi dei gruppi del login possono avere spazi
        f'ICARO_OIDC_GROUP_ROLES="{ruoli}"',
        "ICARO_OIDC_APP_REDIRECT=icaro://oidc?ticket={ticket}",
        "ICARO_OIDC_WEB_SUCCESS=/",
    ]) + "\n"


def prepara_i_codici(testo: str) -> bool:
    """Lascia i codici da scaricare una volta sola, se la console lo chiede. Non li stampa mai: un risultato resta."""
    dove = os.environ.get("TAKIT_CONSEGNA", "")
    if not dove:
        return False
    attrezzi.scrivi(dove, testo, 0o600)
    return True


# --------------------------------------------------------------------------------------------------------------------
# Comandi

def leggi_campi(righe: List[str], quanti: int) -> List[str]:
    return [(righe + [""] * quanti)[i].strip() for i in range(quanti)]


def collega(percorso: str, imp, righe: List[str]) -> int:
    hub, ruolo = leggi_campi(righe, 2)
    hub = hub.rstrip("/")
    ruolo = (ruolo or "user").lower()
    if not attrezzi.RE_HUB.match(hub):
        raise Errore("l'indirizzo dell'Hub va scritto intero, come https://hub.esempio.org (senza niente dopo il nome)")
    if ruolo not in attrezzi.RUOLI_ICARO:
        raise Errore(f"il ruolo degli utenti deve essere uno tra {', '.join(attrezzi.RUOLI_ICARO)}")
    controlla_i_moduli(imp)
    ak = Authentik(AK_URL, chiave_della_gestione(imp))
    pubblico = login_pubblico(imp)

    passo("Pezzi del login già presenti")
    flussi, chiave, ambiti = ak.flussi(), ak.chiave_firma(), ak.ambiti()
    ok("flussi, chiave di firma e ambiti trovati")

    passo("Gruppi (quelli di TAK Portal, nessuno nuovo)")
    presenti = ak.gruppi()
    canali = sorted(n for n in presenti if n.startswith(PREFISSO_CANALI) and not n.startswith(PREFISSO_RUOLI_TAK))
    if canali:
        ok(f"entra chi ha almeno un canale (oggi: {', '.join(canali)}); in ICARO è {ruolo}")
    else:
        avviso("nel login non c'è ancora nessun canale (gruppo tak_): finché in TAK Portal non c'è un'agenzia con i suoi "
               "gruppi, in ICARO entrano solo gli amministratori")
    ok("i gruppi delle agenzie create in futuro entrano da soli")
    mappa, mancanti, fonte = mappa_ruoli(ak, imp)
    globali = [g for g, r in mappa if r == RUOLO_ADMIN_GLOBALE and g != SEGNO_ADMIN_GLOBALE]
    for g in mancanti:
        avviso(f"TAK Portal indica '{g}' come gruppo degli amministratori, ma nel login non c'è")
    if not globali:
        raise Errore(f"nel login non c'è nessun gruppo di amministratori di TAK Portal ({fonte}): ICARO resterebbe "
                     "senza amministratori")
    for g in globali:
        ok(f"'{g}': amministratori globali di TAK Portal ({fonte}), in ICARO sono {RUOLO_ADMIN_GLOBALE}")
    agenzia = [g for g, r in mappa if r == RUOLO_ADMIN_AGENZIA and g != SEGNO_ADMIN_AGENZIA]
    ok(f"amministratori di agenzia, in ICARO sono {RUOLO_ADMIN_AGENZIA}: {', '.join(agenzia)}" if agenzia else
       f"nessun amministratore di agenzia per ora; quando ci saranno, in ICARO saranno {RUOLO_ADMIN_AGENZIA}")
    globali_minuscolo = [g.lower() for g in globali]

    passo("Fornitore OpenID e applicazione")
    callback = hub + RITORNO
    prov = ak.provider(callback, flussi, chiave, ambiti + [ak.mappa(espressione_mappa(globali_minuscolo))])
    ok(f"mappa '{MAPPA}': dice a ICARO chi amministra TAK Portal e gli passa gli attributi dell'utente")
    ok(f"fornitore '{NOME}': ritorno solo verso {callback}")
    app = ak.applicazione(prov["pk"], hub + AVVIO, hub + ICONA)
    ok(f"applicazione '{SLUG}' con l'icona; dalla pagina iniziale del login apre {hub}{AVVIO}")

    passo("Chi può entrare")
    ak.lega(app["pk"], ak.politica(espressione_politica(globali_minuscolo)))
    ok(f"regola '{POLITICA}': chi ha un canale e chi amministra TAK Portal")

    scrivi_la_voce(percorso, {"hub": hub, "ruolo": ruolo})
    ok("collegamento annotato nell'impianto: ICARO è in uso su questo server")
    issuer = f"{pubblico}/application/o/{SLUG}/"
    passo("Controlli da internet")
    controlla_da_fuori(issuer, hub + ICONA)
    codici = prepara_i_codici(righe_hub(issuer, prov, hub, mappa, ruolo, imp.dominio))
    in_breve("✔ ICARO è collegato al login: l'icona è nella pagina iniziale ed entrano tutti gli utenti con almeno un "
             "canale, di tutte le agenzie, più chi amministra TAK Portal.",
             "✔ I codici per l'Hub sono pronti da scaricare. Vanno dati in privato a chi gestisce l'Hub: contengono il "
             "segreto con cui l'Hub entra nel login." if codici else
             "  I codici per l'Hub si scaricano con \"Codici per l'Hub di ICARO\".",
             "  Quando l'Hub li ha caricati: \"Controlla ICARO\".")
    return 0


def codici(imp, nuovo: bool = False) -> int:
    voce = imp.icaro
    if not voce:
        raise Errore("ICARO non è collegato a questo server: prima \"Collega ICARO\"")
    controlla_i_moduli(imp)
    ak = Authentik(AK_URL, chiave_della_gestione(imp))
    prov = ak.trova_provider()
    if not prov:
        raise Errore("nel login non c'è il fornitore ICARO (tolto a mano?): premi di nuovo \"Collega ICARO\"")
    if nuovo:
        passo("Segreto nuovo")
        ak.nuovo_segreto(prov["pk"])
        prov = ak.trova_provider() or prov
        ok("segreto cambiato nel login: quello di prima non vale più")
    issuer = f"{login_pubblico(imp)}/application/o/{SLUG}/"
    preparati = prepara_i_codici(righe_hub(issuer, prov, voce["hub"], mappa_ruoli(ak, imp)[0], voce["ruolo"], imp.dominio))
    if not preparati:
        raise Errore("questo comando lo lancia la console, che prepara il file da scaricare")
    in_breve("✔ Codici per l'Hub pronti da scaricare, per pochi minuti. Vanno dati in privato a chi gestisce l'Hub.",
             "! Finché l'Hub non carica questi codici, in ICARO non si entra con il login." if nuovo else
             "  Contengono il segreto con cui l'Hub entra nel login: dopo averli passati, cancella il file.")
    return 0


def verifica(imp) -> int:
    voce = imp.icaro
    if not voce:
        raise Errore("ICARO non è collegato a questo server: prima \"Collega ICARO\"")
    controlla_i_moduli(imp)
    ak = Authentik(AK_URL, chiave_della_gestione(imp))
    hub, atteso = voce["hub"], f"{login_pubblico(imp)}/application/o/{SLUG}/"
    passo("Nel login di questo server")
    prov = ak.trova_provider()
    esito = 0
    if prov:
        ok("fornitore ICARO presente")
    else:
        avviso("nel login non c'è il fornitore ICARO: premi di nuovo \"Collega ICARO\"")
        esito = 1
    passo("Da internet")
    controlla_da_fuori(atteso, hub + ICONA)
    passo("Sull'Hub di ICARO")
    if SENZA_INTERNET:
        ok("(prova: domanda all'Hub saltata)")
        in_breve("✔ Collegamento presente nel login." if esito == 0 else "! Il collegamento nel login è da rifare.")
        return esito
    stato, corpo = scarica(hub + "/api/auth/oidc/status")
    if stato != 200:
        in_breve(f"! L'Hub di ICARO non risponde (codice {stato}): è acceso e raggiungibile da internet?")
        return 1
    try:
        d = json.loads(corpo.decode() or "{}")
    except ValueError:
        d = {}
    if d.get("enabled"):
        ok("sull'Hub il login unico è acceso")
    else:
        avviso("sull'Hub il login unico è spento")
        esito = 1
    if str(d.get("issuer") or "").rstrip("/") == atteso.rstrip("/"):
        ok(f"l'Hub usa il login di questo server ({atteso})")
    else:
        avviso(f"l'Hub usa {d.get('issuer')!r}, non {atteso}: vanno caricati i codici")
        esito = 1
    if str(d.get("redirectUri") or "") == hub + RITORNO:
        ok("indirizzo di ritorno giusto")
    else:
        avviso(f"indirizzo di ritorno dell'Hub: {d.get('redirectUri')!r}, atteso {hub}{RITORNO}")
        esito = 1
    ambiti = d.get("scopes") or ""
    ambiti = ambiti.split() if isinstance(ambiti, str) else list(ambiti)
    if AMBITO_RUOLI in ambiti:
        ok(f"l'Hub chiede anche i ruoli (ambito '{AMBITO_RUOLI}')")
    else:
        avviso(f"l'Hub non chiede l'ambito '{AMBITO_RUOLI}': gli amministratori delle agenzie future entrerebbero come utenti")
        esito = 1
    attesi = sorted(g for g, _ in mappa_ruoli(ak, imp)[0])
    if sorted(d.get("groupRoleMap") or []) == attesi:
        ok(f"gruppi di TAK Portal riconosciuti dall'Hub: {', '.join(attesi)}")
    else:
        avviso(f"gruppi e ruoli dell'Hub: {d.get('groupRoleMap')}, attesi {attesi}: ripassa all'Hub i codici")
        esito = 1
    in_breve("✔ L'Hub di ICARO usa il login di questo server. Se i codici caricati sono giusti lo dice solo una prova "
             "vera: entra nel login e premi l'icona ICARO." if esito == 0 else
             "! L'Hub di ICARO non è ancora pronto per il login di questo server: il motivo è qui sopra.")
    return esito


def confronta(imp, righe: List[str]) -> int:
    nomi = [n for n in re.split(r"[,;\s]+", " ".join(righe)) if n]
    if not nomi or len(nomi) > 30 or not all(RE_NOME_UTENTE.match(n) for n in nomi):
        raise Errore("scrivi da 1 a 30 nomi utente di ICARO, separati da una virgola")
    controlla_i_moduli(imp)
    ak = Authentik(AK_URL, chiave_della_gestione(imp))
    passo("Nome in ICARO: c'è anche nel login di questo server?")
    uguali = 0
    for nome in nomi:
        u = ak.utente(nome)
        if not u:
            print(f"  {pulisci(nome)}: non c'è, nessun collegamento automatico")
            continue
        uguali += 1
        gruppi = ", ".join(sorted(g.get("name", "") for g in (u.get("groups_obj") or []))) or "nessun gruppo"
        attivo = "attivo" if u.get("is_active", True) else "DISATTIVATO"
        print(f"  {pulisci(nome)}: c'è '{u.get('name') or u.get('username')}' ({attivo}; {gruppi})")
    in_breve(f"  {uguali} nomi su {len(nomi)} ci sono anche qui. Al primo accesso con il login, un account di ICARO si lega "
             "a quello del login con lo stesso nome: va bene solo se è la stessa persona." if uguali else
             f"✔ Nessuno dei {len(nomi)} nomi c'è nel login: nessun account di ICARO verrà legato a uno del login.")
    return 0


def scollega(percorso: str, imp) -> int:
    ak = Authentik(AK_URL, chiave_della_gestione(imp))
    passo("Tolgo ICARO dal login")
    ak.togli()
    scrivi_la_voce(percorso, None)
    ok("tolto dall'impianto: ICARO non è più in uso su questo server")
    in_breve("✔ ICARO è scollegato: niente più icona, e con il login non si entra più in ICARO.",
             "  In ICARO si entra ancora con le sue password. I gruppi del login non sono stati toccati.")
    return 0


def stato(imp) -> int:
    """Il controllo del modulo: il collegamento nel login c'e' ancora?"""
    if not imp.icaro:
        print("ICARO non è collegato a questo server")
        return 1
    ak = Authentik(AK_URL, chiave_della_gestione(imp))
    if not ak.trova_provider():
        print("nel login manca il fornitore ICARO: premi \"Collega ICARO\"")
        return 1
    try:
        ak.chiama("GET", f"core/applications/{SLUG}/")
    except ErroreAK as e:
        if e.codice == 404:
            print("nel login manca l'applicazione ICARO: premi \"Collega ICARO\"")
            return 1
        raise
    print("ICARO collegato al login")
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="ICARO e il login dello stack.")
    ap.add_argument("comando", choices=("collega", "codici", "segreto", "verifica", "confronta", "scollega", "stato"))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = attrezzi.leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    righe = sys.stdin.read().split("\n") if a.comando in ("collega", "confronta") else []
    if a.comando != "stato":
        print("== ICARO")
    try:
        if a.comando == "collega":
            return collega(a.impianto, imp, righe)
        if a.comando in ("codici", "segreto"):
            return codici(imp, nuovo=a.comando == "segreto")
        if a.comando == "verifica":
            return verifica(imp)
        if a.comando == "confronta":
            return confronta(imp, righe)
        if a.comando == "scollega":
            return scollega(a.impianto, imp)
        return stato(imp)
    except Errore as e:
        if a.comando == "stato":
            print(str(e)[:200])
            return 1
        AVVISI.clear()
        testo = str(e)
        print(f"\n== In breve\nERRORE: {testo[:1].upper()}{testo[1:]}" + ("" if testo.endswith((".", "?", "!")) else "."))
        return 1


if __name__ == "__main__":
    sys.exit(main())
