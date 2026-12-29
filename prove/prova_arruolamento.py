"""La prova dell'arruolamento senza telefono (pulsante del TAK Server, formato 7 delle schede): il programma che
fa al TAK Server le domande di un dispositivo, contro un TAK Server finto che, come quello vero, controlla nome
e password su una porta, firma la richiesta di certificato con la sua autorita' intermedia e sull'altra porta
vuole un certificato. I certificati si fanno qui, con openssl."""
import base64
import http.server
import json
import os
import re
import shutil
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
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402
import takit_console as c  # noqa: E402

TAK = os.path.join(RADICE, "moduli", "nucleo-tak")
PROGRAMMA = os.path.join(TAK, "azioni", "prova-arruolamento.py")
NOME = "takserver.prova.example"
GIUSTA = "Giusta-è-questa-2026!"            # con una lettera accentata: una password che esiste si prende com'e'
DEI_CERTIFICATI = "segreto-dei-certificati"
CONFIG = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><ns2:certificateConfig xmlns="http://bbn.com/marti/xml/config" '
          'xmlns:ns2="com.bbn.marti.config"><nameEntries><nameEntry name="O" value="CNSAS"/>'
          '<nameEntry name="OU" value="Stazione di Varese"/></nameEntries></ns2:certificateConfig>')


def lancia(*comando, cwd=None, env=None):
    r = subprocess.run(list(comando), cwd=cwd, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def accendi(prova, gestore, contesto):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestore)
    server.socket = contesto.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    prova.addCleanup(server.server_close)
    prova.addCleanup(server.shutdown)
    return server.server_address[1]


def senza_testa(pem: str) -> str:
    return re.sub(r"-----[A-Z ]+-----|\s", "", pem)


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class TakFinto(unittest.TestCase):
    """Il banco: autorita', certificati e un TAK Server finto su due porte."""

    @classmethod
    def setUpClass(cls):
        cls.cartella = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.cartella, True)

        def openssl(*argomenti, **ambiente):
            lancia("openssl", *argomenti, cwd=cls.cartella, env=dict({"PATH": os.environ["PATH"]}, **ambiente))

        cls.openssl = staticmethod(openssl)
        chiave = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes")
        with open(os.path.join(cls.cartella, "ca.cnf"), "w") as f:
            f.write("basicConstraints=critical,CA:TRUE\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\nkeyUsage=critical,keyCertSign,cRLSign\n")
        with open(os.path.join(cls.cartella, "foglia.cnf"), "w") as f:
            f.write(f"basicConstraints=CA:FALSE\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\nsubjectAltName=DNS:{NOME}\n")
        for nome in ("radice", "pubblica"):          # l'autorita' radice del TAK Server e una "pubblica" finta
            openssl("req", "-new", "-x509", *chiave, "-keyout", nome + ".key", "-out", nome + ".pem", "-days", "30",
                    "-subj", f"/CN={nome}-di-prova", "-addext", "basicConstraints=critical,CA:TRUE",
                    # le versioni recenti di Python lo pretendono da un'autorita' (quelle pubbliche vere ce l'hanno)
                    "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        openssl("req", "-new", *chiave, "-keyout", "intermedia.key", "-out", "intermedia.csr", "-subj", "/CN=intermedia-di-prova")
        openssl("x509", "-req", "-in", "intermedia.csr", "-CA", "radice.pem", "-CAkey", "radice.key", "-out", "intermedia.pem",
                "-days", "20", "-set_serial", "2", "-extfile", "ca.cnf")
        for nome, firma in (("server", "intermedia"), ("server-pubblico", "pubblica"), ("servizi", "intermedia"), ("estraneo", "pubblica")):
            comune = NOME if nome.startswith("server") else ("takit-servizi" if nome == "servizi" else "prova1lab")
            openssl("req", "-new", *chiave, "-keyout", nome + ".key", "-out", nome + ".csr", "-subj", f"/CN={comune}")
            openssl("x509", "-req", "-in", nome + ".csr", "-CA", firma + ".pem", "-CAkey", firma + ".key", "-out", nome + ".pem",
                    "-days", "10", "-set_serial", "7", *(("-extfile", "foglia.cnf") if nome.startswith("server") else ()))
        # quello che il TAK Server dello stack tiene in certs/files: l'autorita' (intermedia e radice) e il
        # certificato dei moduli, con la chiave cifrata dalla password dei certificati
        cls.files = os.path.join(cls.cartella, "files")
        os.makedirs(cls.files)
        with open(os.path.join(cls.files, "ca.pem"), "w") as f:
            for nome in ("intermedia", "radice"):
                with open(os.path.join(cls.cartella, nome + ".pem")) as g:
                    f.write(g.read())
        shutil.copy(os.path.join(cls.cartella, "servizi.pem"), os.path.join(cls.files, "takit-servizi.pem"))
        openssl("pkey", "-in", "servizi.key", "-aes256", "-passout", "env:P", "-out", os.path.join("files", "takit-servizi.key"), P=DEI_CERTIFICATI)

    def setUp(self):
        prova = self
        self.utenti = {"prova1lab": GIUSTA, "senza-gruppi": GIUSTA}
        self.canali = {"prova1lab": ["PROVA Squadra", "PROVA Main"], "senza-gruppi": []}
        self.certificati, self.domande = [], []
        self.firma, self.toglie, self.seriale = 200, 200, 100
        self.provvisori = finto.cartella_temporanea(self)

        class Gestore(http.server.BaseHTTPRequestHandler):
            def rispondi(self, codice, corpo=b"", tipo="application/json"):
                corpo = corpo.encode("utf-8") if isinstance(corpo, str) else corpo
                self.send_response(codice)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *a):
                pass

        class Arruolamento(Gestore):
            """La porta dell'arruolamento: nome e password, nessun certificato."""

            def chi(self):
                a = self.headers.get("Authorization", "")
                try:
                    u, _, p = base64.b64decode(a[6:]).decode("utf-8").partition(":")
                except Exception:
                    return None
                return u if a.startswith("Basic ") and prova.utenti.get(u) == p else None

            def do_GET(self):  # noqa: N802
                prova.domande.append(("GET", self.path))
                if not self.chi():
                    return self.rispondi(401)
                self.rispondi(200, CONFIG, "application/xml") if self.path == "/Marti/api/tls/config" else self.rispondi(403)

            def do_POST(self):  # noqa: N802
                prova.domande.append(("POST", self.path))
                u, p = self.chi(), urllib.parse.urlsplit(self.path)
                corpo = self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("ascii")
                if not u:
                    return self.rispondi(401)
                if p.path != "/Marti/api/tls/signClient/v2":
                    return self.rispondi(403)
                if prova.firma != 200:
                    return self.rispondi(prova.firma)
                dispositivo = urllib.parse.parse_qs(p.query)["clientUid"][0]
                base = os.path.join(prova.cartella, dispositivo)
                with open(base + ".csr", "w") as f:
                    f.write("-----BEGIN CERTIFICATE REQUEST-----\n" + "\n".join(corpo[i:i + 64] for i in range(0, len(corpo), 64))
                            + "\n-----END CERTIFICATE REQUEST-----\n")
                # come il TAK Server: il nome nel certificato e' quello di chi chiede, piu' le voci chieste e basta
                soggetto = lancia("openssl", "req", "-in", base + ".csr", "-noout", "-subject", "-nameopt", "RFC2253").strip()
                voci = sorted(soggetto.split("=", 1)[1].split(","))
                if voci != sorted([f"CN={u}", "O=CNSAS", "OU=Stazione di Varese"]):
                    return self.rispondi(500)
                prova.seriale += 1
                lancia("openssl", "x509", "-req", "-in", base + ".csr", "-CA", os.path.join(prova.cartella, "intermedia.pem"),
                       "-CAkey", os.path.join(prova.cartella, "intermedia.key"), "-out", base + ".pem", "-days", "730",
                       "-set_serial", str(prova.seriale))
                risposta = {}
                for voce, file in (("signedCert", base + ".pem"), ("ca0", os.path.join(prova.cartella, "intermedia.pem")),
                                   ("ca1", os.path.join(prova.cartella, "radice.pem"))):
                    with open(file) as f:
                        risposta[voce] = senza_testa(f.read())
                prova.certificati.append({"id": prova.seriale, "clientUid": dispositivo, "userDn": u, "hash": "x" * 8})
                self.rispondi(200, json.dumps(risposta, indent=2))

        class Dispositivi(Gestore):
            """La porta dei dispositivi: entra solo chi presenta un certificato firmato dall'autorita'."""

            def nome(self):
                for voce in self.connection.getpeercert().get("subject", ()):
                    for chiave, valore in voce:
                        if chiave == "commonName":
                            return valore
                return ""

            def do_GET(self):  # noqa: N802
                p, n = urllib.parse.urlsplit(self.path), self.nome()
                prova.domande.append(("GET", self.path, n))
                if p.path == "/Marti/api/groups/all":
                    if n not in prova.canali:
                        return self.rispondi(403)
                    dati = [{"name": g, "direction": d, "active": True, "type": "SYSTEM", "bitpos": 2}
                            for g in prova.canali[n] for d in ("IN", "OUT")]
                    return self.rispondi(200, json.dumps({"version": "3", "type": "com.bbn.marti.remote.groups.Group", "data": dati}))
                if p.path == "/Marti/api/certadmin/cert" and n == "takit-servizi":
                    u = urllib.parse.parse_qs(p.query).get("username", [""])[0]
                    return self.rispondi(200, json.dumps({"version": "3", "type": "TakCert",
                                                          "data": [x for x in prova.certificati if x["userDn"] == u]}))
                self.rispondi(403)

            def do_DELETE(self):  # noqa: N802
                n = self.nome()
                prova.domande.append(("DELETE", self.path, n))
                if n != "takit-servizi" or not self.path.startswith("/Marti/api/certadmin/cert/delete/"):
                    return self.rispondi(403)
                if prova.toglie == 200:
                    via = {int(x) for x in self.path.rsplit("/", 1)[1].split(",")}
                    prova.certificati[:] = [x for x in prova.certificati if x["id"] not in via]
                self.rispondi(prova.toglie)

        self.Arruolamento, self.Dispositivi = Arruolamento, Dispositivi
        self.porta_arruolamento = self.accendi_arruolamento("server-pubblico")
        contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contesto.load_cert_chain(os.path.join(self.cartella, "server.pem"), os.path.join(self.cartella, "server.key"))
        contesto.load_verify_locations(os.path.join(self.files, "ca.pem"))
        contesto.verify_mode = ssl.CERT_REQUIRED
        self.porta_dispositivi = accendi(self, Dispositivi, contesto)

    def accendi_arruolamento(self, certificato):
        contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contesto.load_cert_chain(os.path.join(self.cartella, certificato + ".pem"), os.path.join(self.cartella, certificato + ".key"))
        return accendi(self, self.Arruolamento, contesto)

    def ambiente(self, utente="prova1lab", parola=GIUSTA, **in_piu):
        return dict({"PATH": os.environ["PATH"], "U": utente, "P": parola, "PS": DEI_CERTIFICATI, "TMPDIR": self.provvisori,
                     "TAKIT_PORTA_ARRUOLAMENTO": str(self.porta_arruolamento), "TAKIT_PORTA_DEL_SERVER": str(self.porta_dispositivi),
                     "TAKIT_AUTORITA_PUBBLICHE": os.path.join(self.cartella, "pubblica.pem"), "TAKIT_ATTESA_PROVA": "20"}, **in_piu)

    def prova(self, utente="prova1lab", parola=GIUSTA, **in_piu):
        r = subprocess.run([sys.executable, "-I", PROGRAMMA, NOME, os.path.join(self.files, "ca.pem"),
                            os.path.join(self.files, "takit-servizi.pem"), os.path.join(self.files, "takit-servizi.key")],
                           env=self.ambiente(utente, parola, **in_piu), capture_output=True, text=True, timeout=120)
        self.assertEqual(r.stderr, "")
        self.assertNotIn(parola, r.stdout, "la password non compare mai")
        self.assertEqual(os.listdir(self.provvisori), [], "la chiave di prova non resta sul disco")
        return r.returncode, r.stdout


class IlProgramma(TakFinto):
    def test_un_utente_a_posto_passa_i_tre_passi_e_non_resta_nulla(self):
        codice, detto = self.prova()
        self.assertEqual(codice, 0, detto)
        righe = detto.split("\n")
        self.assertEqual(righe[0], "== In breve")
        self.assertEqual(righe[1], "✔ Il TAK Server accetta nome e password di \"prova1lab\".")
        self.assertRegex(righe[2], r"^✔ Il TAK Server firma il certificato: firmato da \"intermedia-di-prova\", valido fino al \d\d/\d\d/20\d\d\.$")
        self.assertEqual(righe[3], "✔ Canali assegnati: PROVA Main, PROVA Squadra.")
        self.assertEqual(righe[4], "✔ Nessun residuo: il certificato di prova e' stato rimosso dal TAK Server e la sua chiave eliminata.")
        self.assertIn("== I passi, uno per uno", detto)
        self.assertIn(f"certificato pubblico valido per {NOME}", detto)
        self.assertIn("Dati che il TAK Server vuole nel certificato: O=CNSAS, OU=Stazione di Varese.", detto)
        self.assertEqual(self.certificati, [], "nell'elenco del TAK Server il certificato di prova non c'e' piu'")
        # le domande sono quelle di un dispositivo, nell'ordine; il dispositivo ha un nome che dice che e' una prova
        self.assertEqual(self.domande[0], ("GET", "/Marti/api/tls/config"))
        self.assertRegex(self.domande[1][1], r"^/Marti/api/tls/signClient/v2\?clientUid=takit-prova-[0-9a-f]{12}&version=3$")
        self.assertEqual(self.domande[2], ("GET", "/Marti/api/groups/all?useCache=true", "prova1lab"))
        self.assertEqual(self.domande[3], ("GET", "/Marti/api/certadmin/cert?username=prova1lab", "takit-servizi"))
        self.assertEqual((self.domande[4][0], self.domande[4][2]), ("DELETE", "takit-servizi"))

    def test_una_password_sbagliata_si_ferma_al_primo_passo(self):
        codice, detto = self.prova(parola="Non-è-questa-2026!")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: il TAK Server non accetta nome e password di \"prova1lab\".", detto)
        self.assertIn("l'elenco del login si aggiorna ogni minuto", detto)
        self.assertEqual(self.domande, [("GET", "/Marti/api/tls/config")], "non chiede nessun certificato")
        self.assertNotIn("Nessun residuo", detto)        # non c'era nulla da togliere
        codice, detto = self.prova(utente="non-esiste")
        self.assertEqual(codice, 1)
        self.assertIn("non accetta nome e password di \"non-esiste\"", detto)

    def test_un_utente_senza_gruppi_entra_ma_non_ha_canali(self):
        codice, detto = self.prova(utente="senza-gruppi")
        self.assertEqual(codice, 1)
        self.assertIn("✔ Il TAK Server accetta nome e password di \"senza-gruppi\".", detto)
        self.assertIn("! Il TAK Server lo fa entrare ma non gli assegna alcun canale", detto)
        self.assertIn("✔ Nessun residuo", detto)
        self.assertEqual(self.certificati, [])
        # e se il TAK Server a chi non ha gruppi chiude la porta, si dice lo stesso che cosa manca
        del self.canali["senza-gruppi"]
        codice, detto = self.prova(utente="senza-gruppi")
        self.assertEqual(codice, 1)
        self.assertIn("risponde 403", detto)
        self.assertIn("nel portale, inserirlo in un gruppo", detto)
        self.assertEqual(self.certificati, [])

    def test_senza_certificato_pubblico_sull_arruolamento_avvisa_e_va_avanti(self):
        self.porta_arruolamento = self.accendi_arruolamento("server")       # quello dell'autorita' del TAK Server
        codice, detto = self.prova()
        self.assertEqual(codice, 0, detto)
        self.assertIn("! Sulla porta dell'arruolamento", detto)
        self.assertIn("non c'e' un certificato pubblico valido per " + NOME, detto)
        self.assertIn("Aggiorna il certificato pubblico dell'arruolamento", detto)
        self.assertIn("✔ Canali assegnati: PROVA Main, PROVA Squadra.", detto)
        self.assertEqual(self.certificati, [])
        # un certificato che non e' ne' pubblico ne' dell'autorita' del server ferma la prova prima di dare la password
        # e un certificato che non e' ne' pubblico ne' dell'autorita' del server ferma la prova: la password non
        # si da' a chi non si sa chi e'
        self.porta_arruolamento = self.accendi_arruolamento("server-pubblico")
        codice, detto = self.prova(TAKIT_AUTORITA_PUBBLICHE=os.path.join(self.cartella, "radice.pem"))
        self.assertEqual(codice, 1)
        self.assertIn("presenta un certificato che non e' ne' pubblico ne' della sua autorita'", detto)

    def test_se_il_tak_server_non_firma_lo_dice(self):
        self.firma = 500
        codice, detto = self.prova()
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: il TAK Server accetta nome e password ma non firma il certificato (risposta 500).", detto)
        self.assertNotIn("Nessun residuo", detto)
        self.assertEqual(self.certificati, [])

    def test_se_il_certificato_di_prova_non_si_toglie_lo_dice_e_dice_come_riconoscerlo(self):
        self.toglie = 500
        codice, detto = self.prova()
        self.assertEqual(codice, 0, detto)               # la prova dell'utente e' riuscita: e' la pulizia che non lo e'
        self.assertRegex(detto, r"! Il certificato di prova e' rimasto nell'elenco del TAK Server: .*ha risposto 500\. La sua chiave")
        self.assertRegex(detto, r"si riconosce dal dispositivo \"takit-prova-[0-9a-f]{12}\"")
        self.assertEqual(len(self.certificati), 1)

    def test_a_tak_server_spento_dice_che_e_spento(self):
        codice, detto = self.prova(TAKIT_PORTA_ARRUOLAMENTO="9")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: la porta non si apre: il TAK Server e' spento o sta ripartendo.", detto)


class IlPulsante(TakFinto):
    """azioni/prova-arruolamento.sh, come lo lancia la console: nome e password sulle prime due righe."""

    def setUp(self):
        super().setUp()
        base = finto.cartella_temporanea(self)
        self.dati, self.segreti, self.docker = os.path.join(base, "dati"), os.path.join(base, "segreti.env"), os.path.join(base, "docker")
        files = os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto", "tak", "certs", "files")
        shutil.copytree(self.files, files)
        with open(os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto", "tak", "CoreConfig.xml"), "w") as f:
            f.write('<Configuration><auth default="ldap" x509groups="true"/></Configuration>\n')
        with open(self.segreti, "w") as f:
            f.write(f"TAK_DB_PASSWORD=segreto-del-database\nTAK_CERT_PASSWORD={DEI_CERTIFICATI}\n")
        self.acceso = "true"
        self.scrivi_docker()

    def scrivi_docker(self):
        with open(self.docker, "w") as f:
            f.write(f"#!/bin/sh\n[ \"$1\" = inspect ] && echo {self.acceso}\nexit 0\n")
        os.chmod(self.docker, 0o755)

    def premi(self, ingresso=f"prova1lab\n{GIUSTA}\n", **in_piu):
        ambiente = self.ambiente(TAKIT_DATI=self.dati, TAKIT_SEGRETI=self.segreti, TAKIT_DOCKER=self.docker, TAKIT_DOMINIO="prova.example", **in_piu)
        del ambiente["U"], ambiente["P"], ambiente["PS"]
        return subprocess.run(["/bin/bash", os.path.join(TAK, "azioni", "prova-arruolamento.sh")], input=ingresso, env=ambiente,
                              capture_output=True, text=True, timeout=120)

    def test_dalla_console_la_prova_riesce_e_spiega_che_cosa_dimostra(self):
        r = self.premi()
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout)
        self.assertIn("✔ Canali assegnati: PROVA Main, PROVA Squadra.", r.stdout)
        self.assertIn("== Che cosa vuol dire", r.stdout)
        self.assertIn("Nome e password li ha controllati il login", r.stdout)
        for segreto in (GIUSTA, DEI_CERTIFICATI, "segreto-del-database"):
            self.assertNotIn(segreto, r.stdout)
        self.assertEqual(self.certificati, [])

    def test_dalla_console_un_rifiuto_esce_con_errore_e_senza_spiegazioni_di_troppo(self):
        r = self.premi(ingresso="prova1lab\nsbagliata\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("non accetta nome e password", r.stdout)
        self.assertNotIn("== Che cosa vuol dire", r.stdout)

    def test_si_ferma_prima_se_manca_qualcosa(self):
        for ingresso, motivo in (("pro va\nx\n", "il nome utente non e' valido"), ("prova1lab\n", "manca la password"),
                                 ("abc\nx\n", "il nome utente non e' valido")):
            r = self.premi(ingresso=ingresso)
            self.assertEqual(r.returncode, 1)
            self.assertIn(motivo, r.stdout)
        self.acceso = "false"
        self.scrivi_docker()
        r = self.premi()
        self.assertIn("il TAK Server non e' acceso", r.stdout)
        self.acceso = "true"
        self.scrivi_docker()
        os.remove(os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto", "tak", "certs", "files", "takit-servizi.key"))
        r = self.premi()
        self.assertEqual(r.returncode, 1)
        self.assertIn("manca il certificato dei moduli", r.stdout)
        self.assertEqual(self.domande, [], "al TAK Server non e' arrivato niente")


class Formato7(unittest.TestCase):
    """I due tipi di campo nuovi: una password che esiste gia' e un nome utente."""

    def errori(self, chiede, formato=7, dove="azioni"):
        m = finto.modulo("x", formato=formato, azioni=[{"id": "prova", "nome": "Prova", "descrizione": "", "file": "azioni/prova.sh",
                                                           "argomenti": [], **({"chiede": chiede} if dove == "azioni" else {})}])
        stack = finto.stack_buono()
        stack["x"] = m
        return controlla.controlla_azioni("x", m, None)

    def test_la_scheda_puo_chiedere_una_password_che_esiste_e_un_nome_utente(self):
        campi = [{"id": "utente", "nome": "Nome utente", "tipo": "utente", "descrizione": ""},
                 {"id": "password", "nome": "Password", "tipo": "password", "descrizione": ""}]
        self.assertEqual(self.errori(campi), [])
        self.assertEqual((controlla.FORMATO, controlla.FORMATI), (20, (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20)))
        # in una scheda di prima non ci sono, e l'errore dice da quando
        (errore,) = self.errori(campi[1:], formato=6)
        self.assertIn("'password' c'e' dal formato 7, e solo nei pulsanti", errore)
        # non si possono chiedere all'installazione: quelle risposte vengono conservate
        self.assertNotIn("password", controlla.TIPI_CAMPO_DA_CONSERVARE)
        self.assertNotIn("utente", controlla.TIPI_CAMPO_DA_CONSERVARE)

    def test_la_scheda_del_tak_server_ha_il_pulsante(self):
        with open(os.path.join(TAK, "modulo.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertGreaterEqual(m["formato"], 7)     # dal 20/11/2026 e' al 9: i suoi database si sanno rimettere
        (a,) = [x for x in m["azioni"] if x["id"] == "prova-arruolamento"]
        self.assertEqual([(x["id"], x["tipo"]) for x in a["chiede"]], [("utente", "utente"), ("password", "password")])
        self.assertNotIn("conferma", a)                  # non cambia nulla: non c'e' niente da confermare
        self.assertNotIn("ogni_notte", a)

    def test_dalla_console_il_nome_si_vede_nel_risultato_e_la_password_no(self):
        import prova_consegna as banco
        chiede = [{"id": "utente", "nome": "Nome utente", "descrizione": "", "tipo": "utente"},
                  {"id": "password", "nome": "Password", "descrizione": "", "tipo": "password"}]
        a = banco.azione(chiede=chiede)
        del a["consegna"]
        radice = finto.scrivi_repository(self, banco.stack(formato=7, azioni=[a]), grezzi={"moduli/copie/azioni/dammi.sh": (
            '#!/bin/bash\nIFS= read -r chi\nIFS= read -r parola\necho "== In breve"\necho "utente $chi, password $parola"\n')})
        imp = banco.impianto(self, radice)
        self.assertEqual(c.genera_stato(imp)["moduli"][2]["azioni"][0]["chiede"], chiede)
        esito = c.esegui_lavoro(imp, banco.lavoro({"utente": "prova1lab", "password": GIUSTA}))
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertIn("utente prova1lab, password •••", esito["uscita"])     # arrivano nell'ordine della scheda, una per riga
        c.scrivi_stato(imp)
        self.assertNotIn(GIUSTA, banco.tutto_il_testo(imp.lavoro))
        # chi lavora ricontrolla: un nome che non e' un nome utente non arriva al file
        esito = c.esegui_lavoro(imp, banco.lavoro({"utente": "pro va", "password": GIUSTA}, lid="fedcba9876543210"))
        self.assertEqual(esito["codice"], 2)
        self.assertIn("Nome utente: deve essere un nome utente", esito["uscita"])

    def test_la_console_prende_la_password_com_e_e_non_la_mostra(self):
        self.assertEqual(c.difetto_del_campo("password", GIUSTA), "")
        self.assertEqual(c.difetto_del_campo("password", "corta"), "")           # nessuna regola: e' di qualcun altro
        self.assertEqual(c.difetto_del_campo("password", ""), "manca")
        self.assertIn("non si vedono", c.difetto_del_campo("password", "due\nrighe"))
        self.assertIn("al massimo", c.difetto_del_campo("password", "x" * 200))
        self.assertIn("password", c.TIPI_SEGRETI)
        for nome in ("prova1lab", "mario.rossi", "m_rossi-va", "abcd"):
            self.assertEqual(c.difetto_del_campo("utente", nome), "", nome)
        for nome in ("abc", "mario rossi", "màrio", "-mario", "x" * 65, "a/b.."):
            self.assertIn("nome utente", c.difetto_del_campo("utente", nome), nome)


if __name__ == "__main__":
    unittest.main()
