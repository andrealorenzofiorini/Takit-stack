"""La conservazione dei dati del TAK Server (alfa.50): di fabbrica tiene tutto per sempre.

Lo stack legge e imposta lo strumento ufficiale (Data Retention) con le sue stesse domande; qui il TAK Server e' finto
e risponde come il sorgente pubblico 5.7 (`RetentionApi.java`)."""
import contextlib
import io
import json
import os
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "moduli", "nucleo-tak", "azioni"))

import conservazione as c  # noqa: E402
import controlla  # noqa: E402

GIORNO = 24 * 3600


class TakFinto:
    """Come il TAK Server: le regole in secondi (None = per sempre), l'orario come testo; PUT di una voce alla volta."""

    def __init__(self, regole=None, orario="-", sordo=False):
        self.regole = dict({"cot": None, "files": None, "missionpackages": None, "missions": None, "geochat": None}, **(regole or {}))
        self.orario, self.sordo, self.chiamate = orario, sordo, []

    def chiama(self, metodo, percorso, corpo=None, tipo="application/json"):
        self.chiamate.append((metodo, percorso, corpo, tipo))
        if percorso == "retention/policy":
            if metodo == "PUT" and not self.sordo:
                self.regole.update(json.loads(corpo))
            return dict(self.regole)
        if percorso == "retention/service/schedule":
            if metodo == "PUT" and not self.sordo:
                self.orario = corpo.decode()
            return self.orario
        raise AssertionError(percorso)


def zitto(f, *a):
    uscita = io.StringIO()
    with contextlib.redirect_stdout(uscita):
        codice = f(*a)
    return codice, uscita.getvalue()


class Conservazione(unittest.TestCase):
    def test_di_fabbrica_tiene_tutto_per_sempre_e_lo_dice_come_cosa_da_guardare(self):
        tak = TakFinto()
        self.assertEqual(c.leggi(tak), ({"cot": None, "geochat": None, "files": None, "missionpackages": None, "missions": None}, "-"))
        codice, testo = zitto(c.mostra, tak)
        self.assertEqual(codice, 0)
        self.assertIn("  - posizioni e oggetti sulla mappa: per sempre", testo)
        self.assertIn("  - pulizia: mai (nessun orario)", testo)
        self.assertIn('! Conservazione dei dati: il TAK Server conserva posizioni e chat per sempre, e il database cresce senza limiti. '
                      'Premere "Imposta la conservazione dei dati".', testo)
        self.assertEqual({m for m, *_ in tak.chiamate}, {"GET"})                 # guardare non cambia niente

    def test_imposta_i_giorni_e_l_orario_con_le_domande_della_pagina_del_tak_server(self):
        tak = TakFinto({"files": 99})
        codice, testo = zitto(c.imposta, tak, "30", " 30 ")
        self.assertEqual(codice, 0, testo)
        scritture = [(p, corpo, tipo) for m, p, corpo, tipo in tak.chiamate if m == "PUT"]
        self.assertEqual(scritture, [("retention/policy", b'{"cot": 2592000}', "application/json"),
                                     ("retention/policy", b'{"geochat": 2592000}', "application/json"),
                                     ("retention/service/schedule", b"0 30 2 * * *", "text/plain")])
        self.assertEqual(tak.regole["files"], 99)                                # le voci che lo stack non tocca restano
        self.assertEqual((tak.regole["missions"], tak.regole["missionpackages"]), (None, None))
        self.assertIn("  prima: posizioni per sempre, chat per sempre, pulizia mai", testo)
        self.assertIn("✔ Il TAK Server tiene le posizioni per 30 giorni e le chat per 30 giorni; missioni e file restano.", testo)
        self.assertIn("non si recupera", testo)
        self.assertEqual(c.riassunto(*c.leggi(tak)),
                         ("✔", "Conservazione dei dati: posizioni 30 giorni, chat 30 giorni; missioni e file restano. La pulizia parte ogni notte."))

    def test_zero_vuol_dire_per_sempre_e_senza_durate_la_pulizia_si_ferma(self):
        tak = TakFinto({"cot": 7 * GIORNO, "geochat": GIORNO}, orario="0 30 2 * * *")
        self.assertEqual(c.riassunto(*c.leggi(tak))[1][:66], "Conservazione dei dati: posizioni 7 giorni, chat un giorno; missio")
        codice, testo = zitto(c.imposta, tak, "0", "0")
        self.assertEqual(codice, 0, testo)
        self.assertEqual((tak.regole["cot"], tak.regole["geochat"], tak.orario), (None, None, "-"))
        self.assertIn("✔ Il TAK Server conserva posizioni e chat per sempre: nessuna pulizia.", testo)
        # una durata sola: l'orario resta
        zitto(c.imposta, tak, "90", "0")
        self.assertEqual((tak.regole["cot"], tak.regole["geochat"], tak.orario), (90 * GIORNO, None, "0 30 2 * * *"))

    def test_campi_scritti_male_non_cambiano_niente(self):
        for posizioni, chat in (("", "30"), ("trenta", "30"), ("-1", "30"), ("30", "3651"), ("30", "1.5"), ("99999", "1")):
            tak = TakFinto()
            with self.assertRaises(c.Errore, msg=(posizioni, chat)):
                zitto(c.imposta, tak, posizioni, chat)
            self.assertEqual(tak.chiamate, [])

    def test_se_il_tak_server_non_tiene_quello_che_gli_si_chiede_e_un_errore(self):
        codice, testo = zitto(c.imposta, TakFinto(sordo=True), "30", "30")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: il TAK Server ha risposto, ma le regole rilette non corrispondono a quelle richieste", testo)

    def test_durate_con_la_pulizia_ferma_sono_una_cosa_da_guardare(self):
        segno, frase = c.riassunto({"cot": 30 * GIORNO, "geochat": 2 * 3600, "files": None, "missionpackages": None, "missions": None}, "-")
        self.assertEqual(segno, "!")
        self.assertIn("posizioni 30 giorni, chat 2 ore, ma la pulizia non ha un orario e non si avvia mai", frase)

    def test_la_riga_per_il_controllo_del_database_non_fallisce_mai(self):
        class Spento:
            def chiama(self, *a, **k):
                raise c.Errore("il TAK Server non risponde sulla porta 8443 (rifiutato): è acceso?")
        codice, testo = zitto(c.riga, Spento())
        self.assertEqual(codice, 0)
        self.assertEqual(testo, "  Conservazione dei dati: non letta (il TAK Server non risponde sulla porta 8443 (rifiutato): è acceso?).\n")
        self.assertTrue(zitto(c.riga, TakFinto())[1].startswith("! Conservazione dei dati: il TAK Server conserva"))
        # risposte strane del TAK Server non diventano durate
        self.assertEqual(c.leggi(TakFinto({"cot": "30", "geochat": True}))[0]["cot"], None)

    def test_la_scheda_ha_il_pulsante_con_la_conferma_e_il_controllo_del_database_dice_la_riga(self):
        s = controlla.carica(RADICE)
        self.assertEqual(s.errori, [])
        a = next(x for x in s.moduli["nucleo-tak"]["azioni"] if x["id"] == "conservazione")
        self.assertEqual([(k["id"], k["tipo"], k["esempio"]) for k in a["chiede"]], [("posizioni", "riga", "30"), ("chat", "riga", "30")])
        self.assertIn("non si recuperano", a["conferma"])
        self.assertNotIn("collaudo", a)                                          # cambia i dati: non e' una prova
        self.assertTrue(os.access(os.path.join(RADICE, "moduli", "nucleo-tak", "azioni", "conservazione.sh"), os.X_OK))
        with open(os.path.join(RADICE, "moduli", "nucleo-tak", "azioni", "database.sh"), encoding="utf-8") as f:
            self.assertIn('conservazione.py" riga --impianto "$TAKIT_IMPIANTO" 2>/dev/null || true', f.read())
        self.assertGreaterEqual(controlla.AZIONI_MASSIME, len(s.moduli["nucleo-tak"]["azioni"]))


if __name__ == "__main__":
    unittest.main()
