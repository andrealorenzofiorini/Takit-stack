"""Prove della verifica automatica delle versioni nuove dell'Hub di ICARO (13/12/2026): la lettura delle immagini dal
registro (strumenti/registri.py), il controllo leggero e la prova su una copia (moduli/hub-icaro/prova/), con un
registro finto, un Docker finto e le pagine di una copia finte. La copia del database si prova anche con un PostgreSQL
vero, se sul computer delle prove c'e'."""
import base64
import glob
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import prova_hub_icaro as hub  # noqa: E402  (l'impianto finto della preparazione si riusa qui)
import registri  # noqa: E402

PROVA = os.path.join(hub.MODULO, "prova")
OCI_INDICE = "application/vnd.oci.image.index.v1+json"
OCI_MANIFESTO = "application/vnd.oci.image.manifest.v1+json"
DOCKER_MANIFESTO = "application/vnd.docker.distribution.manifest.v2+json"
LAVORATORE = ["/usr/local/bin/supercronic", "-passthrough-logs", "/home/pi/crontab.worker"]
PROGETTO = "takit-prova-hub-icaro"
CONTATTO = "privacy@esempio.org"
SEGRETO_HUB = "segreto-dentro-i-dati-dell-hub"
SEGRETI_PROVATI = (hub.TOKEN, "segreto-del-database", SEGRETO_HUB)


def impronta(dati: bytes) -> str:
    return "sha256:" + hashlib.sha256(dati).hexdigest()


def porta_chiusa() -> int:
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    return porta


class RegistroFinto(http.server.BaseHTTPRequestHandler):
    """Il registro del gestore di ICARO, come ghcr.io: /token con utente e token, poi indici e manifesti
    (/v2/.../manifests/...) e configurazioni (/v2/.../blobs/...), che il registro rimanda a un altro indirizzo (/cdn/...)
    da cui arrivano senza l'accesso."""
    etichette: dict = {}         # (nome, etichetta) -> byte dell'indice (o del manifesto, per un'immagine sola)
    documenti: dict = {}         # impronta -> byte (manifesti e configurazioni)
    chieste: list = []           # (percorso, con l'intestazione Authorization?)
    token = hub.TOKEN
    vietato = False              # il token va, ma il gestore non concede la lettura
    manomesso = ""               # un'impronta per cui il registro manda un contenuto diverso

    def log_message(self, *a):
        pass

    def manda(self, codice, corpo=b"", tipo="application/json", rinvio=""):
        self.send_response(codice)
        self.send_header("Content-Type", tipo)
        if rinvio:
            self.send_header("Location", rinvio)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):  # noqa: N802
        auth = self.headers.get("Authorization") or ""
        type(self).chieste.append((self.path, bool(auth)))
        if re.match(r"^/token\?service=ghcr\.io&scope=repository:drmauro82/icaro-hub-(api|worker|edge):pull$", self.path):
            if auth != "Basic " + base64.b64encode(f"{hub.UTENTE}:{self.token}".encode()).decode():
                return self.manda(401, b'{"errors": [{"code": "UNAUTHORIZED"}]}')
            return self.manda(200, b'{"token": "dal-registro"}')
        m = re.match(r"^/v2/drmauro82/icaro-hub-(api|worker|edge)/(manifests|blobs)/([A-Za-z0-9_.:-]+)$", self.path)
        if m:
            if auth != "Bearer dal-registro":
                return self.manda(401, b'{"errors": [{"code": "UNAUTHORIZED"}]}')
            if self.vietato:
                return self.manda(403, b'{"errors": [{"code": "DENIED"}]}')
            nome, cosa, rif = m.groups()
            if cosa == "blobs":
                if rif not in self.documenti:
                    return self.manda(404)
                return self.manda(307, rinvio=f"http://127.0.0.1:{self.server.server_address[1]}/cdn/{rif}?firma=temporanea")
            dati = self.documenti.get(rif) if rif.startswith("sha256:") else self.etichette.get((nome, rif))
            if dati is None:
                return self.manda(404, b'{"errors": [{"code": "MANIFEST_UNKNOWN"}]}')
            if rif == self.manomesso:
                dati = dati.replace(b'"schemaVersion": 2', b'"schemaVersion":  2')
            return self.manda(200, dati, json.loads(dati).get("mediaType") or OCI_MANIFESTO)
        m = re.match(r"^/cdn/(sha256:[0-9a-f]{64})\?firma=temporanea$", self.path)
        if m and m.group(1) in self.documenti:
            return self.manda(200, self.documenti[m.group(1)], "application/octet-stream")
        self.manda(404)


class ConRegistro(unittest.TestCase):
    """Un registro finto acceso per ogni prova; pubblica() vi mette le tre immagini di una versione."""
    base = ""

    def avvia_registro(self):
        self.R = type("R", (RegistroFinto,), {"etichette": {}, "documenti": {}, "chieste": []})
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.R)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url_registro = f"http://127.0.0.1:{server.server_address[1]}"

    def pubblica(self, versione, etichetta=None, patto=None, architetture=("amd64", "arm64"), senza=(), indice=True,
                 in_piu=None):
        """Le immagini api, worker ed edge di una versione, come le pubblica il rilascio di ICARO: per ogni etichetta un
        indice con un'immagine per tipo di processore (piu' una voce "unknown", le attestazioni). Il Docker finto le
        "scarica" con le stesse impronte (registro.json). Restituisce {nome: impronta dell'etichetta}."""
        voci = {}
        for nome in ("api", "worker", "edge"):
            if nome in senza:
                self.R.etichette.pop((nome, versione), None)
                continue
            etichette = {"org.opencontainers.image.version": versione if etichetta is None else etichetta,
                         "org.opencontainers.image.source": "https://github.com/drmauro82/icaro"}
            if patto is not None and nome == "api":
                etichette["org.icaro.patto-stack"] = patto
            if nome == "api":
                etichette.update(in_piu or {})
            comando = {"api": ["python3", "app.py"], "worker": LAVORATORE, "edge": ["nginx", "-g", "daemon off;"]}[nome]
            config = json.dumps({"architecture": "amd64", "os": "linux", "config": {
                "Labels": etichette, "User": "" if nome == "edge" else "pi", "Cmd": comando,
                "WorkingDir": "/home/pi/icaro-server", "ExposedPorts": {"80/tcp" if nome == "edge" else "5000/tcp": {}}}}).encode()
            manifesto = json.dumps({"schemaVersion": 2, "mediaType": OCI_MANIFESTO if indice else DOCKER_MANIFESTO,
                                    "config": {"mediaType": "application/vnd.oci.image.config.v1+json",
                                               "digest": impronta(config), "size": len(config)}, "layers": []}).encode()
            self.R.documenti[impronta(config)] = config
            self.R.documenti[impronta(manifesto)] = manifesto
            principale = manifesto
            if indice:
                elenco = [{"mediaType": OCI_MANIFESTO, "digest": impronta(manifesto), "size": len(manifesto),
                           "platform": {"architecture": a, "os": "linux"}} for a in architetture]
                elenco.append({"mediaType": OCI_MANIFESTO, "digest": impronta(b"attestazioni-" + nome.encode()), "size": 9,
                               "platform": {"architecture": "unknown", "os": "unknown"}})
                principale = json.dumps({"schemaVersion": 2, "mediaType": OCI_INDICE, "manifests": elenco}).encode()
            self.R.etichette[(nome, versione)] = principale
            voci[nome] = {"impronta": impronta(principale), "etichetta": etichette["org.opencontainers.image.version"],
                          "cmd": comando}
        if self.base:
            percorso = os.path.join(self.base, "registro.json")
            tutte = json.loads(hub.leggi(percorso)) if os.path.exists(percorso) else {}
            tutte[versione] = voci
            hub.scrivi(percorso, json.dumps(tutte))
        return {n: v["impronta"] for n, v in voci.items()}


class Descrizione(ConRegistro):
    """registri.descrizione(): com'e' fatta un'etichetta di un'immagine, senza scaricarla."""

    def setUp(self):
        self.avvia_registro()

    def descrivi(self, nome="api", etichetta="9.9.2", architettura="amd64", token=hub.TOKEN):
        return registri.descrizione(f"ghcr.io/drmauro82/icaro-hub-{nome}", etichetta, hub.UTENTE, token, architettura,
                                    base=self.url_registro)

    def test_da_un_indice_la_configurazione_per_questo_processore_e_l_impronta_che_annota_docker(self):
        impronte = self.pubblica("9.9.2", patto="1")
        d = self.descrivi()
        self.assertEqual(d["impronta"], impronte["api"])
        self.assertEqual(d["configurazione"], {
            "etichette": {"org.opencontainers.image.version": "9.9.2", "org.opencontainers.image.source":
                          "https://github.com/drmauro82/icaro", "org.icaro.patto-stack": "1"},
            "utente": "pi", "avvio": [], "comando": ["python3", "app.py"], "cartella": "/home/pi/icaro-server",
            "porte": ["5000/tcp"]})
        self.assertEqual(self.descrivi("worker", architettura="arm64")["configurazione"]["comando"], LAVORATORE)
        # l'accesso va al registro, non all'indirizzo da cui arrivano le configurazioni
        chieste = self.R.chieste
        self.assertTrue(chieste[0][0].startswith("/token?") and chieste[0][1])
        self.assertTrue([c for c in chieste if c[0].startswith("/cdn/")])
        self.assertFalse([c for c in chieste if c[0].startswith("/cdn/") and c[1]])
        self.assertTrue(all(a for p, a in chieste if p.startswith("/v2/")))

    def test_un_immagine_sola_senza_indice(self):
        impronte = self.pubblica("9.9.2", indice=False)
        d = self.descrivi()
        self.assertEqual(d["impronta"], impronte["api"])
        self.assertEqual(d["configurazione"]["etichette"]["org.opencontainers.image.version"], "9.9.2")

    def test_quello_che_manca_e_quello_che_non_si_puo_leggere(self):
        self.pubblica("9.9.2", architetture=("arm64",))
        self.assertEqual(self.descrivi(), {"impronta": impronta(self.R.etichette[("api", "9.9.2")]), "manca": "linux/amd64"})
        self.assertEqual(self.descrivi(etichetta="9.9.3"), {"assente": True})
        self.assertIsNone(self.descrivi(token="ghp_" + "x" * 36))           # token che il registro non accetta
        self.R.vietato = True
        self.assertIsNone(self.descrivi())                                  # lettura non concessa
        self.assertIsNone(registri.descrizione("ghcr.io/drmauro82/icaro-hub-api", "9.9.2", hub.UTENTE, "", "amd64",
                                               base=self.url_registro))

    def test_un_contenuto_che_non_e_quello_della_sua_impronta_o_un_registro_che_non_risponde(self):
        self.pubblica("9.9.2")
        indice = json.loads(self.R.etichette[("api", "9.9.2")])
        self.R.manomesso = indice["manifests"][0]["digest"]
        with self.assertRaisesRegex(registri.Errore, "il manifesto dell'immagine non corrisponde alla sua impronta"):
            self.descrivi()
        with self.assertRaisesRegex(registri.Errore, "registro delle immagini non raggiungibile"):
            registri.descrizione("ghcr.io/drmauro82/icaro-hub-api", "9.9.2", hub.UTENTE, hub.TOKEN, "amd64",
                                 base=f"http://127.0.0.1:{porta_chiusa()}")


# Un Docker finto per la prova di versione, in Python: le immagini in un file JSON, i comandi in un registro (mai il
# token). Le immagini si "scaricano" con le impronte del registro finto (registro.json). La copia dell'Hub: i comandi
# "compose" segnano i servizi accesi; "exec" nel programma della copia esegue qui le domande dello stack (domande.py),
# verso le pagine finte, con le sole variabili passate con -e. Con TAKIT_PROVA_POSTGRES_VERI i due database (quello in
# uso e quello della copia) sono due PostgreSQL veri. File nella cartella della prova che cambiano il comportamento:
# "acceso" (database in uso acceso), "database-rotto", "compose-rotto", "copia-db-muta", "carico-rotto", "copia-ferma",
# "copia-lenta", "orari-rotti", "spostata-<nome>", "estensioni", "dimensione" (MB delle tabelle da copiare).
DOCKER_VERSIONE = r'''#!/usr/bin/env python3
import hashlib, json, os, subprocess, sys
BASE = __BASE__
def c(nome): return os.path.join(BASE, nome)
def ce(nome): return os.path.exists(c(nome))
def carica(nome, vuoto):
    try:
        return json.load(open(c(nome)))
    except (OSError, ValueError):
        return vuoto
stato = carica("docker.json", {"immagini": {}, "copia": []})
def salva(): json.dump(stato, open(c("docker.json"), "w"))
a = sys.argv[1:]
with open(c("docker.txt"), "a") as f:
    f.write(" ".join(a) + "\n")
conf = None
if a[:1] == ["--config"]:
    conf, a = a[1], a[2:]
PROGETTO = os.environ.get("TAKIT_PROVA_PROGETTO", "-")
VERI = json.loads(os.environ.get("TAKIT_PROVA_POSTGRES_VERI") or "{}")
if a[:1] == ["login"]:
    if sys.stdin.read() != __TOKEN__:
        print("Error response from daemon: Get https://ghcr.io/v2/: unauthorized"); sys.exit(1)
    os.makedirs(conf, exist_ok=True)
    open(os.path.join(conf, "config.json"), "w").write("{}")
    print("Login Succeeded"); sys.exit(0)
if a[:1] == ["pull"]:
    nome = a[1]
    repo, _, v = nome.rpartition(":")
    breve = repo.rsplit("-", 1)[1]
    if not conf or not os.path.exists(os.path.join(conf, "config.json")):
        print("Error response from daemon: denied"); sys.exit(1)
    voce = carica("registro.json", {}).get(v, {}).get(breve)
    if voce is None:
        print("Error response from daemon: manifest unknown"); sys.exit(1)
    impronta = voce["impronta"]
    if ce("spostata-" + breve):
        impronta = "sha256:" + hashlib.sha256(impronta.encode()).hexdigest()
    stato["immagini"][nome] = {"etichette": {"org.opencontainers.image.version": voce["etichetta"]},
                               "impronte": [repo + "@" + impronta], "cmd": voce["cmd"]}
    salva(); print("Status: Downloaded newer image for " + nome); sys.exit(0)
if a[:2] == ["image", "inspect"]:
    if a[2] == "--format":
        formato, nome = a[3], a[4]
        i = stato["immagini"].get(nome)
        if i is None: sys.exit(1)
        if "RepoDigests" in formato: print("\n".join(i["impronte"]))
        elif ".Config.Cmd" in formato: print(json.dumps(i["cmd"]))
        else: print(i["etichette"].get(formato.split('"')[1], "<no value>"))
        sys.exit(0)
    sys.exit(0 if a[2] in stato["immagini"] else 1)
if a[:2] == ["image", "ls"]:
    for nome in stato["immagini"]:
        r, _, t = nome.rpartition(":")
        if r == a[-1]: print(t)
    sys.exit(0)
if a[:1] == ["tag"]:
    if a[1] not in stato["immagini"]: sys.exit(1)
    stato["immagini"][a[2]] = dict(stato["immagini"][a[1]]); salva(); sys.exit(0)
if a[:1] == ["rmi"]:
    for nome in a[1:]: stato["immagini"].pop(nome, None)
    salva(); sys.exit(0)
if a[:1] == ["compose"]:
    if ce("compose-rotto"):
        print("Error response from daemon: no space left on device"); sys.exit(1)
    stato["copia"] = sorted(set(stato.get("copia", [])) | set(a[a.index("-d") + 1:] if "-d" in a else [])); salva(); sys.exit(0)
if a[:2] == ["inspect", "-f"]:
    nome = a[3]
    if nome == "takit-hub-icaro-db-1": print("true" if ce("acceso") else "false")
    elif nome == PROGETTO + "-hub-icaro-api-1":
        print("true" if "hub-icaro-api" in stato.get("copia", []) and not ce("copia-ferma") else "false")
    else: print("false")
    sys.exit(0)
if a[:1] == ["logs"]:
    print("icaro-docker: avvio")
    print("psycopg2.OperationalError: FATAL: password authentication failed for user icaro_user (segreto-del-database)")
    sys.exit(0)
if a[:1] == ["run"]:
    if ce("orari-rotti"):
        print('time="2026-12-13T04:40:00Z" level=error msg="failed to parse crontab" error="bad crontab line: 61 * * * *"'); sys.exit(1)
    sys.exit(0)
if a[:1] == ["exec"]:
    resto, variabili, ingresso = a[1:], [], False
    while resto and resto[0].startswith("-"):
        if resto[0] == "-i": ingresso, resto = True, resto[1:]
        elif resto[0] == "-e": variabili, resto = variabili + [resto[1]], resto[2:]
        else: resto = resto[1:]
    contenitore, comando = resto[0], resto[1:]
    testo = sys.stdin.read() if ingresso else None
    if contenitore == PROGETTO + "-hub-icaro-db-1" and "hub-icaro-db" not in stato.get("copia", []): sys.exit(1)
    if contenitore in VERI:
        if "-h" in comando:
            i = comando.index("-h"); comando = comando[:i] + comando[i + 2:]
        r = subprocess.run(comando, input=testo, text=True, capture_output=True, env=dict(os.environ, PGHOST=VERI[contenitore]))
        sys.stdout.write(r.stdout); sys.stderr.write(r.stderr); sys.exit(r.returncode)
    if contenitore == "takit-hub-icaro-db-1":
        if ce("database-rotto"): sys.exit(1)
        if comando[0] == "psql" and any("pg_total_relation_size" in x for x in comando):
            print(open(c("dimensione")).read().strip() if ce("dimensione") else "12")
        elif comando[0] == "psql" and any("pg_extension" in x for x in comando):
            print(open(c("estensioni")).read().strip() if ce("estensioni") else
                  "fuzzystrmatch\npostgis\npostgis_raster\npostgis_tiger_geocoder\npostgis_topology")
        elif comando[0] == "pg_dump":
            print("SET statement_timeout = 0;\nCREATE SCHEMA public;\nCOMMENT ON SCHEMA public IS 'standard public schema';\n"
                  "CREATE TABLE public.missioni (id integer, nome text);\nCOPY public.missioni (id, nome) FROM stdin;\n"
                  "1\tRicerca al Campo dei Fiori\n\\.")
        sys.exit(0)
    if contenitore == PROGETTO + "-hub-icaro-db-1":
        if comando[0] == "pg_isready": sys.exit(1 if ce("copia-db-muta") else 0)
        if testo is not None:
            open(c("caricato.sql"), "w").write(testo)
            if ce("carico-rotto"):
                print('ERROR:  invalid input syntax for type integer: "uno"')
                print('CONTEXT:  COPY missioni, line 1: "uno\tdato riservato di una missione"')
                sys.exit(3)
        else:
            with open(c("estensioni-create.txt"), "a") as f: f.write(comando[-1] + "\n")
        sys.exit(0)
    if contenitore == PROGETTO + "-hub-icaro-api-1":
        if "hub-icaro-api" not in stato.get("copia", []) or ce("copia-ferma"): sys.exit(1)
        if testo and "def domande" in testo:
            ambiente = {"PATH": os.environ["PATH"], "TAKIT_PAGINE_DELLA_COPIA": os.environ.get("TAKIT_PAGINE_DELLA_COPIA", "")}
            ambiente.update({n: os.environ.get(n, "") for n in variabili})
            r = subprocess.run([sys.executable, "-I", "-"], input=testo, text=True, capture_output=True, env=ambiente)
            sys.stdout.write(r.stdout); sys.stderr.write(r.stderr); sys.exit(r.returncode)
        sys.exit(1 if ce("copia-lenta") else 0)
    sys.exit(1)
sys.exit(0)
'''


class PagineFinte(http.server.BaseHTTPRequestHandler):
    """Le pagine della copia dell'Hub (nginx di ICARO davanti al programma), come risponde un Hub che va."""
    versione = "9.9.2"
    emittente = ""
    risposte: dict = {}          # percorso -> (codice, corpo), al posto di quelle di un Hub che va
    chieste: list = []

    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        type(self).chieste.append(self.path)
        buone = {
            "/api/health": (200, json.dumps({"ok": True, "version": self.versione, "overall": "degraded", "loggedIn": False})),
            "/api/auth/oidc/status": (200, json.dumps({"enabled": True, "issuer": self.emittente, "button_label": "Accedi"})),
            "/api/privacy": (200, f'<html><body><p>Contatto: <a href="mailto:{CONTATTO}">{CONTATTO}</a></p></body></html>'),
            "/": (200, '<!DOCTYPE html>\n<HTML lang="it"><head><title>ICARO</title></head><body></body></HTML>'),
            "/socket.io/?EIO=4&transport=polling": (200, '0{"sid":"Jk3a9","upgrades":["websocket"],"pingInterval":25000,'
                                                         '"pingTimeout":20000,"maxPayload":1000000}'),
        }
        codice, corpo = self.risposte.get(self.path) or buone.get(self.path) or (404, "")
        dati = corpo.encode()
        self.send_response(codice)
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)


class Impianto(ConRegistro):
    """L'Hub 9.9.1 installato come lo installa la console (prepara.sh, con il login e il registro finti), e la versione
    9.9.2 appena pubblicata dal gestore di ICARO."""

    def setUp(self):
        hub.Preparazione.setUp(self)                    # Authentik finto, segreti, cartelle (self.base, self.dati, ...)
        hub.scrivi(self.docker, DOCKER_VERSIONE.replace("__BASE__", repr(self.base)).replace("__TOKEN__", repr(hub.TOKEN)))
        hub.scrivi(self.provate, "# le versioni provate di questa prova\n9.9.1\n")
        self.avvia_registro()
        self.impronte = {v: self.pubblica(v) for v in ("9.9.1", "9.9.2")}
        self.segna("acceso")
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        self.compatibili = os.path.join(self.hub, "versioni-compatibili.txt")
        self.login = dict(r.split("=", 1) for r in hub.leggi(os.path.join(self.hub, "login.env")).split("\n") if r)
        hub.scrivi(os.path.join(self.hub, "dati", "hub_secrets.json"), json.dumps({"chiave": SEGRETO_HUB}))
        self.P = type("P", (PagineFinte,), {"emittente": self.login["ICARO_OIDC_ISSUER"], "risposte": {}, "chieste": []})
        pagine = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.P)
        threading.Thread(target=pagine.serve_forever, daemon=True).start()
        self.addCleanup(pagine.server_close)
        self.addCleanup(pagine.shutdown)
        self.url_pagine = f"http://127.0.0.1:{pagine.server_address[1]}"
        self.volte = 0

    segna = hub.Preparazione.segna
    prepara = hub.Preparazione.prepara
    immagini = hub.Preparazione.immagini

    def comandi(self):
        """I comandi dati a Docker finora, uno per riga."""
        return [r for r in hub.Preparazione.docker_ha_fatto(self) if r]

    def prova(self, versione="9.9.2", a_fondo=False, **in_piu):
        """prova/prova-versione.sh come lo lancia il motore, con una cartella vuota tutta sua. Controlla anche, ogni
        volta, che nessun segreto finisca sullo schermo o nel motivo dell'esito."""
        self.volte += 1
        cartella = os.path.join(self.base, f"prova-{self.volte}")
        os.makedirs(cartella)
        ambiente = {"PATH": os.environ["PATH"], "HOME": self.base, "TAKIT_DATI": self.dati, "TAKIT_SEGRETI": self.segreti,
                    "TAKIT_DOMINIO": "lab.esempio.org", "TAKIT_IMPIANTO": self.file, "TAKIT_DOCKER": self.docker,
                    "TAKIT_HUB_ICARO_PROVATE": self.provate, "TAKIT_PROVA_SENZA_CHOWN": "1",
                    "TAKIT_REGISTRO_DI_PROVA": self.url_registro, "TAKIT_PROVA_PROCESSORE": "x86_64",
                    "TAKIT_VERSIONE_DA_PROVARE": versione, "TAKIT_VERSIONE_IN_USO": "9.9.1", "TAKIT_VERSIONE_PROVATA": "9.9.1",
                    "TAKIT_PROVA": cartella, "TAKIT_PROVA_PROGETTO": PROGETTO, "HUB_ICARO_VERSIONE": versione,
                    "TAKIT_PAGINE_DELLA_COPIA": self.url_pagine, "TAKIT_PROVA_ATTESA_AVVIO": "2",
                    "TAKIT_PROVA_ATTESA_DOMANDE": "2", "TAKIT_PROVA_ATTESA_DB": "2", "TAKIT_PROVA_PAUSA": "0.2"}
        if a_fondo:
            ambiente["TAKIT_PROVA_A_FONDO"] = "1"
        ambiente.update(in_piu)
        r = subprocess.run(["bash", os.path.join(PROVA, "prova-versione.sh")], capture_output=True, text=True, env=ambiente,
                           timeout=120)
        testo = r.stdout + r.stderr
        percorso = os.path.join(cartella, "esito.txt")
        esito = hub.leggi(percorso).strip() if os.path.exists(percorso) else ""
        for segreto in SEGRETI_PROVATI + (self.login["ICARO_OIDC_CLIENT_SECRET"],):
            self.assertNotIn(segreto, testo)
            self.assertNotIn(segreto, esito)
        return r.returncode, testo, esito, cartella

    def riga(self, versione):
        i = self.impronte[versione]
        return f"{versione} api={i['api']} worker={i['worker']} edge={i['edge']}"


class ControlloLeggero(Impianto):
    """Il controllo leggero: legge dal registro le tre immagini della versione, senza scaricarle."""

    def test_una_versione_con_le_immagini_giuste_e_da_verificare_su_una_copia(self):
        prima = len(self.comandi())
        codice, testo, esito, cartella = self.prova()
        self.assertEqual(codice, 4, testo)
        self.assertEqual(esito, "immagini corrette: prima dell'installazione si verificano su una copia dell'Hub")
        for nome in ("api", "worker", "edge"):
            self.assertIn(f"✔ {nome}: versione 9.9.2, impronta {self.impronte['9.9.2'][nome][7:19]}", testo)
        # le impronte lette restano per la prova su una copia
        self.assertEqual(hub.leggi(os.path.join(cartella, "impronte.txt")), self.riga("9.9.2") + "\n")
        # niente scaricato, niente acceso, niente annotato
        self.assertEqual(self.comandi()[prima:], [])
        self.assertFalse(os.path.exists(self.compatibili))
        self.assertNotIn("9.9.2 ", hub.leggi(os.path.join(self.hub, "versioni-viste.txt")))
        # le configurazioni delle immagini arrivano da un altro indirizzo, senza l'accesso
        self.assertEqual(len([c for c in self.R.chieste if c[0].startswith("/cdn/")]), 3)
        self.assertFalse([c for c in self.R.chieste if c[0].startswith("/cdn/") and c[1]])

    def test_le_novita_della_versione_se_il_gestore_le_scrive_nell_immagine(self):
        """(stack 2.12.0) La console fa leggere le novita' prima dell'aggiornamento: il controllo le lascia in
        novita.txt, e il motore le porta alla pagina. Senza le etichette non lascia niente."""
        _, _, _, cartella = self.prova()
        self.assertFalse(os.path.exists(os.path.join(cartella, "novita.txt")))
        self.pubblica("9.9.2", in_piu={"org.opencontainers.image.created": "2026-12-31T08:05:00Z",
                                       "org.icaro.novita": "- Pannello DRONI anche dal telefono\n- Meteo: corretto ECMWF\n"})
        codice, testo, _, cartella = self.prova()
        self.assertEqual(codice, 4, testo)
        self.assertEqual(hub.leggi(os.path.join(cartella, "novita.txt")),
                         "data: 31/12/2026\n- Pannello DRONI anche dal telefono\n- Meteo: corretto ECMWF\n")
        # solo la data, se il gestore non scrive le novita'; e una data scritta male non e' una data
        self.pubblica("9.9.2", in_piu={"org.opencontainers.image.created": "2027-01-02"})
        self.assertEqual(hub.leggi(os.path.join(self.prova()[3], "novita.txt")), "data: 2/1/2027\n")
        self.pubblica("9.9.2", in_piu={"org.opencontainers.image.created": "ieri"})
        self.assertFalse(os.path.exists(os.path.join(self.prova()[3], "novita.txt")))

    def test_il_patto_con_lo_stack_se_il_gestore_lo_scrive(self):
        self.pubblica("9.9.2", patto="1")
        codice, testo, _, _ = self.prova()
        self.assertEqual(codice, 4, testo)
        self.assertIn("✔ patto con lo stack: 1", testo)
        self.pubblica("9.9.2", patto="2")
        codice, testo, esito, _ = self.prova()
        self.assertEqual(codice, 1, testo)
        self.assertEqual(esito, "la 9.9.2 richiede un adeguamento dello stack (patto con lo stack \"2\", non previsto da "
                                "questa versione dello stack)")

    def test_rilasci_che_non_vanno(self):
        for versione, come, attesa in (
                ("9.9.3", {"senza": ("worker",)}, "il rilascio 9.9.3 di ICARO è incompleto: nel registro manca l'immagine worker"),
                ("9.9.4", {"etichetta": "9.9.0"}, "l'immagine api dichiara la versione \"9.9.0\", non la 9.9.4: da segnalare "
                                                  "al gestore di ICARO"),
                ("9.9.7", {"architetture": ("arm64",)}, "l'immagine api della 9.9.7 non esiste per il processore di questo "
                                                        "server (linux/amd64)")):
            with self.subTest(attesa):
                self.pubblica(versione, **come)
                codice, testo, esito, _ = self.prova(versione)
                self.assertEqual(codice, 1, testo)
                self.assertEqual(esito, attesa)

    def test_immagini_diverse_da_quelle_gia_note_con_lo_stesso_numero(self):
        altra = "sha256:" + "0" * 64
        with open(os.path.join(self.hub, "versioni-viste.txt"), "a", encoding="utf-8") as f:
            f.write(f"9.9.2 api={self.impronte['9.9.2']['api']} worker={altra} edge={self.impronte['9.9.2']['edge']}\n")
        codice, testo, esito, _ = self.prova()
        self.assertEqual(codice, 1, testo)
        self.assertEqual(esito, "l'immagine worker della 9.9.2 non è quella scaricata su questo server la prima volta: con "
                                "lo stesso numero di versione ci sono immagini diverse. Da segnalare al gestore di ICARO")
        hub.scrivi(self.provate, f"9.9.1\n9.9.2 api={altra}\n")
        codice, testo, esito, _ = self.prova()
        self.assertEqual(codice, 1, testo)
        self.assertIn("l'immagine api della 9.9.2 non è quella provata dai manutentori dello stack", esito)

    def test_quando_non_si_puo_dire_si_riprova(self):
        segreti = hub.leggi(self.segreti)
        for cosa, prepara, attesa in (
                ("versione", lambda: {"TAKIT_VERSIONE_DA_PROVARE": "9.9"}, "versione non valida (9.9)"),
                ("processore", lambda: {"TAKIT_PROVA_PROCESSORE": "sparc64"},
                 "tipo di processore non previsto per le immagini di ICARO (sparc64)"),
                ("token", lambda: setattr(self.R, "token", "ghp_" + "y" * 36) or {},
                 f"il registro non consente a {hub.UTENTE} di leggere l'immagine api: token scaduto o revocato, oppure "
                 "lettura non concessa dal gestore di ICARO"),
                ("lettura", lambda: setattr(self.R, "vietato", True) or {}, f"il registro non consente a {hub.UTENTE}"),
                ("registro", lambda: {"TAKIT_REGISTRO_DI_PROVA": f"http://127.0.0.1:{porta_chiusa()}"},
                 "registro delle immagini non raggiungibile"),
                ("accesso", lambda: hub.scrivi(self.segreti, "HUB_ICARO_DB_PASSWORD=segreto-del-database\n") or {},
                 "manca l'accesso alle immagini di ICARO: premere \"Accesso alle immagini di ICARO\" nella pagina del modulo")):
            with self.subTest(cosa):
                self.R.token, self.R.vietato = hub.TOKEN, False
                hub.scrivi(self.segreti, segreti)
                in_piu = prepara()
                codice, testo, esito, _ = self.prova(**in_piu)
                self.assertEqual(codice, 3, testo)
                self.assertTrue(esito.startswith(attesa), esito)


class ProvaSuUnaCopia(Impianto):
    """La prova a fondo: la versione nuova avviata su una copia dell'Hub, senza toccare quello in uso."""

    def test_una_versione_che_va_si_annota_e_l_aggiornamento_non_la_riscarica(self):
        prima = len(self.comandi())
        codice, testo, esito, cartella = self.prova(a_fondo=True)
        self.assertEqual(codice, 0, testo)
        self.assertEqual(esito, "l'Hub di ICARO 9.9.2 si avvia con una copia dei dati di questo server e risponde come "
                                "richiesto dallo stack")
        for atteso in ("✔ immagini scaricate e verificate", "✔ copia del database pronta", "✔ Hub di ICARO 9.9.2 avviato "
                       "sulla copia", "✔ stato, versione, login di questo server, pagina sulla privacy, pagine e collegamento "
                       "continuo corretti", "✔ il lavoratore legge i suoi orari"):
            self.assertIn(atteso, testo)
        # la versione si annota con le impronte lette dal registro; le immagini restano, con il nome dello stack
        self.assertEqual(hub.leggi(self.compatibili), self.riga("9.9.2") + "\n")
        for nome in ("api", "worker", "edge"):
            self.assertIn(f"takit/hub-icaro-{nome}:9.9.2", self.immagini())
        fatti = self.comandi()[prima:]
        # la copia: un progetto tutto suo, con il file dei servizi della prova; l'Hub in uso non si tocca
        compose = [r for r in fatti if r.startswith("compose ")]
        self.assertEqual(len(compose), 2)
        for r in compose:
            self.assertTrue(r.startswith(f"compose --project-name {PROGETTO} --project-directory {PROVA} --env-file "
                                         f"{self.segreti} -f {os.path.join(PROVA, 'compose.yaml')} up -d "), r)
        self.assertTrue(compose[0].endswith(" up -d hub-icaro-db") and compose[1].endswith(" up -d hub-icaro-api hub-icaro-pagine"))
        self.assertFalse([r for r in fatti if re.search(r"\b(stop|restart|kill|down)\b", r) or "takit-hub-icaro-api-1" in r
                          or "takit-hub-icaro-pagine-1" in r or "corrente" in r])
        # il database: solo lettura da quello in uso (estensioni e copia, senza i dati delle carte), poi nella copia le
        # stesse estensioni e la copia, senza la riga che creerebbe di nuovo lo schema
        dal_vero = [r for r in fatti if r.startswith("exec takit-hub-icaro-db-1 ")]
        self.assertEqual(len(dal_vero), 3)
        self.assertIn("pg_total_relation_size", dal_vero[0])
        self.assertIn("SELECT extname FROM pg_extension", dal_vero[1])
        self.assertIn("pg_dump -U icaro_user --schema=public --no-owner --no-privileges --exclude-table-data=osm_* "
                      "--exclude-table-data=overpass_cache --exclude-table-data=dem_rasters icaro_gis", dal_vero[2])
        self.assertEqual(hub.leggi(os.path.join(self.base, "estensioni-create.txt")).split("\n")[:-1],
                         [f'CREATE EXTENSION IF NOT EXISTS "{e}" CASCADE' for e in
                          ("fuzzystrmatch", "postgis", "postgis_raster", "postgis_tiger_geocoder", "postgis_topology")])
        caricato = hub.leggi(os.path.join(self.base, "caricato.sql"))
        self.assertNotIn("CREATE SCHEMA public;", caricato)
        self.assertIn("COMMENT ON SCHEMA public", caricato)
        self.assertIn("Ricerca al Campo dei Fiori", caricato)
        self.assertFalse(os.path.exists(os.path.join(cartella, "icaro.sql")))
        # i file della copia: login e impostazioni dell'Hub in uso, leggibili solo dall'amministratore, e i suoi dati
        for f in ("login.env", "hub.env"):
            self.assertEqual(hub.leggi(os.path.join(cartella, f)), hub.leggi(os.path.join(self.hub, f)))
            self.assertEqual(os.stat(os.path.join(cartella, f)).st_mode & 0o777, 0o600)
        self.assertEqual(hub.leggi(os.path.join(cartella, "dati", "hub_secrets.json")), json.dumps({"chiave": SEGRETO_HUB}))
        # le domande, attraverso le pagine della copia
        self.assertEqual(sorted(set(self.P.chieste)), sorted(["/api/health", "/api/auth/oidc/status", "/api/privacy", "/",
                                                              "/socket.io/?EIO=4&transport=polling"]))
        # il lavoratore: legge i suoi orari, senza rete e senza avviare i lavori
        self.assertEqual([r for r in fatti if r.startswith("run ")],
                         [f"run --rm --network none --user 1000:1000 --label com.docker.compose.project={PROGETTO} "
                          "--entrypoint /usr/local/bin/supercronic takit/hub-icaro-worker:9.9.2 -test /home/pi/crontab.worker"])

        # poi "Aggiorna alla 9.9.2": la preparazione la accetta e non riscarica nulla
        prima = len(self.comandi())
        codice, testo = self.prepara(HUB_ICARO_VERSIONE="9.9.2")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ versione 9.9.2 verificata su una copia su questo server", testo)
        self.assertIn("✔ immagini già scaricate e verificate", testo)
        self.assertEqual([r for r in self.comandi()[prima:] if " pull " in f" {r} "], [])
        self.assertEqual(hub.leggi(os.path.join(self.hub, "versione-in-uso")).strip(), "9.9.2")

    def test_una_versione_che_non_si_avvia_o_risponde_male_non_e_compatibile_e_le_immagini_si_tolgono(self):
        for cosa, prepara, attesa in (
                ("ferma", lambda: self.segna("copia-ferma"),
                 "l'Hub di ICARO 9.9.2 non si avvia con i dati di questo server: psycopg2.OperationalError: FATAL: password "
                 "authentication failed for user icaro_user (•••)"),
                ("privacy", lambda: self.P.risposte.update({"/api/privacy": (200, f"Scrivere a {CONTATTO} oppure a "
                                                                                  "chi.ha.scritto@esempio.net")}),
                 "Hub di ICARO 9.9.2: la pagina pubblica sulla privacy mostra anche altri indirizzi email (1)"),
                ("login", lambda: self.P.risposte.update({"/api/auth/oidc/status": (200, '{"enabled": false}')}),
                 "Hub di ICARO 9.9.2: il login unico non è attivo: l'Hub non legge più le impostazioni del login scritte "
                 "dallo stack"),
                ("versione", lambda: self.P.risposte.update({"/api/health": (200, '{"ok": true, "version": "9.9.1"}')}),
                 "Hub di ICARO 9.9.2: l'Hub dichiara la versione \"9.9.1\" invece della 9.9.2"),
                ("socket", lambda: self.P.risposte.update({"/socket.io/?EIO=4&transport=polling": (400, '{"code": 5}')}),
                 "Hub di ICARO 9.9.2: il collegamento continuo (Socket.IO) non passa dalle pagine (risposta 400)"),
                ("orari", lambda: self.segna("orari-rotti"),
                 "il lavoratore dell'Hub di ICARO 9.9.2 non legge i suoi orari: time=\"2026-12-13T04:40:00Z\" level=error "
                 "msg=\"failed to parse crontab\""),
                ("spostata", lambda: self.segna("spostata-edge"),
                 "l'immagine edge della versione 9.9.2 non è quella letta dal registro poco prima: con lo stesso numero di "
                 "versione ci sono immagini diverse. Da segnalare al gestore di ICARO")):
            with self.subTest(cosa):
                for f in ("copia-ferma", "orari-rotti", "spostata-edge"):
                    if os.path.exists(os.path.join(self.base, f)):
                        os.remove(os.path.join(self.base, f))
                self.P.risposte = {}
                prepara()
                codice, testo, esito, _ = self.prova(a_fondo=True)
                self.assertEqual(codice, 1, testo)
                self.assertTrue(esito.startswith(attesa), esito)
                self.assertNotIn("chi.ha.scritto", testo + esito)
                self.assertFalse(os.path.exists(self.compatibili))
                # le immagini della versione che non va si tolgono; quelle in uso restano
                self.assertFalse([i for i in self.immagini() if i.endswith(":9.9.2")])
                for nome in ("api", "worker", "edge"):
                    self.assertIn(f"takit/hub-icaro-{nome}:corrente", self.immagini())
                    self.assertIn(f"takit/hub-icaro-{nome}:9.9.1", self.immagini())

    def test_quello_che_non_dipende_dalla_versione_si_riprova(self):
        for cosa, prepara, attesa in (
                ("spento", lambda: os.remove(os.path.join(self.base, "acceso")),
                 "il database dell'Hub di ICARO in uso non è attivo: impossibile copiarlo"),
                ("database", lambda: self.segna("database-rotto"),
                 "impossibile leggere la dimensione del database dell'Hub in uso"),
                ("spazio", lambda: self.segna("dimensione", "99999999"),
                 "spazio libero sul disco insufficiente per la copia dell'Hub: "),
                ("compose", lambda: self.segna("compose-rotto"), "la copia del database non si avvia"),
                ("muta", lambda: self.segna("copia-db-muta"), "la copia del database non risponde"),
                ("carico", lambda: self.segna("carico-rotto"), "impossibile caricare la copia del database"),
                ("lenta", lambda: self.segna("copia-lenta"), "la copia dell'Hub di ICARO 9.9.2 non risponde dopo 0 minuti: "
                 "psycopg2.OperationalError: FATAL: password authentication failed for user icaro_user (•••)"),
                ("pagine", lambda: setattr(self, "url_pagine", f"http://127.0.0.1:{porta_chiusa()}"),
                 "la copia dell'Hub di ICARO 9.9.2 non ha risposto alle domande dello stack (le pagine della copia non "
                 "rispondono (URLError))")):
            with self.subTest(cosa):
                for f in ("database-rotto", "compose-rotto", "copia-db-muta", "carico-rotto", "copia-lenta", "dimensione"):
                    if os.path.exists(os.path.join(self.base, f)):
                        os.remove(os.path.join(self.base, f))
                self.segna("acceso")
                prepara()
                prima = len(self.comandi())
                codice, testo, esito, _ = self.prova(a_fondo=True)
                self.assertEqual(codice, 3, testo)
                self.assertTrue(esito.startswith(attesa) and (esito == attesa or attesa.endswith(": ")), esito)
                self.assertFalse(os.path.exists(self.compatibili))
                if cosa in ("spento", "database", "spazio"):
                    # prima di scaricare le immagini
                    self.assertEqual([r for r in self.comandi()[prima:] if " pull " in f" {r} "], [])
                if cosa == "carico":
                    # la riga dell'errore si', quella con i dati (CONTEXT) no
                    self.assertIn('ERROR:  invalid input syntax for type integer: "uno"', testo)
                    self.assertNotIn("dato riservato", testo + esito)

    def test_dati_dell_hub_troppo_grandi_la_copia_parte_senza(self):
        codice, testo, _, cartella = self.prova(a_fondo=True, TAKIT_PROVA_LIMITE_DATI_MB="0")
        self.assertEqual(codice, 0, testo)
        self.assertIn("! dati dell'Hub non copiati (1 MB): la copia parte con i dati vuoti", testo)
        self.assertEqual(os.listdir(os.path.join(cartella, "dati")), [])

    def test_le_domande_dello_stack(self):
        """prova/domande.py da solo, contro le pagine finte (nella copia gira dentro il contenitore del programma)."""
        def chiedi(**ambiente):
            env = {"PATH": os.environ["PATH"], "TAKIT_PAGINE_DELLA_COPIA": self.url_pagine, "ATTESA_VERSIONE": "9.9.2",
                   "ATTESO_LOGIN": self.login["ICARO_OIDC_ISSUER"], "ATTESO_CONTATTO": CONTATTO}
            env.update(ambiente)
            r = subprocess.run([sys.executable, "-I", os.path.join(PROVA, "domande.py")], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.strip().split("\n")[-1]
        self.assertEqual(chiedi(), "OK")
        self.assertEqual(chiedi(ATTESO_LOGIN=self.login["ICARO_OIDC_ISSUER"].rstrip("/")), "OK")
        for percorso, risposta, attesa in (
                ("/api/health", (503, '{"ok": false}'), "NO lo stato dell'Hub risponde 503"),
                ("/api/health", (200, "non json"), "NO lo stato dell'Hub non è leggibile"),
                ("/api/health", (200, '{"ok": false, "version": "9.9.2"}'), "NO l'Hub dichiara di non funzionare"),
                ("/api/health", (200, '{"ok": true}'), "NO l'Hub dichiara la versione \"nessuna\" invece della 9.9.2"),
                ("/api/auth/oidc/status", (500, ""), "NO lo stato del login unico non risponde (risposta 500)"),
                ("/api/auth/oidc/status", (200, '{"enabled": true, "issuer": "https://icaro.altro.example/"}'),
                 "NO l'Hub non usa il login di questo server"),
                ("/api/privacy", (404, ""), "NO la pagina pubblica sulla privacy risponde 404"),
                ("/api/privacy", (200, "Contattare l'autore: chi.ha.scritto@esempio.net"),
                 "NO la pagina pubblica sulla privacy non mostra l'email scelta all'installazione"),
                ("/", (502, "Bad Gateway"), "NO la pagina principale di ICARO risponde 502"),
                ("/", (200, "{}"), "NO la pagina principale di ICARO non è una pagina web"),
                ("/socket.io/?EIO=4&transport=polling", (200, '{"sid": "x"}'),
                 "NO il collegamento continuo (Socket.IO) non passa dalle pagine (risposta 200)")):
            with self.subTest(attesa):
                self.P.risposte = {percorso: risposta}
                riga = chiedi()
                self.assertEqual(riga, attesa)
                self.assertNotIn("chi.ha.scritto", riga)
        self.P.risposte = {}
        self.assertEqual(chiedi(TAKIT_PAGINE_DELLA_COPIA=f"http://127.0.0.1:{porta_chiusa()}"),
                         "ASPETTA le pagine della copia non rispondono (URLError)")


def _postgres():
    """I programmi di un PostgreSQL vero (initdb, pg_ctl), se ci sono; None se no."""
    for cartella in sorted(glob.glob("/usr/lib/postgresql/*/bin"), key=lambda c: int(re.sub(r"\D", "", c) or 0), reverse=True):
        if os.access(os.path.join(cartella, "initdb"), os.X_OK) and os.access(os.path.join(cartella, "pg_ctl"), os.X_OK):
            if all(shutil.which(p) for p in ("psql", "pg_dump", "pg_isready")):
                return cartella
    return None


POSTGRES = _postgres()


@unittest.skipUnless(POSTGRES, "serve un PostgreSQL vero (initdb, pg_ctl, psql, pg_dump) per provare la copia del database")
class CopiaDelDatabaseVera(Impianto):
    """La copia del database con due PostgreSQL veri (quello in uso e quello della copia): le estensioni, i dati, lo
    schema "public" che c'e' gia' nel database nuovo, le tabelle delle carte senza i loro dati."""

    def avvia(self, nome):
        cartella = tempfile.mkdtemp(prefix=f"takit-pg-{nome}-")
        self.addCleanup(shutil.rmtree, cartella, True)
        come = []
        if os.geteuid() == 0:                       # PostgreSQL non parte come root
            try:
                shutil.chown(cartella, "postgres")
            except LookupError:
                self.skipTest("manca l'utente postgres")
            come = ["runuser", "-u", "postgres", "--"]
        subprocess.run(come + [os.path.join(POSTGRES, "initdb"), "-D", f"{cartella}/d", "-U", "icaro_user", "-A", "trust"],
                       check=True, capture_output=True)
        subprocess.run(come + [os.path.join(POSTGRES, "pg_ctl"), "-D", f"{cartella}/d", "-w", "-l", f"{cartella}/registro",
                               "-o", f"-k {cartella} -c listen_addresses=", "start"], check=True, capture_output=True)
        self.addCleanup(subprocess.run, come + [os.path.join(POSTGRES, "pg_ctl"), "-D", f"{cartella}/d", "-m", "immediate",
                                                "stop"], capture_output=True)
        self.sql(cartella, "CREATE DATABASE icaro_gis", "postgres")
        return cartella

    def sql(self, cartella, comando, db="icaro_gis"):
        r = subprocess.run(["psql", "-h", cartella, "-U", "icaro_user", "-d", db, "-At", "-v", "ON_ERROR_STOP=1", "-c", comando],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_la_copia_del_database_con_postgresql_vero(self):
        vero, copia = self.avvia("vero"), self.avvia("copia")
        for comando in ("CREATE EXTENSION hstore", "CREATE EXTENSION pg_trgm",
                        "CREATE TABLE missioni (id serial PRIMARY KEY, nome text NOT NULL, dettagli hstore)",
                        "INSERT INTO missioni (nome, dettagli) VALUES ('Ricerca al Campo dei Fiori', 'squadra=>3'), "
                        "('Soccorso in Valganna', 'squadra=>5')",
                        "CREATE INDEX missioni_nome ON missioni USING gin (nome gin_trgm_ops)",
                        "CREATE TABLE osm_strade (id int, nome text)", "INSERT INTO osm_strade VALUES (1, 'SP1')",
                        "CREATE TABLE overpass_cache (chiave text)", "INSERT INTO overpass_cache VALUES ('molto grande')"):
            self.sql(vero, comando)
        codice, testo, esito, _ = self.prova(a_fondo=True, TAKIT_PROVA_POSTGRES_VERI=json.dumps(
            {"takit-hub-icaro-db-1": vero, f"{PROGETTO}-hub-icaro-db-1": copia}))
        self.assertEqual(codice, 0, testo + esito)
        self.assertEqual(self.sql(copia, "SELECT string_agg(extname, ',' ORDER BY extname) FROM pg_extension"),
                         "hstore,pg_trgm,plpgsql")
        self.assertEqual(self.sql(copia, "SELECT string_agg(nome || ':' || (dettagli->'squadra'), ',' ORDER BY id) FROM missioni"),
                         "Ricerca al Campo dei Fiori:3,Soccorso in Valganna:5")
        self.assertEqual(self.sql(copia, "SELECT count(*) FROM osm_strade") + self.sql(copia, "SELECT count(*) FROM overpass_cache"),
                         "00")
        self.assertEqual(self.sql(copia, "SELECT count(*) FROM pg_indexes WHERE indexname = 'missioni_nome'"), "1")
        # il database in uso non e' cambiato
        self.assertEqual(self.sql(vero, "SELECT count(*) FROM osm_strade"), "1")


if __name__ == "__main__":
    unittest.main()
