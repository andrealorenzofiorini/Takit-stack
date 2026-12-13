"""Prove della federazione (modulo federazione, formato 10 delle schede): i pulsanti veri contro un TAK Server finto che
risponde come l'API di federazione del sorgente pubblico (certificato del client, impronte SHA-256 maiuscole con i due
punti, un certificato per ogni file caricato, canali per autorita' solo se l'autorita' e' tra quelle di cui si fida),
due porte di federazione finte (questo server e un server federato) che presentano la loro catena e vogliono un
certificato, un Docker finto. Autorita' e certificati si fanno qui, con openssl."""
import base64
import hashlib
import http.server
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, os.path.join(RADICE, "moduli", "federazione", "azioni"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import federazione as fed  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import takit_console as c  # noqa: E402

PROGRAMMA = os.path.join(RADICE, "moduli", "federazione", "azioni", "federazione.py")
DOMINIO = "lab.prova.example"
NOME = f"takserver.{DOMINIO}"
ALTRO = "takserver.altro.example"
PASS = "segreto-dei-certificati"

CONFIGURAZIONE = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Configuration xmlns="http://bbn.com/marti/xml/config">
    <network multicastTTL="5" serverId="prova" version="5.8-RELEASE-103-HEAD">
        <input auth="x509" _name="stdssl" protocol="tls" port="8089"/>
    </network>
    <security>
        <tls keymanager="SunX509" keystore="JKS" keystoreFile="certs/files/{NOME}.jks" keystorePass="{PASS}" truststore="JKS" truststoreFile="certs/files/truststore-intermedia.jks" truststorePass="{PASS}" context="TLSv1.2"/>
    </security>
    <federation allowMissionFederation="true" enableFederation="false">
        <!-- <federation-server port="1" v2enabled="false"><tls keystoreFile="certs/vecchio.jks"/></federation-server> -->
        <federation-server port="9000" coreVersion="2" v1enabled="false" v2port="9001" v2enabled="true">
            <tls keymanager="SunX509" keystore="JKS" keystoreFile="certs/files/takserver.jks" keystorePass="{PASS}" truststore="JKS" truststoreFile="certs/files/fed-truststore.jks" truststorePass="{PASS}" context="TLSv1.2"/>
            <federation-port port="9000" tlsVersion="TLSv1.2"/>
        </federation-server>
        <fileFilter>
            <fileExtension>pref</fileExtension>
        </fileFilter>
    </federation>
</Configuration>
"""


def lancia(*comando, cwd=None, env=None):
    r = subprocess.run(list(comando), cwd=cwd, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def der_di(pem_file):
    with open(pem_file) as f:
        testo = f.read()
    b = re.search(r"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", testo, re.S).group(1)
    return base64.b64decode("".join(b.split()))


def impronta(der):
    return ":".join(f"{x:02X}" for x in hashlib.sha256(der).digest())


def campo(*pem_files):
    """Il campo "certificato" come lo manda la pagina: base64 separati da virgole."""
    return ",".join(base64.b64encode(der_di(p)).decode() for p in pem_files)


class PortaFinta:
    """Una porta di federazione: presenta la sua catena, vuole un certificato del client (come il TAK Server)."""

    def __init__(self, catena, chiave, autorita):
        self.contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.contesto.load_cert_chain(catena, chiave)
        self.contesto.load_verify_locations(autorita)
        self.contesto.verify_mode = ssl.CERT_REQUIRED
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.porta = self.sock.getsockname()[1]
        self.acceso = True
        threading.Thread(target=self._giro, daemon=True).start()

    def _giro(self):
        while self.acceso:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            conn.settimeout(5)
            try:
                with self.contesto.wrap_socket(conn, server_side=True) as s:
                    s.recv(1)
            except (OSError, ssl.SSLError):
                pass
            finally:
                conn.close()

    def chiudi(self):
        self.acceso = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)     # sveglia l'accept: senza, la porta resterebbe in ascolto
        except OSError:
            pass
        self.sock.close()


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class Banco(unittest.TestCase):
    """Un server dello stack con il TAK Server installato e acceso, un TAK Server finto, un server federato finto."""

    @classmethod
    def setUpClass(cls):
        cls.pki = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.pki, True)
        os_ = lambda *a, **e: lancia("openssl", *a, cwd=cls.pki, env=dict({"PATH": os.environ["PATH"]}, **e))  # noqa: E731
        chiave = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes")
        with open(os.path.join(cls.pki, "ca.cnf"), "w") as f:
            f.write("basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n"
                    "authorityKeyIdentifier=keyid\n")
        for nome, comune in (("radice", "prova-radice"), ("altra-radice", "altra-radice"), ("estranea", "estranea-radice")):
            os_("req", "-new", "-x509", *chiave, "-keyout", nome + ".key", "-out", nome + ".pem", "-days", "30",
                "-subj", f"/O=Prova/CN={comune}", "-addext", "basicConstraints=critical,CA:TRUE",
                "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        for nome, comune, firma in (("intermedia", "prova-intermedia", "radice"), ("altra-intermedia", "altra-intermedia", "altra-radice")):
            os_("req", "-new", *chiave, "-keyout", nome + ".key", "-out", nome + ".csr", "-subj", f"/O=Prova/CN={comune}")
            os_("x509", "-req", "-in", nome + ".csr", "-CA", firma + ".pem", "-CAkey", firma + ".key", "-out", nome + ".pem",
                "-days", "20", "-set_serial", "2", "-extfile", "ca.cnf")
        for nome, comune, firma, uso in (
                ("server", NOME, "intermedia", "clientAuth,serverAuth"),
                ("servizi", "takit-servizi", "intermedia", "clientAuth"),
                ("altro", ALTRO, "altra-intermedia", "clientAuth,serverAuth"),
                ("dispositivo", "rossi1va", "altra-intermedia", "clientAuth"),
                ("sbagliato", "takserver", "altra-intermedia", "clientAuth,serverAuth")):
            with open(os.path.join(cls.pki, nome + ".cnf"), "w") as f:
                f.write(f"basicConstraints=critical,CA:FALSE\nextendedKeyUsage={uso}\n")
            os_("req", "-new", *chiave, "-keyout", nome + ".key", "-out", nome + ".csr", "-subj", f"/O=Prova/CN={comune}")
            os_("x509", "-req", "-in", nome + ".csr", "-CA", firma + ".pem", "-CAkey", firma + ".key", "-out", nome + ".pem",
                "-days", "10", "-set_serial", "7", "-extfile", nome + ".cnf")
        for nome, pezzi in (("catena-server", ("server", "intermedia", "radice")), ("catena-altro", ("altro", "altra-intermedia", "altra-radice")),
                            ("catena-sbagliato", ("sbagliato", "altra-intermedia", "altra-radice")),
                            ("ca-altro", ("altra-intermedia", "altra-radice")), ("ca", ("intermedia", "radice"))):
            with open(os.path.join(cls.pki, nome + ".pem"), "w") as f:
                for p in pezzi:
                    with open(os.path.join(cls.pki, p + ".pem")) as g:
                        f.write(g.read())
        os_("pkey", "-in", "servizi.key", "-aes256", "-passout", "env:P", "-out", "servizi-cifrata.key", P=PASS)

    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.file = os.path.join(base, "impianto.json")
        self.dati = os.path.join(base, "dati")
        d = {"formato": 1, "profilo": "centrale", "dominio": DOMINIO, "radice": RADICE,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"), "dati": self.dati,
             "copie": {"cartella": os.path.join(base, "copie")}, "docker": os.path.join(base, "docker")}
        self.scrivi(self.file, json.dumps(d))
        self.scrivi(d["segreti"], f"TAK_CERT_PASSWORD={PASS}\nCOPIE_CHIAVE_CIFRATURA=una-chiave-lunga-abbastanza-1234\n")
        os.chmod(d["segreti"], 0o600)
        lib.scrivi_json(os.path.join(d["lavoro"], "installati.json"),
                        {m: {"quando": 1, "acceso": True} for m in ("ingresso", "identita", "nucleo-tak", "portale")})
        # quello che il TAK Server dello stack tiene in certs/files
        self.files = os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto", "tak", "certs", "files")
        os.makedirs(self.files)
        for da, a in (("ca.pem", "ca.pem"), ("radice.pem", "root-ca.pem"), ("catena-server.pem", f"{NOME}.pem"),
                      ("servizi.pem", "takit-servizi.pem"), ("servizi-cifrata.key", "takit-servizi.key")):
            shutil.copy(os.path.join(self.pki, da), os.path.join(self.files, a))
        for nome in (f"{NOME}.jks", "fed-truststore.jks"):
            self.scrivi(os.path.join(self.files, nome), "deposito finto")
        self.configurazione = os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto", "tak", "CoreConfig.xml")
        self.scrivi(self.configurazione, CONFIGURAZIONE)
        # il TAK Server finto: dall'inizio si fida della radice di questo server, come fa makeRootCa.sh
        self.tak = {"autorita": {}, "ca_gruppi": {}, "federati": {}, "uscite": {}, "attivi": [],
                    "canali_noti": ["PROVA Squadra", "PROVA Main"], "uscita_esito": ("CONNECTED", ""), "domande": []}
        self.metti_autorita(der_di(os.path.join(self.pki, "radice.pem")), "CN=prova-radice,O=Prova")
        self.porta_api = self.accendi_api()
        self.qui = PortaFinta(os.path.join(self.pki, "catena-server.pem"), os.path.join(self.pki, "server.key"),
                              os.path.join(self.pki, "altra-radice.pem"))
        self.addCleanup(self.qui.chiudi)
        self.la = PortaFinta(os.path.join(self.pki, "catena-altro.pem"), os.path.join(self.pki, "altro.key"),
                             os.path.join(self.pki, "radice.pem"))
        self.addCleanup(self.la.chiudi)
        self.registro = os.path.join(base, "docker.txt")
        self.docker = os.path.join(base, "docker")
        self.scrivi(self.docker, '#!/bin/bash\necho "$*" >> "$REGISTRO_DOCKER"\n'
                                 'case "$1" in\n'
                                 '  inspect) case "$*" in *PortBindings*) echo "${DOCKER_PORTE:-true}";;\n'
                                 '           *) echo "${DOCKER_ACCESO:-true}";; esac;;\n'
                                 '  exec) [ -n "${DOCKER_TCP:-}" ] && cat "$DOCKER_TCP";;\n'
                                 'esac\nexit 0\n')
        os.chmod(self.docker, 0o755)
        self.consegna = os.path.join(base, "consegna.pem")
        self.ambiente = dict(os.environ, TAKIT_DOCKER=self.docker, REGISTRO_DOCKER=self.registro, TAKIT_IMPIANTO=self.file,
                             TAKIT_PORTA_DEL_SERVER=str(self.porta_api), TAKIT_PROVA_PORTA_FEDERAZIONE=str(self.qui.porta),
                             TAKIT_PROVA_INDIRIZZI=f"{ALTRO}=127.0.0.1:{self.la.porta}", TAKIT_ATTESA_RIPARTENZA="5",
                             TAKIT_ATTESA_FEDERAZIONE="5", TAKIT_ATTESA_COLLEGAMENTO="2", TAKIT_PAUSA_FEDERAZIONE="0.2",
                             TAKIT_CONSEGNA=self.consegna)

    @staticmethod
    def scrivi(percorso, testo):
        os.makedirs(os.path.dirname(percorso), exist_ok=True)
        with open(percorso, "w", encoding="utf-8") as f:
            f.write(testo)

    def metti_autorita(self, der, soggetto):
        self.tak["autorita"][impronta(der)] = {"subjectDN": soggetto, "issuerDN": soggetto}

    def accendi_api(self):
        prova, S = self, self.tak

        class Gestore(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def rispondi(self, codice, dati=None, testo=None):
                corpo = (testo if testo is not None else json.dumps({"version": "3", "type": "x", "data": dati})).encode()
                self.send_response(codice)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def chi(self):
                for voce in self.connection.getpeercert().get("subject", ()):
                    for k, v in voce:
                        if k == "commonName":
                            return v
                return ""

            def corpo(self):
                return self.rfile.read(int(self.headers.get("Content-Length") or 0))

            def _fai(self, metodo):
                u = urllib.parse.urlsplit(self.path)
                p, q = u.path, urllib.parse.parse_qs(u.query)
                S["domande"].append((metodo, urllib.parse.unquote(self.path)))
                if self.chi() != "takit-servizi":
                    return self.rispondi(403)
                if not p.startswith("/Marti/api/"):
                    return self.rispondi(404)
                p = urllib.parse.unquote(p[len("/Marti/api/"):])
                if metodo == "GET" and p == "version":
                    return self.rispondi(200, testo="5.8-RELEASE-103-HEAD")
                if p == "federatecertificates":
                    if metodo == "GET":
                        return self.rispondi(200, [{"fingerPrint": fp, "subjectDN": x["subjectDN"], "issuerDN": x["issuerDN"],
                                                    "serialNumber": 1, "maxHops": -1} for fp, x in S["autorita"].items()])
                    # come il TAK Server: un certificato solo, il primo del file caricato
                    corpo = self.corpo()
                    if b'name="file"' not in corpo or not self.headers.get("Content-Type", "").startswith("multipart/form-data"):
                        return self.rispondi(500)
                    b = re.search(rb"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", corpo, re.S)
                    der = base64.b64decode(b"".join(b.group(1).split()))
                    prova.metti_autorita(der, "CN=caricata")
                    return self.rispondi(200, None)
                if p.startswith("federatecertificates/") and metodo == "DELETE":
                    fp = p.split("/", 1)[1]
                    if fp not in S["autorita"]:
                        return self.rispondi(500, None, json.dumps({"messages": ["Certificate not found for deletion."]}))
                    del S["autorita"][fp]
                    return self.rispondi(200, None)
                if p.startswith("federatecagroups"):
                    if metodo == "POST":
                        d = json.loads(self.corpo())
                        # come addInboundGroupToCA: se l'autorita' non e' tra quelle di cui si fida, non scrive niente
                        if d["caId"] in S["ca_gruppi"] or d["caId"] in S["autorita"]:
                            S["ca_gruppi"].setdefault(d["caId"], {"INBOUND": set(), "OUTBOUND": set()})[d["direction"]].add(d["group"])
                        return self.rispondi(200, d["group"])
                    fp = p.split("/", 1)[1]
                    g = S["ca_gruppi"].get(fp, {"INBOUND": set(), "OUTBOUND": set()})
                    if metodo == "GET":
                        return self.rispondi(200, [{"caId": fp, "group": x, "direction": d} for d in g for x in sorted(g[d])])
                    g[q["direction"][0]].discard(q["group"][0])
                    return self.rispondi(200, q["group"][0])
                if p == "federates":
                    return self.rispondi(200, list(S["federati"].values()))
                if p.startswith("federategroups"):
                    if metodo == "POST":
                        d = json.loads(self.corpo())
                        S["federati"][d["federateId"]]["inboundGroup" if d["direction"] == "INBOUND" else "outboundGroup"].append(d["group"])
                        return self.rispondi(200, d["group"])
                    fid = p.split("/", 1)[1]
                    f = S["federati"][fid]
                    if metodo == "GET":
                        return self.rispondi(200, [{"federateId": fid, "group": x, "direction": "INBOUND"} for x in f["inboundGroup"]]
                                             + [{"federateId": fid, "group": x, "direction": "OUTBOUND"} for x in f["outboundGroup"]])
                    f["inboundGroup" if q["direction"][0] == "INBOUND" else "outboundGroup"].remove(q["group"][0])
                    return self.rispondi(200, q["group"][0])
                if p.startswith("federatedetails/") and metodo == "DELETE":
                    S["federati"].pop(p.split("/", 1)[1], None)
                    return self.rispondi(200, True)
                if p == "outgoingconnections":
                    if metodo == "GET":
                        return self.rispondi(200, list(S["uscite"].values()))
                    d = json.loads(self.corpo())
                    if not re.match(r"^[A-Za-z0-9_\s]{1,30}$", d["displayName"]) or not re.match(r"^[\w\d_\-\.]+$", d["address"]):
                        return self.rispondi(400, None, json.dumps({"messages": ["Invalid outgoing connection display name."]}))
                    valore, errore = S["uscita_esito"]
                    S["uscite"][d["displayName"]] = dict(d, connectionInfoSummary={
                        "connectionStatusValue": valore, "lastError": errore, "federateId": "FD:" + d["address"],
                        "federateName": f"{d['address']}:altra-intermedia"})
                    return self.rispondi(200, d)
                if p.startswith("outgoingconnections/") and metodo == "DELETE":
                    S["uscite"].pop(p.split("/", 1)[1], None)
                    return self.rispondi(200, True)
                if p == "activeconnections":
                    return self.rispondi(200, S["attivi"])
                if p == "groups/all":
                    return self.rispondi(200, [{"name": g, "direction": d} for g in S["canali_noti"] for d in ("IN", "OUT")])
                return self.rispondi(404)

            def do_GET(self):  # noqa: N802
                self._fai("GET")

            def do_POST(self):  # noqa: N802
                self._fai("POST")

            def do_DELETE(self):  # noqa: N802
                self._fai("DELETE")

        contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contesto.load_cert_chain(os.path.join(self.pki, "catena-server.pem"), os.path.join(self.pki, "server.key"))
        contesto.load_verify_locations(os.path.join(self.pki, "ca.pem"))
        contesto.verify_mode = ssl.CERT_REQUIRED
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gestore)
        server.socket = contesto.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def lancia(self, comando, righe="", **in_piu):
        if os.path.exists(self.consegna):
            os.unlink(self.consegna)
        r = subprocess.run([sys.executable, PROGRAMMA, comando, "--impianto", self.file], input=righe,
                           env=dict(self.ambiente, **in_piu), capture_output=True, text=True, timeout=120)
        self.assertNotIn(PASS, r.stdout + r.stderr, "la password dei certificati non compare mai")
        return r

    def breve(self, r):
        return r.stdout.split("== In breve", 1)[-1]

    def imp(self):
        return lib.leggi_impianto(self.file)

    def scritta(self):
        with open(self.configurazione, encoding="utf-8") as f:
            return f.read()

    def docker_chiamato(self):
        try:
            with open(self.registro) as f:
                return f.read()
        except OSError:
            return ""

    def segnaposto(self):
        """L'impronta dell'autorita' segnaposto (alfa.30): con lei il deposito della federazione non e' mai vuoto."""
        return impronta(der_di(os.path.join(self.files, "takit-segnaposto-federazione.pem")))

    def accesa(self):
        r = self.lancia("accendi")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def aggiungi(self, nome="nodo-campo", autorita=None, canali="PROVA Squadra", direzione="entrambe"):
        autorita = autorita or campo(os.path.join(self.pki, "altra-intermedia.pem"), os.path.join(self.pki, "altra-radice.pem"))
        return self.lancia("aggiungi", f"{nome}\n{autorita}\n{canali}\n{direzione}\n")


class Accendere(Banco):
    def test_accende_a_tak_fermo_e_toglie_le_autorita_di_questo_server(self):
        r = self.accesa()
        chiamate = self.docker_chiamato()
        self.assertLess(chiamate.index("stop -t 60 takit-nucleo-tak-server-1"), chiamate.index("start takit-nucleo-tak-server-1"))
        t = self.scritta()
        self.assertIn('enableFederation="true"', t)
        inizio = t.index('<federation-server port="9000"')
        server = t[inizio:t.index("</federation-server>", inizio)]
        self.assertIn(f'keystoreFile="certs/files/{NOME}.jks"', server)
        self.assertIn('truststoreFile="certs/files/fed-truststore.jks"', server)
        self.assertIn('v1enabled="false"', server)
        self.assertIn('v2port="9001"', server)
        # il commento e il resto non si toccano
        self.assertIn('<!-- <federation-server port="1" v2enabled="false"><tls keystoreFile="certs/vecchio.jks"/></federation-server> -->', t)
        self.assertIn('<fileExtension>pref</fileExtension>', t)
        # la radice di questo server non resta tra quelle di cui si fida la federazione; resta il segnaposto, messo prima
        # di toglierla: con il deposito vuoto la parte web del TAK Server non riparte (laboratorio, 20/11/2026)
        self.assertEqual(set(self.tak["autorita"]), {self.segnaposto()})
        domande = self.tak["domande"]
        self.assertLess(domande.index(("POST", "/Marti/api/federatecertificates")),
                        next(i for i, d in enumerate(domande) if d[0] == "DELETE" and "federatecertificates" in d[1]))
        self.assertIn("messo nel deposito della federazione il segnaposto", r.stdout)
        self.assertIn("tolte le autorità di questo stesso server (prova-radice)", r.stdout)
        with open(os.path.join(self.files, "takit-segnaposto-federazione.pem")) as f:
            pem = f.read()
        self.assertIn("BEGIN CERTIFICATE", pem)
        self.assertNotIn("PRIVATE KEY", pem)
        self.assertFalse([x for x in os.listdir(self.files) if "segnaposto" in x and x.endswith(".key")])
        # nell'elenco non e' un'autorita' sconosciuta
        self.assertNotIn("non scritti qui", self.lancia("elenco").stdout)
        # accesa di nuovo: il segnaposto c'e' gia', non si carica due volte
        prima = len([d for d in self.tak["domande"] if d == ("POST", "/Marti/api/federatecertificates")])
        self.accesa()
        self.assertEqual(len([d for d in self.tak["domande"] if d == ("POST", "/Marti/api/federatecertificates")]), prima)
        self.assertIn(f"risponde con il certificato del server ({NOME}), firmato da \"prova-intermedia\"", r.stdout)
        self.assertTrue(lib.federazione_accesa(self.imp()))
        self.assertIn("✔ La federazione è attiva", self.breve(r))

    def test_riaccesa_non_fa_ripartire_il_tak_server(self):
        self.accesa()
        os.unlink(self.registro)
        r = self.accesa()
        self.assertNotIn("stop", self.docker_chiamato())
        self.assertIn("nessuna modifica, nessun riavvio", r.stdout)

    def test_se_la_porta_9001_non_risponde_lo_dice(self):
        self.qui.chiudi()
        r = self.lancia("accendi")
        self.assertEqual(r.returncode, 1, r.stdout)
        breve = self.breve(r)
        self.assertNotIn("✔ La federazione è attiva", breve)
        self.assertIn("ma non risponde: gli altri server non possono collegarsi", breve)
        self.assertIn("! La federazione non risponde: sulla porta 9001 rifiuta il collegamento", breve)

    def motore_finto(self):
        """Il motore che rifa' il contenitore del TAK Server: qui annota soltanto come e' stato chiamato."""
        chiamate = os.path.join(os.path.dirname(self.registro), "motore.txt")
        motore = os.path.join(os.path.dirname(self.registro), "motore.py")
        self.scrivi(motore, "import sys\nwith open(%r, 'a') as f:\n    f.write(' '.join(sys.argv[1:]) + '\\n')\n"
                            "print('== Preparazione\\n  contenitori rifatti')\n" % chiamate)
        return motore, chiamate

    def test_un_contenitore_che_non_pubblica_la_porta_9001_si_rifa(self):
        # in laboratorio (20/11): la federazione accesa, ma il contenitore del TAK Server era di prima della alfa.25 e la
        # porta 9001 non era pubblicata; un riavvio non la pubblica
        motore, chiamate = self.motore_finto()
        senza = json.dumps({"8089/tcp": [{"HostIp": "", "HostPort": "8089"}], "8443/tcp": [{"HostIp": "", "HostPort": "8443"}]})
        r = self.lancia("accendi", DOCKER_PORTE=senza, TAKIT_PROVA_MOTORE=motore)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("non pubblica ancora la porta 9001", r.stdout)
        self.assertIn("viene ricostruito ora", r.stdout)
        self.assertIn("    == Preparazione", r.stdout)                   # le righe del motore, rientrate
        with open(chiamate) as f:
            self.assertEqual(f.read(), f"modulo --fai installa --modulo nucleo-tak --impianto {self.file}\n")
        docker = self.docker_chiamato()
        self.assertIn("stop -t 60 takit-nucleo-tak-server-1", docker)
        self.assertNotIn("start takit-nucleo-tak-server-1", docker)        # lo riaccende il motore, con le porte nuove
        self.assertIn('enableFederation="true"', self.scritta())
        self.assertIn("✔ La federazione è attiva", self.breve(r))
        # gia' accesa nella configurazione, com'era in laboratorio: premere di nuovo lo rifa' lo stesso
        os.unlink(chiamate)
        r = self.lancia("accendi", DOCKER_PORTE=senza, TAKIT_PROVA_MOTORE=motore)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("nessuna modifica, nessun riavvio", r.stdout)
        self.assertTrue(os.path.exists(chiamate))
        # con la porta pubblicata non si rifa' niente
        os.unlink(chiamate)
        con = json.dumps({"9001/tcp": [{"HostIp": "", "HostPort": "9001"}]})
        r = self.lancia("accendi", DOCKER_PORTE=con, TAKIT_PROVA_MOTORE=motore)
        self.assertIn("nessuna modifica, nessun riavvio", r.stdout)
        self.assertFalse(os.path.exists(chiamate))

    def test_server_federati_dice_perche_la_porta_non_risponde(self):
        self.accesa()
        self.qui.chiudi()
        senza = json.dumps({"8089/tcp": [{"HostIp": "", "HostPort": "8089"}]})
        r = self.lancia("elenco", DOCKER_PORTE=senza)
        self.assertIn("! La federazione non risponde: il contenitore del TAK Server non pubblica la porta 9001", r.stdout)
        self.assertIn("Rimedio: nella pagina del TAK Server, Manutenzione, \"Aggiorna l'installazione\"", r.stdout)
        r = self.lancia("stato", DOCKER_PORTE=senza)
        self.assertEqual(r.returncode, 1)
        self.assertIn("non pubblica la porta 9001", r.stdout)
        # pubblicata, ma dentro il contenitore nessuno ascolta: si guarda il registro del TAK Server
        con = json.dumps({"9001/tcp": [{"HostIp": "", "HostPort": "9001"}]})
        tcp = os.path.join(os.path.dirname(self.registro), "tcp.txt")
        self.scrivi(tcp, "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
                         "   0: 00000000:1F99 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1001 0 1234 1\n")
        registro = os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto", "tak", "logs", "takserver-messaging.log")
        self.scrivi(registro, "2026-11-20 INFO tutto bene\n2026-11-20 ERROR c.b.m.f.FederationServer - Federation v2 server "
                              "not started: keystore was tampered with, or password was incorrect\n")
        r = self.lancia("elenco", DOCKER_PORTE=con, DOCKER_TCP=tcp)
        self.assertIn("la porta 9001 è pubblicata, ma dentro il contenitore il TAK Server non ci ascolta", r.stdout)
        self.assertIn("Federation v2 server not started: keystore was tampered with", r.stdout)
        self.assertNotIn("tutto bene", r.stdout)
        # e se ascolta dentro, il guaio e' tra il server e il contenitore
        self.scrivi(tcp, "   1: 00000000:2329 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1001 0 1235 1\n")
        r = self.lancia("elenco", DOCKER_PORTE=con, DOCKER_TCP=tcp)
        self.assertIn("dentro il contenitore il TAK Server ascolta sulla 9001, ma dal server non ci si arriva", r.stdout)

    def test_tak_spento_non_tocca_niente(self):
        r = self.lancia("accendi", DOCKER_ACCESO="false")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: Il TAK Server non è acceso", r.stdout)
        self.assertEqual(self.scritta(), CONFIGURAZIONE)
        self.assertFalse(lib.federazione_accesa(self.imp()))

    def test_se_lo_stack_non_parla_con_il_tak_server_non_tocca_niente(self):
        chiuso = socket.socket()
        chiuso.bind(("127.0.0.1", 0))
        porta = chiuso.getsockname()[1]
        chiuso.close()
        r = self.lancia("accendi", TAKIT_PORTA_DEL_SERVER=str(porta))
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: Il TAK Server non risponde sulla porta", r.stdout)
        self.assertEqual(self.scritta(), CONFIGURAZIONE)
        self.assertEqual(self.docker_chiamato().count("stop"), 0)

    def test_se_dopo_il_cambio_non_riparte_rimette_la_configurazione_di_prima(self):
        posto = fed.Posto(self.imp())
        chiamate, giri = [], iter([False, True])
        vecchi = fed.docker, fed.aspetta, fed.Posto.api
        fed.docker = lambda *a, **k: (chiamate.append(a) or (0, "true"))
        fed.aspetta = lambda prova, secondi: next(giri)
        fed.Posto.api = lambda self_: type("TakFinto", (), {"risponde": lambda x: True})()
        try:
            with self.assertRaises(fed.Errore) as e:
                fed.riparti_con(posto, True)
        finally:
            fed.docker, fed.aspetta, fed.Posto.api = vecchi
        self.assertIn("la configurazione precedente è stata ripristinata e ora risponde", str(e.exception))
        self.assertEqual(self.scritta(), CONFIGURAZIONE)
        self.assertEqual([a[0] for a in chiamate], ["stop", "start", "stop", "start"])

    def test_spegnere_tiene_i_server_federati(self):
        self.accesa()
        self.assertEqual(self.aggiungi().returncode, 0)
        r = self.lancia("spegni")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn('enableFederation="false"', self.scritta())
        self.assertIn(f'keystoreFile="certs/files/{NOME}.jks"', self.scritta())
        imp = self.imp()
        self.assertFalse(lib.federazione_accesa(imp))
        self.assertEqual([s["nome"] for s in imp.federazione["server"]], ["nodo-campo"])
        self.assertIn("restano registrati", self.breve(r))


class DallaConsole(Banco):
    """I pulsanti veri lanciati dalla console vera: i campi arrivano uno per riga, il certificato su una riga sola, il file
    da scaricare porta il nome del server."""

    def lavoro(self, azione, campi=None):
        d = {"tipo": "azione", "id": "0123456789abcdef", "utente": "akadmin", "modulo": "federazione", "azione": azione}
        if campi:
            d["campi"] = campi
        return d

    def test_dati_si_scaricano_con_il_nome_del_server(self):
        esito = c.esegui_lavoro(self.imp(), self.lavoro("dati"))
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertEqual(esito["consegna"]["nome"], f"federazione-{DOMINIO}.pem")

    def test_i_quattro_campi_di_aggiungi_arrivano_al_file(self):
        campi = {"nome": "nodo-campo", "autorita": campo(os.path.join(self.pki, "ca-altro.pem")),
                 "canali": "PROVA Squadra, PROVA Main", "direzione": "entrambe"}
        with open(os.path.join(RADICE, "moduli", "federazione", "modulo.json"), encoding="utf-8") as f:
            chiede = next(a for a in json.load(f)["azioni"] if a["id"] == "aggiungi")["chiede"]
        self.assertEqual(c.difetto_dei_campi(chiede, campi), "")
        self.assertTrue(c.lavoro_valido(self.lavoro("aggiungi", campi)))
        esito = c.esegui_lavoro(self.imp(), self.lavoro("aggiungi", campi))
        # nome, canali e direzione sono stati letti giusti: si ferma solo perche' la federazione e' spenta
        self.assertEqual(esito["codice"], 1, esito["uscita"])
        self.assertIn("ERRORE: La federazione è disattivata: prima \"Attiva la federazione\".", esito["uscita"])

    def test_la_scheda_e_quella_che_la_console_mostra(self):
        stato = c.genera_stato(self.imp())
        m = next(x for x in stato["moduli"] if x["id"] == "federazione")
        self.assertEqual(m["classe"], "aggiuntivo")
        self.assertFalse(m["in_uso"])
        self.assertEqual([a["id"] for a in m["azioni"]],
                         ["attiva", "elenco", "dati", "aggiungi", "collegati", "canali", "togli", "disattiva"])
        aggiungi = next(a for a in m["azioni"] if a["id"] == "aggiungi")
        self.assertEqual([x["tipo"] for x in aggiungi["chiede"]], ["nome", "certificato", "canali", "testo"])


class LaConfigurazione(unittest.TestCase):
    """CoreConfig.xml: cambiano solo i valori della federazione, il resto resta com'era."""

    def test_accendere_due_volte_da_lo_stesso_file(self):
        uno = fed.configurazione_con_federazione(CONFIGURAZIONE, True, f"{NOME}.jks", PASS)
        self.assertEqual(fed.configurazione_con_federazione(uno, True, f"{NOME}.jks", PASS), uno)
        spenta = fed.configurazione_con_federazione(uno, False, "", PASS)
        self.assertEqual(spenta, uno.replace('enableFederation="true"', 'enableFederation="false"'))

    def test_senza_la_voce_della_federazione_la_aggiunge_dopo_la_sicurezza(self):
        senza = re.sub(r"\s*<federation .*?</federation>", "", CONFIGURAZIONE, flags=re.S)
        self.assertNotIn("<federation", senza)
        t = fed.configurazione_con_federazione(senza, True, f"{NOME}.jks", PASS)
        self.assertLess(t.index("</security>"), t.index('<federation enableFederation="true">'))
        self.assertIn(f'keystoreFile="certs/files/{NOME}.jks"', t)
        from xml.dom import minidom
        minidom.parseString(t.encode())
        self.assertEqual(fed.configurazione_con_federazione(senza, False, "", PASS), senza)

    def test_i_nomi_lunghi_restano_diversi_nel_tak_server(self):
        self.assertEqual(fed.nome_per_il_tak("nodo-campo"), "nodo_campo")
        uno, due = (fed.nome_per_il_tak(f"stazione-di-soccorso-alpino-varese-{i}") for i in (1, 2))
        self.assertNotEqual(uno, due)
        self.assertTrue(all(len(x) <= 30 and re.match(r"^[A-Za-z0-9_]+$", x) for x in (uno, due)))

    def test_un_attributo_si_aggiunge_se_manca(self):
        self.assertEqual(fed.attributo('<tls a="1"/>', "b", "2"), '<tls a="1" b="2"/>')
        self.assertEqual(fed.attributo('<federation-server v2port="1">', "port", "9"), '<federation-server v2port="1" port="9">')
        self.assertEqual(fed.attributo('<x enabled="a" v2enabled="b">', "enabled", "c"), '<x enabled="c" v2enabled="b">')


class Dati(Banco):
    def test_il_file_ha_le_autorita_prima_quella_che_firma_e_niente_di_segreto(self):
        self.accesa()
        r = self.lancia("dati")
        self.assertEqual(r.returncode, 0, r.stdout)
        with open(self.consegna) as f:
            testo = f.read()
        certificati = fed.certificati_da_pem(testo)
        self.assertEqual([x.nome for x in certificati], ["prova-intermedia", "prova-radice"])
        self.assertIn(f"indirizzo {NOME} (proprio questo nome, non il numero IP)", testo)
        self.assertIn("porta 9001", testo)
        self.assertNotIn("PRIVATE KEY", testo)
        self.assertIn(impronta(der_di(os.path.join(self.pki, "intermedia.pem"))), testo)
        self.assertIn("si presenta con il certificato del server firmato da \"prova-intermedia\"", r.stdout)
        # il file che lascia si incolla cosi' com'e' nel campo "certificato" della console
        valore = ",".join(base64.b64encode(x.der).decode() for x in certificati)
        self.assertEqual(c.difetto_del_campo("certificato", valore), "")

    def test_a_federazione_spenta_il_file_lo_dice(self):
        r = self.lancia("dati")
        self.assertEqual(r.returncode, 0)
        with open(self.consegna) as f:
            self.assertIn("la federazione e' ancora spenta", f.read())
        self.assertIn("! Su questo server la federazione è ancora spenta", self.breve(r))


class Aggiungere(Banco):
    def test_si_fida_delle_due_autorita_e_le_da_i_canali(self):
        self.accesa()
        r = self.aggiungi(canali="PROVA Squadra, PROVA Main", direzione="riceve e manda")
        self.assertEqual(r.returncode, 0, r.stdout)
        fp_i, fp_r = (impronta(der_di(os.path.join(self.pki, x + ".pem"))) for x in ("altra-intermedia", "altra-radice"))
        self.assertEqual(set(self.tak["autorita"]), {fp_i, fp_r, self.segnaposto()})
        for fp in (fp_i, fp_r):
            self.assertEqual(self.tak["ca_gruppi"][fp], {"INBOUND": {"PROVA Squadra", "PROVA Main"}, "OUTBOUND": {"PROVA Squadra", "PROVA Main"}})
        caricati = [d for d in self.tak["domande"] if d == ("POST", "/Marti/api/federatecertificates")]
        # uno per il segnaposto (accendendo), poi uno per ogni certificato: il TAK Server ne legge uno solo per file
        self.assertEqual(len(caricati), 3, "un file per ogni certificato: il TAK Server ne legge uno solo")
        (s,) = self.imp().federazione["server"]
        self.assertEqual(s["nome"], "nodo-campo")
        self.assertEqual(s["autorita"], [{"impronta": fp_i, "nome": "altra-intermedia"}, {"impronta": fp_r, "nome": "altra-radice"}])
        self.assertEqual((s["canali"], s["direzione"]), (["PROVA Squadra", "PROVA Main"], "entrambe"))
        self.assertIn("✔ \"nodo-campo\" è un server federato", self.breve(r))

    def test_solo_manda_vuol_dire_solo_in_uscita(self):
        self.accesa()
        self.assertEqual(self.aggiungi(direzione="manda").returncode, 0)
        fp = impronta(der_di(os.path.join(self.pki, "altra-intermedia.pem")))
        self.assertEqual(self.tak["ca_gruppi"][fp], {"INBOUND": set(), "OUTBOUND": {"PROVA Squadra"}})

    def test_rifiuta_quello_che_non_va(self):
        self.accesa()
        mia = campo(os.path.join(self.pki, "intermedia.pem"))
        casi = (
            (dict(autorita=mia), "è l'autorità di questo stesso server"),
            (dict(autorita=campo(os.path.join(self.pki, "dispositivo.pem"))), "non di un'autorità"),
            (dict(nome="nodo campo"), "senza spazi"),
            (dict(canali="PROVA;Squadra"), "da uno a dieci canali"),
            (dict(direzione="forse"), "entrambe, manda oppure riceve"),
            (dict(autorita="non-base64!"), "non è leggibile"),
        )
        for argomenti, atteso in casi:
            r = self.aggiungi(**argomenti)
            self.assertEqual(r.returncode, 1, argomenti)
            self.assertIn(atteso, r.stdout, argomenti)
        self.assertEqual(set(self.tak["autorita"]), {self.segnaposto()})
        self.assertIsNone(self.imp().federazione.get("server") or None)

    def test_una_catena_intera_tiene_solo_le_autorita(self):
        self.accesa()
        r = self.aggiungi(autorita=campo(os.path.join(self.pki, "altro.pem"), os.path.join(self.pki, "altra-intermedia.pem")))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(f"\"{ALTRO}\" non è un'autorità", r.stdout)
        self.assertEqual([a["nome"] for a in self.imp().federazione["server"][0]["autorita"]], ["altra-intermedia"])

    def test_due_volte_lo_stesso_nome_o_la_stessa_autorita_no(self):
        self.accesa()
        self.assertEqual(self.aggiungi().returncode, 0)
        r = self.aggiungi()
        self.assertIn("Esiste già un server federato chiamato \"nodo-campo\"", r.stdout)
        r = self.aggiungi(nome="altro-nome")
        self.assertIn("è già del server federato \"nodo-campo\"", r.stdout)

    def test_a_federazione_spenta_no(self):
        r = self.aggiungi()
        self.assertEqual(r.returncode, 1)
        self.assertIn("prima \"Attiva la federazione\"", r.stdout)

    def test_un_canale_che_il_tak_server_non_conosce_e_un_avviso(self):
        self.accesa()
        r = self.aggiungi(canali="PROVA Squadra, Prova main")
        self.assertEqual(r.returncode, 0)
        self.assertIn("il canale \"Prova main\" non è tra quelli attualmente noti al TAK Server", r.stdout)


class Collegarsi(Banco):
    def setUp(self):
        super().setUp()
        self.accesa()
        self.assertEqual(self.aggiungi().returncode, 0)

    def test_si_collega_con_la_versione_2_e_lo_annota(self):
        r = self.lancia("collegati", f"nodo-campo\n{ALTRO}\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        (u,) = self.tak["uscite"].values()
        self.assertEqual((u["displayName"], u["address"], u["port"], u["protocolVersion"], u["enabled"], u["unlimitedRetries"]),
                         ("nodo_campo", ALTRO, 9001, 2, True, True))
        self.assertIn("firmato da \"altra-intermedia\": è l'autorità aggiunta per \"nodo-campo\"", r.stdout)
        self.assertEqual(self.imp().federazione["server"][0]["collegamento"], {"indirizzo": ALTRO, "porta": 9001})
        self.assertIn("✔ Collegato a \"nodo-campo\"", self.breve(r))

    def test_con_un_nome_diverso_da_quello_del_certificato_non_scrive_niente(self):
        sbagliato = PortaFinta(os.path.join(self.pki, "catena-sbagliato.pem"), os.path.join(self.pki, "sbagliato.key"),
                               os.path.join(self.pki, "radice.pem"))
        self.addCleanup(sbagliato.chiudi)
        r = self.lancia("collegati", f"nodo-campo\n{ALTRO}\n", TAKIT_PROVA_INDIRIZZI=f"{ALTRO}=127.0.0.1:{sbagliato.porta}")
        self.assertEqual(r.returncode, 1)
        self.assertIn("risponde con il certificato \"takserver\": per il collegamento va indicato esattamente quel nome", r.stdout)
        self.assertEqual(self.tak["uscite"], {})

    def test_con_un_autorita_diversa_non_scrive_niente(self):
        r = self.lancia("togli", "nodo-campo\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        estranea = campo(os.path.join(self.pki, "estranea.pem"))
        self.assertEqual(self.aggiungi(autorita=estranea).returncode, 0)
        r = self.lancia("collegati", f"nodo-campo\n{ALTRO}\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("firmato da \"altra-intermedia\"", r.stdout)
        self.assertIn("non è l'autorità aggiunta per \"nodo-campo\"", r.stdout)
        self.assertEqual(self.tak["uscite"], {})

    def test_il_numero_ip_no(self):
        r = self.lancia("collegati", "nodo-campo\n203.0.113.7\n")
        self.assertIn("serve il nome del server, non il numero IP", r.stdout)

    def test_se_adesso_non_risponde_scrive_lo_stesso_e_dice_perche_non_va(self):
        self.la.chiudi()
        self.tak["uscita_esito"] = ("RETRY_SCHEDULED", "io.grpc.StatusRuntimeException: UNAVAILABLE: Connection refused")
        r = self.lancia("collegati", f"nodo-campo\n{ALTRO}:9101\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.tak["uscite"]["nodo_campo"]["port"], 9101)
        self.assertIn("il collegamento viene comunque registrato", r.stdout)
        self.assertIn("non riesce: l'altro server rifiuta il collegamento", self.breve(r))

    def test_un_nome_che_non_e_stato_aggiunto_no(self):
        r = self.lancia("collegati", f"nessuno-qui\n{ALTRO}\n")
        self.assertIn("Non c'è un server federato che si chiama \"nessuno-qui\" (quelli aggiunti: nodo-campo)", r.stdout)


class CanaliETogliere(Banco):
    def setUp(self):
        super().setUp()
        self.accesa()
        self.assertEqual(self.aggiungi().returncode, 0)
        self.assertEqual(self.lancia("collegati", f"nodo-campo\n{ALTRO}\n").returncode, 0)
        # il TAK Server ha registrato il collegamento, con i canali dell'autorita' (succede al primo collegamento)
        self.tak["federati"]["FD:" + ALTRO] = {"id": "FD:" + ALTRO, "name": f"{ALTRO}:altra-intermedia",
                                               "inboundGroup": ["PROVA Squadra"], "outboundGroup": ["PROVA Squadra"]}
        self.tak["attivi"] = [{"federateId": "FD:" + ALTRO, "federateName": f"{ALTRO}:altra-intermedia",
                               "connectionStatusValue": "CONNECTED"}]

    def test_cambia_i_canali_anche_sul_collegamento_gia_registrato(self):
        r = self.lancia("canali", "nodo-campo\nPROVA Main\nriceve\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        fp = impronta(der_di(os.path.join(self.pki, "altra-intermedia.pem")))
        self.assertEqual(self.tak["ca_gruppi"][fp], {"INBOUND": {"PROVA Main"}, "OUTBOUND": set()})
        f = self.tak["federati"]["FD:" + ALTRO]
        self.assertEqual((f["inboundGroup"], f["outboundGroup"]), (["PROVA Main"], []))
        s = self.imp().federazione["server"][0]
        self.assertEqual((s["canali"], s["direzione"]), (["PROVA Main"], "riceve"))

    def test_l_elenco_dice_chi_e_collegato(self):
        r = self.lancia("elenco")
        self.assertEqual(r.returncode, 0, r.stdout)
        breve = self.breve(r)
        self.assertIn("✔ Federazione attiva: 1 server federati, 1 collegati ora.", breve)
        self.assertIn("✔ nodo-campo: collegato adesso; canali PROVA Squadra (riceve e invia).", breve)

    def test_l_elenco_si_accorge_di_quello_cambiato_dalla_pagina_del_tak_server(self):
        fp = impronta(der_di(os.path.join(self.pki, "altra-intermedia.pem")))
        self.tak["ca_gruppi"][fp]["OUTBOUND"].add("Tutti")
        self.metti_autorita(der_di(os.path.join(self.pki, "estranea.pem")), "CN=estranea-radice")
        self.tak["federati"]["XX"] = {"id": "XX", "name": "rossi1va:altra-intermedia", "inboundGroup": [], "outboundGroup": []}
        breve = self.breve(self.lancia("elenco"))
        self.assertIn("i canali dell'autorità \"altra-intermedia\" non sono quelli scelti qui", breve)
        self.assertIn("autorità o collegamenti della federazione aggiunti dalla sua pagina di amministrazione", breve)
        self.assertIn("si sono presentati 2 certificati diversi", breve)

    def test_togliere_toglie_collegamento_registrazione_canali_e_autorita(self):
        r = self.lancia("togli", "nodo-campo\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        # tolto l'ultimo server federato, nel deposito resta il segnaposto: vuoto, la parte web non ripartirebbe
        self.assertEqual((self.tak["uscite"], self.tak["federati"], set(self.tak["autorita"])), ({}, {}, {self.segnaposto()}))
        self.assertTrue(all(not g for x in self.tak["ca_gruppi"].values() for g in x.values()))
        self.assertEqual(self.imp().federazione["server"], [])
        self.assertTrue(lib.federazione_accesa(self.imp()))


class Controllo(Banco):
    def test_spenta_non_e_in_uso_accesa_risponde(self):
        r = self.lancia("stato")
        self.assertEqual(r.returncode, 1)
        self.accesa()
        r = self.lancia("stato")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "federazione attiva: 0 server federati, 0 collegamenti attivi")

    def test_se_la_porta_non_risponde_e_da_guardare(self):
        self.accesa()
        self.qui.chiudi()
        r = self.lancia("stato")
        self.assertEqual(r.returncode, 1)
        self.assertIn("sulla porta 9001", r.stdout)

    def test_se_la_configurazione_e_stata_spenta_da_fuori_lo_dice(self):
        self.accesa()
        self.scrivi(self.configurazione, self.scritta().replace('enableFederation="true"', 'enableFederation="false"'))
        r = self.lancia("stato")
        self.assertEqual(r.returncode, 1)
        self.assertIn("la federazione è disattivata: premere \"Attiva la federazione\"", r.stdout)


class Impianto(unittest.TestCase):
    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.file = os.path.join(base, "impianto.json")
        self.d = {"formato": 1, "profilo": "centrale", "dominio": DOMINIO, "radice": RADICE, "lavoro": os.path.join(base, "l"),
                  "segreti": os.path.join(base, "s.env"), "dati": os.path.join(base, "d")}
        self.fp = ":".join(["AB"] * 32)

    def leggi(self, federazione):
        with open(self.file, "w") as f:
            json.dump(dict(self.d, federazione=federazione), f)
        return lib.leggi_impianto(self.file)

    def test_una_voce_scritta_bene_si_legge(self):
        imp = self.leggi({"accesa": True, "server": [{"nome": "nodo-campo", "autorita": [{"impronta": self.fp, "nome": "x"}],
                                                      "canali": ["PROVA Squadra"], "direzione": "entrambe",
                                                      "collegamento": {"indirizzo": ALTRO, "porta": 9001}}]})
        self.assertTrue(lib.federazione_accesa(imp))

    def test_una_voce_scritta_male_ferma(self):
        buono = {"nome": "nodo-campo", "autorita": [{"impronta": self.fp, "nome": "x"}], "canali": ["A"], "direzione": "entrambe"}
        for cattivo in ({"accesa": "si"}, {"accesa": True, "altro": 1}, {"accesa": True, "server": [dict(buono, nome="Nodo Campo")]},
                        {"accesa": True, "server": [dict(buono, direzione="tutte")]},
                        {"accesa": True, "server": [dict(buono, autorita=[{"impronta": "ab:cd", "nome": "x"}])]},
                        {"accesa": True, "server": [buono, dict(buono, nome="altro-nodo")]},       # stessa autorita' due volte
                        {"accesa": True, "server": [dict(buono, collegamento={"indirizzo": "a b", "porta": 1})]}):
            with self.assertRaises(ValueError, msg=cattivo):
                self.leggi(cattivo)

    def test_in_uso_solo_se_accesa(self):
        s = lib.carica_stack(self.leggi({"accesa": False, "server": []}))
        self.assertIn("federazione", lib.moduli_aggiuntivi(s, self.leggi({"accesa": False, "server": []})))
        self.assertFalse(lib.in_uso(s, self.leggi({"accesa": False, "server": []}), "federazione"))
        self.assertTrue(lib.in_uso(s, self.leggi({"accesa": True, "server": []}), "federazione"))


class Ripristino(unittest.TestCase):
    """La federazione segue il backup quando con lui torna il TAK Server: la sua configurazione (accesa o spenta,
    autorita', canali, collegamenti) torna con i suoi dati, e con lei i nomi e le scelte scritti nell'impianto."""

    VOCE = {"accesa": True, "server": [{"nome": "nodo-campo", "autorita": [{"impronta": ":".join(["AB"] * 32), "nome": "x"}],
                                        "canali": ["PROVA Squadra"], "direzione": "entrambe"}]}

    def prova(self, nel_backup, qui, moduli=("ingresso", "nucleo-tak")):
        import ripristino
        base = finto.cartella_temporanea(self)
        d = {"formato": 1, "profilo": "centrale", "dominio": DOMINIO, "radice": RADICE, "lavoro": os.path.join(base, "l"),
             "segreti": os.path.join(base, "s.env"), "dati": os.path.join(base, "d"), "copie": {"cartella": os.path.join(base, "c")}}
        file = os.path.join(base, "impianto.json")
        Banco.scrivi(file, json.dumps(dict(d, federazione=qui) if qui else d))
        Banco.scrivi(d["segreti"], "COPIE_CHIAVE_CIFRATURA=una-chiave-lunga-abbastanza-1234\n")
        dentro = os.path.join(base, "backup")
        Banco.scrivi(os.path.join(dentro, "impianto", "impianto.json"),
                     json.dumps(dict(d, federazione=nel_backup) if nel_backup else d))
        piano = ripristino.Piano("takit-20261120-120000", dentro, {})
        piano.moduli = list(moduli)
        imp = lib.leggi_impianto(file)
        detto = ripristino.rimetti_le_impostazioni(lib.carica_stack(imp), file, imp, piano)
        return lib.leggi_impianto(file).federazione, "\n".join(detto)

    def test_un_server_nuovo_prende_la_federazione_dal_backup(self):
        dopo, testo = self.prova(self.VOCE, None)
        self.assertEqual(dopo, self.VOCE)
        self.assertIn("Dal backup: la federazione", testo)

    def test_se_nel_backup_non_c_era_qui_si_toglie(self):
        dopo, testo = self.prova(None, {"accesa": True, "server": []})
        self.assertIsNone(dopo)
        self.assertIn("la federazione (nel backup non c'era)", testo)

    def test_senza_il_tak_server_nel_backup_resta_quella_di_qui(self):
        dopo, _ = self.prova(None, self.VOCE, moduli=("ingresso",))
        self.assertEqual(dopo, self.VOCE)


class Formato10(unittest.TestCase):
    """I campi nuovi della console: certificati (dalla pagina, base64 separati da virgole) e canali."""

    @classmethod
    def setUpClass(cls):
        cls.cartella = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.cartella, True)
        lancia("openssl", "req", "-new", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
               "-keyout", "k.pem", "-out", "c.pem", "-days", "2", "-subj", "/CN=prova", cwd=cls.cartella)
        cls.valore = campo(os.path.join(cls.cartella, "c.pem"))

    def test_certificati(self):
        self.assertEqual(c.difetto_del_campo("certificato", self.valore), "")
        self.assertEqual(c.difetto_del_campo("certificato", ",".join([self.valore] * 10)), "")
        self.assertIn("da uno a dieci", c.difetto_del_campo("certificato", ",".join([self.valore] * 11)))
        self.assertIn("non è leggibile", c.difetto_del_campo("certificato", self.valore[:40] + self.valore[60:]))     # tagliato
        self.assertIn("non è leggibile", c.difetto_del_campo("certificato", base64.b64encode(b"\x30\x03abc" + b"x" * 200).decode()))
        self.assertIn("da uno a dieci", c.difetto_del_campo("certificato", "-----BEGIN CERTIFICATE-----"))
        # una richiesta con un certificato e' piu' lunga di un campo normale, ma resta una riga che si accetta
        self.assertTrue(c.campo_scritto(self.valore))
        self.assertFalse(c.campo_scritto("x y" * c.CAMPO_MAX))        # lunga si', ma solo se e' fatta come dei certificati

    def test_canali(self):
        self.assertEqual(c.difetto_del_campo("canali", "PROVA Squadra, PROVA Main"), "")
        self.assertIn("da uno a dieci canali", c.difetto_del_campo("canali", "PROVA;Squadra"))
        self.assertIn("da uno a dieci canali", c.difetto_del_campo("canali", ",".join(f"C{i}" for i in range(11))))
        self.assertIn("ripetuto", c.difetto_del_campo("canali", "A, a"))

    def test_la_scheda_puo_chiederli_dal_formato_10_e_un_certificato_solo(self):
        def errori(chiede, formato=10):
            m = finto.modulo("prova", formato=formato, stato="pronto", azioni=[
                {"id": "fai", "nome": "Fai", "descrizione": "", "file": "azioni/fai.sh", "argomenti": [], "chiede": chiede}])
            return controlla.controlla_modulo("prova", m, {}, cartella_sul_disco=None)
        cert = {"id": "a", "nome": "Autorita", "descrizione": "", "tipo": "certificato"}
        can = {"id": "b", "nome": "Canali", "descrizione": "", "tipo": "canali"}
        self.assertEqual([e for e in errori([cert, can]) if "tipo" in e or "certificato" in e], [])
        self.assertTrue(any("c'e' dal formato 10" in e for e in errori([cert], formato=9)))
        self.assertTrue(any("un solo campo 'certificato'" in e for e in errori([cert, dict(cert, id="c")])))

    def test_il_dominio_nel_nome_del_file_da_scaricare(self):
        with open(os.path.join(RADICE, "moduli", "federazione", "modulo.json"), encoding="utf-8") as f:
            m = json.load(f)
        a = next(x for x in m["azioni"] if x["id"] == "dati")
        self.assertEqual(c.consegna_di(m, a, DOMINIO)["nome"], f"federazione-{DOMINIO}.pem")
        vecchia = dict(m, formato=9)
        self.assertTrue(any("{dominio} nel nome c'e' dal formato 10" in e
                            for e in controlla.controlla_modulo("federazione", vecchia, {}, cartella_sul_disco=None)))

    def test_la_pagina_ha_i_campi_nuovi(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            p = f.read()
        self.assertIn('c.tipo==="certificato"', p)
        self.assertIn("PRIVATE KEY", p)                   # una chiave incollata per sbaglio non parte
        self.assertIn('scelta.accept=".pem,.crt,.cer,.txt"', p)
        self.assertIn("canali:", p)


if __name__ == "__main__":
    unittest.main()
