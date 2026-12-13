"""Prove di salute, posta e copie: servizi finti, un fornitore di posta finto, cartelle temporanee."""
import http.server
import json
import os
import shutil
import socket
import socketserver
import sys
import threading
import time
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import copie  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import posta  # noqa: E402
import salute  # noqa: E402
import takit_console as c  # noqa: E402

CHIAVE = "chiave-di-prova-lunga-abbastanza-0123456789"


class PostaFinta(socketserver.ThreadingTCPServer):
    """Un fornitore di posta finto: accetta le email e le tiene da parte."""
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        self.arrivate = []
        super().__init__(("127.0.0.1", 0), self.Gestore)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    class Gestore(socketserver.StreamRequestHandler):
        def handle(self):
            self.wfile.write(b"220 finto\r\n")
            dati, dentro = [], False
            for riga in self.rfile:
                if dentro:
                    if riga == b".\r\n":
                        self.server.arrivate.append(b"".join(dati).decode("utf-8", "replace"))
                        dentro, dati = False, []
                        self.wfile.write(b"250 ok\r\n")
                    else:
                        dati.append(riga)
                    continue
                parola = riga[:4].upper()
                if parola == b"DATA":
                    dentro = True
                    self.wfile.write(b"354 vai\r\n")
                elif parola == b"QUIT":
                    self.wfile.write(b"221 ciao\r\n")
                    return
                elif parola == b"EHLO":
                    self.wfile.write(b"250-finto\r\n250 8BITMIME\r\n")
                else:
                    self.wfile.write(b"250 ok\r\n")


def servizio_finto(prova):
    """Una pagina web finta su una porta libera: sta per un modulo acceso."""
    class Gestore(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gestore)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def spegni():
        s.shutdown()
        s.server_close()
    prova.addCleanup(spegni)
    return s


def porta_chiusa():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def modulo3(mid, **cambi):
    return finto.modulo(mid, formato=3, stato="pronto", **cambi)


class Banco(unittest.TestCase):
    """Un impianto finto: tre moduli, un servizio web finto, un fornitore di posta finto."""

    def prepara(self, moduli, grezzi=None, con_posta=True):
        self.radice = finto.scrivi_repository(
            self, {"moduli": moduli, "profili": {"centrale": finto.profilo("centrale", list(moduli))}}, grezzi=grezzi)
        base = finto.cartella_temporanea(self)
        self.dati, self.arrivo = os.path.join(base, "dati"), os.path.join(base, "copie")
        os.makedirs(self.dati)
        self.posta = PostaFinta()
        self.addCleanup(self.posta.server_close)
        self.addCleanup(self.posta.shutdown)
        self.file_impianto = os.path.join(base, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "radice": self.radice,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"), "dati": self.dati,
             "copie": {"cartella": self.arrivo, "tieni": 2}}
        if con_posta:
            d["posta"] = {"server": "127.0.0.1", "porta": self.posta.server_address[1], "sicurezza": "nessuna",
                          "mittente": "takit@esempio.org", "destinatari": ["anna@esempio.org"]}
        with open(self.file_impianto, "w") as f:
            json.dump(d, f)
        with open(d["segreti"], "w") as f:
            f.write(f"COPIE_CHIAVE_CIFRATURA={CHIAVE}\nPORTALE_TOKEN=un-segreto-da-non-mostrare\n")
        os.makedirs(d["lavoro"])
        self.imp = lib.leggi_impianto(self.file_impianto)
        return self.imp

    def zitto(self, funzione, *argomenti):
        """Lancia una funzione che stampa, e restituisce (codice, testo stampato)."""
        import contextlib
        import io
        testo = io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = funzione(*argomenti)
        return codice, testo.getvalue()


class Formato3(unittest.TestCase):
    def errori(self, **cambi):
        stack = {"moduli": {"uno": modulo3("uno", **cambi)}, "profili": {"centrale": finto.profilo("centrale", ["uno"])}}
        return controlla.carica(finto.scrivi_repository(self, stack, grezzi={"moduli/uno/controllo/stato.sh": "exit 0\n",
                                                                               "moduli/uno/servizi/compose.yaml": "services: {}\n"})).errori

    def test_le_voci_per_la_macchina_scritte_bene(self):
        self.assertEqual(self.errori(controllo={"tipo": "tcp", "bersaglio": "x", "porta": 8089}), [])
        self.assertEqual(self.errori(controllo={"tipo": "http", "bersaglio": "x", "porta": 9000, "percorso": "/salute"}), [])
        self.assertEqual(self.errori(controllo={"tipo": "stato", "bersaglio": "x", "file": "controllo/stato.sh"}), [])
        self.assertEqual(self.errori(dati=[{"nome": "a", "tipo": "cartella", "nota": "Serve.", "percorso": "certs/ca"},
                                           {"nome": "b", "tipo": "database", "nota": "Serve.", "esporta": "controllo/stato.sh"}]), [])
        self.assertEqual(self.errori(servizi={"file": "servizi/compose.yaml"}, segreti=["UNO_DUE"], segreti_forniti=["UNO_DUE"],
                                     offre=["https"], indirizzi=[{"tipo": "sottodominio", "valore": "uno", "accesso": "login",
                                                                  "porta_locale": 3000}]), [])

    def test_le_voci_per_la_macchina_scritte_male(self):
        cattive = (dict(controllo={"tipo": "tcp", "bersaglio": "x", "porta": 0}),
                   dict(controllo={"tipo": "stato", "bersaglio": "x", "porta": 80}),
                   dict(controllo={"tipo": "tcp", "bersaglio": "x", "percorso": "/"}),
                   dict(controllo={"tipo": "http", "bersaglio": "x", "porta": 80, "percorso": "senza-barra"}),
                   dict(controllo={"tipo": "stato", "bersaglio": "x", "file": "controllo/manca.sh"}),
                   dict(controllo={"tipo": "stato", "bersaglio": "x", "file": "../../bin/sh"}),
                   dict(dati=[{"nome": "a", "tipo": "cartella", "nota": "Serve.", "percorso": "/etc"}]),
                   dict(dati=[{"nome": "a", "tipo": "cartella", "nota": "Serve.", "percorso": "a/../../b"}]),
                   dict(dati=[{"nome": "a", "tipo": "cartella", "nota": "Serve.", "percorso": "a", "esporta": "controllo/stato.sh"}]),
                   dict(servizi={"file": "servizi/manca.yaml"}), dict(servizi={"file": "/etc/compose.yaml"}),
                   dict(servizi={"file": "servizi/compose.yaml", "comando": "x"}),
                   dict(segreti=["UNO_DUE"], segreti_forniti=["ALTRO_TRE"]),
                   dict(indirizzi=[{"tipo": "porta", "valore": 8089, "accesso": "pubblico", "porta_locale": 1}]))
        for cambi in cattive:
            with self.subTest(cambi=cambi):
                self.assertTrue(self.errori(**cambi))

    def test_un_formato_scritto_male_non_fa_cadere_il_controllo(self):
        stack = {"moduli": {"uno": finto.modulo("uno", formato="tre")}, "profili": {"centrale": finto.profilo("centrale", ["uno"])}}
        self.assertTrue(controlla.carica(finto.scrivi_repository(self, stack)).errori)


class Salute(Banco):
    def moduli(self, porta_web, porta_tcp):
        return {
            "web": modulo3("web", controllo={"tipo": "http", "bersaglio": "pagina", "porta": porta_web}),
            "rete": modulo3("rete", controllo={"tipo": "tcp", "bersaglio": "porta", "porta": porta_tcp}),
            "file": modulo3("file", controllo={"tipo": "stato", "bersaglio": "x", "file": "controllo/stato.sh"}),
            "vecchio": finto.modulo("vecchio", controllo={"tipo": "tcp", "bersaglio": "8089"}),
        }

    def test_si_misura_come_dice_la_scheda(self):
        acceso = servizio_finto(self)
        porta = acceso.server_address[1]
        imp = self.prepara(self.moduli(porta, porta), {"moduli/file/controllo/stato.sh": "echo tutto bene; exit 0\n"})
        misure = salute.misura_tutti(lib.carica_stack(imp), imp)
        self.assertEqual({k: v["tipo"] for k, v in misure.items()},
                         {"web": "ok", "rete": "ok", "file": "ok", "vecchio": "ignoto"})
        self.assertEqual(misure["file"]["testo"], "tutto bene")

    def test_un_modulo_spento_si_vede(self):
        imp = self.prepara(self.moduli(porta_chiusa(), porta_chiusa()),
                           {"moduli/file/controllo/stato.sh": "echo ultima copia di tre giorni fa; exit 1\n"})
        misure = salute.misura_tutti(lib.carica_stack(imp), imp)
        self.assertEqual([misure[m]["tipo"] for m in ("web", "rete", "file")], ["errore"] * 3)
        self.assertIn("tre giorni fa", misure["file"]["testo"])

    def test_la_console_mostra_la_salute(self):
        acceso = servizio_finto(self)
        imp = self.prepara(self.moduli(acceso.server_address[1], porta_chiusa()),
                           {"moduli/file/controllo/stato.sh": "exit 0\n"})
        stato = c.genera_stato(imp)
        self.assertEqual({m["id"]: m["salute"]["tipo"] for m in stato["moduli"]},
                         {"web": "ok", "rete": "errore", "file": "ok", "vecchio": "ignoto"})

    def test_un_modulo_spento_a_mano_fa_arrivare_l_email(self):
        """La prova di uscita 3 della tappa 2."""
        acceso = servizio_finto(self)
        porta = acceso.server_address[1]
        imp = self.prepara(self.moduli(porta, porta), {"moduli/file/controllo/stato.sh": "exit 0\n"})
        self.assertEqual(self.zitto(salute.giro, imp)[0], 0)
        self.assertEqual(self.posta.arrivate, [])
        acceso.shutdown()                      # il modulo viene spento a mano
        acceso.server_close()
        self.addCleanup(lambda: None)
        codice, testo = self.zitto(salute.giro, imp)
        self.assertEqual((codice, self.posta.arrivate), (0, []), "un solo giro fallito non deve mandare email")
        codice, testo = self.zitto(salute.giro, imp)
        self.assertEqual(codice, 1)
        self.assertEqual(len(self.posta.arrivate), 1)
        email = self.posta.arrivate[0]
        self.assertIn("To: anna@esempio.org", email)
        self.assertIn("NON RISPONDE: Web", email)
        self.assertIn("da verificare", email)
        self.assertIn("NON RISPONDE: Rete", email)
        self.assertIn("https://admin.esempio.org/", email)
        self.zitto(salute.giro, imp)
        self.assertEqual(len(self.posta.arrivate), 1, "finche' resta spento non si ripete l'avviso")

    def test_quando_torna_arriva_un_altra_email(self):
        imp = self.prepara({"file": modulo3("file", controllo={"tipo": "stato", "bersaglio": "x", "file": "controllo/stato.sh"})},
                           {"moduli/file/controllo/stato.sh": "exit 1\n"})
        self.zitto(salute.giro, imp)
        self.zitto(salute.giro, imp)
        with open(os.path.join(self.radice, "moduli", "file", "controllo", "stato.sh"), "w") as f:
            f.write("exit 0\n")
        codice, _ = self.zitto(salute.giro, imp)
        self.assertEqual(codice, 0)
        self.assertEqual(len(self.posta.arrivate), 2)
        self.assertIn("Ripristinato: File", self.posta.arrivate[1])
        self.assertIn("Tutti i moduli rispondono.", self.posta.arrivate[1])

    def test_senza_posta_il_giro_lo_dice_ma_non_si_rompe(self):
        imp = self.prepara({"rete": modulo3("rete", controllo={"tipo": "tcp", "bersaglio": "x", "porta": porta_chiusa()})},
                           con_posta=False)
        self.zitto(salute.giro, imp)
        codice, testo = self.zitto(salute.giro, imp)
        self.assertEqual(codice, 1)
        # fare a meno della posta e' una scelta, non un guasto: lo si dice senza gridare
        self.assertIn("avviso non inviato per email: su questo server la posta non è in uso", testo)
        self.assertNotIn("ERRORE: avviso non mandato", testo)
        self.assertEqual(self.zitto(salute.main, ["fresco", "--impianto", self.file_impianto])[0], 0)

    def test_con_la_posta_impostata_un_avviso_che_non_parte_resta_un_errore(self):
        imp = self.prepara({"rete": modulo3("rete", controllo={"tipo": "tcp", "bersaglio": "x", "porta": porta_chiusa()})})
        self.posta.shutdown()
        self.posta.server_close()                    # il fornitore non risponde piu'
        self.zitto(salute.giro, imp)
        codice, testo = self.zitto(salute.giro, imp)
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: avviso non mandato", testo)


class Posta(Banco):
    def test_l_email_di_prova_arriva(self):
        imp = self.prepara({"uno": modulo3("uno")})
        codice, testo = self.zitto(posta.main, ["prova", "--impianto", self.file_impianto])
        self.assertEqual(codice, 0, testo)
        self.assertEqual(len(self.posta.arrivate), 1)
        self.assertIn("Subject: takit esempio.org: email di prova", self.posta.arrivate[0])
        # dice anche con quali impostazioni l'ha mandata (senza segreti)
        self.assertIn("Parte da: takit@esempio.org", testo)
        self.assertIn("Arriva a: anna@esempio.org", testo)
        self.assertEqual(self.zitto(posta.main, ["stato", "--impianto", self.file_impianto])[0], 0)

    def test_se_il_fornitore_non_risponde_si_dice(self):
        imp = self.prepara({"uno": modulo3("uno")})
        imp.posta["porta"] = porta_chiusa()
        riuscito, esito = posta.manda(imp, "prova", "testo")
        self.assertFalse(riuscito)
        self.assertIn("non riuscita", esito)
        self.assertFalse(lib.leggi_json(imp.p("posta.json"))["riuscito"])

    def test_verso_fuori_servono_cifratura_e_password(self):
        imp = self.prepara({"uno": modulo3("uno")})
        imp.posta.update(server="posta.esempio.org", sicurezza="starttls")
        riuscito, esito = posta.manda(imp, "prova", "testo")
        self.assertFalse(riuscito)
        self.assertIn("mancano nome utente e password del fornitore", esito)
        self.assertIn("Configura la posta", esito)                  # dice dove si mettono
        with open(self.file_impianto) as f:
            d = json.load(f)
        d["posta"]["server"] = "posta.esempio.org"
        with open(self.file_impianto, "w") as f:
            json.dump(d, f)
        with self.assertRaises(ValueError):
            lib.leggi_impianto(self.file_impianto)

    def test_i_segreti_non_finiscono_nei_risultati(self):
        imp = self.prepara({"uno": finto.modulo("uno", formato=2, azioni=[
            {"id": "fai", "nome": "Fai", "descrizione": "", "file": "azioni/fai.sh", "argomenti": []}])},
            {"moduli/uno/azioni/fai.sh": 'echo "il token e\' $(grep PORTALE "$TAKIT_SEGRETI" | cut -d= -f2)"\n'})
        esito = c.esegui_lavoro(imp, {"tipo": "azione", "id": "0123456789abcdef", "utente": "anna", "modulo": "uno", "azione": "fai"})
        self.assertNotIn("un-segreto-da-non-mostrare", esito["uscita"])
        self.assertIn("•••", esito["uscita"])


class Copie(Banco):
    def moduli(self):
        return {
            "carte": modulo3("carte", dati=[{"nome": "certificati", "tipo": "cartella", "nota": "Serve.", "percorso": "certs"},
                                              {"nome": "impostazioni", "tipo": "file", "nota": "Serve.", "percorso": "conf/base.xml"}]),
            "base": modulo3("base", dati=[{"nome": "database utenti", "tipo": "database", "nota": "Serve.", "esporta": "copie/esporta.sh"}]),
            "vuoto": modulo3("vuoto"),
        }

    def prepara_dati(self, esporta='echo "dati del database" > "$TAKIT_COPIA_CARTELLA/utenti.sql"\n'):
        imp = self.prepara(self.moduli(), {"moduli/base/copie/esporta.sh": esporta})
        os.makedirs(os.path.join(self.dati, "carte", "certs", "ca"))
        os.makedirs(os.path.join(self.dati, "carte", "conf"))
        for nome, testo in (("certs/ca/ca.pem", "certificato"), ("certs/server.pem", "altro"), ("conf/base.xml", "<x/>")):
            with open(os.path.join(self.dati, "carte", nome), "w") as f:
                f.write(testo)
        return imp

    def apri_ultima(self, imp):
        dentro = finto.cartella_temporanea(self)
        ultima = os.path.join(self.arrivo, copie.copie_presenti(imp)[-1])
        self.assertIsNone(copie.apri(ultima, os.path.join(dentro, "p.tar.gz"), CHIAVE))
        shutil.unpack_archive(os.path.join(dentro, "p.tar.gz"), os.path.join(dentro, "x"))
        return os.path.join(dentro, "x")

    def test_una_copia_contiene_tutto_quello_che_le_schede_dichiarano(self):
        """La prova di uscita 2 della tappa 2."""
        imp = self.prepara_dati()
        codice, testo = self.zitto(copie.fai_copia, imp)
        self.assertEqual(codice, 0, testo)
        dentro = self.apri_ultima(imp)
        for file in ("carte/certificati/ca/ca.pem", "carte/certificati/server.pem", "carte/impostazioni/base.xml",
                     "base/database-utenti/utenti.sql", "impianto/impianto.json", "impianto/segreti.env", "inventario.json"):
            self.assertTrue(os.path.isfile(os.path.join(dentro, file)), file)
        inventario = lib.leggi_json(os.path.join(dentro, "inventario.json"))
        self.assertTrue(inventario["completa"])
        self.assertEqual([(v["modulo"], v["nome"], v["stato"], v["file"]) for v in inventario["voci"]],
                         [("carte", "certificati", "copiato", 2), ("carte", "impostazioni", "copiato", 1),
                          ("base", "database utenti", "copiato", 1)])
        codice, testo = self.zitto(copie.verifica, imp)
        self.assertEqual(codice, 0, testo)
        self.assertEqual(self.zitto(copie.stato, imp)[0], 0)
        self.assertEqual(self.posta.arrivate, [])

    def test_una_cartella_vuota_e_un_dato_copiato_non_un_dato_che_manca(self):
        """Dal laboratorio, 26/11: "flussi: certificati (0 file)" copiato bene, e la verifica diceva che mancava."""
        imp = self.prepara_dati()
        for nome in ("ca/ca.pem", "server.pem"):
            os.remove(os.path.join(self.dati, "carte", "certs", nome))
        os.rmdir(os.path.join(self.dati, "carte", "certs", "ca"))
        self.assertEqual(os.listdir(os.path.join(self.dati, "carte", "certs")), [])
        codice, testo = self.zitto(copie.fai_copia, imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn("carte: certificati (0 file, 0 byte)", testo)
        voce = lib.leggi_json(os.path.join(self.apri_ultima(imp), "inventario.json"))["voci"][0]
        self.assertEqual((voce["nome"], voce["stato"], voce["file"], voce["perche"]), ("certificati", "copiato", 0, ""))
        codice, testo = self.zitto(copie.verifica, imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ carte: certificati (vuoto: sul server non c'era ancora niente)", testo)
        self.assertNotIn("NON c'è nella copia", testo)
        self.assertNotIn("ERRORE", testo)
        self.assertEqual(self.zitto(copie.stato, imp)[0], 0)
        # dentro il collaudo la verifica non ripete che manca l'archivio fuori: lo ha appena detto la copia
        self.assertIn("Non c'è un archivio fuori dal server", testo)
        with mock.patch.dict(os.environ, {"TAKIT_COLLAUDO": "1"}):
            codice, testo = self.zitto(copie.verifica, imp)
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("Non c'è un archivio fuori dal server", testo)

    def test_la_copia_e_cifrata(self):
        imp = self.prepara_dati()
        self.zitto(copie.fai_copia, imp)
        ultima = os.path.join(self.arrivo, copie.copie_presenti(imp)[-1])
        with open(ultima, "rb") as f:
            grezzo = f.read()
        self.assertNotIn(b"certificato", grezzo)
        self.assertNotIn(CHIAVE.encode(), grezzo)
        self.assertEqual(os.stat(ultima).st_mode & 0o077, 0)
        self.assertIsNotNone(copie.apri(ultima, os.path.join(finto.cartella_temporanea(self), "p"), "chiave-sbagliata-ma-lunga-uguale"))

    def test_se_manca_un_dato_dichiarato_la_copia_lo_dice_forte(self):
        imp = self.prepara_dati()
        shutil.rmtree(os.path.join(self.dati, "carte", "certs"))
        codice, testo = self.zitto(copie.fai_copia, imp)
        self.assertEqual(codice, 1)
        self.assertIn("INCOMPLETA", testo)
        self.assertIn("carte: certificati", testo)
        self.assertEqual(len(self.posta.arrivate), 1)
        self.assertIn("carte: certificati", self.posta.arrivate[0])
        self.assertEqual(self.zitto(copie.stato, imp)[0], 1)
        self.assertEqual(self.zitto(copie.verifica, imp)[0], 1)
        self.assertTrue(os.path.isfile(os.path.join(self.apri_ultima(imp), "carte/impostazioni/base.xml")), "il resto si copia lo stesso")

    def test_un_esportazione_che_fallisce_conta_come_dato_mancante(self):
        for esporta in ("echo database spento; exit 3\n", "exit 0\n"):
            with self.subTest(esporta=esporta):
                imp = self.prepara_dati(esporta)
                codice, testo = self.zitto(copie.fai_copia, imp)
                self.assertEqual(codice, 1)
                self.assertIn("base: database utenti", testo)

    def test_un_dato_dichiarato_senza_dire_dove_sta_conta_come_mancante(self):
        moduli = self.moduli()
        moduli["vecchio"] = finto.modulo("vecchio", dati=[{"nome": "archivio", "tipo": "cartella", "nota": "Serve."}])
        self.moduli = lambda: moduli
        imp = self.prepara_dati()
        codice, testo = self.zitto(copie.fai_copia, imp)
        self.assertEqual(codice, 1)
        self.assertIn("vecchio: archivio MANCA: la scheda non dice dove sta", testo)

    def test_si_tengono_solo_le_ultime_copie(self):
        imp = self.prepara_dati()
        for nome in ("takit-20260101-010101.tar.gz.gpg", "takit-20260102-010101.tar.gz.gpg", "altro.txt"):
            os.makedirs(self.arrivo, exist_ok=True)
            with open(os.path.join(self.arrivo, nome), "w") as f:
                f.write("x")
        self.zitto(copie.fai_copia, imp)
        rimaste = sorted(n for n in os.listdir(self.arrivo) if not n.startswith("."))   # .in-uso e' il blocco delle copie
        self.assertEqual(len(rimaste), 3)
        self.assertEqual((rimaste[0], rimaste[1]), ("altro.txt", "takit-20260102-010101.tar.gz.gpg"))

    def test_senza_chiave_non_si_copia(self):
        imp = self.prepara_dati()
        with open(imp.segreti, "w") as f:
            f.write("COPIE_CHIAVE_CIFRATURA=corta\n")
        codice, testo = self.zitto(copie.fai_copia, imp)
        self.assertEqual(codice, 2)
        self.assertEqual(copie.copie_presenti(imp), [])


class ModuliVeri(Banco):
    """I pulsanti e i controlli dei moduli posta, sorveglianza e copie dello stack vero."""

    def test_i_pulsanti_veri_girano_su_un_impianto_finto(self):
        self.prepara({"uno": modulo3("uno")})
        with open(self.file_impianto) as f:
            d = json.load(f)
        d.update(radice=RADICE, profilo="centrale")
        with open(self.file_impianto, "w") as f:
            json.dump(d, f)
        imp = lib.leggi_impianto(self.file_impianto)
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(imp.p(*d))

        def premi(mid, aid, n):
            return c.esegui_lavoro(imp, {"tipo": "azione", "id": f"{n:016x}", "utente": "anna", "modulo": mid, "azione": aid})

        prova = premi("posta", "prova", 1)
        self.assertEqual(prova["codice"], 0, prova["uscita"])
        self.assertEqual(len(self.posta.arrivate), 1)
        giro = premi("sorveglianza", "giro", 2)
        self.assertIn("Controllo della sorveglianza", giro["uscita"])
        copia = premi("copie", "copia", 3)
        # dal 20/11/2026 (Node-RED con i suoi dati, CloudTAK fuori dal profilo) i moduli veri dicono tutti dove stanno
        # i loro dati: su un impianto senza moduli installati la copia e' completa
        self.assertEqual(copia["codice"], 0, copia["uscita"])
        self.assertNotIn("INCOMPLETA", copia["uscita"])
        self.assertIn("fatta", copia["uscita"])
        self.assertNotIn(CHIAVE, copia["uscita"])
        stato = c.genera_stato(imp)
        salute_di = {m["id"]: m["salute"]["tipo"] for m in stato["moduli"]}
        self.assertEqual((salute_di["posta"], salute_di["sorveglianza"]), ("ok", "ok"))
        self.assertNotEqual(salute_di["copie"], "errore")


class CopiaDiUnaCartellaAccesa(unittest.TestCase):
    def test_un_file_sparito_mentre_si_copia_non_ferma_il_backup(self):
        base = finto.cartella_temporanea(self)
        sorgente = os.path.join(base, "dati")
        os.makedirs(os.path.join(sorgente, "context", "global"))
        for nome in ("flows.json", "context/global/global.json", "context/global/.provvisorio"):
            with open(os.path.join(sorgente, nome), "w") as f:
                f.write("x")
        vero = shutil.copy2

        def sparisce(da, a, **chiavi):
            if da.endswith(".provvisorio"):
                os.unlink(da)                     # il programma l'ha tolto proprio adesso
            return vero(da, a, **chiavi)
        with mock.patch.object(copie.shutil, "copy2", sparisce):
            copie.copia_albero(sorgente, os.path.join(base, "copia"))
        self.assertTrue(os.path.isfile(os.path.join(base, "copia", "flows.json")))
        self.assertTrue(os.path.isfile(os.path.join(base, "copia", "context", "global", "global.json")))
        self.assertFalse(os.path.exists(os.path.join(base, "copia", "context", "global", ".provvisorio")))


if __name__ == "__main__":
    unittest.main()
