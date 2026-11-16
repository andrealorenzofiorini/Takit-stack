#!/usr/bin/env python3
"""Console takit: la pagina unica dello stack, costruita dalle schede dei moduli.

Che cosa fa
  Legge le schede (moduli/<id>/modulo.json, anche quelle delle estensioni) e mostra una pagina con
  una linguetta per modulo: che cos'e', a che punto e', i suoi pulsanti. Un pulsante lancia un file
  .sh che sta nella cartella del modulo ed e' scritto nella scheda, alla voce "azioni".
  Aggiungere un modulo con i suoi pulsanti non richiede di toccare questo file.

Come e' fatta (come la console di Takit-admin, da cui viene)
  servi    il servizio web. Gira senza privilegi, ascolta solo su 127.0.0.1 e sta dietro
           all'ingresso e al login. Non lancia nulla: scrive una richiesta in una cartella.
  lavora   svuota la cartella delle richieste. Gira come amministratore. Rilegge le schede,
           ricontrolla tutto e solo allora lancia il file.
  La pagina non manda mai comandi: manda il nome di un modulo e il nome di un'azione.

Uso
  takit_console.py servi     --impianto FILE
  takit_console.py lavora    --impianto FILE [--sempre]
  takit_console.py stato     --impianto FILE
  takit_console.py anteprima --impianto FILE --esce pagina.html

Solo libreria standard di Python.
"""
import argparse
import base64
import fcntl
import http.server
import json
import os
import re
import secrets
import signal
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
from typing import Dict, List, Optional, Tuple

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE_STACK = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE_STACK, "strumenti"))
import controlla  # noqa: E402

VERSIONE = "2.0.0-alfa.1"
FORMATO_IMPIANTO = 1
PORTA_PREDEFINITA = 19391
LAVORO_PREDEFINITO = "/var/lib/takit-stack/console"

LAVORI = ("servizio", "lavori")          # ci scrive il servizio web, li svuota chi lavora
TMP = ("servizio", "tmp")
STATO = ("pubblico", "stato.json")       # da qui in giu' scrive solo chi lavora
ESITI = ("pubblico", "esiti")
IN_CORSO = ("pubblico", "in-corso.json")
IN_CORSO_TESTO = ("pubblico", "in-corso.txt")
BLOCCO = ("pubblico", ".blocco")

RE_LAVORO = re.compile(r"^[0-9a-f]{16}$")
RE_UTENTE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@-]{0,63}$")
RE_PERCORSO = re.compile(r"^/[A-Za-z0-9_./-]{1,200}$")   # niente spazi ne' due punti: finiscono in un elenco
RE_DOMINIO = re.compile(r"^(?=.{4,120}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$")
RE_COLORI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Za-z0-9]|\r")
RE_SPORCO = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

USCITA_MAX = 60000          # caratteri tenuti del risultato di un'azione
ATTESA_SCRIPT = 15 * 60     # dopo questo tempo l'azione viene fermata
ESITI_TENUTI = 40
LAVORO_MAX = 4096           # una richiesta piu' grande di cosi' non e' una richiesta
SENZA_ATTESA = ("stato",)   # lavori di servizio: non occupano la console
CHIAVI_IMPIANTO = ("formato", "profilo", "dominio", "estensioni", "radice", "lavoro", "porta")


# --------------------------------------------------------------------------
# L'impianto: quale profilo gira su questo server, con quali estensioni
# --------------------------------------------------------------------------
class Impianto:
    def __init__(self, profilo: str, radice: str = RADICE_STACK, estensioni: Tuple[str, ...] = (),
                 dominio: str = "", lavoro: str = LAVORO_PREDEFINITO, porta: int = PORTA_PREDEFINITA):
        self.profilo, self.radice, self.estensioni = profilo, radice, tuple(estensioni)
        self.dominio, self.lavoro, self.porta = dominio, lavoro, porta

    def p(self, *pezzi: str) -> str:
        return os.path.join(self.lavoro, *pezzi)


def leggi_impianto(percorso: str) -> Impianto:
    """Legge il file dell'impianto. Se qualcosa non va lo dice con ValueError, in parole semplici."""
    try:
        with open(percorso, encoding="utf-8") as f:
            d = json.load(f)
    except OSError as e:
        raise ValueError(f"non riesco a leggere {percorso}: {e.strerror}")
    except ValueError as e:
        raise ValueError(f"{percorso} non e' scritto bene: {e}")
    if not isinstance(d, dict) or d.get("formato") != FORMATO_IMPIANTO:
        raise ValueError(f"{percorso}: 'formato' deve essere {FORMATO_IMPIANTO}")
    for k in d:
        if k not in CHIAVI_IMPIANTO and not k.startswith(controlla.PREFISSO_LIBERO):
            raise ValueError(f"{percorso}: voce '{k}' non prevista")
    profilo = d.get("profilo")
    if not isinstance(profilo, str) or not controlla.RE_ID.match(profilo):
        raise ValueError(f"{percorso}: 'profilo' deve essere il nome di un profilo, per esempio centrale")
    dominio = d.get("dominio", "")
    if not isinstance(dominio, str) or (dominio and not RE_DOMINIO.match(dominio)):
        raise ValueError(f"{percorso}: 'dominio' deve essere un dominio, per esempio takit.org")
    estensioni = d.get("estensioni", [])
    if (not isinstance(estensioni, list) or len(estensioni) > 20
            or not all(isinstance(x, str) and RE_PERCORSO.match(x) and ".." not in x for x in estensioni)):
        raise ValueError(f"{percorso}: 'estensioni' deve essere un elenco di cartelle scritte per intero (/...)")
    percorsi = {}
    for chiave, predefinito in (("radice", RADICE_STACK), ("lavoro", LAVORO_PREDEFINITO)):
        v = d.get(chiave, predefinito)
        if not isinstance(v, str) or not RE_PERCORSO.match(v) or ".." in v:
            raise ValueError(f"{percorso}: '{chiave}' deve essere una cartella scritta per intero (/...)")
        percorsi[chiave] = v
    porta = d.get("porta", PORTA_PREDEFINITA)
    if not isinstance(porta, int) or isinstance(porta, bool) or not 1024 <= porta <= 65535:
        raise ValueError(f"{percorso}: 'porta' deve essere un numero tra 1024 e 65535")
    return Impianto(profilo, percorsi["radice"], tuple(estensioni), dominio, percorsi["lavoro"], porta)


# --------------------------------------------------------------------------
# File: letture e scritture che non lasciano mai un file a meta'
# --------------------------------------------------------------------------
def leggi_json(percorso: str, altrimenti=None):
    try:
        with open(percorso, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return altrimenti


def leggi(percorso: str) -> str:
    try:
        with open(percorso, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def scrivi(percorso: str, testo: str, modo: int = 0o644) -> None:
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    tmp = f"{percorso}.{secrets.token_hex(4)}.tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, modo), "w", encoding="utf-8") as f:
        f.write(testo)
    os.replace(tmp, percorso)


def scrivi_json(percorso: str, dati, modo: int = 0o644) -> None:
    scrivi(percorso, json.dumps(dati, ensure_ascii=False), modo)


def togli(percorso: str) -> None:
    try:
        os.unlink(percorso)
    except OSError:
        pass


# --------------------------------------------------------------------------
# Lo stato: quello che la pagina mostra, costruito dalle schede
# --------------------------------------------------------------------------
def carica_stack(imp: Impianto) -> "controlla.Stack":
    return controlla.carica(imp.radice, list(imp.estensioni))


def moduli_in_uso(s, imp: Impianto) -> List[str]:
    """I moduli del profilo di questo impianto, nell'ordine in cui il profilo li elenca."""
    if imp.profilo not in s.effettivi:
        return []
    return [mid for mid in s.effettivi[imp.profilo][0] if mid in s.moduli]


def elenco_esiti(imp: Impianto) -> List[dict]:
    """Le ultime cose fatte, dalla piu' recente, senza il testo lungo."""
    esiti = []
    try:
        nomi = sorted(os.listdir(imp.p(*ESITI)), reverse=True)
    except OSError:
        nomi = []
    for n in nomi[:ESITI_TENUTI]:
        e = leggi_json(imp.p(*ESITI, n))
        if isinstance(e, dict):
            e.pop("uscita", None)
            esiti.append(e)
    return esiti


def _indirizzo(imp: Impianto, i: dict) -> dict:
    if i["tipo"] == "sottodominio":
        mostra = f"{i['valore']}.{imp.dominio}" if imp.dominio else f"{i['valore']}.(dominio da scegliere)"
    else:
        mostra = f"porta {i['valore']}"
    return {"tipo": i["tipo"], "mostra": mostra, "accesso": i["accesso"]}


def _apri(imp: Impianto, m: dict) -> Optional[dict]:
    pagina = m.get("pagina") if m.get("formato") == 2 else None
    if not isinstance(pagina, dict):
        return None
    if "indirizzo" in pagina:
        return {"nome": pagina["nome"], "url": pagina["indirizzo"]}
    if not imp.dominio:
        return None
    return {"nome": pagina["nome"], "url": f"https://{pagina['sottodominio']}.{imp.dominio}/"}


def genera_stato(imp: Impianto) -> dict:
    s = carica_stack(imp)
    errori = list(s.errori)
    profilo = s.profili.get(imp.profilo)
    if profilo is None and not errori:
        errori.append(f"il profilo '{imp.profilo}' scritto nel file dell'impianto non esiste")
    esiti = elenco_esiti(imp)
    moduli = []
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        ultimo = next((e for e in esiti if e.get("modulo") == mid), None)
        moduli.append({
            "id": mid, "nome": m["nome"], "descrizione": m["descrizione"], "tipo": m["tipo"], "stato": m["stato"],
            "estensione": s.estensione_di.get(mid) or "",
            "oggi": {"fornitore": m["oggi"]["fornitore"], "nota": m["oggi"]["nota"]},
            "origine": {k: m["origine"][k] for k in ("progetto", "indirizzo", "licenza", "uso")},
            "indirizzi": [_indirizzo(imp, i) for i in m["indirizzi"]],
            "dati": [d["nome"] for d in m["dati"]], "segreti": len(m["segreti"]),
            "azioni": [{"id": a["id"], "nome": a["nome"], "descrizione": a["descrizione"],
                        "evidenza": bool(a.get("evidenza")), "conferma": a.get("conferma") or ""}
                       for a in controlla.azioni_di(m)],
            "apri": _apri(imp, m),
            "ultimo": ultimo,
        })
    return {
        "console": VERSIONE, "generato": int(time.time()),
        "profilo": {"id": imp.profilo, "nome": profilo["nome"] if profilo else imp.profilo,
                    "stato": profilo["stato"] if profilo else ""},
        "dominio": imp.dominio, "estensioni": len(imp.estensioni),
        "fermo": bool(errori), "errori": errori[:30], "avvisi": list(s.avvisi)[:30],
        "moduli": moduli, "esiti": esiti,
    }


def scrivi_stato(imp: Impianto) -> dict:
    stato = genera_stato(imp)
    scrivi_json(imp.p(*STATO), stato)
    return stato


# --------------------------------------------------------------------------
# Chi lavora: prende una richiesta, ricontrolla tutto, lancia il file
# --------------------------------------------------------------------------
def pulisci_uscita(grezzo: bytes) -> str:
    testo = grezzo.decode("utf-8", errors="replace")
    return RE_SPORCO.sub("", RE_COLORI.sub("", testo))


def file_sicuro(cartella: str, file: str) -> Tuple[str, str]:
    """Il file di un'azione, solo se sta davvero nella cartella del modulo e nessun altro puo' cambiarlo.

    Restituisce (percorso, "") oppure ("", perche' no)."""
    percorso = os.path.join(cartella, file)
    vera = os.path.realpath(cartella)
    if os.path.islink(percorso) or not os.path.realpath(percorso).startswith(vera + os.sep):
        return "", f"il file {file} non sta nella cartella del modulo"
    try:
        st = os.lstat(percorso)
    except OSError:
        return "", f"manca il file {file}"
    if not stat.S_ISREG(st.st_mode):
        return "", f"{file} non e' un file"
    da_guardare, qui = [percorso], os.path.dirname(os.path.realpath(percorso))
    while qui.startswith(vera):
        da_guardare.append(qui)
        if qui == vera:
            break
        qui = os.path.dirname(qui)
    for x in da_guardare:
        st = os.stat(x)
        if st.st_mode & 0o022 or st.st_uid not in (0, os.geteuid()):
            return "", f"{os.path.relpath(x, vera)} puo' essere cambiato da altri utenti del server: non lo lancio"
    return percorso, ""


def ambiente_azione(imp: Impianto, mid: str, cartella: str, utente: str) -> Dict[str, str]:
    """Quello che un'azione sa del posto in cui gira. Niente altro passa dall'ambiente di chi lavora."""
    return {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "HOME": os.environ.get("HOME") or "/root",
        "TAKIT_RADICE": imp.radice, "TAKIT_PROFILO": imp.profilo, "TAKIT_DOMINIO": imp.dominio,
        "TAKIT_ESTENSIONI": ":".join(imp.estensioni),
        "TAKIT_MODULO": mid, "TAKIT_CARTELLA_MODULO": cartella, "TAKIT_UTENTE": utente,
    }


def lancia_e_segui(comando: List[str], cartella: str, ambiente: Dict[str, str], file_vivo: str,
                   attesa: int = ATTESA_SCRIPT) -> Tuple[int, str]:
    """Lancia un comando e intanto tiene aggiornato un file con le ultime righe, per la pagina."""
    try:
        p = subprocess.Popen(comando, cwd=cartella, env=ambiente, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    except OSError as e:
        return 127, f"ERRORE: non riesco ad avviarlo: {e.strerror}"
    pezzi: List[bytes] = []
    quanti = [0, 0.0]

    def leggi_uscita() -> None:
        for riga in iter(p.stdout.readline, b""):
            if quanti[0] < USCITA_MAX:
                pezzi.append(riga)
                quanti[0] += len(riga)
            if time.time() - quanti[1] > 0.4:
                quanti[1] = time.time()
                try:
                    scrivi(file_vivo, pulisci_uscita(b"".join(pezzi[-12:]))[-3000:])
                except OSError:
                    pass

    lettore = threading.Thread(target=leggi_uscita, daemon=True)
    lettore.start()
    fermato = False
    try:
        codice = p.wait(timeout=attesa)
    except subprocess.TimeoutExpired:
        fermato = True
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.wait()
        codice = 124
    lettore.join(timeout=5)
    try:
        p.stdout.close()
    except OSError:
        pass
    uscita = pulisci_uscita(b"".join(pezzi))[:USCITA_MAX]
    if quanti[0] >= USCITA_MAX:
        uscita += "\n! Il resto del testo e' stato tagliato: era troppo lungo."
    if fermato:
        uscita += f"\nERRORE: fermato dopo {attesa // 60} minuti senza finire."
    return codice, uscita


def leggi_lavoro(percorso: str) -> Optional[dict]:
    """Una richiesta lasciata dal servizio web: un file vero, piccolo, con dentro un oggetto."""
    try:
        fd = os.open(percorso, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > LAVORO_MAX:
            return None
        d = json.loads(os.read(fd, LAVORO_MAX).decode("utf-8"))
    except (OSError, ValueError):
        return None
    finally:
        os.close(fd)
    return d if isinstance(d, dict) else None


def salva_esito(imp: Impianto, esito: dict) -> None:
    nome = f"{int(time.time() * 1000):015d}-{esito['id']}.json"
    scrivi_json(imp.p(*ESITI, nome), esito)
    try:
        for vecchio in sorted(os.listdir(imp.p(*ESITI)), reverse=True)[ESITI_TENUTI:]:
            togli(imp.p(*ESITI, vecchio))
    except OSError:
        pass


def lavoro_valido(lavoro: dict) -> bool:
    return (lavoro.get("tipo") == "azione"
            and all(isinstance(lavoro.get(k), str) for k in ("id", "utente", "modulo", "azione"))
            and bool(RE_LAVORO.match(lavoro["id"])) and bool(RE_UTENTE.match(lavoro["utente"]))
            and bool(controlla.RE_ID.match(lavoro["modulo"])) and bool(controlla.RE_ID.match(lavoro["azione"])))


def esegui_lavoro(imp: Impianto, lavoro: dict) -> Optional[dict]:
    """Esegue una richiesta e ne salva il risultato. Qui si ricontrolla tutto: della pagina non ci si fida."""
    if not lavoro_valido(lavoro):
        return None
    mid, aid, utente = lavoro["modulo"], lavoro["azione"], lavoro["utente"]
    esito = {"id": lavoro["id"], "tipo": "azione", "modulo": mid, "azione": aid, "nome": f"{mid}: {aid}",
             "utente": utente, "inizio": int(time.time())}

    def chiudi(codice: int, uscita: str) -> dict:
        esito.update(fine=int(time.time()), codice=codice, uscita=uscita)
        salva_esito(imp, esito)
        return esito

    s = carica_stack(imp)
    if s.errori:
        return chiudi(2, "ERRORE: le schede hanno errori, quindi non lancio nulla.\n  - " + "\n  - ".join(s.errori[:10]))
    if mid not in moduli_in_uso(s, imp):
        return chiudi(2, f"ERRORE: il modulo {mid} non fa parte del profilo {imp.profilo}.")
    m = s.moduli[mid]
    a = next((x for x in controlla.azioni_di(m) if x["id"] == aid), None)
    if a is None:
        return chiudi(2, f"ERRORE: la scheda del modulo {mid} non ha l'azione {aid}.")
    esito["nome"] = f"{m['nome']}: {a['nome']}"
    cartella = s.cartella_di[mid]
    percorso, perche = file_sicuro(cartella, a["file"])
    if perche:
        return chiudi(2, f"ERRORE: {perche}.")
    scrivi_json(imp.p(*IN_CORSO), {"id": esito["id"], "nome": esito["nome"], "utente": utente,
                                   "inizio": esito["inizio"]})
    codice, uscita = lancia_e_segui(["/bin/bash", percorso] + list(a["argomenti"]), cartella,
                                    ambiente_azione(imp, mid, cartella, utente), imp.p(*IN_CORSO_TESTO))
    return chiudi(codice, uscita)


def cmd_lavora(imp: Impianto, sempre: bool = False) -> int:
    for d in (LAVORI, TMP, ESITI):
        os.makedirs(imp.p(*d), exist_ok=True)
    with open(imp.p(*BLOCCO), "w") as blocco:
        try:
            fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0    # c'e' gia' qualcuno che lavora
        while True:
            for nome in sorted(os.listdir(imp.p(*LAVORI))):
                percorso = imp.p(*LAVORI, nome)
                lavoro = leggi_lavoro(percorso)
                if lavoro and lavoro_valido(lavoro):
                    # prima si dice che e' in corso, poi si toglie la richiesta: la pagina non vede mai un vuoto
                    scrivi_json(imp.p(*IN_CORSO), {"id": lavoro["id"], "nome": "Sta partendo…",
                                                   "utente": lavoro["utente"], "inizio": int(time.time())})
                togli(percorso)
                if lavoro:
                    esegui_lavoro(imp, lavoro)
                scrivi_stato(imp)
                togli(imp.p(*IN_CORSO))
                togli(imp.p(*IN_CORSO_TESTO))
            if os.listdir(imp.p(*LAVORI)):
                continue
            scrivi_stato(imp)
            if not sempre:
                return 0
            time.sleep(1)
            while not os.listdir(imp.p(*LAVORI)):
                time.sleep(1)


# --------------------------------------------------------------------------
# Il servizio web: mostra lo stato e mette in coda le richieste
# --------------------------------------------------------------------------
def e_lavoro_vero(nome: str) -> bool:
    return not any(nome.endswith(f"-{t}.json") for t in SENZA_ATTESA)


class Servizio:
    def __init__(self, imp: Impianto):
        self.imp = imp
        self.blocco = threading.Lock()

    def coda(self) -> List[str]:
        try:
            return sorted(os.listdir(self.imp.p(*LAVORI)))
        except OSError:
            return []

    def in_corso(self) -> Optional[dict]:
        d = leggi_json(self.imp.p(*IN_CORSO))
        if isinstance(d, dict) and time.time() - int(d.get("inizio") or 0) < ATTESA_SCRIPT + 300:
            return d
        return None

    def accoda(self, lavoro: dict) -> None:
        tipo = str(lavoro.get("tipo") or "")
        coda = tipo if tipo in SENZA_ATTESA else lavoro["id"]
        nome = f"{int(time.time() * 1000):015d}-{secrets.token_hex(3)}-{coda}.json"
        tmp = self.imp.p(*TMP, nome)
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump(lavoro, f)
        os.replace(tmp, self.imp.p(*LAVORI, nome))

    def stato(self, utente: str) -> dict:
        stato = leggi_json(self.imp.p(*STATO))
        coda, corso = self.coda(), self.in_corso()
        vecchio = not isinstance(stato, dict) or time.time() - int(stato.get("generato") or 0) > 120
        if vecchio and not coda and not corso:
            with self.blocco:
                if not self.coda():
                    self.accoda({"tipo": "stato"})
                    coda = self.coda()
        if not isinstance(stato, dict):
            stato = {"console": VERSIONE, "generato": 0, "profilo": {"id": self.imp.profilo, "nome": self.imp.profilo,
                                                                      "stato": ""},
                     "dominio": self.imp.dominio, "estensioni": 0, "fermo": True, "errori": [], "avvisi": [],
                     "moduli": [], "esiti": [], "in_attesa": True}
        stato["utente"] = utente
        if corso:
            corso["uscita"] = leggi(self.imp.p(*IN_CORSO_TESTO))[-3000:]
        stato["in_corso"] = corso
        stato["in_coda"] = not corso and any(e_lavoro_vero(n) for n in coda)
        stato["aggiorno"] = bool(coda)
        return stato

    def azione(self, dati, utente: str) -> Tuple[int, dict]:
        if not isinstance(dati, dict):
            return 400, {"errore": "richiesta non valida"}
        mid, aid = dati.get("modulo"), dati.get("azione")
        if not (isinstance(mid, str) and isinstance(aid, str)
                and controlla.RE_ID.match(mid) and controlla.RE_ID.match(aid)):
            return 400, {"errore": "richiesta non valida"}
        stato = leggi_json(self.imp.p(*STATO), {}) or {}
        if stato.get("fermo"):
            return 409, {"errore": "le schede hanno errori: i pulsanti sono fermi finche' non si sistemano"}
        m = next((x for x in stato.get("moduli", []) if x.get("id") == mid), None)
        if not m or not any(a.get("id") == aid for a in m.get("azioni", [])):
            return 404, {"errore": "questo pulsante non c'e' piu': ricarica la pagina"}
        with self.blocco:
            if self.in_corso() or any(e_lavoro_vero(n) for n in self.coda()):
                return 409, {"errore": "c'e' gia' un lavoro in corso: aspetta che finisca"}
            lavoro = {"tipo": "azione", "id": secrets.token_hex(8), "utente": utente, "modulo": mid, "azione": aid,
                      "ora": int(time.time())}
            self.accoda(lavoro)
        return 200, {"id": lavoro["id"]}

    def esito(self, lid: str) -> Tuple[int, dict]:
        if not RE_LAVORO.match(lid):
            return 400, {"errore": "richiesta non valida"}
        try:
            nomi = os.listdir(self.imp.p(*ESITI))
        except OSError:
            nomi = []
        for n in nomi:
            if n.endswith(f"-{lid}.json"):
                e = leggi_json(self.imp.p(*ESITI, n))
                if isinstance(e, dict):
                    return 200, e
        return 404, {"errore": "non trovato"}


def leggi_pagina() -> str:
    with open(os.path.join(QUI, "pagina.html"), encoding="utf-8") as f:
        return f.read().replace("@@VERSIONE@@", VERSIONE)


def leggi_icona() -> bytes:
    with open(os.path.join(QUI, "icona.svg"), "rb") as f:
        return f.read()


def gestore_per(servizio: Servizio):
    pagina, icona = leggi_pagina().encode("utf-8"), leggi_icona()

    class Gestore(http.server.BaseHTTPRequestHandler):
        server_version = "takit-console"
        sys_version = ""
        timeout = 15

        def log_message(self, *a):
            pass

        def _manda(self, codice: int, dati, tipo: str = "application/json; charset=utf-8") -> None:
            corpo = dati if isinstance(dati, bytes) else json.dumps(dati, ensure_ascii=False).encode("utf-8")
            self.send_response(codice)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def _utente(self) -> str:
            """L'amministratore che il login ha fatto entrare: lo scrive l'ingresso, dopo aver tolto
            quello che eventualmente manda il browser. Senza, la richiesta non e' passata dal login."""
            u = (self.headers.get("X-Authentik-Username") or "").strip()
            return u if RE_UTENTE.match(u) else ""

        def do_GET(self):  # noqa: N802
            u = urllib.parse.urlsplit(self.path)
            if u.path == "/icona.svg":
                return self._manda(200, icona, "image/svg+xml")
            utente = self._utente()
            if not utente:
                return self._manda(403, {"errore": "serve il login"})
            if u.path in ("/", "/index.html"):
                return self._manda(200, pagina, "text/html; charset=utf-8")
            if u.path == "/api/stato":
                return self._manda(200, servizio.stato(utente))
            if u.path == "/api/esito":
                codice, risposta = servizio.esito((urllib.parse.parse_qs(u.query).get("id") or [""])[0])
                return self._manda(codice, risposta)
            self._manda(404, {"errore": "non trovato"})

        def do_POST(self):  # noqa: N802
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n < 0 or n > 16384:
                return self._manda(413, {"errore": "richiesta non valida"})
            try:
                dati = json.loads(self.rfile.read(n).decode("utf-8") or "null")
            except (ValueError, UnicodeDecodeError):
                return self._manda(400, {"errore": "richiesta non valida"})
            utente = self._utente()
            if not utente:
                return self._manda(403, {"errore": "serve il login"})
            # contro i siti che provano a far cliccare il browser dell'amministratore
            origine = urllib.parse.urlsplit(self.headers.get("Origin") or "").netloc
            if self.headers.get("X-Takit-Console") != "1" or (origine and origine != self.headers.get("Host")):
                return self._manda(403, {"errore": "richiesta non accettata"})
            if urllib.parse.urlsplit(self.path).path != "/api/azione":
                return self._manda(404, {"errore": "non trovato"})
            codice, risposta = servizio.azione(dati, utente)
            self._manda(codice, risposta)

    return Gestore


def cmd_servi(imp: Impianto) -> int:
    for d in (LAVORI, TMP):
        os.makedirs(imp.p(*d), exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", imp.porta), gestore_per(Servizio(imp)))
    server.daemon_threads = True
    print(f"console takit {VERSIONE} in ascolto su 127.0.0.1:{imp.porta}, profilo {imp.profilo}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


# --------------------------------------------------------------------------
# L'anteprima: la stessa pagina in un file solo, da aprire senza server
# --------------------------------------------------------------------------
def anteprima(imp: Impianto, utente: str = "anteprima") -> str:
    """La pagina con dentro lo stato di adesso. I pulsanti si vedono ma non fanno nulla."""
    stato = genera_stato(imp)
    stato.update(utente=utente, in_corso=None, in_coda=False, aggiorno=False)
    esiti = {}
    for e in stato["esiti"]:
        for n in os.listdir(imp.p(*ESITI)):
            if n.endswith(f"-{e['id']}.json"):
                esiti[e["id"]] = leggi_json(imp.p(*ESITI, n), {})
    finto = json.dumps({"stato": stato, "esiti": esiti}, ensure_ascii=False).replace("</", "<\\/")
    icona = "data:image/svg+xml;base64," + base64.b64encode(leggi_icona()).decode("ascii")
    pagina = leggi_pagina().replace("/icona.svg", icona)
    return pagina.replace("<script>", f"<script>window.STATO_FINTO={finto};</script>\n<script>", 1)


def main(argomenti: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Console takit: la pagina unica dello stack.")
    sotto = ap.add_subparsers(dest="comando", required=True)
    for nome, aiuto in (("servi", "il servizio web"), ("lavora", "esegue le richieste in coda"),
                        ("stato", "stampa lo stato che la pagina mostrerebbe"),
                        ("anteprima", "scrive la pagina in un file solo")):
        c = sotto.add_parser(nome, help=aiuto)
        c.add_argument("--impianto", required=True, help="il file che dice profilo ed estensioni di questo server")
        if nome == "lavora":
            c.add_argument("--sempre", action="store_true", help="resta in attesa di nuove richieste")
        if nome == "anteprima":
            c.add_argument("--esce", required=True, help="il file da scrivere")
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 2
    if a.comando == "servi":
        return cmd_servi(imp)
    if a.comando == "lavora":
        return cmd_lavora(imp, a.sempre)
    if a.comando == "stato":
        print(json.dumps(genera_stato(imp), ensure_ascii=False, indent=1))
        return 0
    with open(a.esce, "w", encoding="utf-8") as f:
        f.write(anteprima(imp))
    print(f"✔ anteprima scritta in {a.esce}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
