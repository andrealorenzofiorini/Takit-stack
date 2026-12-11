"""Prove delle novita' di ogni versione (docs/novita.md) e del lavoro di GitHub che ne fa etichette e release."""
import os
import re
import subprocess
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))

import novita  # noqa: E402

LAVORO = os.path.join(RADICE, ".github", "workflows", "versioni.yml")
PROGRAMMA = os.path.join(RADICE, "strumenti", "novita.py")
ESEMPIO = """# Novità

Due parole prima.

## 2.4.2 (11/12/2026)

- Una cosa.
- Un'altra.

## 2.4.1 (11/12/2026)

- Quella di prima.

## 2.4 (mai)

## 2.4.0
"""


class Novita(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(RADICE, "docs", "novita.md"), encoding="utf-8") as f:
            self.testo = f.read()

    def test_la_voce_di_una_versione_e_solo_la_sua(self):
        self.assertEqual(novita.note(ESEMPIO, "2.4.2"), "- Una cosa.\n- Un'altra.")
        self.assertEqual(novita.note(ESEMPIO, "2.4.1"), "- Quella di prima.")

    def test_una_versione_senza_voce_o_con_la_voce_vuota_non_ha_note(self):
        self.assertEqual(novita.note(ESEMPIO, "2.5.0"), "")
        self.assertEqual(novita.note(ESEMPIO, "2.4.0"), "")
        # "2.4" non e' "2.4.2": il numero si confronta intero, non per come comincia
        self.assertEqual(novita.note(ESEMPIO, "2.4"), "")
        self.assertEqual(novita.titoli(ESEMPIO), ["2.4.2", "2.4.1", "2.4", "2.4.0"])

    def test_il_numero_si_legge_dal_file_della_console(self):
        self.assertEqual(novita.versione('"""x"""\nVERSIONE = "2.4.2"\nALTRO = 1\n'), "2.4.2")
        self.assertEqual(novita.versione('   VERSIONE = "9.9.9"\n'), "")
        self.assertEqual(novita.versione("niente"), "")
        self.assertRegex(novita.versione_di(), r"^\d+\.\d+\.\d+")

    def test_un_commit_che_non_e_un_commit_non_arriva_a_git(self):
        for brutto in ("main", "v2.4.2", "abc", "$(id)", "abcdef1; id", "--help"):
            with self.assertRaises(ValueError):
                novita.versione_di(brutto)

    def test_la_versione_di_adesso_ha_la_sua_voce(self):
        # Senza la voce il lavoro di GitHub fallisce e la versione resta senza etichetta e senza release: la voce si
        # scrive nello stesso commit che cambia il numero.
        adesso = novita.versione_di()
        if not novita.RE_DA_PUBBLICARE.match(adesso):
            self.skipTest(f"{adesso} non e' una versione a tre numeri")
        self.assertTrue(novita.note(self.testo, adesso),
                        f"in docs/novita.md manca la voce della versione {adesso}")
        self.assertEqual(novita.titoli(self.testo)[0], adesso, "la versione di adesso e' la prima voce")

    def test_le_voci_sono_una_per_versione_dalla_piu_nuova(self):
        voci = novita.titoli(self.testo)
        self.assertEqual(len(voci), len(set(voci)), "una versione ha due voci")
        for voce in voci:
            self.assertRegex(voce, r"^\d+\.\d+\.\d+$")
            self.assertTrue(novita.note(self.testo, voce), f"la voce {voce} e' vuota")
        numeri = [tuple(int(n) for n in voce.split(".")) for voce in voci]
        self.assertEqual(numeri, sorted(numeri, reverse=True))

    def test_le_novita_non_parlano_di_persone_ne_di_altri_server(self):
        # e' il testo delle release: lo legge chiunque installi lo stack (regola del 10/12/2026)
        self.assertIsNone(re.search(r"andrea|fiorini|infra-?tak|cnsas|takit\.org|laboratorio vero|claude", self.testo, re.I))

    def test_il_programma_dice_numero_e_note_e_sbaglia_con_garbo(self):
        def lancia(*argomenti):
            return subprocess.run([sys.executable, PROGRAMMA, *argomenti], capture_output=True, text=True)
        adesso = lancia("versione")
        self.assertEqual((adesso.returncode, adesso.stdout.strip()), (0, novita.versione_di()))
        note = lancia("note", "2.4.2")
        self.assertEqual(note.returncode, 0)
        self.assertIn("mesh2tak", note.stdout)
        manca = lancia("note", "0.0.0")
        self.assertEqual((manca.returncode, manca.stdout), (1, ""))
        self.assertIn("manca la voce della versione 0.0.0", manca.stderr)
        self.assertEqual(lancia("versione", "$(id)").returncode, 1)
        self.assertEqual(lancia().returncode, 2)

    def test_il_lavoro_di_github_non_sposta_etichette_e_non_si_fida_di_quello_che_gli_si_scrive(self):
        with open(LAVORO, encoding="utf-8") as f:
            lavoro = f.read()
        self.assertIn("branches: [main]", lavoro)
        self.assertIn("contents: write", lavoro)
        self.assertIn("strumenti/novita.py versione", lavoro)
        self.assertIn("strumenti/novita.py note", lavoro)
        # una release che c'e' gia' non si tocca, e si guarda prima di creare
        self.assertLess(lavoro.index('gh release view "v$NUMERO"'), lavoro.index('gh release create "v$NUMERO"'))
        self.assertNotIn("gh release edit", lavoro)
        self.assertNotIn("gh release delete", lavoro)
        self.assertNotRegex(lavoro, r"git (tag|push)")
        # quello che scrive chi lancia il lavoro a mano entra come variabile, mai dentro il testo dei comandi
        corpo = lavoro[lavoro.index("run: |"):]
        self.assertNotIn("${{", corpo)
        self.assertIn("COMMIT: ${{ inputs.commit }}", lavoro)
        self.assertIn('"$COMMIT" =~ ^[0-9a-f]{7,40}$', lavoro)
        self.assertIn("git merge-base --is-ancestor", lavoro)


if __name__ == "__main__":
    unittest.main()
