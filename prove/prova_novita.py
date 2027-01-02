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

    def test_il_testo_di_un_rilascio_di_un_altro_progetto_diventa_pochi_punti_di_testo_semplice(self):
        # (2.12.0) le novita' di un modulo, da leggere nella console prima di aggiornarlo
        corpo = ("<!-- Release notes generated using configuration in .github/release.yml -->\r\n## What's Changed\r\n"
                 "* Fix the **thing** when `x` is set by @mario in https://github.com/a/b/pull/12\r\n"
                 "* Add [new page](https://esempio.org/x) for users (#44)\r\n  continued on the next line\r\n"
                 "1. numbered ![figura](https://esempio.org/f.png) item\r\n\r\nA paragraph\r\nover two lines.\r\n\r\n"
                 "```\r\ncodice da non mostrare\r\n```\r\n---\r\n### New Contributors\r\n"
                 "* @tizio made their first contribution in https://github.com/a/b/pull/9\r\n\r\n## Altro\r\n- dopo i ringraziamenti\r\n"
                 "**Full Changelog**: https://github.com/a/b/compare/v1...v2\r\n<img src=x onerror=alert(1)>\r\n")
        punti, altri = novita.punti_di_un_rilascio(corpo)
        self.assertEqual(punti, ["Fix the thing when x is set", "Add new page for users (#44) continued on the next line",
                                 "numbered item", "A paragraph over two lines.", "dopo i ringraziamenti"])
        self.assertEqual(altri, 0)
        self.assertFalse([x for x in punti if "<" in x or "http" in x])
        # pochi e corti: il resto si legge dal progetto
        punti, altri = novita.punti_di_un_rilascio("\n".join(f"- voce numero {n} " + "x" * 400 for n in range(25)))
        self.assertEqual((len(punti), altri), (novita.PUNTI_DI_UN_RILASCIO, 25 - novita.PUNTI_DI_UN_RILASCIO))
        self.assertTrue(all(len(x) == novita.PUNTO_DI_UN_RILASCIO and x.endswith("…") for x in punti))
        for niente in (None, 7, "", "   \n\n", "## Solo un titolo\n"):
            self.assertEqual(novita.punti_di_un_rilascio(niente), ([], 0))

    def test_le_versioni_uscite_dopo_quella_di_un_server(self):
        # (12/12/2026) quello che la console fa leggere prima di aggiornare: le voci sopra quella della versione di adesso
        self.assertEqual([v["versione"] for v in novita.nuove(ESEMPIO, "2.4.1")], ["2.4.2"])
        self.assertEqual(novita.nuove(ESEMPIO, "2.4.1")[0], {"versione": "2.4.2", "data": "11/12/2026",
                                                             "punti": ["Una cosa.", "Un'altra."]})
        self.assertEqual(novita.nuove(ESEMPIO, "2.4.2"), [])
        # un server la cui versione non ha una voce: si danno le prime, al massimo tante
        self.assertEqual([v["versione"] for v in novita.nuove(ESEMPIO, "1.0.0", massimo=2)], ["2.4.2", "2.4.1"])
        self.assertEqual(novita.voci(ESEMPIO)[2], {"versione": "2.4", "data": "mai", "corpo": ""})

    def test_una_voce_diventa_punti_di_testo_semplice(self):
        corpo = ("- **Rete radio**: la pagina prende l'aspetto dello stack (`marca/tema.json`),\n"
                 "  con la serie chiara a scelta.\n\n- Non fa ripartire il TAK Server.\n")
        self.assertEqual(novita.punti(corpo), ["Rete radio: la pagina prende l'aspetto dello stack (marca/tema.json), con la "
                                               "serie chiara a scelta.", "Non fa ripartire il TAK Server."])
        lunghi = novita.punti("- " + "parola " * 200 + "\n" + "".join(f"- punto {i}\n" for i in range(30)))
        self.assertEqual(len(lunghi), novita.PUNTI_MASSIMI)
        self.assertLessEqual(len(lunghi[0]), novita.PUNTO_MASSIMO)
        self.assertTrue(lunghi[0].endswith("…"))
        # le voci vere del file, tutte: ognuna ha almeno un punto, e nessuno ha piu' i segni della scrittura
        for v in novita.nuove(self.testo, "0.0.0", massimo=100):
            self.assertTrue(v["punti"], v["versione"])
            for x in v["punti"]:
                self.assertNotIn("`", x)
                self.assertNotIn("**", x)

    def test_dal_terminale_le_versioni_dopo_una_data(self):
        prima = novita.titoli(self.testo)[1]
        fatto = subprocess.run([sys.executable, PROGRAMMA, "dopo", prima], capture_output=True, text=True, check=False)
        self.assertEqual(fatto.returncode, 0, fatto.stderr)
        self.assertTrue(fatto.stdout.startswith("  " + novita.titoli(self.testo)[0] + " ("), fatto.stdout)
        self.assertIn("\n    - ", fatto.stdout)
        ultima = subprocess.run([sys.executable, PROGRAMMA, "dopo", novita.titoli(self.testo)[0]], capture_output=True,
                                text=True, check=False)
        self.assertEqual((ultima.returncode, ultima.stdout), (0, ""))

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
