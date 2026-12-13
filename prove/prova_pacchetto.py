"""Prove del caricamento di un file dalla console (il pacchetto che un modulo aspetta dall'amministratore)."""
import contextlib
import hashlib
import http.client
import http.server
import io
import json
import os
import socket
import stat
import sys
import threading
import unittest
import zipfile

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402
import takit_console as c  # noqa: E402

REGOLE = {"nome": "Pacchetto di prova", "descrizione": "Un file che si scarica altrove.", "prefisso": "pacco-",
          "estensione": ".zip", "massimo_mb": 1, "dentro": ["docker/", "tak/"]}
LOGIN = {"X-Authentik-Username": "anna", "X-Takit-Console": "1"}


def zip_con(voci):
    grezzo = io.BytesIO()
    with zipfile.ZipFile(grezzo, "w") as z:
        for nome, testo in voci.items():
            z.writestr(nome, testo)
    return grezzo.getvalue()


BUONO = zip_con({"pacco-1.0/docker/Dockerfile": "FROM x", "pacco-1.0/tak/CoreConfig.xml": "<x/>", "pacco-1.0/leggimi.txt": "ciao"})


class Caricamento(unittest.TestCase):
    def setUp(self):
        moduli = {"tak": finto.modulo("tak", formato=3, stato="pronto", pacchetto=REGOLE, servizi={"file": "servizi/compose.yaml"}),
                  "altro": finto.modulo("altro", formato=3, stato="pronto")}
        radice = finto.scrivi_repository(self, {"moduli": moduli, "profili": {"centrale": finto.profilo("centrale", ["tak", "altro"])}},
                                         grezzi={"moduli/tak/servizi/compose.yaml": "services: {}\n"})
        base = finto.cartella_temporanea(self)
        with open(os.path.join(base, "docker"), "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(base, "docker"), 0o755)
        self.file = os.path.join(base, "impianto.json")
        with open(self.file, "w") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "radice": radice, "lavoro": os.path.join(base, "lavoro"),
                       "segreti": os.path.join(base, "segreti.env"), "dati": os.path.join(base, "dati"),
                       "motore": os.path.join(base, "motore"), "docker": os.path.join(base, "docker")}, f)
        self.imp = lib.leggi_impianto(self.file)
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d))
        c.cmd_lavora(self.imp)
        self.servizio = c.Servizio(self.imp)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), c.gestore_per(self.servizio))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.porta = server.server_address[1]
        self.arrivo = os.path.join(self.imp.dati, "tak", "pacchetto")

    def carica(self, corpo=BUONO, nome="pacco-1.0.zip", modulo="tak", intestazioni=None):
        k = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=5)
        self.addCleanup(k.close)
        try:
            k.request("PUT", f"/api/pacchetto?modulo={modulo}&nome={nome}", body=corpo, headers=LOGIN if intestazioni is None else intestazioni)
            r = k.getresponse()
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
        except (BrokenPipeError, ConnectionResetError):
            return 0, {}       # il server ha chiuso senza nemmeno leggere il file: e' un rifiuto

    def lavora(self, risposta):
        c.cmd_lavora(self.imp)
        return self.servizio.esito(risposta["id"])[1]

    def al_sicuro(self):
        return sorted(os.listdir(self.arrivo)) if os.path.isdir(self.arrivo) else []

    def avanzi(self):
        cartella = self.imp.p(*c.CARICATI)
        return os.listdir(cartella) if os.path.isdir(cartella) else []

    def test_un_file_buono_viene_messo_al_sicuro(self):
        codice, risposta = self.carica()
        self.assertEqual(codice, 200, risposta)
        self.assertEqual(self.al_sicuro(), [], "prima che chi lavora lo controlli non deve stare tra i dati")
        esito = self.lavora(risposta)
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertEqual(self.al_sicuro(), ["pacco-1.0.zip"])
        finale = os.path.join(self.arrivo, "pacco-1.0.zip")
        with open(finale, "rb") as f:
            self.assertEqual(f.read(), BUONO)
        self.assertEqual(stat.S_IMODE(os.stat(finale).st_mode), 0o600)
        impronta = hashlib.sha256(BUONO).hexdigest()
        self.assertIn(impronta, esito["uscita"])
        caricato = {m["id"]: m for m in c.genera_stato(self.imp)["moduli"]}["tak"]["pacchetto"]["caricato"]
        self.assertEqual((caricato["nome"], caricato["byte"], caricato["sha256"], caricato["utente"]), ("pacco-1.0.zip", len(BUONO), impronta, "anna"))
        self.assertEqual(self.avanzi(), [])

    def test_un_file_nuovo_prende_il_posto_di_quello_vecchio(self):
        self.lavora(self.carica()[1])
        nuovo = zip_con({"docker/Dockerfile": "FROM y", "tak/x": "1"})         # senza la cartella in cima: va bene lo stesso
        esito = self.lavora(self.carica(nuovo, "pacco-2.0.zip")[1])
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertEqual(self.al_sicuro(), ["pacco-2.0.zip"])

    def test_chi_non_e_entrato_non_carica_nulla(self):
        for intestazioni in ({}, {"X-Authentik-Username": "anna"}, {"X-Takit-Console": "1"}, dict(LOGIN, Origin="https://altro.esempio.org")):
            with self.subTest(intestazioni=intestazioni):
                self.assertEqual(self.carica(intestazioni=intestazioni)[0], 403)
        self.assertEqual((self.avanzi(), self.servizio.coda()), ([], []))

    def test_alla_porta_si_fermano_i_file_che_non_c_entrano(self):
        self.assertEqual(self.carica(modulo="altro")[0], 404)
        self.assertEqual(self.carica(modulo="inventato")[0], 404)
        for nome in ("altro.zip", "pacco-1.0.exe", "pacco-..%2F..%2Fx.zip", "pacco-%20.zip", ""):
            with self.subTest(nome=nome):
                self.assertEqual(self.carica(nome=nome)[0], 400)
        self.assertIn(self.carica(corpo=b"x" * (1024 * 1024 + 1))[0], (413, 0))
        self.assertEqual(self.carica(corpo=b"")[0], 413)
        self.assertEqual((self.avanzi(), self.servizio.coda()), ([], []))

    def test_un_caricamento_interrotto_non_lascia_nulla(self):
        with socket.create_connection(("127.0.0.1", self.porta), timeout=5) as s:
            s.sendall(b"PUT /api/pacchetto?modulo=tak&nome=pacco-1.0.zip HTTP/1.1\r\nHost: x\r\nX-Authentik-Username: anna\r\n"
                      b"X-Takit-Console: 1\r\nContent-Length: 5000\r\n\r\nsolo un pezzo")
            s.shutdown(socket.SHUT_WR)
            risposta = s.recv(4096).decode()
        self.assertIn(" 400 ", risposta.split("\r\n")[0])
        self.assertEqual((self.avanzi(), self.servizio.coda()), ([], []))

    def test_chi_lavora_rifiuta_i_file_che_non_sono_il_pacchetto(self):
        cattivi = ((b"non sono uno zip" * 10, "non è un file zip"),
                   (zip_con({"pacco/docker/x": "1", "pacco/tak/x": "1", "pacco/../../etc/passwd": "x"}), "escono dalla loro cartella"),
                   (zip_con({"/etc/passwd": "x", "docker/x": "1", "tak/x": "1"}), "escono dalla loro cartella"),
                   (zip_con({"pacco/docker/x": "1", "pacco/altro/x": "1"}), "pacchetto corretto: manca tak/"),
                   (zip_con({"leggimi.txt": "ciao"}), "pacchetto corretto: manca docker/, tak/"))
        for corpo, parola in cattivi:
            with self.subTest(parola=parola):
                codice, risposta = self.carica(corpo)
                self.assertEqual(codice, 200)
                esito = self.lavora(risposta)
                self.assertEqual(esito["codice"], 2)
                self.assertIn(parola, esito["uscita"])
                self.assertEqual((self.al_sicuro(), self.avanzi()), ([], []))
        self.assertIsNone({m["id"]: m for m in c.genera_stato(self.imp)["moduli"]}["tak"]["pacchetto"]["caricato"])

    def test_chi_lavora_non_si_fida_di_quello_che_dice_la_richiesta(self):
        def richiesta_cambiata(**cambi):
            self.assertEqual(self.carica()[0], 200)
            nome = self.servizio.coda()[0]
            lavoro = c.leggi_json(self.imp.p(*c.LAVORI, nome))
            lavoro.update(cambi)
            with open(self.imp.p(*c.LAVORI, nome), "w") as f:
                json.dump(lavoro, f)
            c.cmd_lavora(self.imp)
            return lavoro
        for cambi in ({"sha256": "0" * 64}, {"byte": len(BUONO) - 1}, {"byte": len(BUONO) + 1}, {"modulo": "altro"}, {"nome": "altro.zip"}):
            with self.subTest(cambi=cambi):
                lavoro = richiesta_cambiata(**cambi)
                self.assertEqual(self.servizio.esito(lavoro["id"])[1]["codice"], 2)
                self.assertEqual((self.al_sicuro(), self.avanzi()), ([], []))
        for cambi in ({"file": "../../../etc/passwd"}, {"file": "x.dato"}, {"nome": "../pacco-1.0.zip"}, {"byte": "tanti"}):
            with self.subTest(cambi=cambi):
                lavoro = richiesta_cambiata(**cambi)
                self.assertEqual(self.servizio.esito(lavoro["id"])[0], 404, "una richiesta scritta male si butta")
                self.assertEqual(self.al_sicuro(), [])
                for avanzo in self.avanzi():
                    os.unlink(self.imp.p(*c.CARICATI, avanzo))

    def test_un_collegamento_al_posto_del_file_caricato_non_viene_seguito(self):
        segreto = os.path.join(finto.cartella_temporanea(self), "segreto.txt")
        with open(segreto, "wb") as f:
            f.write(BUONO)
        os.makedirs(self.imp.p(*c.CARICATI))
        os.symlink(segreto, self.imp.p(*c.CARICATI, "0123456789abcdef.dato"))
        esito = c.esegui_lavoro(self.imp, {"tipo": "pacchetto", "id": "fedcba9876543210", "utente": "anna", "modulo": "tak",
                                           "file": "0123456789abcdef.dato", "nome": "pacco-1.0.zip", "byte": len(BUONO),
                                           "sha256": hashlib.sha256(BUONO).hexdigest()})
        self.assertEqual(esito["codice"], 2)
        self.assertEqual(self.al_sicuro(), [])
        self.assertTrue(os.path.exists(segreto))

    def test_il_modulo_non_si_installa_finche_il_file_non_e_caricato(self):
        def installa():
            testo = io.StringIO()
            with contextlib.redirect_stdout(testo):
                return motore.main(["modulo", "--modulo", "tak", "--fai", "installa", "--impianto", self.file]), testo.getvalue()
        codice, testo = installa()
        self.assertEqual(codice, 2)
        self.assertIn("prima va caricato dalla console", testo)
        self.lavora(self.carica()[1])
        self.assertEqual(installa()[0], 0)


if __name__ == "__main__":
    unittest.main()
