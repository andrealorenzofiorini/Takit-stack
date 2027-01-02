#!/usr/bin/env python3
"""Il connettore per Claude (modulo "Assistente"): un server MCP in sola lettura sullo stato del server.

Gira sul server come utente takit-assistente, senza privilegi, dietro l'ingresso (sottodominio pubblico). Non usa
Docker e non legge i segreti dello stack. Che cosa vede:
  - lo stato che la console scrive per la sua pagina (<lavoro>/pubblico/stato.json), il giro della sorveglianza
    (<lavoro>/salute.json) e i risultati delle operazioni (<lavoro>/pubblico/esiti): sono gli stessi file, in sola
    lettura, che legge la pagina della console;
  - memoria, carico e disco del server, letti da /proc e dal disco;
  - i pulsanti dell'elenco moduli/assistente/pulsanti.json: il connettore lascia una richiesta in
    <lavoro>/assistente/richieste, e la console (da amministratore del server) la ricontrolla contro lo stesso elenco
    e la esegue come un pulsante premuto dalla pagina. Il risultato compare tra le operazioni della console, con il
    nome di chi ha chiesto preceduto da "claude.". I file che quei pulsanti producono (rapporto, diagnosi) la console
    li consegna in <lavoro>/assistente/consegne, che questo programma puo' solo leggere.

Chi entra: un amministratore dello stack (gruppo "authentik Admins" del login), con il login unico e il codice dal
telefono. Il connettore e' un server di autorizzazione OAuth 2.1 per Claude (registrazione dinamica, PKCE S256) che
rimanda la persona al login unico (Authentik), verifica che sia un amministratore, le chiede conferma e solo allora da'
a Claude un gettone suo. Ogni rinnovo del gettone ripassa dal login: un amministratore tolto dal gruppo, o un utente
disattivato, perde l'accesso al rinnovo successivo (al massimo un'ora). Ogni chiamata resta nel registro.

Solo libreria standard di Python.

Uso:  assistente.py servi --lavoro <cartella del lavoro della console> --stato <cartella sua> --radice <stack>
                         --base https://mcp.<dominio> [--porta 19580] [--dati <cartella dei dati>]

Cartelle: <stato> (/var/lib/takit-assistente) e' solo sua: registrazioni, impronte dei gettoni, registro.
<lavoro>/assistente/login.json (lo scrive servizi/login.py) e <lavoro>/assistente/consegne le legge soltanto;
<lavoro>/assistente/richieste e' l'unica cartella fuori dalla sua in cui scrive.
"""
import argparse
import base64
import datetime
import hashlib
import hmac
import html
import http.server
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

VERSIONE = "1.0.1"
# le versioni del protocollo MCP che questo server parla: la prima e' quella proposta se il client ne chiede un'altra
PROTOCOLLI = ("2025-11-25", "2025-06-18", "2025-03-26")
PORTA_PREDEFINITA = 19580

# Dove puo' tornare il browser dopo il login: le app di Claude (claude.ai sul web, Desktop, telefono) e Claude Code,
# che usa un indirizzo locale con una porta che cambia ogni volta (RFC 8252, documentazione dei connettori di Claude).
RITORNI_FISSI = ("https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback")
RE_RITORNO_LOCALE = re.compile(r"^http://(localhost|127\.0\.0\.1)(:[0-9]{1,5})?/callback$")
ORIGINI_AMMESSE = ("https://claude.ai", "https://claude.com")

DURATA_ACCESSO = 3600               # secondi: il gettone che Claude usa a ogni chiamata
DURATA_RINNOVO = 30 * 86400         # quello con cui lo rinnova: comunque non oltre il rinnovo del login
DURATA_CODICE = 120                 # il codice che Claude scambia con i gettoni, subito dopo il login
DURATA_ATTESA = 600                 # dal pulsante "Connetti" di Claude alla conferma sulla pagina
CLIENTI_MASSIMI = 500               # registrazioni senza un collegamento attivo: oltre, si dimenticano le piu' vecchie
REGISTRAZIONI_ALL_ORA = 300         # in tutto
REGISTRAZIONI_PER_INDIRIZZO = 20    # all'ora, dallo stesso indirizzo
CORPO_MASSIMO = 256 * 1024
TESTO_MASSIMO = 30000               # caratteri per risposta: il resto si chiede con "da"
ATTESA_PULSANTE = 45                # secondi che una chiamata aspetta il risultato di un pulsante
RIGHE_DEL_REGISTRO = 2000
GRUPPI_AMMINISTRATORI = ("authentik Admins",)
RE_UTENTE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@-]{0,55}$")
RE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
RE_LAVORO = re.compile(r"^[0-9a-f]{16}$")
RE_ESITO = re.compile(r"^[0-9]{15}-([0-9a-f]{16})\.json$")

try:
    from zoneinfo import ZoneInfo
    FUSO = ZoneInfo("Europe/Rome")
except Exception:                      # noqa: BLE001 - senza i fusi del sistema si usa l'ora del server
    FUSO = None


def ora(t) -> str:
    try:
        t = float(t)
    except (TypeError, ValueError):
        return ""
    if t <= 0:
        return ""
    return datetime.datetime.fromtimestamp(t, FUSO).strftime("%Y-%m-%d %H:%M:%S")


def impronta(testo: str) -> str:
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()


def leggi_json(percorso: str, massimo: int = 8 << 20):
    try:
        with open(percorso, "rb") as f:
            dati = f.read(massimo + 1)
        if len(dati) > massimo:
            return None
        return json.loads(dati.decode("utf-8"))
    except (OSError, ValueError):
        return None


def scrivi_privato(percorso: str, dati) -> None:
    tmp = f"{percorso}.{secrets.token_hex(4)}.tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(dati, f, ensure_ascii=False)
    os.replace(tmp, percorso)


def ritorno_ammesso(uri: str) -> bool:
    return uri in RITORNI_FISSI or bool(RE_RITORNO_LOCALE.match(uri))


def stesso_ritorno(registrato: str, chiesto: str) -> bool:
    """Un indirizzo di ritorno chiesto e' quello registrato. Per quelli locali di Claude Code la porta non conta
    (RFC 8252, 7.3): cambia a ogni sessione."""
    if registrato == chiesto:
        return True
    a, b = RE_RITORNO_LOCALE.match(registrato), RE_RITORNO_LOCALE.match(chiesto)
    return bool(a and b and a.group(1) == b.group(1))


def pkce_valido(verificatore: str, sfida: str) -> bool:
    if not (43 <= len(verificatore) <= 128) or not re.match(r"^[A-Za-z0-9._~-]+$", verificatore):
        return False
    calcolata = base64.urlsafe_b64encode(hashlib.sha256(verificatore.encode("ascii")).digest()).rstrip(b"=").decode()
    return hmac.compare_digest(calcolata, sfida)


# ---------------------------------------------------------------------------------------------------------------------
# Il login unico (Authentik): i suoi indirizzi e il fornitore OpenID del connettore, scritti da servizi/login.py

class ErroreLogin(Exception):
    def __init__(self, definitivo: bool, messaggio: str):
        super().__init__(messaggio)
        self.definitivo = definitivo   # True: il login ha detto di no; False: non ha risposto


class Login:
    def __init__(self, dati: dict):
        self.autorizza = str(dati["autorizza"])
        self.gettone = str(dati["gettone"])
        self.utente = str(dati["utente"])
        self.cliente = str(dati["client_id"])
        self.segreto = str(dati["client_secret"])
        self.gruppi = [str(g).lower() for g in (dati.get("gruppi") or GRUPPI_AMMINISTRATORI)]
        self._apri = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _chiama(self, rq: urllib.request.Request) -> dict:
        try:
            with self._apri.open(rq, timeout=10) as r:
                return json.loads(r.read(1 << 20).decode("utf-8"))
        except urllib.error.HTTPError as e:
            # 400/401/403: il login dice di no (codice scaduto, utente disattivato, rinnovo revocato)
            raise ErroreLogin(e.code in (400, 401, 403), f"il login risponde {e.code}")
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise ErroreLogin(False, f"il login non risponde ({e})")

    def _gettoni(self, campi: dict) -> dict:
        corpo = urllib.parse.urlencode(dict(campi, client_id=self.cliente, client_secret=self.segreto)).encode()
        return self._chiama(urllib.request.Request(self.gettone, data=corpo, method="POST", headers={
            "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}))

    def scambia(self, codice: str, ritorno: str, verificatore: str) -> dict:
        return self._gettoni({"grant_type": "authorization_code", "code": codice, "redirect_uri": ritorno,
                              "code_verifier": verificatore})

    def rinnova(self, rinnovo: str) -> dict:
        return self._gettoni({"grant_type": "refresh_token", "refresh_token": rinnovo})

    def chi_e(self, accesso: str) -> dict:
        return self._chiama(urllib.request.Request(self.utente, headers={
            "Authorization": f"Bearer {accesso}", "Accept": "application/json"}))

    def amministratore(self, info: dict) -> str:
        """Il nome dell'amministratore, oppure "" se chi e' entrato non lo e'."""
        nome = str(info.get("preferred_username") or "")
        gruppi = info.get("groups")
        if not RE_UTENTE.match(nome) or not isinstance(gruppi, list):
            return ""
        return nome if any(str(g).lower() in self.gruppi for g in gruppi) else ""


# ---------------------------------------------------------------------------------------------------------------------
# Quello che resta tra un riavvio e l'altro: le registrazioni di Claude e i gettoni (solo le impronte)

class Archivio:
    def __init__(self, cartella: str):
        self.file = os.path.join(cartella, "archivio.json")
        self.blocco = threading.Lock()
        d = leggi_json(self.file)
        d = d if isinstance(d, dict) else {}
        self.clienti: Dict[str, dict] = d.get("clienti") if isinstance(d.get("clienti"), dict) else {}
        self.gettoni: Dict[str, dict] = d.get("gettoni") if isinstance(d.get("gettoni"), dict) else {}
        self.registrazioni: List[Tuple[float, str]] = []     # quando, e da quale indirizzo

    def salva(self) -> None:
        adesso = time.time()
        self.gettoni = {k: v for k, v in self.gettoni.items() if isinstance(v, dict) and float(v.get("scade", 0)) > adesso}
        # (2.8.2) chi ha un collegamento attivo resta sempre: la registrazione e' aperta a tutti, e prima bastava
        # registrarne abbastanza per far dimenticare Claude, cioe' per scollegarlo
        collegati = {v.get("cliente") for v in self.gettoni.values()}
        liberi = [k for k in self.clienti if k not in collegati]
        if len(liberi) > CLIENTI_MASSIMI:
            liberi.sort(key=lambda k: float(self.clienti[k].get("usato") or self.clienti[k].get("creato") or 0))
            for k in liberi[:-CLIENTI_MASSIMI]:
                del self.clienti[k]
        scrivi_privato(self.file, {"formato": 1, "clienti": self.clienti, "gettoni": self.gettoni})

    def registra(self, ritorni: List[str], nome: str, da: str = "") -> Optional[dict]:
        with self.blocco:
            adesso = time.time()
            self.registrazioni = [x for x in self.registrazioni if adesso - x[0] < 3600]
            if (len(self.registrazioni) >= REGISTRAZIONI_ALL_ORA
                    or sum(1 for x in self.registrazioni if x[1] == da) >= REGISTRAZIONI_PER_INDIRIZZO):
                return None
            self.registrazioni.append((adesso, da))
            cliente = {"ritorni": ritorni, "nome": nome[:80], "creato": int(adesso)}
            cid = "takit-" + secrets.token_urlsafe(18)
            self.clienti[cid] = cliente
            self.salva()
            return dict(cliente, id=cid)

    def emetti(self, utente: str, cliente: str, rinnovo_login: str, famiglia: str = "",
               scadenza_rinnovo: float = 0) -> dict:
        """Una coppia di gettoni nuova. "famiglia" lega i rinnovi successivi allo stesso collegamento."""
        with self.blocco:
            adesso = time.time()
            accesso, rinnovo = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            famiglia = famiglia or secrets.token_hex(8)
            scade = scadenza_rinnovo or adesso + DURATA_RINNOVO
            self.gettoni[impronta(accesso)] = {"tipo": "accesso", "utente": utente, "cliente": cliente,
                                               "famiglia": famiglia, "scade": int(adesso + DURATA_ACCESSO)}
            self.gettoni[impronta(rinnovo)] = {"tipo": "rinnovo", "utente": utente, "cliente": cliente,
                                               "famiglia": famiglia, "scade": int(scade), "login": rinnovo_login}
            if cliente in self.clienti:
                self.clienti[cliente]["usato"] = int(adesso)
            self.salva()
        return {"access_token": accesso, "token_type": "Bearer", "expires_in": DURATA_ACCESSO,
                "refresh_token": rinnovo, "scope": "takit"}

    def accesso(self, gettone: str) -> Optional[dict]:
        v = self.gettoni.get(impronta(gettone))
        if isinstance(v, dict) and v.get("tipo") == "accesso" and float(v.get("scade", 0)) > time.time():
            return v
        return None

    def prendi_rinnovo(self, gettone: str, cliente: str) -> Optional[dict]:
        """Il rinnovo vale una volta sola: si toglie subito. Se arriva un rinnovo gia' usato (qualcuno l'ha copiato),
        si chiude tutto il collegamento, come chiede OAuth 2.1 per i client pubblici."""
        with self.blocco:
            chiave = impronta(gettone)
            v = self.gettoni.pop(chiave, None)
            if isinstance(v, dict) and v.get("tipo") == "usato":
                self._chiudi_famiglia(str(v.get("famiglia")))
                self.salva()
                return None
            if not (isinstance(v, dict) and v.get("tipo") == "rinnovo" and float(v.get("scade", 0)) > time.time()
                    and v.get("cliente") == cliente):
                if v is not None:
                    self.salva()
                return None
            self.gettoni[chiave] = {"tipo": "usato", "cliente": cliente, "famiglia": v.get("famiglia"),
                                     "scade": int(time.time() + 86400)}
            # il gettone d'accesso della stessa famiglia resta valido fino alla sua scadenza (al massimo un'ora)
            self.salva()
            return v

    def _chiudi_famiglia(self, famiglia: str) -> None:
        self.gettoni = {k: v for k, v in self.gettoni.items() if v.get("famiglia") != famiglia}

    def collegati(self) -> List[dict]:
        visti = {}
        for v in self.gettoni.values():
            if v.get("tipo") == "rinnovo":
                visti[v.get("famiglia")] = {"utente": v.get("utente"), "scade": v.get("scade"),
                                           "client": (self.clienti.get(v.get("cliente")) or {}).get("nome", "")}
        return list(visti.values())


# ---------------------------------------------------------------------------------------------------------------------
# Quello che il connettore sa leggere

class Lettore:
    def __init__(self, lavoro: str, radice: str):
        self.lavoro, self.radice = lavoro, radice

    def p(self, *pezzi: str) -> str:
        return os.path.join(self.lavoro, *pezzi)

    def pulsanti(self) -> List[Tuple[str, str]]:
        d = leggi_json(os.path.join(self.radice, "moduli", "assistente", "pulsanti.json"))
        voci = d.get("pulsanti") if isinstance(d, dict) else None
        return [(str(v.get("modulo")), str(v.get("azione"))) for v in voci or []
                if isinstance(v, dict) and RE_ID.match(str(v.get("modulo"))) and RE_ID.match(str(v.get("azione")))]

    def stato(self) -> Optional[dict]:
        s = leggi_json(self.p("pubblico", "stato.json"))
        return s if isinstance(s, dict) else None

    def esiti(self) -> List[Tuple[str, str]]:
        """(id, file) dal piu' recente."""
        try:
            nomi = sorted(os.listdir(self.p("pubblico", "esiti")), reverse=True)
        except OSError:
            return []
        return [(m.group(1), n) for n in nomi for m in [RE_ESITO.match(n)] if m]

    def esito(self, lid: str) -> Optional[dict]:
        for i, nome in self.esiti():
            if i == lid:
                e = leggi_json(self.p("pubblico", "esiti", nome))
                return e if isinstance(e, dict) else None
        return None

    def consegnato(self, lid: str) -> Optional[str]:
        try:
            with open(self.p("assistente", "consegne", lid + ".txt"), "rb") as f:
                return f.read(20 << 20).decode("utf-8", "replace")
        except OSError:
            return None


def misure_del_server(dati: str = "/") -> dict:
    m: Dict[str, object] = {}
    try:
        info = {}
        with open("/proc/meminfo") as f:
            for riga in f:
                k, _, v = riga.partition(":")
                info[k] = int(v.split()[0]) * 1024
        m["memoria"] = {"totale_gb": round(info["MemTotal"] / 2**30, 1),
                        "disponibile_gb": round(info["MemAvailable"] / 2**30, 1),
                        "scambio_usato_gb": round((info.get("SwapTotal", 0) - info.get("SwapFree", 0)) / 2**30, 1),
                        "scambio_totale_gb": round(info.get("SwapTotal", 0) / 2**30, 1)}
    except (OSError, KeyError, ValueError):
        pass
    try:
        with open("/proc/loadavg") as f:
            m["carico_1_5_15_min"] = [float(x) for x in f.read().split()[:3]]
        m["processori"] = os.cpu_count()
    except (OSError, ValueError):
        pass
    try:
        with open("/proc/uptime") as f:
            m["acceso_da_ore"] = round(float(f.read().split()[0]) / 3600, 1)
    except (OSError, ValueError):
        pass
    for nome, cartella in (("disco_sistema", "/"), ("disco_dati", dati)):
        try:
            v = os.statvfs(cartella)
            totale, libero = v.f_blocks * v.f_frsize, v.f_bavail * v.f_frsize
            m[nome] = {"cartella": cartella, "totale_gb": round(totale / 2**30, 1), "libero_gb": round(libero / 2**30, 1),
                       "usato_percento": round(100 * (1 - libero / totale)) if totale else None}
        except OSError:
            pass
    return m


def in_breve(e: dict) -> dict:
    return {"id": e.get("id"), "operazione": e.get("nome"), "modulo": e.get("modulo"), "azione": e.get("azione"),
            "utente": e.get("utente"), "inizio": ora(e.get("inizio")), "fine": ora(e.get("fine")),
            "riuscita": e.get("codice") == 0, "codice": e.get("codice"),
            "file_per_il_connettore": bool(e.get("assistente") and e.get("consegna_assistente"))}


def taglia(testo: str, da: int) -> str:
    da = max(0, int(da or 0))
    pezzo = testo[da:da + TESTO_MASSIMO]
    if da + TESTO_MASSIMO < len(testo):
        pezzo += (f"\n\n[... testo interrotto: {len(testo)} caratteri in tutto. Per il seguito richiamare lo stesso "
                  f"strumento con da={da + TESTO_MASSIMO}]")
    return pezzo


class Strumenti:
    def __init__(self, lettore: Lettore, dati: str = "/"):
        self.l, self.dati = lettore, dati
        self.blocco_pulsanti = threading.Lock()

    ELENCO = [
        {"name": "stato_del_server",
         "title": "Stato del server",
         "description": "Lo stato del server takit come lo vede la console: versione dello stack e aggiornamenti "
                        "disponibili, moduli (installati, attivi, salute, versione), controlli della sorveglianza, "
                        "avvisi, operazione in corso; in piu' memoria, carico e disco letti ora. Da usare per primo.",
         "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
        {"name": "sorveglianza",
         "title": "Ultimo giro della sorveglianza",
         "description": "L'ultimo giro della sorveglianza (ogni cinque minuti): stato di ogni modulo, controlli del "
                        "server (disco, memoria, rete, contenitori, riavvii, orologio, accessi, codice dal telefono "
                        "degli amministratori), ultimo avviso inviato, allarme esterno, pause.",
         "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
        {"name": "ultime_operazioni",
         "title": "Ultime operazioni della console",
         "description": "Le ultime operazioni eseguite dalla console (pulsanti premuti dagli amministratori, giri "
                        "notturni, ripristini automatici, collaudi), dalla piu' recente, senza il testo completo.",
         "inputSchema": {"type": "object", "additionalProperties": False, "properties": {
             "modulo": {"type": "string", "description": "Solo le operazioni di questo modulo (id, es. nucleo-tak)."},
             "quante": {"type": "integer", "minimum": 1, "maximum": 40, "default": 15}}}},
        {"name": "risultato_operazione",
         "title": "Risultato di un'operazione",
         "description": "Il testo completo del risultato di un'operazione (id da ultime_operazioni o da "
                        "esegui_pulsante). Con parte='file' il file prodotto per il connettore (rapporto per "
                        "l'assistenza, diagnosi dell'Hub di ICARO). I testi lunghi arrivano a pezzi: usare 'da'.",
         "inputSchema": {"type": "object", "required": ["id"], "additionalProperties": False, "properties": {
             "id": {"type": "string", "pattern": "^[0-9a-f]{16}$"},
             "parte": {"type": "string", "enum": ["uscita", "file"], "default": "uscita"},
             "da": {"type": "integer", "minimum": 0, "default": 0}}}},
        {"name": "pulsanti_disponibili",
         "title": "Pulsanti che il connettore puo' eseguire",
         "description": "I pulsanti della console, solo di lettura, che il connettore puo' eseguire su questo "
                        "server: modulo, azione, nome e descrizione.",
         "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
        {"name": "esegui_pulsante",
         "title": "Esegue un pulsante di sola lettura",
         "description": "Esegue uno dei pulsanti di pulsanti_disponibili, come se fosse premuto dalla console (compare "
                        "tra le operazioni con il nome dell'amministratore preceduto da 'claude.'). Aspetta il "
                        "risultato fino a 45 secondi; se l'operazione dura di piu' (il rapporto per l'assistenza puo' "
                        "richiedere qualche minuto) restituisce l'id da passare poi a risultato_operazione. Un solo "
                        "pulsante alla volta.",
         "inputSchema": {"type": "object", "required": ["modulo", "azione"], "additionalProperties": False,
                         "properties": {"modulo": {"type": "string"}, "azione": {"type": "string"}}}},
    ]
    for _s in ELENCO:
        _s["annotations"] = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False,
                             "idempotentHint": _s["name"] != "esegui_pulsante"}

    def chiama(self, nome: str, argomenti: dict, utente: str) -> Tuple[str, bool]:
        if not isinstance(argomenti, dict):
            return "Argomenti non validi.", True
        metodo = getattr(self, "s_" + nome, None) if nome in {s["name"] for s in self.ELENCO} else None
        if metodo is None:
            return f"Strumento sconosciuto: {nome}.", True
        try:
            return metodo(argomenti, utente)
        except (TypeError, ValueError) as e:
            return f"Argomenti non validi: {e}.", True

    @staticmethod
    def _testo(dati) -> str:
        return json.dumps(dati, ensure_ascii=False, indent=1)

    def s_stato_del_server(self, a: dict, utente: str) -> Tuple[str, bool]:
        s = self.l.stato()
        risposta: Dict[str, object] = {"ora_del_server": ora(time.time()), "misure_di_ora": misure_del_server(self.dati)}
        if s is None:
            risposta["console"] = "stato della console non disponibile: la console non e' installata o non ha ancora scritto lo stato"
            return self._testo(risposta), False
        stack = s.get("stack") if isinstance(s.get("stack"), dict) else {}
        risposta.update({
            "stato_scritto_alle": ora(s.get("generato")), "console": s.get("console"),
            "dominio": s.get("dominio"), "profilo": (s.get("profilo") or {}).get("nome"),
            "stack": {"versione": stack.get("versione"), "modifiche_disponibili": stack.get("nuove"),
                      "novita": stack.get("novita")},
            "errori_delle_schede": s.get("errori"), "avvisi": s.get("avvisi"),
            "pausa_avvisi_fino": ora(s.get("pausa_avvisi")), "ripristini_automatici_fermi": bool(s.get("rimedi_fermi")),
            "backup_solo_su_questo_server": s.get("backup_solo_qui"),
            "accesso_diretto_aperto": (s.get("accesso_diretto") or {}).get("aperto"),
            "prima_installazione": s.get("prima_installazione"),
            "controlli_della_sorveglianza": s.get("controlli"), "sorveglianza_alle": ora(s.get("controllati")),
        })
        moduli = []
        for m in s.get("moduli") or []:
            if not isinstance(m, dict):
                continue
            # senza le novita' della versione nuova (dalla 2.12.0 dello stack): sono testo scritto da altri progetti
            versione = ({k: v for k, v in m["versione"].items() if k != "novita"}
                        if isinstance(m.get("versione"), dict) else None)
            sistema = m.get("sistema") if isinstance(m.get("sistema"), dict) else None
            ultimo = m.get("ultimo") if isinstance(m.get("ultimo"), dict) else None
            moduli.append({"id": m.get("id"), "nome": m.get("nome"), "classe": m.get("classe"), "in_uso": m.get("in_uso"),
                           "salute": m.get("salute"), "installazione": sistema, "versione": versione,
                           "pacchetto": m.get("pacchetto"),
                           "ultima_operazione": in_breve(ultimo) if ultimo else None})
        risposta["moduli"] = moduli
        return self._testo(risposta), False

    def s_sorveglianza(self, a: dict, utente: str) -> Tuple[str, bool]:
        s = leggi_json(self.l.p("salute.json"))
        if not isinstance(s, dict):
            return "Nessun giro della sorveglianza registrato su questo server.", False
        risposta = {"giro_alle": ora(s.get("quando")), "moduli": s.get("moduli"), "controlli_del_server": s.get("server"),
                    "ultimo_avviso": s.get("ultimo_avviso"), "allarme_esterno": s.get("campanello"),
                    "sospesi": s.get("sospesi")}
        pausa = leggi_json(self.l.p("pausa-avvisi.json"))
        if isinstance(pausa, dict):
            risposta["pausa_avvisi_fino"] = ora(pausa.get("fino"))
        return self._testo(risposta), False

    def s_ultime_operazioni(self, a: dict, utente: str) -> Tuple[str, bool]:
        modulo, quante = str(a.get("modulo") or ""), int(a.get("quante") or 15)
        quante = max(1, min(40, quante))
        voci = []
        for _, nome in self.l.esiti():
            e = leggi_json(self.l.p("pubblico", "esiti", nome))
            if not isinstance(e, dict) or (modulo and e.get("modulo") != modulo):
                continue
            voci.append(in_breve(e))
            if len(voci) >= quante:
                break
        in_corso = leggi_json(self.l.p("pubblico", "in-corso.json"))
        return self._testo({"in_corso": {"operazione": in_corso.get("nome"), "utente": in_corso.get("utente"),
                                         "dal": ora(in_corso.get("inizio"))} if isinstance(in_corso, dict) else None,
                            "operazioni": voci}), False

    def s_risultato_operazione(self, a: dict, utente: str) -> Tuple[str, bool]:
        lid, parte, da = str(a.get("id") or ""), str(a.get("parte") or "uscita"), int(a.get("da") or 0)
        if not RE_LAVORO.match(lid):
            return "Id non valido: 16 caratteri esadecimali, come in ultime_operazioni.", True
        if parte == "file":
            testo = self.l.consegnato(lid)
            if testo is None:
                return ("Nessun file per il connettore con questo id: solo i pulsanti eseguiti dal connettore che "
                        "producono un file lo lasciano, e il file resta 24 ore."), True
            return taglia(testo, da), False
        e = self.l.esito(lid)
        if e is None:
            return "Operazione non trovata: la console tiene solo le ultime 40.", True
        testa = self._testo(in_breve(e))
        return testa + "\n\n== Risultato\n" + taglia(str(e.get("uscita") or ""), da), False

    def _consentiti(self) -> List[dict]:
        s = self.l.stato() or {}
        elenco = set(self.l.pulsanti())
        voci = []
        for m in s.get("moduli") or []:
            if not isinstance(m, dict) or not m.get("in_uso"):
                continue
            for x in m.get("azioni") or []:
                if isinstance(x, dict) and (m.get("id"), x.get("id")) in elenco:
                    voci.append({"modulo": m.get("id"), "azione": x.get("id"), "nome": x.get("nome"),
                                 "descrizione": x.get("descrizione"), "produce_un_file": bool(x.get("consegna"))})
        return voci

    def s_pulsanti_disponibili(self, a: dict, utente: str) -> Tuple[str, bool]:
        return self._testo(self._consentiti()), False

    def s_esegui_pulsante(self, a: dict, utente: str) -> Tuple[str, bool]:
        modulo, azione = str(a.get("modulo") or ""), str(a.get("azione") or "")
        if not any(v["modulo"] == modulo and v["azione"] == azione for v in self._consentiti()):
            return ("Pulsante non consentito al connettore, o modulo non installato su questo server: "
                    "vedere pulsanti_disponibili."), True
        cartella = self.l.p("assistente", "richieste")
        if not self.blocco_pulsanti.acquire(blocking=False):
            return "Un altro pulsante chiesto dal connettore e' in attesa: riprovare tra poco.", True
        try:
            try:
                if any(not n.startswith(".") for n in os.listdir(cartella)):
                    return "Un altro pulsante chiesto dal connettore e' in attesa: riprovare tra poco.", True
            except OSError:
                return "Il connettore non puo' chiedere pulsanti su questo server (manca la cartella delle richieste).", True
            lid = secrets.token_hex(8)
            nome = f"{int(time.time() * 1000):015d}-{lid}.json"
            tmp = os.path.join(cartella, "." + nome)
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640), "w", encoding="utf-8") as f:
                json.dump({"id": lid, "utente": utente, "modulo": modulo, "azione": azione}, f)
            os.replace(tmp, os.path.join(cartella, nome))
        finally:
            self.blocco_pulsanti.release()
        fine = time.time() + ATTESA_PULSANTE
        while time.time() < fine:
            e = self.l.esito(lid)
            if e is not None:
                testo = self._testo(in_breve(e)) + "\n\n== Risultato\n" + taglia(str(e.get("uscita") or ""), 0)
                if e.get("consegna_assistente"):
                    testo += f"\n\n[Il file prodotto si legge con risultato_operazione(id='{lid}', parte='file').]"
                return testo, e.get("codice") != 0
            time.sleep(1)
        return (f"Operazione in coda o in corso (id {lid}). Richiamare risultato_operazione con questo id tra un "
                "minuto o due."), False


# ---------------------------------------------------------------------------------------------------------------------
# Il server: OAuth per Claude e MCP

PAGINA = """<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><meta name="viewport"
content="width=device-width,initial-scale=1"><title>takit: connettore per Claude</title><style>
body{font-family:system-ui,sans-serif;max-width:34rem;margin:3rem auto;padding:0 1rem;color:#1b1f24;line-height:1.5}
h1{font-size:1.3rem}.nota{background:#fff4e5;border-left:4px solid #e08a00;padding:.6rem .8rem}
button{font-size:1rem;padding:.6rem 1.1rem;margin:.3rem .4rem .3rem 0;border-radius:6px;border:1px solid #888;cursor:pointer}
.si{background:#1d4ed8;color:#fff;border-color:#1d4ed8}</style></head><body>@@CORPO@@</body></html>"""


def pagina(corpo: str) -> bytes:
    return PAGINA.replace("@@CORPO@@", corpo).encode("utf-8")


class Servizio:
    def __init__(self, base: str, archivio: Archivio, login: Optional[Login], strumenti: Strumenti, stato: str):
        self.base = base.rstrip("/")
        self.risorsa = self.base + "/mcp"
        self.archivio, self.login, self.strumenti = archivio, login, strumenti
        self.registro = os.path.join(stato, "registro.jsonl")
        self.blocco = threading.Lock()
        self.attese: Dict[str, dict] = {}     # stato mandato al login -> richiesta di Claude
        self.consensi: Dict[str, dict] = {}   # gettone della pagina di conferma -> amministratore entrato
        self.codici: Dict[str, dict] = {}     # impronta del codice per Claude -> collegamento da creare

    def annota(self, voce: dict) -> None:
        voce = dict(voce, quando=int(time.time()))
        with self.blocco:
            try:
                with open(os.open(self.registro, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
                    f.write(json.dumps(voce, ensure_ascii=False) + "\n")
                if os.path.getsize(self.registro) > 2 << 20:
                    with open(self.registro, encoding="utf-8") as f:
                        righe = f.readlines()[-RIGHE_DEL_REGISTRO:]
                    tmp = self.registro + ".tmp"
                    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                        f.writelines(righe)
                    os.replace(tmp, self.registro)
            except OSError:
                pass

    def pulisci(self) -> None:
        adesso = time.time()
        with self.blocco:
            for d in (self.attese, self.consensi, self.codici):
                for k in [k for k, v in d.items() if v["scade"] < adesso]:
                    d.pop(k, None)

    # --- metadati -------------------------------------------------------------------------------------------------
    def risorsa_protetta(self) -> dict:
        return {"resource": self.risorsa, "authorization_servers": [self.base], "scopes_supported": ["takit"],
                "bearer_methods_supported": ["header"], "resource_name": "takit-stack"}

    def server_autorizzazione(self) -> dict:
        return {"issuer": self.base, "authorization_endpoint": self.base + "/authorize",
                "token_endpoint": self.base + "/token", "registration_endpoint": self.base + "/register",
                "response_types_supported": ["code"], "response_modes_supported": ["query"],
                "grant_types_supported": ["authorization_code", "refresh_token"],
                "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"],
                "scopes_supported": ["takit", "offline_access"],
                "authorization_response_iss_parameter_supported": True}

    # --- registrazione (RFC 7591) ---------------------------------------------------------------------------------
    def registra(self, corpo: dict, da: str = "") -> Tuple[int, dict]:
        ritorni = corpo.get("redirect_uris")
        if not (isinstance(ritorni, list) and 1 <= len(ritorni) <= 5 and all(isinstance(r, str) for r in ritorni)):
            return 400, {"error": "invalid_redirect_uri", "error_description": "redirect_uris mancante"}
        if not all(ritorno_ammesso(r) for r in ritorni):
            return 400, {"error": "invalid_redirect_uri",
                         "error_description": "questo connettore accetta solo Claude (claude.ai, Claude Code)"}
        # client pubblici soltanto: se il programma chiede un altro metodo, la risposta dice "none" (RFC 7591, 3.2.1:
        # il server di autorizzazione puo' cambiare i metadati chiesti e restituisce quelli che valgono)
        nome = str(corpo.get("client_name") or "")
        cliente = self.archivio.registra(ritorni, nome, da)
        if cliente is None:
            return 429, {"error": "invalid_client_metadata", "error_description": "troppe registrazioni: riprovare tra un'ora"}
        self.annota({"evento": "registrazione", "client": nome[:80], "ritorni": ritorni})
        return 201, {"client_id": cliente["id"], "client_id_issued_at": cliente["creato"], "client_name": nome[:80],
                     "redirect_uris": ritorni, "token_endpoint_auth_method": "none",
                     "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]}

    # --- autorizzazione ---------------------------------------------------------------------------------------------
    def autorizza(self, q: Dict[str, str]) -> Tuple[int, dict, bytes]:
        """(codice http, intestazioni, corpo). Gli errori prima di sapere dove tornare si mostrano qui."""
        cid, ritorno = q.get("client_id", ""), q.get("redirect_uri", "")
        cliente = self.archivio.clienti.get(cid)
        if cliente is None:
            return 400, {}, pagina("<h1>Richiesta non valida</h1><p>Client sconosciuto: ricollegare il connettore "
                                   "da Claude.</p>")
        if not ritorno and len(cliente["ritorni"]) == 1:
            ritorno = cliente["ritorni"][0]
        if not any(stesso_ritorno(r, ritorno) for r in cliente["ritorni"]):
            return 400, {}, pagina("<h1>Richiesta non valida</h1><p>Indirizzo di ritorno non registrato.</p>")
        stato_claude = q.get("state", "")

        def torna(errore: str) -> Tuple[int, dict, bytes]:
            return 302, {"Location": self._ritorno(ritorno, {"error": errore, "state": stato_claude})}, b""

        if q.get("response_type") != "code":
            return torna("unsupported_response_type")
        if q.get("code_challenge_method") != "S256" or not re.match(r"^[A-Za-z0-9_-]{43}$", q.get("code_challenge", "")):
            return torna("invalid_request")
        if q.get("resource") and q["resource"].rstrip("/") not in (self.risorsa, self.base):
            return torna("invalid_target")
        if self.login is None:
            return 503, {}, pagina("<h1>Connettore non pronto</h1><p>Manca il collegamento al login unico: dalla "
                                   "console, pagina del modulo Assistente, premere \"Aggiorna l'installazione\".</p>")
        self.pulisci()
        stato_login, verificatore = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        sfida = base64.urlsafe_b64encode(hashlib.sha256(verificatore.encode()).digest()).rstrip(b"=").decode()
        with self.blocco:
            if len(self.attese) > 200:
                return 429, {}, pagina("<h1>Troppe richieste</h1><p>Riprovare tra qualche minuto.</p>")
            self.attese[stato_login] = {"cliente": cid, "ritorno": ritorno, "stato": stato_claude,
                                        "sfida": q["code_challenge"], "verificatore": verificatore,
                                        "scade": time.time() + DURATA_ATTESA}
        verso = self.login.autorizza + "?" + urllib.parse.urlencode({
            "response_type": "code", "client_id": self.login.cliente, "redirect_uri": self.base + "/callback",
            "scope": "openid profile email offline_access", "state": stato_login,
            "code_challenge": sfida, "code_challenge_method": "S256"})
        return 302, {"Location": verso}, b""

    @staticmethod
    def _ritorno(ritorno: str, campi: Dict[str, str]) -> str:
        sep = "&" if "?" in ritorno else "?"
        return ritorno + sep + urllib.parse.urlencode({k: v for k, v in campi.items() if v})

    def dal_login(self, q: Dict[str, str]) -> Tuple[int, dict, bytes]:
        with self.blocco:
            attesa = self.attese.pop(q.get("state", ""), None)
        if attesa is None or attesa["scade"] < time.time():
            return 400, {}, pagina("<h1>Richiesta scaduta</h1><p>Ripetere il collegamento da Claude.</p>")
        if q.get("error") or not q.get("code"):
            return 302, {"Location": self._ritorno(attesa["ritorno"], {"error": "access_denied",
                                                                       "state": attesa["stato"]})}, b""
        try:
            gettoni = self.login.scambia(q["code"], self.base + "/callback", attesa["verificatore"])
            info = self.login.chi_e(str(gettoni.get("access_token") or ""))
        except ErroreLogin as e:
            self.annota({"evento": "login non riuscito", "motivo": str(e)})
            return 502, {}, pagina("<h1>Login non riuscito</h1><p>Il login unico non ha confermato l'accesso. "
                                   "Riprovare; se si ripete, preparare un rapporto per l'assistenza.</p>")
        utente = self.login.amministratore(info)
        if not utente:
            self.annota({"evento": "accesso negato", "utente": str(info.get("preferred_username") or "")[:60]})
            return 403, {}, pagina("<h1>Accesso negato</h1><p>Il connettore per Claude è riservato agli "
                                   "amministratori dello stack (gruppo \"authentik Admins\").</p>")
        gettone = secrets.token_urlsafe(24)
        with self.blocco:
            self.consensi[gettone] = dict(attesa, utente=utente, login=str(gettoni.get("refresh_token") or ""),
                                          scade=time.time() + DURATA_ATTESA)
        cliente = self.archivio.clienti.get(attesa["cliente"], {})
        locale = bool(RE_RITORNO_LOCALE.match(attesa["ritorno"]))
        chi = ("Claude Code o un altro programma su questo computer (indirizzo locale)" if locale
               else f"Claude ({urllib.parse.urlsplit(attesa['ritorno']).hostname})")
        nota = ('<p class="nota">Il ritorno è un indirizzo locale: confermare solo se il collegamento è stato '
                'avviato ora da Claude Code su questo computer.</p>' if locale else "")
        corpo = (f"<h1>Collegare Claude al server {html.escape(urllib.parse.urlsplit(self.base).hostname or '')}?</h1>"
                 f"<p><b>{html.escape(chi)}</b> chiede di leggere, a nome di <b>{html.escape(utente)}</b>, lo stato del "
                 "server, la sorveglianza e i risultati delle operazioni, e di eseguire i pulsanti di sola lettura "
                 "(controlli, rapporto per l'assistenza). Non può modificare nulla.</p>"
                 + (f"<p>Nome dichiarato dal programma: {html.escape(str(cliente.get('nome') or '-'))}</p>")
                 + nota +
                 '<form method="post" action="/consenso">'
                 f'<input type="hidden" name="gettone" value="{gettone}">'
                 '<button class="si" name="scelta" value="si">Consenti</button>'
                 '<button name="scelta" value="no">Annulla</button></form>'
                 "<p>Il collegamento si revoca dalla console, pagina del modulo Assistente, «Scollega Claude».</p>")
        return 200, {}, pagina(corpo)

    def consenso(self, campi: Dict[str, str]) -> Tuple[int, dict, bytes]:
        with self.blocco:
            c = self.consensi.pop(campi.get("gettone", ""), None)
        if c is None or c["scade"] < time.time():
            return 400, {}, pagina("<h1>Richiesta scaduta</h1><p>Ripetere il collegamento da Claude.</p>")
        if campi.get("scelta") != "si":
            self.annota({"evento": "collegamento annullato", "utente": c["utente"]})
            return 302, {"Location": self._ritorno(c["ritorno"], {"error": "access_denied", "state": c["stato"]})}, b""
        codice = secrets.token_urlsafe(32)
        with self.blocco:
            self.codici[impronta(codice)] = dict(c, scade=time.time() + DURATA_CODICE)
        self.annota({"evento": "collegamento consentito", "utente": c["utente"],
                     "client": self.archivio.clienti.get(c["cliente"], {}).get("nome", "")})
        return 302, {"Location": self._ritorno(c["ritorno"], {"code": codice, "state": c["stato"], "iss": self.base})}, b""

    def gettoni(self, campi: Dict[str, str]) -> Tuple[int, dict]:
        tipo, cid = campi.get("grant_type", ""), campi.get("client_id", "")
        if cid not in self.archivio.clienti:
            return 401, {"error": "invalid_client"}
        if tipo == "authorization_code":
            with self.blocco:
                c = self.codici.pop(impronta(campi.get("code", "")), None)
            if (c is None or c["scade"] < time.time() or c["cliente"] != cid
                    or not stesso_ritorno(c["ritorno"], campi.get("redirect_uri", c["ritorno"]))
                    or not pkce_valido(campi.get("code_verifier", ""), c["sfida"])):
                return 400, {"error": "invalid_grant"}
            return 200, self.archivio.emetti(c["utente"], cid, c["login"])
        if tipo == "refresh_token":
            v = self.archivio.prendi_rinnovo(campi.get("refresh_token", ""), cid)
            if v is None:
                return 400, {"error": "invalid_grant"}
            # ogni rinnovo ripassa dal login: l'amministratore deve esserlo ancora
            nuovi = None
            try:
                nuovi = self.login.rinnova(str(v.get("login") or "")) if self.login else None
                if nuovi is None:
                    return 400, {"error": "invalid_grant"}
                info = self.login.chi_e(str(nuovi.get("access_token") or ""))
            except ErroreLogin as e:
                if e.definitivo:
                    self.annota({"evento": "rinnovo negato dal login", "utente": v.get("utente")})
                    return 400, {"error": "invalid_grant"}
                # il login non risponde: il rinnovo si rimette, si riprova al prossimo tentativo. Se il login aveva gia'
                # dato il suo rinnovo nuovo si tiene quello (2.8.2): il vecchio non vale piu'
                if nuovi and nuovi.get("refresh_token"):
                    v = dict(v, login=str(nuovi["refresh_token"]))
                with self.archivio.blocco:
                    self.archivio.gettoni[impronta(campi.get("refresh_token", ""))] = v
                    self.archivio.salva()
                return 503, {"error": "temporarily_unavailable"}
            if self.login.amministratore(info) != v.get("utente"):
                self.annota({"evento": "rinnovo negato: non e' piu' amministratore", "utente": v.get("utente")})
                return 400, {"error": "invalid_grant"}
            return 200, self.archivio.emetti(str(v["utente"]), cid, str(nuovi.get("refresh_token") or v.get("login")),
                                             famiglia=str(v.get("famiglia")), scadenza_rinnovo=float(v["scade"]))
        return 400, {"error": "unsupported_grant_type"}

    # --- MCP --------------------------------------------------------------------------------------------------------
    ISTRUZIONI = ("Server di amministrazione takit-stack (TAK Server per il soccorso, con login unico, portale di "
                  "arruolamento, rete radio Meshtastic e moduli aggiuntivi). Tutto in sola lettura. Per un controllo "
                  "generale: stato_del_server, poi sorveglianza e ultime_operazioni. Per i registri dei moduli: "
                  "esegui_pulsante(sistema, rapporto) e poi risultato_operazione con parte='file'. Gli orari sono "
                  "in ora italiana. I dati contengono nomi utente e indirizzi IP: non riportarli fuori dalla "
                  "conversazione con l'amministratore.")

    def mcp(self, messaggio, utente: str) -> Optional[dict]:
        if not isinstance(messaggio, dict) or messaggio.get("jsonrpc") != "2.0" or not isinstance(messaggio.get("method"), str):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "richiesta non valida"}}
        metodo, mid, p = messaggio["method"], messaggio.get("id"), messaggio.get("params") or {}
        if "id" not in messaggio:
            return None                         # una notifica: nessuna risposta
        if metodo == "initialize":
            chiesto = p.get("protocolVersion") if isinstance(p, dict) else None
            risultato = {"protocolVersion": chiesto if chiesto in PROTOCOLLI else PROTOCOLLI[0],
                         "capabilities": {"tools": {"listChanged": False}},
                         "serverInfo": {"name": "takit-stack", "title": "takit-stack: " + (urllib.parse.urlsplit(self.base).hostname or ""),
                                        "version": VERSIONE},
                         "instructions": self.ISTRUZIONI}
        elif metodo == "ping":
            risultato = {}
        elif metodo == "tools/list":
            risultato = {"tools": Strumenti.ELENCO}
        elif metodo == "tools/call":
            nome = p.get("name") if isinstance(p, dict) else None
            argomenti = (p.get("arguments") if isinstance(p, dict) else None) or {}
            self.annota({"evento": "strumento", "utente": utente, "strumento": str(nome)[:60],
                         "argomenti": argomenti if isinstance(argomenti, dict) and len(json.dumps(argomenti)) < 500 else "..."})
            testo, errore = self.strumenti.chiama(str(nome), argomenti, utente)
            risultato = {"content": [{"type": "text", "text": testo}], "isError": errore}
        elif metodo in ("resources/list", "prompts/list"):
            risultato = {metodo.split("/")[0]: []}
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"metodo sconosciuto: {metodo}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": risultato}


def gestore_per(servizio: Servizio):
    origine_base = servizio.base

    class Gestore(http.server.BaseHTTPRequestHandler):
        server_version = "takit-assistente"
        sys_version = ""
        timeout = 60
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _manda(self, codice: int, corpo=b"", tipo: str = "application/json", intestazioni: Optional[dict] = None) -> None:
            if isinstance(corpo, (dict, list)):
                corpo = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
            self.send_response(codice)
            if corpo:
                self.send_header("Content-Type", tipo + "; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            # "same-origin" e non "no-referrer": con "no-referrer" il browser manda "Origin: null" con il modulo della
            # pagina di conferma, e la conferma veniva respinta (21/12/2026, primo collegamento su takit lab)
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                                                        "form-action 'self' https://claude.ai https://claude.com http://localhost:* "
                                                        "http://127.0.0.1:*; frame-ancestors 'none'")
            for k, v in (intestazioni or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if corpo and self.command != "HEAD":
                self.wfile.write(corpo)

        def _corpo(self) -> Optional[bytes]:
            try:
                lunga = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return None
            if lunga < 0 or lunga > CORPO_MASSIMO:
                return None
            return self.rfile.read(lunga) if lunga else b""

        def _modulo(self, corpo: bytes) -> Dict[str, str]:
            return {k: v[0] for k, v in urllib.parse.parse_qs(corpo.decode("utf-8", "replace"), keep_blank_values=True).items()}

        def _non_autorizzato(self, errore: str = "") -> None:
            valore = f'Bearer resource_metadata="{origine_base}/.well-known/oauth-protected-resource"'
            if errore:
                valore += f', error="{errore}"'
            self._manda(401, {"error": errore or "unauthorized"}, intestazioni={"WWW-Authenticate": valore})

        def do_GET(self):  # noqa: N802
            u = urllib.parse.urlsplit(self.path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            if u.path == "/salute":
                return self._manda(200, {"ok": True, "versione": VERSIONE})
            if u.path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp"):
                return self._manda(200, servizio.risorsa_protetta())
            if u.path in ("/.well-known/oauth-authorization-server", "/.well-known/oauth-authorization-server/mcp"):
                return self._manda(200, servizio.server_autorizzazione())
            if u.path == "/authorize":
                codice, intestazioni, corpo = servizio.autorizza(q)
                return self._manda(codice, corpo, "text/html", intestazioni)
            if u.path == "/callback":
                codice, intestazioni, corpo = servizio.dal_login(q)
                return self._manda(codice, corpo, "text/html", intestazioni)
            if u.path == "/mcp":
                return self._manda(405, {"error": "solo POST"}, intestazioni={"Allow": "POST"})
            if u.path == "/":
                return self._manda(200, pagina("<h1>takit: connettore per Claude</h1><p>Questo indirizzo si "
                                               "aggiunge in Claude come connettore personalizzato: "
                                               f"<code>{html.escape(servizio.risorsa)}</code></p>"), "text/html")
            return self._manda(404, {"error": "non trovato"})

        def do_POST(self):  # noqa: N802
            u = urllib.parse.urlsplit(self.path)
            corpo = self._corpo()
            if corpo is None:
                return self._manda(413, {"error": "richiesta troppo grande"})
            origine = self.headers.get("Origin")
            if u.path == "/register":
                try:
                    dati = json.loads(corpo.decode("utf-8") or "{}")
                except ValueError:
                    return self._manda(400, {"error": "invalid_client_metadata"})
                if not isinstance(dati, dict):
                    return self._manda(400, {"error": "invalid_client_metadata"})
                # l'ultimo indirizzo e' quello scritto dall'ingresso; quelli prima li puo' scrivere chi chiama
                da = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()[:64]
                codice, risposta = servizio.registra(dati, da)
                return self._manda(codice, risposta)
            if u.path == "/token":
                campi = self._modulo(corpo)
                if not campi.get("client_id"):
                    # client_secret_basic con il solo identificativo: si accetta l'identificativo
                    auth = self.headers.get("Authorization") or ""
                    if auth.startswith("Basic "):
                        try:
                            campi["client_id"] = urllib.parse.unquote(base64.b64decode(auth[6:]).decode().split(":", 1)[0])
                        except (ValueError, UnicodeDecodeError):
                            pass
                codice, risposta = servizio.gettoni(campi)
                return self._manda(codice, risposta, intestazioni={"Pragma": "no-cache"})
            if u.path == "/consenso":
                # il modulo della pagina di conferma: solo dalla pagina stessa
                # "null": browser che nascondono l'origine; la protezione vera e' il gettone, casuale e da usare una volta
                if origine and origine.rstrip("/") not in (origine_base, "null"):
                    return self._manda(403, pagina("<h1>Richiesta non valida</h1>"), "text/html")
                codice, intestazioni, pag = servizio.consenso(self._modulo(corpo))
                return self._manda(codice, pag, "text/html", intestazioni)
            if u.path == "/mcp":
                if origine and origine.rstrip("/") not in ORIGINI_AMMESSE:
                    return self._manda(403, {"error": "origine non ammessa"})
                auth = self.headers.get("Authorization") or ""
                if not auth.startswith("Bearer "):
                    return self._non_autorizzato()
                voce = servizio.archivio.accesso(auth[7:].strip())
                if voce is None:
                    return self._non_autorizzato("invalid_token")
                try:
                    messaggio = json.loads(corpo.decode("utf-8"))
                except ValueError:
                    return self._manda(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON non valido"}})
                utente = str(voce.get("utente"))
                if isinstance(messaggio, list):
                    risposte = [r for r in (servizio.mcp(m, utente) for m in messaggio[:20]) if r is not None]
                    return self._manda(200, risposte) if risposte else self._manda(202)
                risposta = servizio.mcp(messaggio, utente)
                return self._manda(200, risposta) if risposta is not None else self._manda(202)
            return self._manda(404, {"error": "non trovato"})

        def do_DELETE(self):  # noqa: N802
            return self._manda(405, {"error": "sessioni non usate"}, intestazioni={"Allow": "POST"})

    return Gestore


def crea_servizio(lavoro: str, stato: str, radice: str, base: str, dati: str = "/") -> Servizio:
    # scritto da servizi/login.py (amministratore del server), leggibile solo da root e da questo servizio
    d = leggi_json(os.path.join(lavoro, "assistente", "login.json"))
    try:
        login = Login(d) if isinstance(d, dict) else None
    except (KeyError, TypeError):
        login = None
    return Servizio(base, Archivio(stato), login, Strumenti(Lettore(lavoro, radice), dati), stato)


def main(argomenti=None) -> int:
    a = argparse.ArgumentParser(description="Connettore per Claude (takit-stack)")
    sotto = a.add_subparsers(dest="comando", required=True)
    s = sotto.add_parser("servi")
    s.add_argument("--lavoro", required=True)
    s.add_argument("--stato", required=True)
    s.add_argument("--radice", required=True)
    s.add_argument("--base", required=True)
    s.add_argument("--dati", default="/")
    s.add_argument("--porta", type=int, default=PORTA_PREDEFINITA)
    x = a.parse_args(argomenti)
    if not x.base.startswith("https://") and not os.environ.get("TAKIT_PROVA_ASSISTENTE"):
        print("ERRORE: l'indirizzo del connettore deve essere https.", file=sys.stderr)
        return 2
    os.umask(0o077)
    servizio = crea_servizio(x.lavoro, x.stato, x.radice, x.base, x.dati)
    if servizio.login is None:
        print("! login unico non collegato: il connettore risponde ma nessuno può collegarsi", flush=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", x.porta), gestore_per(servizio))
    server.daemon_threads = True
    print(f"connettore takit {VERSIONE} in ascolto su 127.0.0.1:{x.porta}, {servizio.risorsa}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
