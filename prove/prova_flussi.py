"""Il modulo Flussi (Node-RED): la scheda, il file dei servizi, le impostazioni, la preparazione e i pulsanti.

I pulsanti dei certificati girano davvero (bash, openssl vero, un'autorita' di prova) con Docker finto, come le prove
del pulsante "Crea il certificato per un programma" del TAK Server, di cui usano lo stesso file
(moduli/nucleo-tak/servizi/programmi.sh). La prova del collegamento (servizi/prova-collegamento.js) gira con node
contro un TAK Server finto in TLS che vuole il certificato del client, come quello vero sulla 8089.
"""
import http.server
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, QUI)

import finto  # noqa: E402
from prova_consegna import DOCKER_DEI_PROGRAMMI, CertificatoDellAmministratore  # noqa: E402

MODULO = os.path.join(RADICE, "moduli", "flussi")
NODE = shutil.which("node")


def leggi(*pezzi):
    return testo(os.path.join(MODULO, *pezzi))


def testo(file):
    with open(file, encoding="utf-8") as f:
        return f.read()


class Scheda(unittest.TestCase):
    def setUp(self):
        self.scheda = json.loads(leggi("modulo.json"))

    def test_editor_solo_per_gli_amministratori_e_porta_solo_sul_server(self):
        self.assertEqual(self.scheda["indirizzi"], [{"tipo": "sottodominio", "valore": "flussi",
                                                     "accesso": "login-amministratori", "porta_locale": 19480}])
        self.assertEqual(self.scheda["controllo"]["porta"], 19480)
        servizi = leggi("servizi", "compose.yaml")
        self.assertIn('      - "127.0.0.1:19480:1880"\n', servizi)
        self.assertEqual(servizi.count("1880"), 1)                       # nessun'altra porta aperta
        for riga in ('    user: "1000:1000"\n', "      - ALL\n", "      - no-new-privileges:true\n", "    mem_limit: 1g\n",
                     "      - ${TAKIT_DATI:?}/flussi/dati:/data\n", "      - ${TAKIT_DATI:?}/flussi/certificati:/certs:ro\n",
                     "      NODE_RED_CREDENTIAL_SECRET: ${FLUSSI_CHIAVE_CREDENZIALI:?}\n"):
            self.assertIn(riga, servizi)

    def test_la_versione_provata_e_quella_dell_immagine(self):
        v = self.scheda["versione"]
        self.assertEqual(v["variabile"], "FLUSSI_VERSIONE")
        self.assertEqual(v["novita"], {"github": "node-red/node-red"})
        self.assertRegex(v["provata"], r"^5\.\d+\.\d+$")
        self.assertIn("    image: docker.io/nodered/node-red:${FLUSSI_VERSIONE:?}-24\n", leggi("servizi", "compose.yaml"))

    def test_i_pulsanti(self):
        azioni = {a["id"]: a for a in self.scheda["azioni"]}
        self.assertEqual(sorted(azioni), ["certificato", "controlla", "togli-certificato"])
        self.assertEqual([(c["id"], c["tipo"]) for c in azioni["certificato"]["chiede"]],
                         [("nome", "nome"), ("canale", "testo"), ("cosa", "testo")])
        self.assertNotIn("consegna", azioni["certificato"])              # niente file da scaricare: va a Node-RED
        for a in azioni.values():
            self.assertTrue(os.access(os.path.join(MODULO, a["file"]), os.X_OK), a["file"])
        for f in ("prepara", "dopo"):
            self.assertTrue(os.access(os.path.join(MODULO, self.scheda["servizi"][f]), os.X_OK), f)

    @unittest.skipUnless(NODE, "serve node")
    def test_le_impostazioni_si_caricano_e_dicono_quello_che_promettono(self):
        r = subprocess.run([NODE, "-e", "const s=require(process.argv[1]); console.log(JSON.stringify({c: s.credentialSecret, "
                            "t: s.telemetry, a: s.adminAuth === undefined, p: s.editorTheme.projects.enabled, "
                            "d: s.contextStorage.default.module, h: s.uiHost, u: s.uiPort, f: s.flowFile}))",
                            os.path.join(MODULO, "servizi", "settings.js")],
                           capture_output=True, text=True, env={"PATH": os.environ["PATH"], "NODE_RED_CREDENTIAL_SECRET": "abc"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {"c": "abc", "t": {"enabled": False}, "a": True, "p": False,
                                                "d": "localfilesystem", "h": "0.0.0.0", "u": 1880, "f": "flows.json"})


class Prepara(unittest.TestCase):
    def test_cartelle_e_impostazioni(self):
        base = finto.cartella_temporanea(self)
        for volta in (1, 2):                                             # si puo' rilanciare
            r = subprocess.run(["bash", os.path.join(MODULO, "servizi", "prepara.sh")], capture_output=True, text=True,
                               env={"PATH": os.environ["PATH"], "TAKIT_DATI": base})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("cartelle pronte", r.stdout)
        for cartella in ("dati", "certificati"):
            self.assertEqual(os.stat(os.path.join(base, "flussi", cartella)).st_mode & 0o777, 0o700)
        impostazioni = os.path.join(base, "flussi", "dati", "settings.js")
        self.assertEqual(testo(impostazioni), leggi("servizi", "settings.js"))
        self.assertEqual(os.stat(impostazioni).st_mode & 0o777, 0o600)
        if os.geteuid() == 0:
            self.assertEqual(os.stat(impostazioni).st_uid, 1000)


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class CertificatoPerNodeRed(CertificatoDellAmministratore):
    """Il pulsante "Dai a Node-RED il certificato di un programma": openssl vero, autorita' di prova, Docker finto.
    Come succede davvero, il pulsante di un altro modulo non riceve le risposte date al TAK Server: i dati per il
    certificato li prende dall'autorita' che firma."""

    def setUp(self):
        super().setUp()
        p = "pass:" + self.SEGRETO
        for passo in (("req", "-new", "-newkey", "rsa:2048", "-sha256", "-keyout", "ca-do-not-share.key", "-passout", p, "-x509",
                       "-days", "30", "-out", "ca.pem", "-subj", "/C=IT/ST=Lombardia/L=Varese/O=CNSAS/OU=Stazione/CN=takit-intermedia"),):
            r = self.openssl(*passo)
            self.assertEqual(r.returncode, 0, r.stderr)
        self.base = os.path.dirname(self.segreti)
        self.docker = os.path.join(self.base, "docker")
        with open(self.docker, "w") as f:
            f.write(DOCKER_DEI_PROGRAMMI)
        os.chmod(self.docker, 0o755)
        self.ambiente.update(TAKIT_DOCKER=self.docker, FILES_DI_PROVA=self.files, TAKIT_ATTESA_PARTI="0")
        self.certificati_di_node_red = os.path.join(self.base, "dati", "flussi", "certificati")
        self.programmi = os.path.join(self.base, "dati", "nucleo-tak", "programmi")

    def crea(self, nome="flusso-elicotteri", canale="Elicotteri", cosa="scrive"):
        return subprocess.run(["bash", os.path.join(MODULO, "azioni", "certificato.sh")], input=f"{nome}\n{canale}\n{cosa}\n",
                              env=self.ambiente, capture_output=True, text=True)

    def togli(self, nome="flusso-elicotteri", da="flussi"):
        file = os.path.join(MODULO, "azioni", "togli-certificato.sh") if da == "flussi" else \
            os.path.join(RADICE, "moduli", "nucleo-tak", "azioni", "togli-programma.sh")
        return subprocess.run(["bash", file], input=nome + "\n", env=self.ambiente, capture_output=True, text=True)

    def registrato(self):
        try:
            with open(os.path.join(self.base, "registrato")) as f:
                return f.read()
        except OSError:
            return ""

    def test_scrive_solo_e_i_file_sono_quelli_che_node_red_sa_leggere(self):
        r = self.crea()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        scritto = self.registrato()
        self.assertIn("CANALE=Elicotteri", scritto)
        self.assertIn('UserManager.jar certmod -ig "$CANALE" "certs/files/$NOME.pem"', scritto)
        self.assertNotIn("certmod -A", scritto)
        n = os.path.join(self.certificati_di_node_red, "flusso-elicotteri")
        # lo stesso certificato del TAK Server, la chiave senza password, e le autorita'
        self.assertEqual(self.openssl("x509", "-in", n + ".pem", "-noout", "-fingerprint").stdout,
                         self.openssl("x509", "-in", os.path.join(self.files, "flusso-elicotteri.pem"), "-noout", "-fingerprint").stdout)
        chiave = self.openssl("pkey", "-in", n + ".key", "-pubout", "-passin", "pass:sbagliata")
        self.assertEqual(chiave.returncode, 0, chiave.stderr)                # nessuna password da chiedere
        self.assertEqual(chiave.stdout, self.openssl("x509", "-in", n + ".pem", "-noout", "-pubkey").stdout)
        self.assertIn(testo(os.path.join(self.files, "ca.pem")).strip(), testo(os.path.join(self.certificati_di_node_red, "ca.pem")))
        self.assertEqual(os.stat(n + ".key").st_mode & 0o777, 0o400)
        self.assertEqual(os.stat(n + ".pem").st_mode & 0o777, 0o444)
        self.assertEqual(os.stat(self.certificati_di_node_red).st_mode & 0o777, 0o700)
        self.assertEqual(sorted(os.listdir(self.certificati_di_node_red)), ["ca.pem", "flusso-elicotteri.key", "flusso-elicotteri.pem"])
        with open(os.path.join(self.programmi, "flusso-elicotteri")) as f:
            self.assertEqual(f.read(), "Elicotteri\nscrive\nflussi\n")
        # e che cosa scrivere nei nodi
        for pezzo in ("Certificate      /certs/flusso-elicotteri.pem", "Private Key      /certs/flusso-elicotteri.key",
                      "CA Certificate   /certs/ca.pem", "Host takserver.lab.esempio.org, Port 8089",
                      'scrive (senza leggere) nel solo canale "Elicotteri"'):
            self.assertIn(pezzo, r.stdout)
        self.assertNotIn(self.SEGRETO, r.stdout + r.stderr)

    def test_legge_oppure_legge_e_scrive(self):
        self.assertEqual(self.crea(nome="flusso-verso-altro", cosa="legge").returncode, 0)
        self.assertIn('certmod -og "$CANALE"', self.registrato())
        r = self.crea(nome="flusso-doppio", cosa="Scrive e legge")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn('certmod -g "$CANALE"', self.registrato())
        self.assertIn("legge e scrive nel solo canale", r.stdout)

    def test_ridato_con_un_altro_canale_rifa_i_file_e_non_il_certificato(self):
        self.assertEqual(self.crea().returncode, 0)
        primo = testo(os.path.join(self.files, "flusso-elicotteri.pem"))
        r = self.crea(canale="PROVA Squadra", cosa="legge")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("il programma esiste già", r.stdout)
        self.assertEqual(testo(os.path.join(self.files, "flusso-elicotteri.pem")), primo)
        with open(os.path.join(self.programmi, "flusso-elicotteri")) as f:
            self.assertEqual(f.read(), "PROVA Squadra\nlegge\nflussi\n")

    def test_i_campi_sbagliati_si_fermano_prima_di_fare_qualunque_cosa(self):
        for nome, canale, cosa, frase in (("flusso-uno", "Elicotteri", "boh", "rispondi scrive, legge oppure scrive e legge"),
                                          ("ab", "Elicotteri", "scrive", "da 5 a 40 caratteri"),
                                          ("admin", "Elicotteri", "scrive", "usano già per sé"),
                                          ("takit-intermedia", "Elicotteri", "scrive", "usano già per sé"),
                                          ("flusso-uno", "-A", "scrive", "il canale va scritto")):
            r = self.crea(nome=nome, canale=canale, cosa=cosa)
            self.assertEqual(r.returncode, 1, (nome, canale, cosa))
            self.assertIn(frase, r.stdout)
        self.assertEqual(self.registrato(), "")
        self.assertFalse(os.path.exists(self.certificati_di_node_red))
        open(os.path.join(self.files, "fatto-a-mano.pem"), "w").close()
        r = self.crea(nome="fatto-a-mano")
        self.assertEqual(r.returncode, 1)
        self.assertIn("non è stato creato da questo pulsante", r.stdout)

    def test_senza_i_dati_dell_autorita_non_crea_niente(self):
        r = self.openssl("req", "-new", "-newkey", "rsa:2048", "-sha256", "-keyout", "ca-do-not-share.key", "-passout",
                         "pass:" + self.SEGRETO, "-x509", "-days", "30", "-out", "ca.pem", "-subj", "/C=IT/O=TAK/CN=takit-ca")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.crea()
        self.assertEqual(r.returncode, 1)
        self.assertIn("non trovo organizzazione, unità, città e regione", r.stdout)
        self.assertEqual(self.registrato(), "")

    def test_togliere_il_certificato_a_node_red_e_farlo_rientrare(self):
        self.assertEqual(self.crea().returncode, 0)
        r = self.togli()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('certmod -D "certs/files/$NOME.pem"', self.registrato())
        self.assertEqual(os.listdir(self.certificati_di_node_red), ["ca.pem"])
        self.assertIn("- flusso-elicotteri: accesso tolto, per Node-RED", r.stdout)
        self.assertEqual(self.crea().returncode, 0)                      # rientra con lo stesso certificato
        self.assertIn('- flusso-elicotteri: canale "Elicotteri" (scrive, per Node-RED)', self.togli("nome-sbagliato").stdout)

    def test_togliere_il_programma_dalla_pagina_del_tak_server_toglie_anche_i_file_di_node_red(self):
        self.assertEqual(self.crea().returncode, 0)
        r = self.togli(da="nucleo-tak")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("era un programma di Node-RED", r.stdout)
        self.assertEqual(os.listdir(self.certificati_di_node_red), ["ca.pem"])

    def test_se_il_tak_server_e_spento_non_fa_niente(self):
        open(os.path.join(self.base, "spento"), "w").close()
        r = self.crea()
        self.assertEqual(r.returncode, 1)
        self.assertIn("il TAK Server non è acceso", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.files, "flusso-elicotteri.pem")))


# usa gli attrezzi della classe dell'amministratore (autorita' di prova, openssl), non le sue prove
for _nome in [n for n in dir(CertificatoDellAmministratore) if n.startswith("test_") and n not in CertificatoPerNodeRed.__dict__]:
    setattr(CertificatoPerNodeRed, _nome, None)


def porta_libera():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def openssl(cartella, *argomenti):
    r = subprocess.run(["openssl", *argomenti], cwd=cartella, capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(r.stderr)


def autorita_e_certificati(cartella, sigla):
    """Un'autorita', un certificato del server per localhost e uno di un programma, tutti senza password."""
    openssl(cartella, "req", "-new", "-newkey", "rsa:2048", "-nodes", "-x509", "-days", "2", "-keyout", f"{sigla}-ca.key",
            "-out", f"{sigla}-ca.pem", "-subj", f"/CN={sigla}-ca")
    with open(os.path.join(cartella, "san.cnf"), "w") as f:
        f.write("subjectAltName = DNS:localhost\n")
    for nome, estensioni in (("server", ["-extfile", "san.cnf"]), ("programma", [])):
        openssl(cartella, "req", "-new", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{sigla}-{nome}.key",
                "-out", f"{sigla}-{nome}.csr", "-subj", f"/CN={sigla}-{nome}")
        openssl(cartella, "x509", "-req", "-days", "2", "-in", f"{sigla}-{nome}.csr", "-CA", f"{sigla}-ca.pem",
                "-CAkey", f"{sigla}-ca.key", "-set_serial", "0x" + os.urandom(6).hex(), "-out", f"{sigla}-{nome}.pem", *estensioni)


@unittest.skipUnless(NODE and shutil.which("openssl"), "servono node e openssl")
class ProvaDelCollegamento(unittest.TestCase):
    """servizi/prova-collegamento.js contro un TAK Server finto: TLS, vuole il certificato del client."""

    def setUp(self):
        self.cartella = finto.cartella_temporanea(self)
        autorita_e_certificati(self.cartella, "nostra")
        autorita_e_certificati(self.cartella, "altra")
        self.certs = os.path.join(self.cartella, "certs")
        os.makedirs(self.certs)

    def server(self, sigla_server="nostra", accetta="nostra"):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(os.path.join(self.cartella, f"{sigla_server}-server.pem"), os.path.join(self.cartella, f"{sigla_server}-server.key"))
        ctx.load_verify_locations(os.path.join(self.cartella, f"{accetta}-ca.pem"))
        ctx.verify_mode = ssl.CERT_REQUIRED
        presa = socket.socket()
        presa.bind(("127.0.0.1", 0))
        presa.listen(5)
        self.addCleanup(presa.close)

        def servi():
            while True:
                try:
                    c, _ = presa.accept()
                except OSError:
                    return
                try:
                    s = ctx.wrap_socket(c, server_side=True)
                    s.settimeout(5)
                    try:
                        s.recv(1)                 # resta collegato finche' l'altro chiude
                    except OSError:
                        pass
                    s.close()
                except (ssl.SSLError, OSError):
                    c.close()
        threading.Thread(target=servi, daemon=True).start()
        return presa.getsockname()[1]

    def prova(self, porta, programma="nostra", ca="nostra", nome="flusso-uno"):
        for sorgente, destinazione in ((f"{programma}-programma.pem", f"{nome}.pem"), (f"{programma}-programma.key", f"{nome}.key"),
                                       (f"{ca}-ca.pem", "ca.pem")):
            shutil.copy(os.path.join(self.cartella, sorgente), os.path.join(self.certs, destinazione))
        with open(os.path.join(MODULO, "servizi", "prova-collegamento.js")) as f:
            r = subprocess.run([NODE, "-", nome, "localhost", str(porta), self.certs], stdin=f, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_il_tak_server_accetta_il_programma(self):
        self.assertEqual(self.prova(self.server()), "ok")

    def test_il_tak_server_non_accetta_un_certificato_di_un_altra_autorita(self):
        esito = self.prova(self.server(), programma="altra")
        self.assertTrue(esito.startswith("errore:"), esito)

    def test_un_server_che_non_si_fa_riconoscere(self):
        esito = self.prova(self.server(sigla_server="altra", accetta="nostra"))
        self.assertTrue(esito.startswith("errore: il TAK Server non si fa riconoscere"), esito)

    def test_nessuno_sulla_porta_e_file_mancanti(self):
        porta = porta_libera()
        self.assertEqual(self.prova(porta), f"errore: il TAK Server non accetta collegamenti sulla porta {porta}")
        with open(os.path.join(MODULO, "servizi", "prova-collegamento.js")) as f:
            r = subprocess.run([NODE, "-", "non-c-e", "localhost", "8089", self.certs], stdin=f, capture_output=True, text=True, timeout=30)
        self.assertTrue(r.stdout.startswith("errore: non leggo i file del certificato"), r.stdout)


class NodeRedFinto(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        corpo = {"/settings": {"version": "5.0.10"},
                 "/flows": [{"id": "a", "type": "tab"}, {"id": "b", "type": "tab", "disabled": True},
                            {"id": "n1", "z": "a", "type": "inject"}, {"id": "n2", "z": "a", "type": "tcp out"},
                            {"id": "n3", "z": "b", "type": "debug"}, {"id": "t", "type": "tls-config"}]}.get(self.path)
        dati = json.dumps(corpo).encode()
        self.send_response(200 if corpo is not None else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)


DOCKER_DI_NODE_RED = """#!/bin/bash
# Docker finto: Node-RED acceso (salvo il file "spento"), e la prova del collegamento che risponde quello che c'e'
# nel file "collegamento" (se manca: ok)
Q="$(dirname "$0")"
case "$1" in
  inspect) [ -f "$Q/spento" ] && { echo false; exit 0; }; echo true ;;
  logs) echo "registro di Node-RED" ;;
  exec) cat > /dev/null; if [ -f "$Q/collegamento" ]; then cat "$Q/collegamento"; else echo ok; fi ;;
esac
"""


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class Controlla(unittest.TestCase):
    def setUp(self):
        self.base = finto.cartella_temporanea(self)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), NodeRedFinto)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.docker = os.path.join(self.base, "docker")
        with open(self.docker, "w") as f:
            f.write(DOCKER_DI_NODE_RED)
        os.chmod(self.docker, 0o755)
        certificati = os.path.join(self.base, "dati", "flussi", "certificati")
        programmi = os.path.join(self.base, "dati", "nucleo-tak", "programmi")
        os.makedirs(certificati)
        os.makedirs(programmi)
        openssl(certificati, "req", "-new", "-newkey", "rsa:2048", "-nodes", "-x509", "-days", "30", "-keyout", "flusso-uno.key",
                "-out", "flusso-uno.pem", "-subj", "/CN=flusso-uno")
        shutil.copy(os.path.join(certificati, "flusso-uno.pem"), os.path.join(certificati, "ca.pem"))
        with open(os.path.join(programmi, "flusso-uno"), "w") as f:
            f.write("Elicotteri\nscrive\nflussi\n")
        self.ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": os.path.join(self.base, "dati"), "TAKIT_DOMINIO": "lab.esempio.org",
                         "TAKIT_DOCKER": self.docker, "TAKIT_PROVA_PORTA_FLUSSI": str(self.server.server_address[1])}

    def lancia(self):
        return subprocess.run(["bash", os.path.join(MODULO, "azioni", "controlla.sh")], env=self.ambiente,
                              capture_output=True, text=True, timeout=60)

    def test_tutto_a_posto(self):
        r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ Node-RED 5.0.10 risponde: 2 flussi (1 spenti), 3 nodi", r.stdout)
        self.assertRegex(r.stdout, r'✔ flusso-uno: vale fino al \d+/\d+/\d{4}, scrive nel canale "Elicotteri"; da Node-RED il TAK Server lo accetta')
        self.assertIn("✔ Node-RED è a posto. L'editor è su https://flussi.lab.esempio.org", r.stdout)

    def test_un_collegamento_che_non_riesce_e_un_programma_tolto(self):
        with open(os.path.join(self.base, "collegamento"), "w") as f:
            f.write("errore: il TAK Server non accetta collegamenti sulla porta 8089\n")
        r = self.lancia()
        self.assertEqual(r.returncode, 1)
        self.assertIn("collegamento: il TAK Server non accetta collegamenti sulla porta 8089", r.stdout)
        os.unlink(os.path.join(self.base, "collegamento"))
        open(os.path.join(self.base, "dati", "nucleo-tak", "programmi", "flusso-uno.tolto"), "w").close()
        r = self.lancia()
        self.assertEqual(r.returncode, 1)
        self.assertIn("nel TAK Server non ha più canali", r.stdout)

    def test_node_red_spento(self):
        open(os.path.join(self.base, "spento"), "w").close()
        r = self.lancia()
        self.assertEqual(r.returncode, 1)
        self.assertIn("✘ Node-RED è spento", r.stdout)
        self.assertIn("collegamento non provato (Node-RED non è acceso)", r.stdout)


if __name__ == "__main__":
    unittest.main()
