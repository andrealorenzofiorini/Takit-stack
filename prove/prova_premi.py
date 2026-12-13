"""strumenti/premi.py: un pulsante della console premuto dal terminale, per la prova automatica di installazione.
Qui con le schede vere e un impianto in una cartella temporanea: la richiesta deve passare dalla coda e dai controlli
della console, e il risultato deve essere quello che la pagina mostrerebbe."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
PREMI = os.path.join(RADICE, "strumenti", "premi.py")


class Premi(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        d = {"formato": 1, "profilo": "centrale", "dominio": "prova.test", "radice": RADICE,
             "lavoro": os.path.join(t.name, "lavoro"), "segreti": os.path.join(t.name, "segreti.env"),
             "dati": os.path.join(t.name, "dati"), "motore": os.path.join(t.name, "motore"),
             "accesso": os.path.join(t.name, "accesso")}
        self.file = os.path.join(t.name, "impianto.json")
        with open(self.file, "w") as f:
            json.dump(d, f)
        open(d["segreti"], "w").close()
        self.lavoro = d["lavoro"]

    def premi(self, *argomenti, ambiente=None):
        return subprocess.run([sys.executable, PREMI, "--impianto", self.file, "--attesa", "60", *argomenti],
                              capture_output=True, text=True,
                              env=dict(os.environ, TAKIT_PROVA_PREMI="1", **(ambiente or {})))

    def test_un_pulsante_che_non_chiede_niente(self):
        r = self.premi("sistema", "piano")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("== Sistema: ", r.stdout.splitlines()[0])
        esiti = os.listdir(os.path.join(self.lavoro, "pubblico", "esiti"))
        self.assertEqual(len(esiti), 1)
        with open(os.path.join(self.lavoro, "pubblico", "esiti", esiti[0])) as f:
            esito = json.load(f)
        self.assertEqual((esito["modulo"], esito["azione"], esito["utente"]), ("sistema", "piano", "prova-automatica"))
        self.assertEqual(os.listdir(os.path.join(self.lavoro, "servizio", "lavori")), [])      # la coda e' vuota

    def test_un_pulsante_che_non_esiste_esce_con_il_no_della_console(self):
        r = self.premi("sistema", "inventato")
        self.assertEqual(r.returncode, 2)
        self.assertIn("non ha l'azione inventato", r.stdout)

    def test_una_richiesta_che_la_pagina_non_manderebbe_non_entra_in_coda(self):
        r = self.premi("Sistema!", "piano")
        self.assertEqual(r.returncode, 2)
        self.assertIn("richiesta non valida per la pagina", r.stderr)
        self.assertFalse(os.path.isdir(os.path.join(self.lavoro, "servizio", "lavori"))
                         and os.listdir(os.path.join(self.lavoro, "servizio", "lavori")))

    def test_senza_essere_amministratore_non_si_preme_niente(self):
        if os.geteuid() == 0:
            self.skipTest("questa prova gira da amministratore")
        r = subprocess.run([sys.executable, PREMI, "--impianto", self.file, "sistema", "piano"], capture_output=True,
                           text=True, env={k: v for k, v in os.environ.items() if k != "TAKIT_PROVA_PREMI"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("solo l'amministratore", r.stderr)

    def test_i_campi_si_scrivono_nome_uguale_valore(self):
        r = self.premi("sistema", "piano", "--campo", "senza-uguale")
        self.assertEqual(r.returncode, 2)
        self.assertIn("si scrive nome=valore", r.stderr)


if __name__ == "__main__":
    unittest.main()
