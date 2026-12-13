"""Prove del pulsante "Certificato TAK dell'Hub" (13/12/2026; dalla 2.5.7 nei due sensi): il programma che scrive e
legge solo nei canali scelti, i
file che l'Hub legge, il riavvio e la verifica del collegamento, con openssl vero, un'autorita' di prova, il Docker
finto dei programmi del TAK Server e un Hub finto che dice come va il suo collegamento. E la disinstallazione, che
toglie l'ascolto."""
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, QUI)

import finto  # noqa: E402
import prova_hub_icaro as hub  # noqa: E402
from prova_consegna import DOCKER_DEI_PROGRAMMI  # noqa: E402

AZIONE = os.path.join(hub.MODULO, "azioni", "certificato-tak.sh")
SEGRETO = "segreto-del-server-123"


class StatoTakFinto(http.server.BaseHTTPRequestHandler):
    """/api/tak/status dell'Hub, come lo risponde ICARO: il certificato c'e' se i tre file sono nella cartella; il
    collegamento riesce se "collega" e' vero."""
    cartella = ""
    collega = True
    errore = "connessione rifiutata"
    chieste: list = []

    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        type(self).chieste.append(self.path)
        if self.path != "/api/tak/status":
            self.send_response(404)
            self.end_headers()
            return
        c = all(os.path.exists(os.path.join(self.cartella, f)) for f in ("client.pem", "client.key", "ca.pem"))
        ingresso = {"url": "tls://takserver.lab.esempio.org:8089", "tls": True, "certConfigured": c,
                    "connected": c and self.collega,
                    "lastError": None if c and self.collega else ("certificato client mancante" if not c else self.errore)}
        dati = json.dumps({"ok": True, "product": "ICARO TAK bridge", "ingress": ingresso}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class CertificatoTakDellHub(unittest.TestCase):
    def setUp(self):
        base = self.base = finto.cartella_temporanea(self)
        self.dati = os.path.join(base, "dati")
        self.files = os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto", "tak", "certs", "files")
        os.makedirs(self.files)
        p = "pass:" + SEGRETO
        for passo in (("req", "-new", "-newkey", "rsa:2048", "-sha256", "-keyout", "ca-do-not-share.key", "-passout", p, "-x509",
                       "-days", "30", "-out", "ca.pem", "-subj", "/C=IT/ST=Lombardia/L=Varese/O=CNSAS/OU=Stazione/CN=takit-intermedia"),
                      ("req", "-new", "-newkey", "rsa:2048", "-sha256", "-keyout", "root.key", "-passout", p, "-x509",
                       "-days", "30", "-out", "root-ca.pem", "-subj", "/C=IT/ST=Lombardia/L=Varese/O=CNSAS/OU=Stazione/CN=takit-radice")):
            r = self.openssl(*passo)
            self.assertEqual(r.returncode, 0, r.stderr)
        self.segreti = os.path.join(base, "segreti.env")
        hub.scrivi(self.segreti, f"TAK_DB_PASSWORD=altro-segreto-456\nTAK_CERT_PASSWORD={SEGRETO}\n"
                                 "HUB_ICARO_DB_PASSWORD=segreto-del-database\n")
        self.hub = os.path.join(self.dati, "hub-icaro")
        hub.scrivi(os.path.join(self.hub, "versione-in-uso"), "0.3.1\n")
        os.makedirs(os.path.join(self.hub, "tak"))
        self.docker = os.path.join(base, "docker")
        # come quello dei programmi del TAK Server, e annota anche ogni comando (per il riavvio dell'Hub)
        q = 'Q="$(dirname "$0")"\n'
        self.assertIn(q, DOCKER_DEI_PROGRAMMI)
        hub.scrivi(self.docker, DOCKER_DEI_PROGRAMMI.replace(q, q + 'echo "$*" >> "$Q/comandi"\n', 1))
        os.chmod(self.docker, 0o755)
        self.programmi = os.path.join(self.dati, "nucleo-tak", "programmi")
        self.S = type("S", (StatoTakFinto,), {"cartella": os.path.join(self.hub, "tak"), "chieste": []})
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.S)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.dati, "TAKIT_SEGRETI": self.segreti,
                         "TAKIT_DOMINIO": "lab.esempio.org", "TAKIT_DOCKER": self.docker, "FILES_DI_PROVA": self.files,
                         "TAKIT_ATTESA_PARTI": "0", "TAKIT_PORTA_HUB_ICARO": str(self.server.server_address[1]),
                         "TAKIT_PROVA_ATTESA_AVVIO": "2", "TAKIT_PROVA_ATTESA_TAK": "2", "TAKIT_PROVA_PAUSA": "0.2"}

    def openssl(self, *argomenti, cwd=None):
        return subprocess.run(["openssl", *argomenti], cwd=cwd or self.files, capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"]})

    def premi(self, canali="Squadra"):
        r = subprocess.run(["bash", AZIONE], input=canali + "\n", env=self.ambiente, capture_output=True, text=True, timeout=120)
        testo = r.stdout + r.stderr
        self.assertNotIn(SEGRETO, testo)
        self.assertNotIn("segreto-del-database", testo)
        return r.returncode, testo

    def leggi(self, *pezzi):
        try:
            return hub.leggi(os.path.join(*pezzi))
        except FileNotFoundError:
            return ""

    def registrato(self):
        return self.leggi(self.base, "registrato")

    def comandi(self):
        return [r for r in self.leggi(self.base, "comandi").split("\n") if r]

    def test_scrive_e_legge_e_l_hub_riceve_i_file_che_sa_leggere_poi_si_riavvia_e_si_collega(self):
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        # nel TAK Server: nei due sensi (-g), come il certificato della rete radio, nel canale scelto, mai amministratore
        self.assertIn('UserManager.jar certmod -g "$CANALE" "certs/files/$NOME.pem"', self.registrato())
        self.assertIn("CANALE=Squadra", self.registrato())
        self.assertIn("NOME=hub-icaro", self.registrato())
        self.assertNotIn("certmod -A", self.registrato())
        self.assertEqual(self.leggi(self.programmi, "hub-icaro"), "Squadra\nentrambi\nhub-icaro\n")
        # nella cartella dell'Hub: lo stesso certificato, la chiave senza password, le due autorita'
        tak = os.path.join(self.hub, "tak")
        self.assertEqual(sorted(os.listdir(tak)), ["ca.pem", "client.key", "client.pem"])
        impronta = lambda f: self.openssl("x509", "-in", f, "-noout", "-fingerprint").stdout  # noqa: E731
        self.assertEqual(impronta(os.path.join(tak, "client.pem")), impronta(os.path.join(self.files, "hub-icaro.pem")))
        chiave = self.openssl("pkey", "-in", os.path.join(tak, "client.key"), "-pubout", "-passin", "pass:sbagliata")
        self.assertEqual(chiave.returncode, 0, chiave.stderr)                # nessuna password da chiedere
        self.assertEqual(chiave.stdout, self.openssl("x509", "-in", os.path.join(tak, "client.pem"), "-noout", "-pubkey").stdout)
        autorita = self.leggi(tak, "ca.pem")
        for f in ("ca.pem", "root-ca.pem"):
            self.assertIn(self.leggi(self.files, f).strip(), autorita)
        self.assertEqual(os.stat(os.path.join(tak, "client.key")).st_mode & 0o777, 0o400)
        self.assertEqual(os.stat(os.path.join(tak, "client.pem")).st_mode & 0o777, 0o444)
        self.assertEqual(os.stat(tak).st_mode & 0o777, 0o700)
        self.assertFalse(os.path.exists(os.path.join(self.hub, ".tak.nuovo")))
        # il programma dell'Hub si riavvia per leggerli, e poi dice di essere collegato
        self.assertIn("restart takit-hub-icaro-api-1", self.comandi())
        self.assertIn("/api/tak/status", self.S.chieste)
        for atteso in ('✔ L\'Hub di ICARO è collegato al TAK Server, nel canale "Squadra", nei due sensi.',
                       '✔ Nel TAK Server il programma "hub-icaro" scrive e legge solo in questi canali e non è amministratore.',
                       "! Quello che arriva in questi canali è visibile a chiunque acceda a ICARO Web, di qualunque agenzia.",
                       "! Quello che l'Hub invia, comprese le posizioni degli utenti di ICARO di ogni agenzia, lo riceve chi è "
                       "in questi canali."):
            self.assertIn(atteso, testo)

    def test_piu_canali_e_ripremendo_si_cambiano(self):
        codice, testo = self.premi("Squadra,  PROVA Squadra")
        self.assertEqual(codice, 0, testo)
        self.assertIn('UserManager.jar certmod -g "$CANALE" -g "$CANALE_2" "certs/files/$NOME.pem"', self.registrato())
        self.assertIn('collegato al TAK Server, nei canali "Squadra", "PROVA Squadra", nei due sensi', testo)
        os.unlink(os.path.join(self.base, "registrato"))
        codice, testo = self.premi("Direzione")
        self.assertEqual(codice, 0, testo)
        self.assertIn('il programma esiste già, in "Squadra", "PROVA Squadra": aggiornamento dei canali', testo)
        self.assertIn('UserManager.jar certmod -g "$CANALE" "certs/files/$NOME.pem"', self.registrato())
        self.assertEqual(self.leggi(self.programmi, "hub-icaro").split("\n")[0], "Direzione")

    def test_un_hub_che_prima_leggeva_soltanto_passa_ai_due_sensi(self):
        """(13/12/2026 sera) La 2.5.6 lo registrava in sola lettura: ripremendo, stessi canali, nei due sensi."""
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        hub.scrivi(os.path.join(self.programmi, "hub-icaro"), "Squadra\nlegge\nhub-icaro\n")
        os.unlink(os.path.join(self.base, "registrato"))
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        self.assertIn('UserManager.jar certmod -g "$CANALE" "certs/files/$NOME.pem"', self.registrato())
        self.assertEqual(self.leggi(self.programmi, "hub-icaro"), "Squadra\nentrambi\nhub-icaro\n")

    def test_senza_hub_installato_o_con_canali_scritti_male_non_tocca_niente(self):
        for prepara, ingresso, attesa in (
                (lambda: os.unlink(os.path.join(self.hub, "versione-in-uso")), "Squadra", "l'Hub di ICARO non è installato"),
                (lambda: hub.scrivi(os.path.join(self.hub, "versione-in-uso"), "0.3.1\n"), "Squadra; rm -rf /", "va scritto"),
                (lambda: None, "Squadra, squadra", "scritto due volte"),
                (lambda: open(os.path.join(self.base, "spento"), "w").close(), "Squadra", "il TAK Server non è acceso")):
            with self.subTest(attesa):
                prepara()
                codice, testo = self.premi(ingresso)
                self.assertEqual(codice, 1, testo)
                self.assertIn(attesa, testo)
                self.assertEqual(self.registrato(), "")
                self.assertEqual(os.listdir(os.path.join(self.hub, "tak")), [])
                self.assertNotIn("restart takit-hub-icaro-api-1", self.comandi())

    def test_se_l_hub_non_si_collega_lo_dice_e_il_certificato_resta(self):
        self.S.collega = False
        codice, testo = self.premi()
        self.assertEqual(codice, 1, testo)
        self.assertIn("ERRORE: l'Hub ha il certificato ma non si collega al TAK Server (connessione rifiutata).", testo)
        self.assertIn("Il certificato è registrato", testo)
        self.assertEqual(sorted(os.listdir(os.path.join(self.hub, "tak"))), ["ca.pem", "client.key", "client.pem"])

    def test_un_hub_che_non_trova_il_certificato_va_reinstallato(self):
        # un Hub installato prima di questo pulsante monta un'altra cartella: i file non li vede
        self.S.cartella = os.path.join(self.base, "altrove")
        codice, testo = self.premi()
        self.assertEqual(codice, 1, testo)
        self.assertIn("ERRORE: l'Hub non trova il certificato.", testo)
        self.assertIn("premere \"Aggiorna l'installazione\" in questa pagina, poi di nuovo questo pulsante", testo)

    def test_un_hub_che_non_risponde_dopo_il_riavvio(self):
        self.server.shutdown()
        self.server.server_close()
        codice, testo = self.premi()
        self.assertEqual(codice, 1, testo)
        self.assertIn("ERRORE: l'Hub non risponde dopo il riavvio.", testo)

    def test_la_scheda_chiede_i_canali_e_avvisa_chi_vede_i_dati(self):
        azioni = {a["id"]: a for a in hub.scheda()["azioni"]}
        a = azioni["certificato-tak"]
        self.assertEqual(a["nome"], "Certificato TAK dell'Hub")
        self.assertEqual([(c["id"], c["tipo"], c.get("ricorda")) for c in a["chiede"]], [("canali", "canali", True)])
        self.assertIn("visibile a chiunque acceda a ICARO Web", a["conferma"])
        self.assertIn("anche le posizioni degli utenti di ICARO di ogni agenzia", a["conferma"])
        self.assertIn("scrive e legge solo lì, mai amministratore", a["descrizione"])
        self.assertIn("nei due sensi", a["descrizione"])
        self.assertNotIn("collaudo", a)                      # cambia il TAK Server: non e' un collaudo
        self.assertTrue(os.access(AZIONE, os.X_OK))


class Disinstallazione(unittest.TestCase):
    """servizi/togli.sh: se l'Hub ascoltava il TAK Server, il TAK Server gli toglie i canali e il certificato esce dalla
    cartella dell'Hub. Il collegamento con il login si toglie come prima (prova in prova_hub_icaro)."""

    def test_toglie_l_ascolto_e_il_certificato(self):
        base = finto.cartella_temporanea(self)
        dati = os.path.join(base, "dati")
        programmi = os.path.join(dati, "nucleo-tak", "programmi")
        hub.scrivi(os.path.join(programmi, "hub-icaro"), "Squadra\nlegge\nhub-icaro\n")
        hub.scrivi(os.path.join(dati, "hub-icaro", "tak", "client.key"), "chiave\n")
        segreti = os.path.join(base, "segreti.env")
        hub.scrivi(segreti, f"TAK_DB_PASSWORD=altro\nTAK_CERT_PASSWORD={SEGRETO}\n")
        docker = os.path.join(base, "docker")
        hub.scrivi(docker, DOCKER_DEI_PROGRAMMI)
        os.chmod(docker, 0o755)
        # il collegamento con il login lo toglie icaro.py: qui una copia dei file dei servizi con un icaro.py finto, che
        # riesce. togli.sh cerca i file del TAK Server accanto ai suoi (../../nucleo-tak/servizi): quelli veri
        moduli = os.path.join(base, "moduli")
        servizi = os.path.join(moduli, "hub-icaro", "servizi")
        shutil.copytree(os.path.join(hub.MODULO, "servizi"), servizi)
        hub.scrivi(os.path.join(servizi, "icaro.py"), "import sys\nsys.exit(0)\n")
        os.makedirs(os.path.join(moduli, "nucleo-tak"))
        os.symlink(os.path.join(RADICE, "moduli", "nucleo-tak", "servizi"), os.path.join(moduli, "nucleo-tak", "servizi"))
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": dati, "TAKIT_IMPIANTO": os.path.join(base, "impianto.json"),
                    "TAKIT_SEGRETI": segreti, "TAKIT_DOMINIO": "lab.esempio.org", "TAKIT_DOCKER": docker}
        r = subprocess.run(["bash", os.path.join(servizi, "togli.sh")], capture_output=True, text=True, env=ambiente)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ tolto all'Hub l'ascolto del TAK Server", r.stdout)
        self.assertIn('certmod -D "certs/files/$NOME.pem"', hub.leggi(os.path.join(base, "registrato")))
        self.assertTrue(os.path.exists(os.path.join(programmi, "hub-icaro.tolto")))
        self.assertFalse(os.path.exists(os.path.join(dati, "hub-icaro", "tak")))
        self.assertNotIn(SEGRETO, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
