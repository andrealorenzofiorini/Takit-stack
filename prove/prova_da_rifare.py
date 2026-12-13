"""I moduli da reinstallare (dalla alfa.29): ogni installazione riuscita annota le impronte dei file di servizi/; quando un
aggiornamento dello stack li cambia, la console lo dice in "Da fare" finche' non si preme "Aggiorna l'installazione".
Il 20/11/2026 in laboratorio la porta 9001 non rispondeva per questo: lo diceva solo il risultato dell'aggiornamento."""
import hashlib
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

import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402
from prova_motore import Banco  # noqa: E402

PRIMA, ALLORA, DOPO = 1790000000, 1790003600, 1790007200     # un commit, l'installazione un'ora dopo, un commit dopo


def sha(testo: str) -> str:
    return hashlib.sha256(testo.encode()).hexdigest()


class Impronte(unittest.TestCase):
    def test_contano_i_file_di_servizi_e_non_quelli_compilati_o_nascosti(self):
        base = finto.cartella_temporanea(self)
        for nome, testo in (("servizi/compose.yaml", "uno"), ("servizi/sotto/prepara.sh", "due"),
                            ("servizi/__pycache__/x.cpython-312.pyc", "no"), ("servizi/vecchio.pyc", "no"),
                            ("servizi/.prepara.sh.swp", "no"), ("azioni/pulsante.sh", "no"), ("modulo.json", "no")):
            lib.scrivi(os.path.join(base, nome), testo, 0o644)
        os.symlink("compose.yaml", os.path.join(base, "servizi", "collegato.yaml"))
        impronte = lib.impronte_dei_servizi(base)
        self.assertEqual(impronte, {"compose.yaml": sha("uno"), "sotto/prepara.sh": sha("due"),
                                    "collegato.yaml": "link:" + sha("compose.yaml")})
        self.assertEqual(lib.impronte_dei_servizi(os.path.join(base, "non-c-e")), {})

    def test_cambiati_nuovi_e_tolti_ma_niente_senza_impronte_annotate(self):
        prima = {"a": "1", "b": "2", "c": "3"}
        self.assertEqual(lib.servizi_cambiati(prima, {"a": "1", "b": "9", "d": "4"}), ["b", "c", "d"])
        self.assertEqual(lib.servizi_cambiati(prima, dict(prima)), [])
        for niente in (None, {}, "x", []):
            self.assertEqual(lib.servizi_cambiati(niente, {"a": "1"}), [])


class DopoUnaInstallazione(Banco):
    def setUp(self):
        self.docker_finto()
        self.prepara()
        os.makedirs(self.imp.lavoro)

    def compose(self):
        return os.path.join(self.radice, "moduli", "ingresso", "servizi", "compose.yaml")

    def test_un_installazione_riuscita_annota_i_file_e_la_console_vede_quando_cambiano(self):
        import takit_console as c
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 0, testo)
        with open(self.compose()) as f:
            self.assertEqual(lib.leggi_installati(self.imp)["ingresso"]["servizi"], {"compose.yaml": sha(f.read())})
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d), exist_ok=True)

        def da_rifare():
            stato = c.genera_stato(lib.leggi_impianto(self.file))
            s = next(m for m in stato["moduli"] if m["id"] == "ingresso")["sistema"]
            return s["da_rifare"], s["da_rifare_quanti"]
        self.assertEqual(da_rifare(), ([], 0))
        # un aggiornamento dello stack cambia il file con cui si installa
        with open(self.compose(), "a") as f:
            f.write("# una porta in piu'\n")
        self.assertEqual(da_rifare(), (["compose.yaml"], 1))
        # spento apposta: "Riaccendi" rifa' l'installazione, non serve dirlo
        self.assertEqual(self.fai("ingresso", "spegni")[0], 0)
        self.assertEqual(da_rifare(), ([], 0))
        # riacceso con l'installazione: le impronte sono quelle nuove
        self.assertEqual(self.fai("ingresso", "installa")[0], 0)
        self.assertEqual(da_rifare(), ([], 0))
        # riavviare non rifa' l'installazione: le impronte restano quelle di prima
        with open(self.compose(), "a") as f:
            f.write("# un'altra\n")
        self.assertEqual(self.fai("ingresso", "riavvia")[0], 0)
        self.assertEqual(da_rifare(), (["compose.yaml"], 1))

    def test_un_installazione_che_non_arriva_in_fondo_non_annota(self):
        lib.scrivi(os.path.join(self.radice, "moduli", "ingresso", "servizi", "dopo.sh"), "exit 1\n", 0o755)
        # la scheda di prova non ha il passo "dopo": lo si aggiunge sul disco, e non riesce
        scheda = os.path.join(self.radice, "moduli", "ingresso", "modulo.json")
        with open(scheda) as f:
            d = json.load(f)
        d["servizi"]["dopo"] = "servizi/dopo.sh"
        lib.scrivi(scheda, json.dumps(d), 0o644)
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 1, testo)
        self.assertIn("ingresso", lib.leggi_installati(self.imp))
        self.assertNotIn("servizi", lib.leggi_installati(self.imp)["ingresso"])


class ServerDiPrima(Banco):
    """Un server installato prima della alfa.29: le impronte di allora si ricostruiscono con git, una volta."""

    def git(self, *argomenti, quando=None):
        ambiente = dict(os.environ, GIT_AUTHOR_NAME="prova", GIT_AUTHOR_EMAIL="prova@esempio.org",
                        GIT_COMMITTER_NAME="prova", GIT_COMMITTER_EMAIL="prova@esempio.org")
        if quando:
            ambiente.update(GIT_AUTHOR_DATE=f"{quando} +0000", GIT_COMMITTER_DATE=f"{quando} +0000")
        subprocess.run(["git", "-C", self.radice, *argomenti], check=True, capture_output=True, env=ambiente)

    def setUp(self):
        self.prepara()
        os.makedirs(self.imp.lavoro)
        self.compose = os.path.join(self.radice, "moduli", "ingresso", "servizi", "compose.yaml")
        with open(self.compose) as f:
            self.di_allora = f.read()
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "uno", quando=PRIMA)
        with open(self.compose, "a") as f:
            f.write("# la porta 9001\n")
        self.git("commit", "-q", "-am", "due", quando=DOPO)
        lib.scrivi_json(self.imp.p("installati.json"), {"ingresso": {"quando": ALLORA, "acceso": True},
                                                        "identita": {"quando": DOPO + 60, "acceso": True}}, 0o644)

    def annota(self):
        return motore.annota_le_impronte(lib.carica_stack(self.imp), self.imp)

    def test_dal_registro_di_git_le_impronte_di_quando_e_stato_installato(self):
        self.assertEqual(motore.impronte_di_allora(self.radice, "moduli/ingresso", ALLORA),
                         {"compose.yaml": sha(self.di_allora)})
        self.assertEqual(self.annota(), {"ingresso": 1, "identita": 1})
        installati = lib.leggi_installati(self.imp)
        self.assertEqual(installati["ingresso"], {"quando": ALLORA, "acceso": True,
                                                  "servizi": {"compose.yaml": sha(self.di_allora)}})
        with open(self.compose) as f:
            adesso = f.read()
        self.assertEqual(lib.servizi_cambiati(installati["ingresso"]["servizi"],
                                              lib.impronte_dei_servizi(os.path.dirname(os.path.dirname(self.compose)))),
                         ["compose.yaml"])
        # installato dopo l'ultimo commit: niente da rifare
        self.assertEqual(lib.servizi_cambiati(installati["identita"]["servizi"],
                                              lib.impronte_dei_servizi(os.path.join(self.radice, "moduli", "identita"))), [])
        self.assertNotEqual(adesso, self.di_allora)
        # una volta sola: chi ha gia' le sue impronte non si tocca
        self.assertEqual(self.annota(), {})

    def test_senza_il_registro_vale_l_ultimo_commit_di_prima(self):
        import shutil
        shutil.rmtree(os.path.join(self.radice, ".git", "logs"))
        self.assertEqual(motore.impronte_di_allora(self.radice, "moduli/ingresso", ALLORA),
                         {"compose.yaml": sha(self.di_allora)})
        # prima di ogni commit git non sa dire niente: nessuna impronta, nessun avviso
        self.assertIsNone(motore.impronte_di_allora(self.radice, "moduli/ingresso", PRIMA - 100))

    def test_un_aggiornamento_di_versione_riuscito_conta_come_installazione(self):
        esiti = self.imp.p("pubblico", "esiti")
        os.makedirs(esiti)
        lib.scrivi_json(os.path.join(esiti, "a1.json"), {"modulo": "ingresso", "azione": "sistema-aggiorna", "codice": 0,
                                                         "fine": DOPO + 10}, 0o644)
        lib.scrivi_json(os.path.join(esiti, "a2.json"), {"modulo": "ingresso", "azione": "sistema-aggiorna", "codice": 1,
                                                         "fine": DOPO + 99999}, 0o644)
        self.annota()
        with open(self.compose) as f:
            self.assertEqual(lib.leggi_installati(self.imp)["ingresso"]["servizi"], {"compose.yaml": sha(f.read())})

    def test_lo_fa_il_motore_quando_si_aggiorna_lo_stack(self):
        codice, testo = self.lancia("sistema")
        self.assertEqual(codice, 0, testo)
        self.assertIn("file dei servizi annotati: Ingresso (1)", testo)
        self.assertIn("servizi", lib.leggi_installati(self.imp)["ingresso"])

    def test_senza_git_non_si_annota_niente(self):
        vecchio = motore.GIT
        motore.GIT = "/non/c/e/git"
        self.addCleanup(setattr, motore, "GIT", vecchio)
        self.assertEqual(self.annota(), {})
        self.assertNotIn("servizi", lib.leggi_installati(self.imp)["ingresso"])


class Pagina(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            self.t = f.read()

    def test_da_fare_e_la_pagina_del_modulo_lo_dicono_con_il_pulsante(self):
        t = self.t
        self.assertIn("const daRifare=m=>!!(m.sistema&&m.sistema.installato&&m.sistema.acceso&&m.sistema.da_rifare&&m.sistema.da_rifare.length);", t)
        # dalla alfa.39 quella che si sta rifacendo da sola, dopo un aggiornamento dello stack, non chiede di premere
        self.assertIn('for(const m of stato.moduli.filter(x=>daRifare(x)&&!inCoda.has(x.id)))cose.push({tipo:"avviso",titolo:m.nome+": aggiornamento dell\'installazione necessario",', t)
        self.assertIn(':{tipo:"avviso",titolo:"Aggiornamento dell\'installazione necessario",dettaglio:testoDaRifare(m),azione:faiDaRifare(m)});', t)
        self.assertIn('fai:()=>lancia({modulo:m.id,azione:"sistema-installa"},null,"Aggiorna l\'installazione")};}', t)
        # per il TAK Server la conferma dice dei telefoni
        self.assertIn('(m.id==="nucleo-tak"?', t)
        self.assertIn("i telefoni si scollegano, poi si ricollegano automaticamente", t.split("function faiDaRifare(m)")[1].split("\n}")[0])


if __name__ == "__main__":
    unittest.main()
