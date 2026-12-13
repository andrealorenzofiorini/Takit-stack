"""I testi che legge chi amministra seguono docs/testi.md (13/12/2026, Andrea: "la parte scritta di tutto lo stack
dovrebbe essere un po' più professionale").

Si controllano le forme più comuni da evitare, dove sono già state tolte: le schede dei moduli, la pagina della
console, i messaggi della console e della sorveglianza. Non è un correttore: una frase può essere colloquiale anche
senza queste parole. Serve a non far tornare, con un testo nuovo, il "tu", la console che parla in prima persona e le
parole sostituite."""
import glob
import json
import os
import re
import unittest

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# seconda persona, console in prima persona, parole sostituite (docs/testi.md, "Parole")
DA_EVITARE = re.compile(
    r"\b(ti|tuo|tua|tuoi|tue|puoi|hai|vuoi|fallo|falla"
    r"|riesco|faccio|sistemo|premo|lancio|accetto|metto|non so"
    r"|tutto a posto|da fuori|rimedi automatici|rimedio automatico|secondo accesso|chi cura lo stack|da guardare)\b",
    re.IGNORECASE)
# chiavi delle schede che non sono testo da leggere
CHIAVI_TECNICHE = ("id", "file", "comando", "immagine", "variabile", "registro", "prefisso", "estensione")
# i file di programma i cui messaggi sono già stati riscritti
PROGRAMMI = ("console/takit_console.py", "strumenti/vigilanza.py", "strumenti/salute.py")


def testi_delle_schede():
    for percorso in sorted(glob.glob(os.path.join(RADICE, "moduli", "*", "modulo.json"))):
        def giro(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k not in CHIAVI_TECNICHE:
                        yield from giro(v)
            elif isinstance(x, list):
                for v in x:
                    yield from giro(v)
            elif isinstance(x, str):
                yield x
        with open(percorso, encoding="utf-8") as f:
            for testo in giro(json.load(f)):
                yield os.path.relpath(percorso, RADICE), testo


def testi_della_pagina():
    with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
        t = f.read()
    t = t[t.find("<script"):]
    t = re.sub(r"/\*[\s\S]*?\*/", "", t)            # i commenti raccontano la storia, anche con le parole di allora
    t = re.sub(r"(?m)^\s*//.*$", "", t)
    for testo in re.findall(r'"((?:[^"\\\n]|\\.)*)"', t):
        yield "console/pagina.html", testo


def testi_dei_programmi():
    for nome in PROGRAMMI:
        with open(os.path.join(RADICE, nome), encoding="utf-8") as f:
            t = f.read()
        t = "\n".join(r for r in t.split("\n") if not r.strip().startswith("#"))
        t = re.sub(r'"""[\s\S]*?"""', "", t)
        t = re.sub(r"#[^\n\"']*$", "", t, flags=re.M)
        for testo in re.findall(r'"((?:[^"\\\n]|\\.)*)"', t):
            yield nome, testo


class Testi(unittest.TestCase):
    def test_le_regole_ci_sono(self):
        with open(os.path.join(RADICE, "docs", "testi.md"), encoding="utf-8") as f:
            regole = f.read()
        for pezzo in ("Niente \"tu\"", "infinito", "prima persona", "| allarme da fuori | allarme esterno |"):
            self.assertIn(pezzo, regole)

    def test_schede_pagina_e_messaggi_non_usano_le_forme_da_evitare(self):
        trovati = [f"{dove}: {testo[:140]}"
                   for dove, testo in [*testi_delle_schede(), *testi_della_pagina(), *testi_dei_programmi()]
                   if DA_EVITARE.search(testo)]
        self.assertEqual(trovati, [], "Testi da riscrivere secondo docs/testi.md:\n" + "\n".join(trovati))

    def test_la_prova_vede_davvero_i_testi(self):
        # se il modo di leggerli smettesse di funzionare, la prova sopra passerebbe senza controllare nulla
        self.assertGreater(len(list(testi_delle_schede())), 300)
        self.assertGreater(len(list(testi_della_pagina())), 800)
        self.assertGreater(len(list(testi_dei_programmi())), 400)
        self.assertTrue(DA_EVITARE.search("Se il server si spegne, nessuno ti avvisa"))
        self.assertTrue(DA_EVITARE.search("Non riesco a leggere il risultato"))
        self.assertFalse(DA_EVITARE.search("Allarme esterno non configurato"))


if __name__ == "__main__":
    unittest.main()
