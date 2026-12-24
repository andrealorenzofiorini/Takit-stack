"""Modulo Rete radio (mesh2tak dentro lo stack, dal 19/11/2026): l'installatore che scarica e controlla
rete-meshtastic.sh dalla release di GitHub, e i backup che non contano i moduli non installati."""
import contextlib
import hashlib
import http.server
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import unittest
import zipfile

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import copie  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import prova_flussi  # noqa: E402

INSTALLA = os.path.join(RADICE, "moduli", "rete-radio", "servizi", "installa.py")
_spec = importlib.util.spec_from_file_location("installa_rete_radio", INSTALLA)
installa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(installa)


def script_finto(versione, scritta=None):
    """Un rete-meshtastic.sh finto: dice la versione dove la dice quello vero e scrive gli argomenti accanto a se'."""
    v = scritta or versione
    return (f"#!/usr/bin/env bash\n#  Rete Meshtastic sul server infra-TAK  (mesh2tak {v})\n"
            f'# VERSIONE = "{v}"\necho "$@" > "$(dirname "$0")/argomenti.txt"\nexit 0\n').encode()


class GitHubFinto:
    def __init__(self):
        self.file, self.chiesti = {}, []
        g = self

        class G(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):  # noqa: N802
                g.chiesti.append(self.path)
                corpo = g.file.get(self.path)
                self.send_response(200 if corpo is not None else 404)
                self.send_header("Content-Length", str(len(corpo or b"")))
                self.end_headers()
                self.wfile.write(corpo or b"")

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), G)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def catalogo(self, dati):
        """Il catalogo delle icone al suo indirizzo (quello di catalogo-icone.txt, con l'indirizzo di prova)."""
        with open(os.path.join(os.path.dirname(INSTALLA), "catalogo-icone.txt")) as f:
            indirizzo = next(r.split()[0] for r in f if r.strip() and not r.startswith("#"))
        self.file[indirizzo.replace("https://raw.githubusercontent.com", "", 1)] = dati

    def pubblica(self, versione, script, somma=None):
        base = f"/andrealorenzofiorini/mesh2tak/releases/download/v{versione}"
        self.file[f"{base}/rete-meshtastic.sh"] = script
        somma = somma or hashlib.sha256(script).hexdigest()
        self.file[f"{base}/SHA256SUMS"] = f"{somma}  rete-meshtastic.sh\n{'0' * 64}  mesh2tak.py\n".encode()

    def ferma(self):
        self.server.shutdown()
        self.server.server_close()


class Installatore(unittest.TestCase):
    def setUp(self):
        self.github = GitHubFinto()
        self.addCleanup(self.github.ferma)
        self.dati = os.path.join(finto.cartella_temporanea(self), "dati")
        self.cartella = os.path.join(self.dati, "rete-radio")

    def lancia(self, versione, **cambi):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.dati, "TAKIT_DOMINIO": "lab.esempio.org",
                    "TAKIT_RADICE": "/opt/takit-stack", "TAKIT_IMPIANTO": "/etc/takit/impianto.json",
                    "RETE_RADIO_VERSIONE": versione, "TAKIT_PROVA_GITHUB": self.github.url}
        ambiente.update(cambi)
        r = subprocess.run([sys.executable, "-I", INSTALLA], env=ambiente, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout + r.stderr

    def argomenti(self):
        with open(os.path.join(self.cartella, "argomenti.txt")) as f:
            return f.read().split()

    def test_scarica_controlla_e_lancia_con_lo_stack(self):
        self.github.pubblica("9.9.0", script_finto("9.9.0"))
        codice, testo = self.lancia("9.9.0")
        self.assertEqual(codice, 0, testo)
        # il catalogo delle icone qui non c'e' (GitHub finto risponde 404): lo dice e installa lo stesso, senza figure
        self.assertIn("! Figure delle icone: GitHub risponde 404", testo)
        # dalla 1.22.0 anche dove scrivere l'elenco dei gateway: lo stack pubblica meshtastic-NOME per ognuno
        self.assertEqual(self.argomenti(), ["installa", "--takit-stack", "--dominio", "lab.esempio.org", "--takit-radice",
                                            "/opt/takit-stack", "--takit-impianto", "/etc/takit/impianto.json",
                                            "--takit-pagine", os.path.join(self.cartella, "pagine.json")])
        self.assertIn("controllato con la sua release", testo)
        self.assertEqual(oct(os.stat(self.cartella).st_mode & 0o777), "0o700")
        self.assertEqual(oct(os.stat(os.path.join(self.cartella, "rete-meshtastic-9.9.0.sh")).st_mode & 0o777), "0o600")
        with open(os.path.join(self.cartella, "versioni-viste.txt")) as f:
            self.assertEqual(f.read().split(), ["9.9.0", hashlib.sha256(script_finto("9.9.0")).hexdigest()])
        # la seconda volta non riscarica, ma ricontrolla quello che ha (il catalogo che non c'era lo richiede)
        def dalla_release():
            return [x for x in self.github.chiesti if "/releases/" in x]
        chiesti = len(dalla_release())
        codice, testo = self.lancia("9.9.0")
        self.assertEqual(codice, 0, testo)
        self.assertIn("gia' scaricato e controllato", testo)
        self.assertEqual(len(dalla_release()), chiesti)

    def con_il_catalogo(self, dati, attesa=None):
        """prepara_le_icone, qui dentro: con un catalogo di prova e la sua impronta al posto di quelli veri."""
        qui = finto.cartella_temporanea(self)
        with open(os.path.join(qui, "catalogo-icone.txt"), "w") as f:
            f.write(f"# di prova\nhttps://raw.githubusercontent.com/prova/icone/abc/icon-catalog.json "
                    f"{attesa or hashlib.sha256(dati).hexdigest()}\n")
        self.github.file["/prova/icone/abc/icon-catalog.json"] = dati
        for nome, valore in (("QUI", qui), ("GITHUB_FILE", self.github.url)):
            vecchio = getattr(installa, nome)
            setattr(installa, nome, valore)
            self.addCleanup(setattr, installa, nome, vecchio)
        os.makedirs(self.cartella, mode=0o700, exist_ok=True)

    def test_il_catalogo_delle_icone_si_scarica_si_controlla_e_si_tiene(self):
        dati = json.dumps({"OSM": {"uid": "x", "groups": {}}}).encode()
        self.con_il_catalogo(dati)
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            file = installa.prepara_le_icone(self.cartella)
        self.assertEqual(file, os.path.join(self.cartella, "icon-catalog.json"))
        self.assertIn("catalogo delle icone di ATAK scaricato e controllato", uscita.getvalue())
        with open(file, "rb") as f:
            self.assertEqual(f.read(), dati)
        self.assertEqual(oct(os.stat(file).st_mode & 0o777), "0o600")
        chiesti = len(self.github.chiesti)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(installa.prepara_le_icone(self.cartella), file)
        self.assertEqual(len(self.github.chiesti), chiesti, "gia' scaricato e giusto: non si riscarica")

    def test_un_catalogo_diverso_non_si_usa(self):
        self.con_il_catalogo(b'{"cambiato": true}', attesa="c" * 64)
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(installa.prepara_le_icone(self.cartella), "")
        self.assertIn("impronta diversa", uscita.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.cartella, "icon-catalog.json")))

    def test_il_catalogo_vero_e_scritto_bene(self):
        with open(os.path.join(os.path.dirname(INSTALLA), "catalogo-icone.txt")) as f:
            righe = [r.split() for r in f if r.strip() and not r.startswith("#")]
        self.assertEqual(len(righe), 1)
        self.assertRegex(righe[0][0], r"^https://raw\.githubusercontent\.com/takwerx/infra-TAK/[0-9a-f]{40}/nodered/icon-catalog\.json$")
        self.assertRegex(righe[0][1], r"^[0-9a-f]{64}$")

    def test_prima_della_1_22_niente_elenco_dei_gateway(self):
        self.github.pubblica("1.21.9", script_finto("1.21.9"))
        codice, testo = self.lancia("1.21.9")
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("--takit-pagine", self.argomenti())        # la 1.21 non lo conosce: si fermerebbe

    def test_impronta_diversa_dalla_release_non_si_lancia(self):
        self.github.pubblica("9.9.1", script_finto("9.9.1"), somma="a" * 64)
        codice, testo = self.lancia("9.9.1")
        self.assertEqual(codice, 1)
        self.assertIn("non e' quello della release", testo)
        self.assertFalse(os.path.exists(os.path.join(self.cartella, "rete-meshtastic-9.9.1.sh")))
        self.assertFalse(os.path.exists(os.path.join(self.cartella, "argomenti.txt")))

    def test_dentro_deve_esserci_la_versione(self):
        self.github.pubblica("9.9.2", script_finto("9.9.2", scritta="9.9.3"))
        codice, testo = self.lancia("9.9.2")
        self.assertEqual(codice, 1)
        self.assertIn("non c'e' scritta la versione 9.9.2", testo)

    def test_una_versione_gia_vista_non_puo_cambiare(self):
        self.github.pubblica("9.9.4", script_finto("9.9.4"))
        self.assertEqual(self.lancia("9.9.4")[0], 0)
        os.unlink(os.path.join(self.cartella, "rete-meshtastic-9.9.4.sh"))
        self.github.pubblica("9.9.4", script_finto("9.9.4") + b"# cambiato\n")
        codice, testo = self.lancia("9.9.4")
        self.assertEqual(codice, 1)
        self.assertIn("diverso da quello scaricato la prima volta", testo)

    def test_versione_provata_vuole_la_sua_impronta(self):
        with self.assertRaises(installa.Errore) as e:
            installa.controlla(script_finto("1.0.0"), "1.0.0", "", "b" * 64, "")
        self.assertIn("non e' quello provato con lo stack", str(e.exception))
        buona = hashlib.sha256(script_finto("1.0.0")).hexdigest()
        self.assertEqual(installa.controlla(script_finto("1.0.0"), "1.0.0", buona, buona, ""), buona)

    def test_release_che_non_esiste_e_dati_sbagliati(self):
        codice, testo = self.lancia("9.9.9")
        self.assertEqual(codice, 1)
        self.assertIn("GitHub risponde 404", testo)
        self.assertEqual(self.lancia("latest")[0], 2)
        self.assertEqual(self.lancia("9.9.0", TAKIT_DOMINIO="")[0], 2)
        self.assertEqual(self.lancia("9.9.0", TAKIT_IMPIANTO="impianto.json")[0], 2)

    def test_le_versioni_provate_hanno_un_impronta(self):
        with open(os.path.join(os.path.dirname(INSTALLA), "versioni-provate.txt")) as f:
            righe = [r.split() for r in f if r.strip() and not r.startswith("#")]
        for r in righe:
            self.assertEqual(len(r), 2)
            self.assertRegex(r[0], r"^\d+\.\d+\.\d+$")
            self.assertRegex(r[1], r"^[0-9a-f]{64}$")
        with open(os.path.join(RADICE, "moduli", "rete-radio", "modulo.json")) as f:
            provata = json.load(f)["versione"]["provata"]
        self.assertIn(provata, [r[0] for r in righe], "la versione provata della scheda deve avere la sua impronta")


class BackupDeiModuliNonInstallati(unittest.TestCase):
    def test_un_aggiuntivo_non_installato_non_rende_il_backup_incompleto(self):
        m = finto.modulo("radio", formato=3, stato="pronto", servizi={"file": "servizi/compose.yaml"},
                         dati=[{"nome": "rete", "tipo": "cartella", "nota": "I gateway.", "percorso": "rete"}])
        n = finto.modulo("altro", formato=3, stato="pronto", dati=[{"nome": "cose", "tipo": "cartella", "nota": "Le cose.", "percorso": "cose"}])
        radice = finto.scrivi_repository(self, {"moduli": {"radio": m, "altro": n},
                                                "profili": {"centrale": finto.profilo("centrale", ["radio", "altro"])}},
                                         grezzi={"moduli/radio/servizi/compose.yaml": "services: {}\n"})
        base = finto.cartella_temporanea(self)
        with open(os.path.join(base, "impianto.json"), "w") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "radice": radice,
                       "lavoro": os.path.join(base, "lavoro"), "dati": os.path.join(base, "dati")}, f)
        os.makedirs(os.path.join(base, "lavoro"))
        imp = lib.leggi_impianto(os.path.join(base, "impianto.json"))
        s = lib.carica_stack(imp)
        self.assertEqual(s.errori, [])
        self.assertEqual([v["modulo"] for v in copie.dati_dichiarati(s, imp)], ["altro"])
        lib.scrivi_json(imp.p("installati.json"), {"radio": {"quando": 1, "acceso": True}}, 0o644)
        self.assertEqual(sorted(v["modulo"] for v in copie.dati_dichiarati(s, imp)), ["altro", "radio"])



PROGRAMMA_FINTO = """#!/usr/bin/env python3
# mesh2tak finto: ha il comando "certificato-convertitore" e tiene quello che riceve
import os, shutil, sys
assert sys.argv[1:3] == ["certificato-convertitore", "--pacchetto"], sys.argv
shutil.copyfile(sys.argv[3], __file__ + ".ricevuto.zip")
maschera = os.umask(0)
with open(__file__ + ".maschera", "w") as f:
    f.write(oct(maschera))
print("certificato preso")
"""


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class CertificatoPerIGatewayInAscolto(prova_flussi.CertificatoPerNodeRed):
    """Il pulsante "Certificato per i gateway in ascolto" (mesh2tak dalla 1.23.0): crea il programma come il pulsante
    del TAK Server e lo passa a mesh2tak con il suo comando. Dalla alfa successiva alla .55 il programma scrive e
    legge: il convertitore deve sapere chi e' collegato via internet, per non ripeterlo dalla radio."""

    def setUp(self):
        super().setUp()
        self.programma = os.path.join(self.base, "rete_meshtastic.py")
        with open(self.programma, "w") as f:
            f.write(PROGRAMMA_FINTO)
        self.ambiente["TAKIT_PROVA_RETE_RADIO"] = self.programma

    def premi(self, canale="Squadra"):
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "rete-radio", "azioni", "certificato-ascolto.sh")],
                              input=canale + "\n", env=self.ambiente, capture_output=True, text=True)

    def test_scrive_e_legge_e_mesh2tak_riceve_certificato_chiave_senza_password_e_autorita(self):
        r = self.premi()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('UserManager.jar certmod -g "$CANALE" "certs/files/$NOME.pem"', self.registrato())
        self.assertIn("CANALE=Squadra", self.registrato())
        with open(os.path.join(self.programmi, "rete-radio-ascolto")) as f:
            self.assertEqual(f.read(), "Squadra\nentrambi\nrete-radio\n")
        with zipfile.ZipFile(self.programma + ".ricevuto.zip") as z:
            self.assertEqual(sorted(z.namelist()), ["README.txt", "ca.pem", "rete-radio-ascolto.key", "rete-radio-ascolto.pem"])
            self.assertEqual(z.read("README.txt").decode(), "Server: takserver.lab.esempio.org\nPort: 8089\n")
            chiave = z.read("rete-radio-ascolto.key").decode()
            self.assertIn("BEGIN PRIVATE KEY", chiave)                      # senza password: la legge il convertitore
            self.assertNotIn("ENCRYPTED", chiave)
        self.assertNotIn(self.SEGRETO, r.stdout + r.stderr)
        self.assertIn("scrive e legge nel solo canale \"Squadra\"", r.stdout)

    def test_mesh2tak_parte_con_la_maschera_normale_e_il_resto_resta_riservato(self):
        """Con la maschera stretta di questo file mesh2tak installava le librerie del convertitore leggibili solo da
        root: il convertitore, che gira senza privilegi, non partiva (11/12/2026, sul laboratorio vero)."""
        r = self.premi()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(self.programma + ".maschera") as f:
            self.assertEqual(f.read(), "0o22")
        # quello che scrive questo file resta com'era: l'elenco dei canali del programma lo legge solo root
        self.assertEqual(os.stat(os.path.join(self.programmi, "rete-radio-ascolto")).st_mode & 0o077, 0)

    def test_dice_che_serve_ai_gateway_nuovi_e_ai_due_sensi(self):
        """Dalla 1.28.0 di mesh2tak ogni gateway nuovo affida la conversione al server: il pulsante lo dice."""
        r = self.premi()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("si può approvare un gateway nuovo", r.stdout)
        self.assertIn("quello che quelle persone scrivono dal TAK Server arriva alle radio", r.stdout)
        with open(os.path.join(RADICE, "moduli", "rete-radio", "modulo.json")) as f:
            azione = next(a for a in json.load(f)["azioni"] if a["id"] == "certificato-ascolto")
        # il nome resta quello che mesh2tak scrive nel suo messaggio quando il certificato manca
        self.assertEqual(azione["nome"], "Certificato per i gateway in ascolto")
        self.assertIn("gateway nuovo", azione["descrizione"])
        self.assertIn("nei due sensi", azione["descrizione"])

    def test_con_un_mesh2tak_di_prima_si_ferma_senza_creare_niente(self):
        with open(self.programma, "w") as f:
            f.write("# mesh2tak 1.22.0\n")
        r = self.premi()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("serve mesh2tak 1.23.0", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.files, "rete-radio-ascolto.pem")))
        self.assertEqual(self.registrato(), "")

    def test_piu_canali_la_stessa_opzione_ripetuta_e_ripremendo_si_cambiano(self):
        """Dal 9/12/2026: "Squadra, PROVA Squadra" registra il programma in tutti e due; ripremuto con un altro
        elenco, valgono quelli nuovi (certmod sostituisce) e il risultato dice da quali si viene."""
        r = self.premi("Squadra,  PROVA Squadra")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('UserManager.jar certmod -g "$CANALE" -g "$CANALE_2" "certs/files/$NOME.pem"', self.registrato())
        self.assertIn("CANALE=Squadra", self.registrato())
        self.assertIn("CANALE_2=PROVA Squadra", self.registrato())
        self.assertIn('scrive e legge nei soli canali "Squadra", "PROVA Squadra"', r.stdout)
        with open(os.path.join(self.programmi, "rete-radio-ascolto")) as f:
            self.assertEqual(f.read().splitlines(), ["Squadra, PROVA Squadra", "entrambi", "rete-radio"])
        os.unlink(os.path.join(self.base, "registrato"))
        r = self.premi("Direzione")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('il programma esiste già, in "Squadra", "PROVA Squadra": aggiornamento dei canali', r.stdout)
        self.assertIn('UserManager.jar certmod -g "$CANALE" "certs/files/$NOME.pem"', self.registrato())
        self.assertNotIn("CANALE_2", self.registrato())
        self.assertIn('scrive e legge nel solo canale "Direzione"', r.stdout)
        with open(os.path.join(self.programmi, "rete-radio-ascolto")) as f:
            self.assertEqual(f.read().splitlines()[0], "Direzione")

    def test_canali_scritti_male_non_toccano_niente(self):
        for male, perche in (("Squadra, squadra", "scritto due volte"), ("Squadra,,Altro", "va scritto come si legge"),
                             (", ".join(f"C{i}" for i in range(11)), "da uno a 10"), ("Squadra; rm -rf /", "va scritto")):
            r = self.premi(male)
            self.assertEqual(r.returncode, 1, male)
            self.assertIn(perche, r.stdout, male)
            self.assertEqual(self.registrato(), "", male)

    def test_il_manifesto_ha_il_pulsante(self):
        with open(os.path.join(RADICE, "moduli", "rete-radio", "modulo.json")) as f:
            azioni = {a["id"]: a for a in json.load(f)["azioni"]}
        # dal 9/12 (2.4.0) i canali si scelgono da un elenco, anche piu' d'uno, e la console ricorda quelli di adesso
        self.assertEqual([(c["id"], c["tipo"], c.get("ricorda")) for c in azioni["certificato-ascolto"]["chiede"]],
                         [("canali", "canali", True)])
        self.assertNotIn("collaudo", azioni["certificato-ascolto"])           # cambia il TAK Server: non e' un collaudo


if __name__ == "__main__":
    unittest.main()
