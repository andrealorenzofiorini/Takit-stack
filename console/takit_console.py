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
import salute  # noqa: E402
from impianto import (ATTESA_SCRIPT, Impianto, ambiente_azione, carica_stack, e_installato,  # noqa: E402,F401
                      file_sicuro, ha_servizi, lancia_e_segui, leggi, leggi_impianto, leggi_installati, leggi_json,
                      leggi_segreti, moduli_in_uso, nascondi_segreti, pulisci_uscita, scrivi, scrivi_json, togli)

# quello che la console sa fare da sola su ogni modulo che ha i suoi servizi: non sta nelle schede
AZIONI_DI_SISTEMA = {"sistema-installa": "Installa", "sistema-spegni": "Spegni", "sistema-riavvia": "Riavvia",
                     "sistema-registro": "Mostra il registro"}

VERSIONE = "2.0.0-alfa.1"

LAVORI = ("servizio", "lavori")          # ci scrive il servizio web, li svuota chi lavora
TMP = ("servizio", "tmp")
STATO = ("pubblico", "stato.json")       # da qui in giu' scrive solo chi lavora
ESITI = ("pubblico", "esiti")
IN_CORSO = ("pubblico", "in-corso.json")
IN_CORSO_TESTO = ("pubblico", "in-corso.txt")
BLOCCO = ("pubblico", ".blocco")

RE_LAVORO = re.compile(r"^[0-9a-f]{16}$")
RE_UTENTE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@-]{0,63}$")

ESITI_TENUTI = 40
LAVORO_MAX = 4096           # una richiesta piu' grande di cosi' non e' una richiesta
SENZA_ATTESA = ("stato",)   # lavori di servizio: non occupano la console


# --------------------------------------------------------------------------
# Lo stato: quello che la pagina mostra, costruito dalle schede
# --------------------------------------------------------------------------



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
    pagina = m.get("pagina") if m.get("formato") in (2, 3) else None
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
    misure = {} if errori else salute.misura_tutti(s, imp)
    installati, presenti = leggi_installati(imp), leggi_segreti(imp)

    def sistema(mid: str, m: dict) -> Optional[dict]:
        """Per i moduli che si installano da qui: a che punto sono e che cosa manca per installarli."""
        if not ha_servizi(m):
            return None
        voce = installati.get(mid) or {}
        return {"installato": bool(voce), "acceso": bool(voce.get("acceso")), "quando": int(voce.get("quando") or 0),
                "mancano": [s.moduli[x]["nome"] for x in m["richiede"]
                            if x in s.moduli and not e_installato(s.moduli[x], x, installati)],
                "segreti": [n for n in m.get("segreti_forniti", []) if not presenti.get(n)]}

    moduli = []
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        ultimo = next((e for e in esiti if e.get("modulo") == mid), None)
        moduli.append({
            "id": mid, "nome": m["nome"], "descrizione": m["descrizione"], "tipo": m["tipo"], "stato": m["stato"],
            "estensione": s.estensione_di.get(mid) or "",
            "icona": m.get("icona", "") if m.get("formato") in (2, 3) else "",
            "oggi": {"fornitore": m["oggi"]["fornitore"], "nota": m["oggi"]["nota"]},
            "origine": {k: m["origine"][k] for k in ("progetto", "indirizzo", "licenza", "uso")},
            "indirizzi": [_indirizzo(imp, i) for i in m["indirizzi"]],
            "dati": [d["nome"] for d in m["dati"]], "segreti": len(m["segreti"]),
            "azioni": [{"id": a["id"], "nome": a["nome"], "descrizione": a["descrizione"],
                        "evidenza": bool(a.get("evidenza")), "conferma": a.get("conferma") or ""}
                       for a in controlla.azioni_di(m)],
            "apri": _apri(imp, m),
            "ultimo": ultimo,
            "sistema": sistema(mid, m),
            "salute": misure.get(mid) or {"tipo": "ignoto", "testo": ""},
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
    if aid in AZIONI_DI_SISTEMA:
        if not ha_servizi(m):
            return chiudi(2, f"ERRORE: {m['nome']} non ha i suoi servizi: non si installa da qui.")
        if not imp.file:
            return chiudi(2, "ERRORE: manca il file dell'impianto: il motore non sa dove lavorare.")
        esito["nome"] = f"{m['nome']}: {AZIONI_DI_SISTEMA[aid]}"
        scrivi_json(imp.p(*IN_CORSO), {"id": esito["id"], "nome": esito["nome"], "utente": utente,
                                       "inizio": esito["inizio"]})
        # il motore e' quello che sta accanto a questa console, non uno preso dalla cartella delle schede
        comando = [sys.executable, os.path.join(RADICE_STACK, "strumenti", "motore.py"), "modulo", "--fai", aid[8:],
                   "--modulo", mid, "--impianto", imp.file]
        codice, uscita = lancia_e_segui(comando, RADICE_STACK, ambiente_azione(imp, mid, s.cartella_di[mid], utente),
                                        imp.p(*IN_CORSO_TESTO))
        return chiudi(codice, nascondi_segreti(uscita, leggi_segreti(imp)))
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
    return chiudi(codice, nascondi_segreti(uscita, leggi_segreti(imp)))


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
        di_sistema = bool(m) and aid in AZIONI_DI_SISTEMA and bool(m.get("sistema"))
        if not m or not (di_sistema or any(a.get("id") == aid for a in m.get("azioni", []))):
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
