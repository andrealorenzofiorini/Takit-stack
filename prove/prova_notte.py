#!/usr/bin/env python3
"""Prove del giro di ogni notte: i pulsanti che lo stack preme da solo, e i comandi che lo installano.

Si lanciano con:  python3 -m unittest discover -s prove -p "prova_*.py"
Usano solo la libreria standard di Python.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402
import motore  # noqa: E402
import takit_console as c  # noqa: E402

# il pulsante finto: scrive che cosa gli e' arrivato; parla solo se nella cartella del modulo c'e' "parla",
# fallisce se c'e' "fallisci"
FILE = """#!/bin/bash
echo "lanciato: di notte=[${TAKIT_DI_NOTTE:-}] da $TAKIT_UTENTE" >> "$TAKIT_CARTELLA_MODULO/registro"
if [ -e "$TAKIT_CARTELLA_MODULO/parla" ]; then echo "== In breve"; echo "✔ ho fatto una cosa"; fi
[ ! -e "$TAKIT_CARTELLA_MODULO/fallisci" ] || { echo "ERRORE: non ci sono riuscito"; exit 3; }
"""


def azione(aid="rinnova", **cambi):
    base = {"id": aid, "nome": "Rinnova la cosa", "descrizione": "La rinnova.", "file": "azioni/rinnova.sh",
            "argomenti": [], "ogni_notte": True}
    base.update(cambi)
    return base


def stack(formato=4, azioni=None):
    s = finto.stack_buono()
    s["moduli"]["copie"] = finto.modulo("copie", tipo="strumento", usa=["archivio-s3"], formato=formato,
                                        azioni=[azione()] if azioni is None else azioni)
    return s


def repository(prova, s=None):
    return finto.scrivi_repository(prova, s or stack(), grezzi={"moduli/copie/azioni/rinnova.sh": FILE})


class Schede(unittest.TestCase):
    def errori(self, s):
        return controlla.carica(repository(self, s)).errori

    def test_un_pulsante_puo_essere_affidato_al_giro_di_notte(self):
        self.assertEqual(self.errori(stack()), [])

    def test_di_notte_non_c_e_nessuno_a_rispondere(self):
        campo = {"id": "password", "nome": "Password", "descrizione": "", "tipo": "password-nuova"}
        consegna = {"nome": "file.p12", "descrizione": "", "minuti": 5}
        for in_piu in ({"chiede": [campo]}, {"consegna": consegna}, {"conferma": "Sei sicuro?"}):
            with self.subTest(in_piu=in_piu):
                errori = self.errori(stack(azioni=[azione(**in_piu)]))
                self.assertTrue(any("'ogni_notte'" in e for e in errori), errori)

    def test_si_scrive_true_e_solo_dal_formato_4(self):
        for valore in (False, "si", 1):
            with self.subTest(valore=valore):
                self.assertTrue(any("'ogni_notte'" in e for e in self.errori(stack(azioni=[azione(ogni_notte=valore)]))))
        errori = self.errori(stack(formato=3))
        self.assertTrue(any("'ogni_notte'" in e and "formato 4" in e for e in errori), errori)


class Giro(unittest.TestCase):
    """La console: il giro mette in coda, chi lavora esegue, e resta scritto solo quello che e' successo."""

    def setUp(self):
        self.radice = repository(self)
        self.imp = c.Impianto("centrale", radice=self.radice, dominio="esempio.org", lavoro=finto.cartella_temporanea(self))
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d))
        self.modulo = os.path.join(self.radice, "moduli", "copie")
        self.installa()

    def installa(self, *moduli):
        with open(self.imp.p("installati.json"), "w") as f:
            json.dump({m: {"quando": 1, "acceso": True} for m in (moduli or ("copie",))}, f)

    def segno(self, nome):
        with open(os.path.join(self.modulo, nome), "w") as f:
            f.write("")

    def registro(self):
        try:
            with open(os.path.join(self.modulo, "registro")) as f:
                return f.read()
        except OSError:
            return ""

    def notte(self):
        """Il giro, e poi chi lavora: sul server lo sveglia la richiesta in coda."""
        with contextlib.redirect_stdout(io.StringIO()):
            codice = c.cmd_notte(self.imp)
        in_coda = len(os.listdir(self.imp.p(*c.LAVORI)))
        c.cmd_lavora(self.imp)
        return codice, in_coda

    def test_lo_stato_dice_quali_pulsanti_preme_anche_lo_stack(self):
        azioni = c.genera_stato(self.imp)["moduli"][2]["azioni"]
        self.assertEqual([(a["id"], a["ogni_notte"]) for a in azioni], [("rinnova", True)])

    def test_una_notte_in_cui_non_c_e_niente_da_fare_non_lascia_traccia(self):
        codice, in_coda = self.notte()
        self.assertEqual((codice, in_coda), (0, 1))
        self.assertEqual(self.registro(), "lanciato: di notte=[1] da takit-di-notte\n")
        self.assertEqual(c.elenco_esiti(self.imp), [])
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])
        self.assertFalse(os.path.exists(self.imp.p(*c.IN_CORSO)))

    def test_una_notte_in_cui_il_pulsante_ha_fatto_qualcosa_resta_nella_console(self):
        self.segno("parla")
        self.notte()
        esiti = c.elenco_esiti(self.imp)
        self.assertEqual(len(esiti), 1)
        self.assertEqual((esiti[0]["utente"], esiti[0]["codice"], esiti[0]["modulo"]), ("takit-di-notte", 0, "copie"))
        stato = c.genera_stato(self.imp)
        self.assertEqual(stato["moduli"][2]["ultimo"]["utente"], "takit-di-notte")

    def test_una_notte_andata_male_resta_nella_console(self):
        self.segno("fallisci")
        self.notte()
        esiti = c.elenco_esiti(self.imp)
        self.assertEqual([e["codice"] for e in esiti], [3])

    def test_premuto_a_mano_il_pulsante_risponde_sempre(self):
        esito = c.esegui_lavoro(self.imp, {"tipo": "azione", "id": "0123456789abcdef", "utente": "anna", "modulo": "copie",
                                           "azione": "rinnova"})
        self.assertEqual(esito["codice"], 0)
        self.assertEqual(self.registro(), "lanciato: di notte=[] da anna\n")
        self.assertEqual(len(c.elenco_esiti(self.imp)), 1)      # anche senza niente da dire, chi ha premuto vede il risultato

    def test_il_giro_tocca_solo_i_moduli_installati_e_i_pulsanti_affidati(self):
        s = stack(azioni=[azione(), azione("altro", nome="Altro", ogni_notte=None)])
        del s["moduli"]["copie"]["azioni"][1]["ogni_notte"]
        self.radice = repository(self, s)
        self.imp = c.Impianto("centrale", radice=self.radice, dominio="esempio.org", lavoro=self.imp.lavoro)
        self.modulo = os.path.join(self.radice, "moduli", "copie")
        self.assertEqual(self.notte(), (0, 1))                        # uno solo dei due pulsanti
        self.installa("ingresso")                                      # "copie" non e' piu' tra gli installati
        self.assertEqual(self.notte(), (0, 0))
        self.assertEqual(self.registro().count("lanciato"), 1)

    def test_una_richiesta_di_notte_per_un_pulsante_non_affidato_si_rifiuta(self):
        s = stack(azioni=[{k: v for k, v in azione().items() if k != "ogni_notte"}])
        imp = c.Impianto("centrale", radice=repository(self, s), dominio="esempio.org", lavoro=self.imp.lavoro)
        esito = c.esegui_lavoro(imp, {"tipo": "azione", "id": "0123456789abcdef", "utente": "takit-di-notte",
                                      "modulo": "copie", "azione": "rinnova", "di_notte": True})
        self.assertEqual(esito["codice"], 2)
        self.assertIn("non è tra quelle", esito["uscita"])
        self.assertFalse(c.lavoro_valido({"tipo": "azione", "id": "0123456789abcdef", "utente": "anna", "modulo": "copie",
                                          "azione": "rinnova", "di_notte": "si"}))

    def test_con_le_schede_rotte_il_giro_non_parte(self):
        with open(os.path.join(self.modulo, "modulo.json"), "w") as f:
            f.write("{ rotto")
        with contextlib.redirect_stdout(io.StringIO()) as detto:
            self.assertEqual(c.cmd_notte(self.imp), 2)
        self.assertIn("le operazioni notturne non vengono avviate", detto.getvalue())
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])

    def test_si_lancia_dalla_riga_di_comando(self):
        file = os.path.join(finto.cartella_temporanea(self), "impianto.json")
        with open(file, "w") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "estensioni": [],
                       "radice": self.radice, "lavoro": self.imp.lavoro}, f)
        r = subprocess.run([sys.executable, os.path.join(RADICE, "console", "takit_console.py"), "notte", "--impianto", file],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 pulsante da premere", r.stdout)
        self.assertEqual(len(os.listdir(self.imp.p(*c.LAVORI))), 1)


class ServiziDiSistema(unittest.TestCase):
    """Il motore scrive il giro di notte tra i servizi di sistema, e sa scrivere solo quelli."""

    def setUp(self):
        self.radice = repository(self)
        self.lavoro = finto.cartella_temporanea(self)
        self.esce = os.path.join(self.lavoro, "motore")
        self.file = os.path.join(self.lavoro, "impianto.json")
        with open(self.file, "w") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "estensioni": [],
                       "radice": self.radice, "lavoro": self.lavoro, "segreti": os.path.join(self.lavoro, "segreti.env"),
                       "dati": os.path.join(self.lavoro, "dati"), "motore": self.esce}, f)

    def test_il_giro_di_notte_parte_dopo_la_copia_e_non_recupera_le_notti_perse(self):
        unita = motore.unita_di_sistema(motore.leggi_impianto(self.file))
        self.assertIn(f"takit_console.py notte --impianto {self.file}", unita["takit-notte.service"])
        self.assertIn("OnCalendar=*-*-* 04:30:00", unita["takit-notte.timer"])
        self.assertIn("OnCalendar=*-*-* 03:40:00", unita["takit-copie.timer"])
        self.assertNotIn("Persistent", unita["takit-notte.timer"])
        for nome in motore.DA_ACCENDERE:                 # quelle da accendere esistono tutte
            self.assertIn(nome, unita)
        self.assertIn("takit-notte.timer", motore.DA_ACCENDERE)

    def test_il_comando_sistema_scrive_solo_i_servizi_di_sistema(self):
        with contextlib.redirect_stdout(io.StringIO()):
            codice = motore.main(["sistema", "--impianto", self.file])
        self.assertEqual(codice, 0)
        self.assertEqual(os.listdir(self.esce), ["systemd"])          # niente file dell'ingresso, niente file del login
        nomi = sorted(os.listdir(os.path.join(self.esce, "systemd")))
        self.assertIn("takit-notte.timer", nomi)
        self.assertIn("takit-console.service", nomi)
        with open(os.path.join(self.esce, "systemd", "da-accendere.txt")) as f:
            self.assertEqual(f.read().split(), list(motore.DA_ACCENDERE))
        self.assertFalse(os.path.exists(os.path.join(self.lavoro, "segreti.env")))     # e non crea segreti

    def test_con_le_schede_rotte_non_scrive_nulla(self):
        with open(os.path.join(self.radice, "moduli", "copie", "modulo.json"), "w") as f:
            f.write("{ rotto")
        with contextlib.redirect_stdout(io.StringIO()) as detto:
            self.assertEqual(motore.main(["sistema", "--impianto", self.file]), 2)
        self.assertIn("nessun file scritto", detto.getvalue())
        self.assertFalse(os.path.exists(self.esce))


class ComandiNelTerminale(unittest.TestCase):
    """installa.sh e aggiorna.sh non si possono provare qui (serve un server): si controlla come sono scritti."""

    def leggi(self, nome):
        with open(os.path.join(RADICE, nome), encoding="utf-8") as f:
            return f.read()

    def test_sono_scritti_bene(self):
        for nome in ("installa.sh", "aggiorna.sh"):
            r = subprocess.run(["bash", "-n", os.path.join(RADICE, nome)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_nessuno_dei_due_riscrive_il_file_dell_ingresso_o_del_login(self):
        # "motore.py prepara" senza sapere quali moduli sono installati pubblicherebbe gli indirizzi di tutti
        for nome in ("installa.sh", "aggiorna.sh"):
            testo = self.leggi(nome)
            self.assertNotIn("motore.py\" prepara", testo, nome)
            self.assertIn("motore.py\" sistema", testo, nome)
            self.assertIn("da-accendere.txt", testo, nome)

    def test_l_aggiornamento_non_tocca_dati_segreti_e_password(self):
        testo = self.leggi("aggiorna.sh")
        for vietato in ("apri-accesso", "segreti.env", "rm -", "reset --hard", "docker ", "getpass", "read -"):
            self.assertNotIn(vietato, testo, vietato)
        self.assertIn("pull --ff-only", testo)                      # non inventa fusioni: o va liscio, o si ferma
        self.assertIn('exec bash "$QUI/aggiorna.sh" --seconda-parte', testo)   # il resto lo fa la versione appena scaricata
        self.assertIn("systemctl restart takit-console.service", testo)


if __name__ == "__main__":
    unittest.main()
