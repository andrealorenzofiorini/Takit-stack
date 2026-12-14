"""I testi che legge chi amministra seguono docs/testi.md (13/12/2026, Andrea: "la parte scritta di tutto lo stack
dovrebbe essere un po' più professionale").

Si controllano le forme più comuni da evitare, dove sono già state tolte: le schede dei moduli, la pagina della
console, i messaggi della console, della sorveglianza e dei programmi che i pulsanti lanciano (dal 13/12/2026, seconda
parte). Restano fuori i file `servizi/` dei moduli e `strumenti/controlla.py` (docs/testi.md, "Eccezioni"). Non è un
correttore: una frase può essere colloquiale anche senza queste parole. Serve a non far tornare, con un testo nuovo,
il "tu", la console che parla in prima persona e le parole sostituite."""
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
    r"|tutto a posto|da fuori|rimedi automatici|rimedio automatico|secondo accesso|chi cura lo stack|da guardare"
    r"|ricordi|scrivine|scegline|entri|sono riuscito|non ho|ho rimesso|rifaccio|rimetto|tolgo|preparo|aspetto che"
    r"|vado avanti|procedo|non posso|ridò|mandalo|scaricalo|premi|rifà da sola|rifà da solo"
    r"|chi amministra|chi non amministra)\b",
    re.IGNORECASE)
# (14/12/2026) Testi dei file che il motore genera per il login, che vedono i volontari: non si cambiano per il solo
# stile, perche' cambiarli fa riscrivere quei file su ogni server (docs/testi.md, "Eccezioni").
NEI_FILE_GENERATI = {
    ("strumenti/motore.py", "  name: takit - codice per chi amministra"),
    ("strumenti/motore.py", "Il secondo fattore per chi amministra. Lo scrive il motore."),
    ("strumenti/motore.py", "        # chi amministra e non ha ancora un secondo fattore: questo passo glielo fa configurare"),
}
# (14/12/2026) I pulsanti rinominati il 13/12 (2.5.4): il vecchio nome non deve tornare in un messaggio. Il rapporto di
# takit lab del 14/12 citava ancora "Togli l'accesso a un programma", scritto il giorno dopo da un'altra parte dello stack.
VECCHI_NOMI = (
    "Mostra come si entra", "Togli tutti i blocchi", "Togli una chiave", "Spegni l'accesso con la password",
    "Spegni il blocco dei tentativi", "Riaccendi l'accesso con la password", "Prova le porte da fuori",
    "Fai un backup adesso", "Imposta l'archivio fuori dal server", "Rimetti un backup", "Accendi la federazione",
    "Collegati a un server federato", "Cambia i canali di un server federato", "Togli un server federato",
    "Spegni la federazione", "Togli un certificato a Node-RED", "Fai ripartire l'elenco di utenti e gruppi",
    "Manda un'email di prova", "Togli il codice di un utente", "Spegni il codice per chi amministra",
    "Riaccendi il codice per chi amministra", "Fai ripartire il TAK Server", "Togli l'accesso a un programma",
    "Imposta la posta", "Togli la posta", "Fai il collaudo del server", "Guarda il collegamento a internet",
    "Rileggi gli indirizzi dei moduli", "Riaccendi gli avvisi", "Imposta l'allarme da fuori",
    "Prova l'allarme da fuori", "Togli l'allarme da fuori", "Ferma i rimedi automatici",
    "Riaccendi i rimedi automatici", "Dati di questo server per la federazione", "Rifai autorità e certificati",
    "Crea o cambia un utente per l'arruolamento")
# chiavi delle schede che non sono testo da leggere
CHIAVI_TECNICHE = ("id", "file", "comando", "immagine", "variabile", "registro", "prefisso", "estensione")
# i file di programma i cui messaggi sono già stati riscritti: la console, gli strumenti, le azioni e le prove di versione
# dei moduli, l'installazione. Non i file servizi/ (cambiarli fa rifare un'installazione) e non controlla.py, che e' per
# chi sviluppa.
FUORI = ("strumenti/controlla.py", "strumenti/nuovo_modulo.py")
PROGRAMMI = tuple(sorted(
    p for p in ["console/takit_console.py", "installa.sh", "aggiorna.sh"]
    + [os.path.relpath(x, RADICE) for x in glob.glob(os.path.join(RADICE, "strumenti", "*.py"))
       + glob.glob(os.path.join(RADICE, "moduli", "*", "azioni", "*")) + glob.glob(os.path.join(RADICE, "moduli", "*", "prova", "*.sh"))
       + glob.glob(os.path.join(RADICE, "moduli", "*", "prova", "*.py"))]
    if p not in FUORI and os.path.isfile(os.path.join(RADICE, p))))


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
                   if DA_EVITARE.search(testo) and (dove, testo) not in NEI_FILE_GENERATI]
        self.assertEqual(trovati, [], "Testi da riscrivere secondo docs/testi.md:\n" + "\n".join(trovati))

    def test_i_messaggi_non_citano_pulsanti_con_il_vecchio_nome(self):
        trovati = [f"{dove}: \"{vecchio}\" in {testo[:120]}"
                   for dove, testo in [*testi_delle_schede(), *testi_della_pagina(), *testi_dei_programmi()]
                   for vecchio in VECCHI_NOMI if vecchio in testo.replace('\\"', '"')]
        self.assertEqual(trovati, [], "Pulsanti citati con il nome di prima del 13/12/2026:\n" + "\n".join(trovati))

    def test_le_eccezioni_esistono_ancora(self):
        # un'eccezione rimasta senza il suo testo nasconderebbe la prossima frase scritta male
        presenti = set(testi_dei_programmi())
        for voce in NEI_FILE_GENERATI:
            self.assertIn(voce, presenti)

    def test_la_prova_vede_davvero_i_testi(self):
        # se il modo di leggerli smettesse di funzionare, la prova sopra passerebbe senza controllare nulla
        self.assertGreater(len(list(testi_delle_schede())), 300)
        self.assertGreater(len(list(testi_della_pagina())), 800)
        self.assertGreater(len(list(testi_dei_programmi())), 5000)
        self.assertIn("strumenti/copie.py", PROGRAMMI)
        self.assertIn("moduli/nucleo-tak/azioni/pacchetto.py", PROGRAMMI)
        self.assertFalse(any("/servizi/" in p for p in PROGRAMMI))
        self.assertTrue(DA_EVITARE.search("Se il server si spegne, nessuno ti avvisa"))
        self.assertTrue(DA_EVITARE.search("Non riesco a leggere il risultato"))
        self.assertTrue(DA_EVITARE.search("Se non ricordi il nome, scrivine uno qualunque"))
        self.assertTrue(DA_EVITARE.search("Non ho cambiato niente"))
        self.assertTrue(DA_EVITARE.search("Codice dal telefono per chi amministra"))
        self.assertFalse(DA_EVITARE.search("Allarme esterno non configurato"))


if __name__ == "__main__":
    unittest.main()
