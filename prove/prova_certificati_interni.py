"""I certificati interni (2/12/2026): servono alla prova automatica di installazione da zero, su una
macchina il cui nome non esiste su internet. Qui: la voce "certificati" dell'impianto, il file dell'ingresso che ne
segue, e il file di installazione che sa lavorare senza domande."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import impianto as lib  # noqa: E402
import motore  # noqa: E402


def impianto(dove, **in_piu):
    d = {"formato": 1, "profilo": "centrale", "dominio": "prova.test", "radice": RADICE,
         "lavoro": os.path.join(dove, "lavoro"), "segreti": os.path.join(dove, "segreti.env"),
         "dati": os.path.join(dove, "dati"), "motore": os.path.join(dove, "motore"),
         "accesso": os.path.join(dove, "accesso")}
    d.update(in_piu)
    file = os.path.join(dove, "impianto.json")
    with open(file, "w") as f:
        json.dump(d, f)
    return file


class LaVoceDellImpianto(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dove = t.name

    def test_senza_la_voce_i_certificati_sono_pubblici(self):
        self.assertEqual(lib.leggi_impianto(impianto(self.dove)).certificati, "pubblici")

    def test_interni_si_legge(self):
        self.assertEqual(lib.leggi_impianto(impianto(self.dove, certificati="interni")).certificati, "interni")

    def test_un_valore_inventato_non_passa(self):
        with self.assertRaises(ValueError) as e:
            lib.leggi_impianto(impianto(self.dove, certificati="finti"))
        self.assertIn("'certificati' deve essere uno tra pubblici, interni", str(e.exception))


class IlFileDellIngresso(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dove = t.name

    def testo(self, **in_piu):
        imp = lib.leggi_impianto(impianto(self.dove, **in_piu))
        return motore.caddyfile(lib.carica_stack(imp), imp, {"ingresso", "sistema"})[0]

    def test_con_i_certificati_pubblici_nessun_blocco_generale(self):
        testo = self.testo()
        self.assertNotIn("local_certs", testo)
        self.assertFalse([r for r in testo.splitlines() if r == "{"])

    def test_con_gli_interni_il_blocco_generale_viene_prima_di_ogni_pagina(self):
        testo = self.testo(certificati="interni")
        righe = testo.splitlines()
        inizio = righe.index("{")
        self.assertEqual(righe[inizio:inizio + 4], ["{", "\tlocal_certs", "\tskip_install_trust", "}"])
        self.assertLess(inizio, righe.index("prova.test {"))
        self.assertEqual(testo.count("local_certs"), 1)


class InstallazioneSenzaDomande(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(RADICE, "installa.sh"), encoding="utf-8") as f:
            self.testo = f.read()

    def test_senza_domande_non_serve_un_terminale_e_non_si_apre_il_secondo_accesso(self):
        self.assertIn('[ -t 0 ] || [ -n "$SENZA_DOMANDE" ] ||', self.testo)
        uscita = self.testo.index('if [ -n "$SENZA_DOMANDE" ]; then\n  dici ""')
        self.assertLess(uscita, self.testo.index("apri-accesso --impianto"))

    def test_il_pezzo_che_sceglie_dominio_profilo_e_certificati(self):
        """Il pezzo del file che decide dominio, profilo e certificati, lanciato da solo con un ambiente finto."""
        inizio = self.testo.index('  dominio=""\n')
        fine = self.testo.index("  cat > \"$IMPIANTO\" <<JSON")
        pezzo = ("set -euo pipefail\nerrore() { echo \"ERRORE: $*\" >&2; exit 1; }\nQUI=%s\n"
                 "SENZA_DOMANDE=${TAKIT_SENZA_DOMANDE:-}\nRIPRISTINO=\n" % RADICE
                 + self.testo[inizio:fine] + '\necho "$dominio|$profilo|$certificati"\necho "ripristino:$RIPRISTINO" >&2\n')

        def lancia(**ambiente):
            return subprocess.run(["bash", "-c", pezzo], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                  env=dict(os.environ, TAKIT_SENZA_DOMANDE="1", **ambiente))
        r = lancia(TAKIT_DOMINIO="prova.test", TAKIT_CERTIFICATI="interni")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, 'prova.test|centrale|  "certificati": "interni",'), r.stderr)
        r = lancia(TAKIT_DOMINIO="prova.test")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "prova.test|centrale|"), r.stderr)
        r = lancia(TAKIT_DOMINIO="non un dominio")
        self.assertEqual(r.returncode, 1)
        self.assertIn("serve TAKIT_DOMINIO", r.stderr)
        r = lancia(TAKIT_DOMINIO="prova.test", TAKIT_PROFILO="inventato")
        self.assertIn("il profilo inventato non esiste", r.stderr)
        r = lancia(TAKIT_DOMINIO="prova.test", TAKIT_CERTIFICATI="finti")
        self.assertIn("pubblici o interni", r.stderr)
        r = lancia(TAKIT_DOMINIO="prova.test", TAKIT_RIPRISTINO="1")
        self.assertEqual((r.returncode, r.stderr.strip()), (0, "ripristino:1"))
        r = lancia(TAKIT_DOMINIO="prova.test", TAKIT_RIPRISTINO="forse")
        self.assertIn("TAKIT_RIPRISTINO deve valere 1", r.stderr)

    def test_docker_si_installa_solo_se_manca(self):
        self.assertIn("if docker compose version >/dev/null 2>&1 && docker buildx version >/dev/null 2>&1; then", self.testo)


if __name__ == "__main__":
    unittest.main()
