"""Modulo Rete radio (mesh2tak dentro lo stack, dal 19/11/2026): l'installatore che scarica e controlla
rete-meshtastic.sh dalla release di GitHub, e i backup che non contano i moduli non installati."""
import hashlib
import http.server
import importlib.util
import json
import os
import subprocess
import sys
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import copie  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402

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
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.dati, "TAKIT_DOMINIO": "lab.takit.org",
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
        self.assertEqual(self.argomenti(), ["installa", "--takit-stack", "--dominio", "lab.takit.org", "--takit-radice",
                                            "/opt/takit-stack", "--takit-impianto", "/etc/takit/impianto.json"])
        self.assertIn("controllato con la sua release", testo)
        self.assertEqual(oct(os.stat(self.cartella).st_mode & 0o777), "0o700")
        self.assertEqual(oct(os.stat(os.path.join(self.cartella, "rete-meshtastic-9.9.0.sh")).st_mode & 0o777), "0o600")
        with open(os.path.join(self.cartella, "versioni-viste.txt")) as f:
            self.assertEqual(f.read().split(), ["9.9.0", hashlib.sha256(script_finto("9.9.0")).hexdigest()])
        # la seconda volta non riscarica, ma ricontrolla quello che ha
        chiesti = len(self.github.chiesti)
        codice, testo = self.lancia("9.9.0")
        self.assertEqual(codice, 0, testo)
        self.assertIn("gia' scaricato e controllato", testo)
        self.assertEqual(len(self.github.chiesti), chiesti)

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


if __name__ == "__main__":
    unittest.main()
