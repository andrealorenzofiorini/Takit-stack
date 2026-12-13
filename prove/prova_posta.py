"""La posta impostata dalla console e le email che lo stack manda quando fa una cosa da solo (18/11/2026).
Il fornitore di posta e' finto: quello delle prove di salute e copie."""
import base64
import contextlib
import email
import email.policy
import io
import json
import os
import shutil
import socketserver
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import posta  # noqa: E402
import prova_salute_copie as banco  # noqa: E402
import takit_console as c  # noqa: E402

BUONE = ["smtp-relay.brevo.com", "587", "8a1b2c001@smtp-brevo.com", "xsmtpsib-0123abcd-XyZ9", "avvisi@esempio.org",
         "anna@esempio.org, bruno@esempio.org"]
ACCETTATA = (True, "consegnata a smtp-relay.brevo.com per 2 destinatari")


def letta(grezza: str):
    """Un'email arrivata al fornitore finto, come la leggerebbe un programma di posta: (oggetto, testo)."""
    m = email.message_from_string(grezza, policy=email.policy.default)
    return str(m["Subject"]), m.get_content()


class Impostazione(banco.Banco):
    """posta.py imposta: prima prova, poi scrive."""

    def setUp(self):
        self.imp = self.prepara({"uno": banco.modulo3("uno")}, con_posta=False)
        os.chmod(self.file_impianto, 0o640)          # come lo lascia installa.sh: lo legge anche il servizio web
        os.chmod(self.imp.segreti, 0o600)
        self.chiamate = []

    def imposta(self, righe=None, risposta=ACCETTATA):
        def finta(c_, utente, parola, oggetto, testo):
            # al momento della prova sul disco non e' cambiato ancora niente
            with open(self.file_impianto) as f, open(self.imp.segreti) as g:
                self.chiamate.append({"c": c_, "utente": utente, "parola": parola, "oggetto": oggetto, "testo": testo,
                                      "impianto": f.read(), "segreti": g.read()})
            return risposta
        with mock.patch.object(posta, "consegna", finta), contextlib.redirect_stdout(io.StringIO()) as detto:
            codice = posta.imposta(self.file_impianto, lib.leggi_impianto(self.file_impianto), list(BUONE if righe is None else righe))
        return codice, detto.getvalue()

    def test_prova_poi_scrive_e_non_tocca_il_resto(self):
        with open(self.file_impianto) as f:
            prima = json.load(f)
        codice, detto = self.imposta()
        self.assertEqual(codice, 0, detto)
        (una,) = self.chiamate
        self.assertEqual(una["c"], {"server": "smtp-relay.brevo.com", "porta": 587, "sicurezza": "starttls",
                                    "mittente": "avvisi@esempio.org", "destinatari": ["anna@esempio.org", "bruno@esempio.org"]})
        self.assertEqual((una["utente"], una["parola"]), ("8a1b2c001@smtp-brevo.com", "xsmtpsib-0123abcd-XyZ9"))
        self.assertNotIn("posta", json.loads(una["impianto"]))            # la prova e' venuta prima della scrittura
        self.assertNotIn("POSTA_", una["segreti"])
        with open(self.file_impianto) as f:
            dopo = json.load(f)
        self.assertEqual(dopo.pop("posta"), una["c"])
        self.assertEqual(dopo, prima)                                     # tutto il resto e' rimasto com'era
        self.assertEqual(stat.S_IMODE(os.stat(self.file_impianto).st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(os.stat(self.imp.segreti).st_mode), 0o600)
        segreti = lib.leggi_segreti(self.imp)
        self.assertEqual((segreti["POSTA_UTENTE"], segreti["POSTA_PASSWORD"]), ("8a1b2c001@smtp-brevo.com", "xsmtpsib-0123abcd-XyZ9"))
        self.assertEqual(segreti["PORTALE_TOKEN"], "un-segreto-da-non-mostrare")
        self.assertEqual(lib.leggi_impianto(self.file_impianto).posta["destinatari"], ["anna@esempio.org", "bruno@esempio.org"])
        self.assertIn("✔ Posta impostata: gli avvisi partono da avvisi@esempio.org e arrivano a anna@esempio.org, bruno@esempio.org.", detto)
        self.assertIn("! Controlla che sia arrivata.", detto)
        self.assertNotIn("xsmtpsib", detto)
        self.assertEqual(os.listdir(os.path.dirname(self.file_impianto)).count("impianto.json"), 1)
        self.assertFalse([n for n in os.listdir(os.path.dirname(self.file_impianto)) if ".tmp" in n or ".prova-" in n])
        # e il controllo del modulo ora dice che la posta va
        self.assertEqual(self.zitto(posta.main, ["stato", "--impianto", self.file_impianto])[0], 0)

    def test_se_la_prova_non_parte_non_cambia_niente(self):
        with open(self.file_impianto, "rb") as f, open(self.imp.segreti, "rb") as g:
            prima = (f.read(), g.read())
        codice, detto = self.imposta(risposta=(False, "smtp-relay.brevo.com non accetta nome utente e password"))
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: l'email di prova non è partita: smtp-relay.brevo.com non accetta nome utente e password.", detto)
        self.assertIn("non quelli con cui entri nel suo sito", detto)
        self.assertIn("Non ho cambiato niente: la posta resta da impostare.", detto)
        with open(self.file_impianto, "rb") as f, open(self.imp.segreti, "rb") as g:
            self.assertEqual((f.read(), g.read()), prima)

    def test_una_posta_che_funzionava_resta_se_quella_nuova_non_parte(self):
        self.assertEqual(self.imposta()[0], 0)
        with open(self.file_impianto, "rb") as f, open(self.imp.segreti, "rb") as g:
            prima = (f.read(), g.read())
        nuove = list(BUONE)
        nuove[0] = "smtp.sbagliato.example"
        codice, detto = self.imposta(nuove, risposta=(False, "consegna a smtp.sbagliato.example non riuscita: timed out"))
        self.assertEqual(codice, 1)
        self.assertIn("Non ho cambiato niente: restano le impostazioni di prima.", detto)
        with open(self.file_impianto, "rb") as f, open(self.imp.segreti, "rb") as g:
            self.assertEqual((f.read(), g.read()), prima)

    def test_quello_che_e_scritto_male_si_dice_prima_di_provare(self):
        for posto, valore, motivo in ((0, "non un server", "Server del fornitore"), (0, "localhost", "Server del fornitore"),
                                      (1, "posta", "Porta"), (1, "70000", "Porta"),
                                      (2, "con spazio", "Nome utente del fornitore"),
                                      # il file dei segreti lo legge anche Docker, per tutti i moduli: niente segni che li' vogliono dire qualcosa
                                      (3, 'una"virgoletta', "Password o chiave del fornitore"), (3, "un$dollaro", "Password o chiave del fornitore"),
                                      (3, "un#cancelletto", "Password o chiave del fornitore"),
                                      (4, "non-un-indirizzo", "Indirizzo che manda"),
                                      (5, "anna@esempio.org, bruno", "Chi riceve gli avvisi")):
            righe = list(BUONE)
            righe[posto] = valore
            codice, detto = self.imposta(righe)
            self.assertEqual(codice, 1, valore)
            self.assertIn(f"ERRORE: {motivo}:", detto, valore)
            self.assertIn("Non ho cambiato niente.", detto)
        self.assertEqual(self.chiamate, [], "nessuna prova e' partita")
        self.assertEqual(self.imposta(BUONE[:5])[0], 2)                   # manca una riga
        self.assertIsNone(lib.leggi_impianto(self.file_impianto).posta)

    def test_la_porta_465_vuol_dire_cifrato_dall_inizio(self):
        righe = list(BUONE)
        righe[1], righe[5] = "465", "anna@esempio.org"
        self.assertEqual(self.imposta(righe)[0], 0)
        self.assertEqual(lib.leggi_impianto(self.file_impianto).posta["sicurezza"], "ssl")
        self.assertEqual(lib.leggi_impianto(self.file_impianto).posta["destinatari"], ["anna@esempio.org"])

    def test_dalla_console_i_dati_arrivano_una_riga_per_campo(self):
        def finta(*a):
            return ACCETTATA
        with mock.patch.object(posta, "consegna", finta), mock.patch.object(sys, "stdin", io.StringIO("\n".join(BUONE) + "\n")):
            codice, detto = self.zitto(posta.main, ["imposta", "--impianto", self.file_impianto])
        self.assertEqual(codice, 0, detto)
        self.assertEqual(detto.split("\n")[0], "== In breve")
        self.assertEqual(lib.leggi_impianto(self.file_impianto).posta["server"], "smtp-relay.brevo.com")

    def test_finche_non_e_impostata_il_controllo_dice_che_cosa_premere(self):
        codice, detto = self.zitto(posta.main, ["stato", "--impianto", self.file_impianto])
        self.assertEqual(codice, 1)
        self.assertIn("Configura la posta", detto)
        riuscito, esito = posta.manda(self.imp, "prova", "testo")
        self.assertFalse(riuscito)
        self.assertIn("Configura la posta", esito)


class FornitoreCifrato(socketserver.ThreadingTCPServer):
    """Un fornitore finto che, come quelli veri, vuole la cifratura (STARTTLS) e poi nome utente e password."""
    allow_reuse_address = True
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass                                   # chi manda ha chiuso il collegamento (non si fidava): e' previsto

    def __init__(self, contesto, utente, parola):
        self.contesto, self.utente, self.parola, self.arrivate, self.visti = contesto, utente, parola, [], []
        super().__init__(("127.0.0.1", 0), self.Gestore)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    class Gestore(socketserver.StreamRequestHandler):
        def handle(self):
            s = self.server
            self.wfile.write(b"220 finto\r\n")
            cifrato, entrato, dentro, dati = False, False, False, []
            while True:
                riga = self.rfile.readline()
                if not riga:
                    return
                if dentro:
                    if riga == b".\r\n":
                        s.arrivate.append(b"".join(dati).decode("utf-8", "replace"))
                        dentro, dati = False, []
                        self.wfile.write(b"250 ok\r\n")
                    else:
                        dati.append(riga)
                    continue
                parola = riga.split()[0].upper() if riga.split() else b""
                s.visti.append((parola.decode(), cifrato))
                if parola == b"EHLO":
                    self.wfile.write(b"250-finto\r\n250 AUTH PLAIN\r\n" if cifrato else b"250-finto\r\n250 STARTTLS\r\n")
                elif parola == b"STARTTLS":
                    self.wfile.write(b"220 vai\r\n")
                    self.wfile.flush()
                    self.connection = s.contesto.wrap_socket(self.connection, server_side=True)
                    self.rfile, self.wfile, cifrato = self.connection.makefile("rb"), self.connection.makefile("wb", 0), True
                elif parola == b"AUTH":
                    _, chi, segreto = base64.b64decode(riga.split()[2]).decode().split("\0")
                    entrato = cifrato and (chi, segreto) == (s.utente, s.parola)
                    self.wfile.write(b"235 entrato\r\n" if entrato else b"535 5.7.8 no\r\n")
                elif parola in (b"MAIL", b"RCPT"):
                    self.wfile.write(b"250 ok\r\n" if entrato else b"530 prima entra\r\n")
                elif parola == b"DATA":
                    dentro = True
                    self.wfile.write(b"354 vai\r\n")
                elif parola == b"QUIT":
                    self.wfile.write(b"221 ciao\r\n")
                    return
                else:
                    self.wfile.write(b"250 ok\r\n")


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class ConUnFornitoreCheVuoleLaCifratura(banco.Banco):
    """La strada che fa la posta vera: cifratura, nome utente e password, poi l'email. Con il fornitore finto
    delle altre prove (senza cifratura) questa strada non veniva mai percorsa."""

    @classmethod
    def setUpClass(cls):
        cls.cartella = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.cartella, True)

        def openssl(*argomenti):
            r = subprocess.run(["openssl", *argomenti], cwd=cls.cartella, capture_output=True, text=True)
            assert r.returncode == 0, r.stderr

        chiave = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes")
        with open(os.path.join(cls.cartella, "foglia.cnf"), "w") as f:
            f.write("basicConstraints=CA:FALSE\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\nsubjectAltName=IP:127.0.0.1\n")
        for nome in ("a", "b"):                    # "a" firma il certificato del fornitore, "b" e' un'altra autorita'
            openssl("req", "-new", "-x509", *chiave, "-keyout", nome + ".key", "-out", nome + ".pem", "-days", "5",
                    "-subj", f"/CN=autorita-di-prova-{nome}", "-addext", "basicConstraints=critical,CA:TRUE",
                    "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        openssl("req", "-new", *chiave, "-keyout", "s.key", "-out", "s.csr", "-subj", "/CN=127.0.0.1")
        openssl("x509", "-req", "-in", "s.csr", "-CA", "a.pem", "-CAkey", "a.key", "-out", "s.pem", "-days", "3", "-set_serial", "5",
                "-extfile", "foglia.cnf")

    def setUp(self):
        self.imp = self.prepara({"uno": banco.modulo3("uno")}, con_posta=False)
        del_server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        del_server.load_cert_chain(os.path.join(self.cartella, "s.pem"), os.path.join(self.cartella, "s.key"))
        self.fornitore = FornitoreCifrato(del_server, "8a1b2c001@smtp-brevo.com", "xsmtpsib-0123abcd-XyZ9")
        self.addCleanup(self.fornitore.server_close)
        self.addCleanup(self.fornitore.shutdown)
        # chi manda si fida dell'autorita' di prova al posto di quelle pubbliche
        fidato = ssl.create_default_context(cafile=os.path.join(self.cartella, "a.pem"))
        self.di_un_altra = ssl.create_default_context(cafile=os.path.join(self.cartella, "b.pem"))
        ferma = mock.patch.object(posta.ssl, "create_default_context", lambda *a, **k: fidato)
        ferma.start()
        self.addCleanup(ferma.stop)
        self.righe = ["127.0.0.1", str(self.fornitore.server_address[1]), "8a1b2c001@smtp-brevo.com", "xsmtpsib-0123abcd-XyZ9",
                      "avvisi@esempio.org", "anna@esempio.org"]

    def imposta(self, righe):
        with contextlib.redirect_stdout(io.StringIO()) as detto:
            codice = posta.imposta(self.file_impianto, lib.leggi_impianto(self.file_impianto), list(righe))
        return codice, detto.getvalue()

    def test_imposta_prova_davvero_e_poi_gli_avvisi_partono(self):
        codice, detto = self.imposta(self.righe)
        self.assertEqual(codice, 0, detto)
        (una,) = self.fornitore.arrivate
        oggetto, testo = letta(una)
        self.assertEqual(oggetto, "takit esempio.org: la posta è impostata")
        self.assertIn("arrivano a: anna@esempio.org", testo)
        # prima la cifratura, poi nome utente e password, mai al contrario
        ordine = [p for p, _ in self.fornitore.visti]
        self.assertLess(ordine.index("STARTTLS"), ordine.index("AUTH"))
        self.assertTrue(all(cifrato for p, cifrato in self.fornitore.visti if p in ("AUTH", "MAIL", "DATA")))
        self.assertIn("✔ Email di prova consegnata a 127.0.0.1 per 1 destinatario.", detto)
        # da adesso un avviso dello stack parte con quello che e' stato salvato
        imp = lib.leggi_impianto(self.file_impianto)
        self.assertEqual(imp.posta["sicurezza"], "starttls")
        self.assertEqual(posta.manda(imp, "takit: un avviso", "testo"), (True, "consegnata a 127.0.0.1 per 1 destinatario"))
        self.assertEqual(len(self.fornitore.arrivate), 2)

    def test_la_chiave_sbagliata_si_dice_e_non_si_salva(self):
        righe = list(self.righe)
        righe[3] = "xsmtpsib-un-altra-chiave"
        codice, detto = self.imposta(righe)
        self.assertEqual(codice, 1)
        self.assertIn("127.0.0.1 non accetta nome utente e password", detto)
        self.assertIn("Non ho cambiato niente", detto)
        self.assertEqual(self.fornitore.arrivate, [])
        self.assertIsNone(lib.leggi_impianto(self.file_impianto).posta)
        self.assertNotIn("POSTA_", open(self.imp.segreti).read())

    def test_un_fornitore_di_cui_non_ci_si_puo_fidare_non_riceve_la_chiave(self):
        with mock.patch.object(posta.ssl, "create_default_context", lambda *a, **k: self.di_un_altra):
            codice, detto = self.imposta(self.righe)
        self.assertEqual(codice, 1)
        self.assertIn("il certificato del server non è valido per quel nome", detto)
        self.assertNotIn("AUTH", [p for p, _ in self.fornitore.visti])

    def test_i_guasti_si_dicono_in_parole(self):
        righe = list(self.righe)
        righe[1] = str(banco.porta_chiusa())
        self.assertIn("il server non accetta collegamenti sulla porta", self.imposta(righe)[1])
        righe = list(self.righe)
        righe[0] = "smtp.non-esiste.invalid"
        self.assertIn("un server con questo nome non esiste", self.imposta(righe)[1])


class Segreti(unittest.TestCase):
    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.file = os.path.join(base, "segreti.env")
        self.imp = mock.Mock(segreti=self.file)

    def test_cambia_quelli_che_ci_sono_e_aggiunge_gli_altri(self):
        with open(self.file, "w") as f:
            f.write("TAK_DB_PASSWORD=uno\nPOSTA_UTENTE=vecchio\n# una nota\nTAK_CERT_PASSWORD=due")     # senza a capo in fondo
        os.chmod(self.file, 0o600)
        lib.cambia_segreti(self.imp, {"POSTA_UTENTE": "nuovo@smtp.example", "POSTA_PASSWORD": "chiave-1"})
        with open(self.file) as f:
            self.assertEqual(f.read(), "TAK_DB_PASSWORD=uno\nPOSTA_UTENTE=nuovo@smtp.example\n# una nota\nTAK_CERT_PASSWORD=due\nPOSTA_PASSWORD=chiave-1\n")
        self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)

    def test_se_il_file_non_c_e_lo_crea_leggibile_solo_dall_amministratore(self):
        lib.cambia_segreti(self.imp, {"POSTA_UTENTE": "u"})
        self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)
        with open(self.file) as f:
            self.assertEqual(f.read(), "POSTA_UTENTE=u\n")

    def test_non_scrive_valori_che_romperebbero_il_file_per_tutti(self):
        with open(self.file, "w") as f:
            f.write("TAK_DB_PASSWORD=uno\n")
        for cattivo in ("due righe\nALTRO=x", 'con"virgolette', "con spazio", "", "dollaro$HOME", "x" * 300):
            with self.assertRaises(ValueError):
                lib.cambia_segreti(self.imp, {"POSTA_PASSWORD": cattivo})
        with self.assertRaises(ValueError):
            lib.cambia_segreti(self.imp, {"nome storto": "valore"})
        with open(self.file) as f:
            self.assertEqual(f.read(), "TAK_DB_PASSWORD=uno\n")

    def test_riscrivere_lascia_i_permessi_che_c_erano(self):
        with open(self.file, "w") as f:
            f.write("x")
        for modo in (0o640, 0o600, 0o644):
            os.chmod(self.file, modo)
            lib.riscrivi(self.file, "nuovo\n")
            self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), modo)
        with open(self.file) as f:
            self.assertEqual(f.read(), "nuovo\n")
        self.assertEqual(os.listdir(os.path.dirname(self.file)), ["segreti.env"])


class CampiNuovi(unittest.TestCase):
    """Formato 7: indirizzo email, elenco di indirizzi, riga senza spazi."""

    def test_la_console_li_controlla(self):
        self.assertEqual(c.difetto_del_campo("email", "avvisi@esempio.org"), "")
        for no in ("avvisi", "a@b", "due@esempio.org tre@esempio.org", "a b@esempio.org"):
            self.assertIn("indirizzo email", c.difetto_del_campo("email", no), no)
        for si in ("anna@esempio.org", "anna@esempio.org, bruno@esempio.org", "anna@esempio.org;bruno@esempio.org carla@esempio.org"):
            self.assertEqual(c.difetto_del_campo("indirizzi", si), "", si)
        for no in ("anna", "anna@esempio.org, bruno", ",", ", ".join(f"p{i}@esempio.org" for i in range(11))):
            self.assertIn("indirizzi email", c.difetto_del_campo("indirizzi", no), no)
        self.assertEqual(c.difetto_del_campo("riga", "8a1b2c001@smtp-brevo.com"), "")
        for no in ("con spazio", "accènto", "x" * 200):
            self.assertIn("senza spazi", c.difetto_del_campo("riga", no), no)
        self.assertEqual(controlla.TIPI_CAMPO_FORMATO_7, ("password", "utente", "email", "indirizzi", "riga"))
        for tipo in controlla.TIPI_CAMPO_FORMATO_7:
            self.assertNotIn(tipo, controlla.TIPI_CAMPO_DA_CONSERVARE)

    def test_la_scheda_della_posta_ha_il_pulsante_e_dice_che_cosa_scrivere(self):
        with open(os.path.join(RADICE, "moduli", "posta", "modulo.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertEqual(m["formato"], 15)
        (a,) = [x for x in m["azioni"] if x["id"] == "imposta"]
        self.assertEqual([(x["id"], x["tipo"]) for x in a["chiede"]],
                         [("server", "testo"), ("porta", "testo"), ("utente", "riga"), ("chiave", "password"),
                          ("mittente", "email"), ("destinatari", "indirizzi")])
        # l'ordine dei campi e' quello in cui posta.py li legge
        self.assertEqual(len(a["chiede"]), len(posta.CAMPI_DA_SCRIVERE))
        self.assertEqual([x["nome"] for x in a["chiede"]], list(posta.CAMPI_DA_SCRIVERE))
        self.assertEqual({x["id"]: x.get("esempio") for x in a["chiede"]}["server"], "smtp-relay.brevo.com")
        self.assertTrue(os.path.isfile(os.path.join(RADICE, "moduli", "posta", "azioni", "imposta.sh")))

    def test_la_pagina_riceve_gli_esempi_e_ricorda_quello_che_non_e_segreto(self):
        import prova_consegna as consegne
        chiede = [{"id": "server", "nome": "Server", "descrizione": "", "tipo": "testo", "esempio": "smtp-relay.brevo.com"},
                  {"id": "chiave", "nome": "Chiave", "descrizione": "", "tipo": "password"}]
        a = consegne.azione(chiede=chiede)
        del a["consegna"]
        radice = finto.scrivi_repository(self, consegne.stack(formato=7, azioni=[a]), grezzi={"moduli/copie/azioni/dammi.sh": "#!/bin/bash\n"})
        self.assertEqual(c.genera_stato(consegne.impianto(self, radice))["moduli"][2]["azioni"][0]["chiede"], chiede)
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        self.assertIn("scritti.set(x.i.id,v)", pagina)
        self.assertIn("c.risposta||scritti.get(base)", pagina)
        self.assertNotIn("scritti.set(x.uno", pagina)                     # le password non si ricordano


class LettereDelloStack(banco.Banco):
    """Quello che lo stack fa da solo e lascia un risultato arriva anche per posta."""

    def setUp(self):
        self.imp = self.prepara({"uno": banco.modulo3("uno")})

    def esito(self, utente=c.UTENTE_DI_GUARDIA, codice=0, uscita=None, nome="Login unico (Authentik): Riavvia l'elenco di utenti e gruppi"):
        if uscita is None:
            uscita = ("== Riavvio dell'elenco\nriga di lavoro\n== In breve\n✔ L'elenco di utenti e gruppi risponde: 7 utenti.\n"
                      "  Gruppi che il TAK Server usera' come canali: PROVA Squadra (1 utente)\n== Altro\nnon serve\n")
        return {"id": "0123456789abcdef", "tipo": "azione", "modulo": "identita", "azione": "riavvia-elenco", "nome": nome,
                "utente": utente, "inizio": 1795000000, "fine": 1795000042, "codice": codice, "uscita": uscita}

    def test_un_rimedio_della_guardia_arriva_con_il_suo_risultato(self):
        c.avvisa_per_posta(self.imp, self.esito())
        (una,) = self.posta.arrivate
        oggetto, testo = letta(una)
        self.assertEqual(oggetto, "takit esempio.org: ripristino automatico, Login unico (Authentik): riuscito")
        self.assertIn("Lo stack ha eseguito automaticamente \"Riavvia l'elenco di utenti e gruppi\" (Login unico (Authentik)), alle ", testo)
        self.assertIn("il controllo di Login unico (Authentik) non riusciva da almeno 2 controlli della sorveglianza", testo)
        self.assertIn("Esito: riuscito, in 42 secondi.", testo)
        self.assertIn("✔ L'elenco di utenti e gruppi risponde: 7 utenti.", testo)
        self.assertIn("PROVA Squadra (1 utente)", testo)
        self.assertNotIn("riga di lavoro", testo)                         # solo "In breve"
        self.assertNotIn("non serve", testo)
        self.assertIn("al massimo 3 volte al giorno", testo)
        self.assertIn("https://admin.esempio.org/", testo)

    def test_un_rimedio_che_non_riesce_si_vede_dall_oggetto(self):
        c.avvisa_per_posta(self.imp, self.esito(codice=1, uscita="== In breve\nERRORE: l'elenco non riparte.\n"))
        oggetto, testo = letta(self.posta.arrivate[0])
        self.assertEqual(oggetto, "takit esempio.org: ripristino automatico, Login unico (Authentik): NON RIUSCITO")
        self.assertIn("non riuscito (codice 1)", testo)
        self.assertIn("ERRORE: l'elenco non riparte.", testo)

    def test_di_notte_arriva_solo_quello_che_ha_qualcosa_da_dire(self):
        notte = dict(utente=c.UTENTE_DI_NOTTE, nome="TAK Server: Controlla le scadenze dei certificati")
        c.avvisa_per_posta(self.imp, self.esito(uscita="", **notte))                    # una notte senza novita'
        c.avvisa_per_posta(self.imp, None)                                             # una richiesta che non era una richiesta
        self.assertEqual(self.posta.arrivate, [])
        c.avvisa_per_posta(self.imp, self.esito(uscita="== In breve\n! L'autorità intermedia scade tra 60 giorni.\n", **notte))
        oggetto, testo = letta(self.posta.arrivate[0])
        self.assertEqual(oggetto, "takit esempio.org: operazioni notturne, TAK Server: da verificare")
        self.assertIn("! L'autorità intermedia scade tra 60 giorni.", testo)
        self.assertIn("è una delle operazioni che lo stack esegue ogni notte", testo)
        self.assertNotIn("al massimo 3 volte", testo)
        c.avvisa_per_posta(self.imp, self.esito(uscita="✔ certificato pubblico nuovo, TAK Server riavviato\n", **notte))
        self.assertEqual(letta(self.posta.arrivate[1])[0], "takit esempio.org: operazioni notturne, TAK Server: eseguito")
        self.assertIn("TAK Server riavviato", letta(self.posta.arrivate[1])[1])         # senza "In breve": le ultime righe

    def test_dopo_un_aggiornamento_dello_stack_arriva_solo_quello_che_non_riesce(self):
        # (24/11/2026) le installazioni rifatte da sole dopo un aggiornamento dello stack: nessuna email se riescono
        dopo = dict(utente=c.UTENTE_DOPO_L_AGGIORNAMENTO, nome="TAK Server: Aggiorna l'installazione")
        c.avvisa_per_posta(self.imp, self.esito(uscita="== In breve\n✔ TAK Server installato e acceso.\n", **dopo))
        self.assertEqual(self.posta.arrivate, [])
        c.avvisa_per_posta(self.imp, self.esito(codice=1, uscita="== In breve\nERRORE: il TAK Server non risponde.\n", **dopo))
        oggetto, testo = letta(self.posta.arrivate[0])
        self.assertEqual(oggetto, "takit esempio.org: dopo l'aggiornamento dello stack, TAK Server: NON RIUSCITO")
        self.assertIn("Lo stack ha eseguito automaticamente \"Aggiorna l'installazione\" (TAK Server)", testo)
        self.assertIn("lo stack è appena stato aggiornato e ripete automaticamente l'installazione subito dopo", testo)
        self.assertIn("ERRORE: il TAK Server non risponde.", testo)
        self.assertNotIn("ogni notte", testo)

    def test_quello_che_preme_una_persona_non_manda_niente(self):
        c.avvisa_per_posta(self.imp, self.esito(utente="andrea"))
        c.avvisa_per_posta(self.imp, self.esito(utente=c.UTENTE_DIRETTO))
        self.assertEqual(self.posta.arrivate, [])

    def test_senza_posta_o_con_la_posta_ferma_chi_lavora_va_avanti(self):
        self.imp.posta["porta"] = banco.porta_chiusa()
        c.avvisa_per_posta(self.imp, self.esito())                                     # non solleva niente
        self.assertFalse(lib.leggi_json(self.imp.p("posta.json"))["riuscito"])           # e resta scritto che non e' partita
        self.imp.posta = None
        c.avvisa_per_posta(self.imp, self.esito())

    def test_dalla_coda_alla_posta(self):
        """Un pulsante del giro di notte che avvisa: chi lavora lo esegue, salva il risultato e manda l'email."""
        azione = {"id": "scadenze", "nome": "Controlla le scadenze", "descrizione": "", "file": "azioni/scadenze.sh", "argomenti": [],
                  "ogni_notte": True}
        self.imp = self.prepara({"uno": finto.modulo("uno", formato=4, stato="pronto", azioni=[azione])},
                                {"moduli/uno/azioni/scadenze.sh": 'echo "== In breve"\necho "! Un certificato scade tra 45 giorni."\n'})
        for d in (c.LAVORI, c.TMP):
            os.makedirs(self.imp.p(*d), exist_ok=True)
        c.metti_in_coda(self.imp, {"tipo": "azione", "id": "0123456789abcdef", "utente": c.UTENTE_DI_NOTTE, "modulo": "uno",
                                   "azione": "scadenze", "di_notte": True})
        self.assertEqual(self.zitto(c.cmd_lavora, self.imp)[0], 0)
        (una,) = self.posta.arrivate
        oggetto, testo = letta(una)
        self.assertEqual(oggetto, "takit esempio.org: operazioni notturne, Uno: da verificare")
        self.assertIn("! Un certificato scade tra 45 giorni.", testo)


class DopoUnAggiornamentoDelloStack(banco.Banco):
    """Trovato sul server di prova il 19/11: "Aggiorna lo stack" aveva portato schede in un formato nuovo, e chi
    lavorava, ancora con il codice di prima in memoria, ha rifatto lo stato della console leggendole con le
    regole vecchie: "le schede hanno errori", pulsanti fermi per due minuti."""

    def prepara_l_aggiornamento(self):
        azione = {"id": "aggiorna", "nome": "Aggiorna lo stack", "descrizione": "", "file": "azioni/aggiorna.sh", "argomenti": []}
        # il pulsante finto fa quello che fa git: sposta lo stack su un'altra versione
        self.imp = self.prepara({"uno": finto.modulo("uno", formato=2, stato="pronto", azioni=[azione])},
                                {"moduli/uno/azioni/aggiorna.sh": 'echo ' + "b" * 40 + ' > "$TAKIT_RADICE/.git/HEAD"\n'
                                                                  'echo "== In breve"\necho "✔ Stack aggiornato"\n'})
        os.makedirs(os.path.join(self.radice, ".git"))
        with open(os.path.join(self.radice, ".git", "HEAD"), "w") as f:
            f.write("a" * 40 + "\n")
        for d in (c.LAVORI, c.TMP):
            os.makedirs(self.imp.p(*d), exist_ok=True)
        c.metti_in_coda(self.imp, {"tipo": "azione", "id": "0123456789abcdef", "utente": "anna", "modulo": "uno", "azione": "aggiorna"})

    def test_chi_lavora_cede_il_posto_prima_di_rileggere_le_schede(self):
        self.prepara_l_aggiornamento()
        fatti, vero = [], c.scrivi_stato

        def stato(imp):
            fatti.append(("stato", c.macchina.versione_dello_stack(imp.radice)))
            return vero(imp)

        def riparti():
            # il momento in cui il programma vecchio lascia: che cosa trova quello nuovo
            fatti.append(("riparte", os.path.exists(self.imp.p(*c.IN_CORSO)),
                          [n.rsplit("-", 1)[1] for n in os.listdir(self.imp.p(*c.LAVORI))],
                          sorted(os.listdir(self.imp.p(*c.ESITI)))))

        with mock.patch.object(c, "scrivi_stato", stato), mock.patch.object(c, "riparti", riparti):
            self.assertEqual(self.zitto(c.cmd_lavora, self.imp)[0], 0)
        self.assertEqual(fatti[0][0], "riparte", "lo stato non si rifa' con il codice di prima")
        _, in_corso, coda, esiti = fatti[0]
        self.assertTrue(in_corso, "il lavoro resta segnato in corso: la pagina non vede un vuoto")
        self.assertEqual(coda, ["stato.json"], "chi riparte trova una richiesta di stato")
        self.assertEqual(len(esiti), 1, "il risultato del lavoro e' gia' salvato")
        # chi riparte rifa' lo stato (qui e' lo stesso programma, sul server e' quello riletto dal disco) e chiude
        self.assertEqual([x[0] for x in fatti[1:]].count("stato") >= 1, True)
        self.assertTrue(all(x[1] == "b" * 7 for x in fatti[1:] if x[0] == "stato"))
        self.assertFalse(os.path.exists(self.imp.p(*c.IN_CORSO)))
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])
        self.assertEqual([x[0] for x in fatti].count("riparte"), 1, "riparte una volta sola")

    def test_il_programma_vero_riparte_davvero_e_finisce_bene(self):
        """Senza niente di finto: il comando che lancia il servizio di sistema, che si rilancia da solo."""
        self.prepara_l_aggiornamento()
        r = subprocess.run([sys.executable, os.path.join(RADICE, "console", "takit_console.py"), "lavora", "--impianto", self.file_impianto],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout)
        stato = lib.leggi_json(self.imp.p(*c.STATO))
        self.assertEqual(stato["stack"]["versione"], "b" * 7)
        self.assertFalse(stato["fermo"])
        self.assertEqual((stato["esiti"][0]["nome"], stato["esiti"][0]["codice"]), ("Uno: Aggiorna lo stack", 0))
        self.assertFalse(os.path.exists(self.imp.p(*c.IN_CORSO)))
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])

    def test_se_non_riesce_a_ripartire_finisce_il_lavoro_lo_stesso(self):
        self.prepara_l_aggiornamento()

        def non_riesce():
            raise OSError("exec format error")

        with mock.patch.object(c, "riparti", non_riesce):
            self.assertEqual(self.zitto(c.cmd_lavora, self.imp)[0], 0)
        self.assertFalse(os.path.exists(self.imp.p(*c.IN_CORSO)))
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])
        self.assertEqual(lib.leggi_json(self.imp.p(*c.STATO))["esiti"][0]["codice"], 0)

    def test_un_lavoro_qualsiasi_non_fa_ripartire_nessuno(self):
        azione = {"id": "fai", "nome": "Fai", "descrizione": "", "file": "azioni/fai.sh", "argomenti": []}
        self.imp = self.prepara({"uno": finto.modulo("uno", formato=2, stato="pronto", azioni=[azione])},
                                {"moduli/uno/azioni/fai.sh": 'echo fatto\n'})
        os.makedirs(os.path.join(self.radice, ".git"))
        with open(os.path.join(self.radice, ".git", "HEAD"), "w") as f:
            f.write("a" * 40 + "\n")
        for d in (c.LAVORI, c.TMP):
            os.makedirs(self.imp.p(*d), exist_ok=True)
        c.metti_in_coda(self.imp, {"tipo": "azione", "id": "0123456789abcdef", "utente": "anna", "modulo": "uno", "azione": "fai"})
        with mock.patch.object(c, "riparti", side_effect=AssertionError("non doveva ripartire")):
            self.assertEqual(self.zitto(c.cmd_lavora, self.imp)[0], 0)
        self.assertEqual(lib.leggi_json(self.imp.p(*c.STATO))["esiti"][0]["codice"], 0)


if __name__ == "__main__":
    unittest.main()


class MandaPerUnModulo(banco.Banco):
    """posta.py manda: l'avviso di un modulo (la rete radio, mesh2tak) con la posta dello stack, e com'e' andata in una
    riga JSON. Lo chiama root, per conto del modulo: i segreti della posta non escono dallo stack."""

    def setUp(self):
        self.imp = self.prepara({"uno": banco.modulo3("uno")})

    def manda(self, ingresso):
        with mock.patch("sys.stdin", io.StringIO(ingresso)):
            codice, detto = self.zitto(posta.main, ["manda", "--impianto", self.file_impianto])
        self.assertEqual(codice, 0, detto)
        return json.loads(detto.strip().splitlines()[-1])

    def test_manda_agli_amministratori(self):
        r = self.manda(json.dumps({"oggetto": "[Rete Meshtastic] Gateway casa: non risponde", "testo": "Da 10 minuti.\nRiga 2"}))
        self.assertEqual(r["esito"], "mandato", r)
        (arrivata,) = self.posta.arrivate
        oggetto, testo = letta(arrivata)
        self.assertEqual(oggetto, "[Rete Meshtastic] Gateway casa: non risponde")
        self.assertIn("Riga 2", testo)

    def test_senza_posta_nessuno(self):
        self.imp = self.prepara({"uno": banco.modulo3("uno")}, con_posta=False)
        r = self.manda(json.dumps({"oggetto": "x", "testo": "y"}))
        self.assertEqual(r["esito"], "nessuno")
        self.assertEqual(self.posta.arrivate, [])

    def test_in_pausa_non_parte(self):
        lib.scrivi_json(self.imp.p("pausa-avvisi.json"), {"fino": 4102444800, "da": "anna"}, 0o644)
        r = self.manda(json.dumps({"oggetto": "x", "testo": "y"}))
        self.assertEqual(r["esito"], "pausa")
        self.assertIn("in pausa fino alle", r["dettaglio"])
        self.assertEqual(self.posta.arrivate, [])

    def test_richieste_sbagliate(self):
        for ingresso in ("", "non json", json.dumps([]), json.dumps({"oggetto": "", "testo": "y"}),
                         json.dumps({"oggetto": "due\nrighe", "testo": "y"}), json.dumps({"oggetto": "x" * 201, "testo": "y"}),
                         json.dumps({"oggetto": "x", "testo": "y" * 50001}), json.dumps({"oggetto": "x"})):
            self.assertEqual(self.manda(ingresso)["esito"], "errore", ingresso[:40])
        self.assertEqual(self.posta.arrivate, [])
