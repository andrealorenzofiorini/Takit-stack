#!/usr/bin/env python3
"""Prove di strumenti/controlla.py.

    python3 -m unittest discover -s prove -p "prova_*.py" -v

Ogni prova costruisce un piccolo repository finto in una cartella temporanea,
ci mette un errore preciso e controlla che venga trovato e detto in modo chiaro.
Le ultime prove guardano il repository vero.
"""
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
import controlla  # noqa: E402

INTERFACCE = {
    "formato": 1,
    "interfacce": [
        {"id": "https", "nome": "HTTPS", "descrizione": "Pubblica una pagina."},
        {"id": "ldap", "nome": "LDAP", "descrizione": "Elenco utenti."},
        {"id": "posta", "nome": "Posta", "descrizione": "Email."},
        {"id": "archivio-s3", "nome": "Archivio", "descrizione": "Fuori dal server.", "esterna": True},
    ],
}


def modulo(mid, **cambi):
    base = {
        "formato": 1, "id": mid, "nome": mid.capitalize(), "descrizione": "Fa una cosa.",
        "tipo": "servizio", "stato": "previsto",
        "oggi": {"fornitore": "nessuno", "nota": "Non c'e'."},
        "origine": {"progetto": "prova", "indirizzo": "", "licenza": "GPL-3.0", "uso": "da-scrivere"},
        "richiede": [], "offre": [], "usa": [], "usa_se_presente": [],
        "indirizzi": [], "segreti": [], "dati": [],
        "controllo": {"tipo": "nessuno"},
    }
    base.update(cambi)
    return base


def profilo(pid, moduli, **cambi):
    base = {"formato": 1, "id": pid, "nome": pid, "descrizione": "Un profilo.", "stato": "bozza",
            "moduli": moduli, "esterni": []}
    base.update(cambi)
    return base


def stack_buono():
    return {
        "moduli": {
            "ingresso": modulo("ingresso", offre=["https"],
                               indirizzi=[{"tipo": "porta", "valore": 443, "accesso": "pubblico"}]),
            "identita": modulo("identita", richiede=["ingresso"], offre=["ldap"], usa=["https"],
                               usa_se_presente=["posta"]),
            "copie": modulo("copie", tipo="strumento", usa=["archivio-s3"]),
        },
        "profili": {"centrale": profilo("centrale", ["ingresso", "identita", "copie"], esterni=["archivio-s3"])},
    }


class ConRepositoryFinto(unittest.TestCase):
    def scrivi(self, stack, interfacce=None, grezzi=None):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        radice = cartella.name
        os.makedirs(os.path.join(radice, "moduli"))
        os.makedirs(os.path.join(radice, "profili"))
        with open(os.path.join(radice, "moduli", "interfacce.json"), "w", encoding="utf-8") as f:
            json.dump(interfacce if interfacce is not None else INTERFACCE, f)
        for mid, dati in stack["moduli"].items():
            os.makedirs(os.path.join(radice, "moduli", mid))
            with open(os.path.join(radice, "moduli", mid, "modulo.json"), "w", encoding="utf-8") as f:
                json.dump(dati, f)
        for pid, dati in stack["profili"].items():
            with open(os.path.join(radice, "profili", pid + ".json"), "w", encoding="utf-8") as f:
                json.dump(dati, f)
        for percorso, testo in (grezzi or {}).items():
            pieno = os.path.join(radice, percorso)
            os.makedirs(os.path.dirname(pieno), exist_ok=True)
            with open(pieno, "w", encoding="utf-8") as f:
                f.write(testo)
        return radice

    def errori(self, stack, **altro):
        return controlla.carica(self.scrivi(stack, **altro)).errori

    def assert_un_errore_con(self, errori, *pezzi):
        self.assertTrue(errori, "doveva esserci un errore")
        for e in errori:
            if all(p in e for p in pezzi):
                return
        self.fail(f"nessun errore contiene {pezzi}: {errori}")

    def test_stack_buono_senza_errori(self):
        s = controlla.carica(self.scrivi(stack_buono()))
        self.assertEqual(s.errori, [])
        self.assertEqual(sorted(s.moduli), ["copie", "identita", "ingresso"])
        self.assertEqual(list(s.profili), ["centrale"])

    def test_manca_una_voce_obbligatoria(self):
        st = stack_buono()
        del st["moduli"]["copie"]["controllo"]
        self.assert_un_errore_con(self.errori(st), "moduli/copie/modulo.json", "manca 'controllo'")

    def test_id_diverso_dalla_cartella(self):
        st = stack_buono()
        st["moduli"]["copie"]["id"] = "backup"
        self.assert_un_errore_con(self.errori(st), "copie", "uguale al nome della cartella")

    def test_valore_non_ammesso(self):
        st = stack_buono()
        st["moduli"]["copie"]["tipo"] = "plugin"
        self.assert_un_errore_con(self.errori(st), "copie", "'tipo' deve essere uno tra")

    def test_vero_o_falso_al_posto_di_un_numero(self):
        st = stack_buono()
        st["moduli"]["copie"]["formato"] = True
        self.assert_un_errore_con(self.errori(st), "copie", "'formato'")

    def test_interfaccia_sconosciuta(self):
        st = stack_buono()
        st["moduli"]["copie"]["usa"] = ["telepatia"]
        self.assert_un_errore_con(self.errori(st), "copie", "'telepatia'", "non e' in moduli/interfacce.json")

    def test_un_modulo_non_puo_offrire_un_servizio_esterno(self):
        st = stack_buono()
        st["moduli"]["copie"]["offre"] = ["archivio-s3"]
        st["moduli"]["copie"]["usa"] = []
        self.assert_un_errore_con(self.errori(st), "copie", "interfaccia esterna")

    def test_richiede_un_modulo_che_non_esiste(self):
        st = stack_buono()
        st["moduli"]["identita"]["richiede"] = ["fantasma"]
        self.assert_un_errore_con(self.errori(st), "identita", "richiede 'fantasma'", "non esiste")

    def test_usa_una_interfaccia_che_nessuno_offre(self):
        st = stack_buono()
        st["moduli"]["copie"]["usa"] = ["archivio-s3", "posta"]
        self.assert_un_errore_con(self.errori(st), "copie", "usa 'posta'", "nessun modulo offre")

    def test_interfaccia_facoltativa_non_obbliga(self):
        # identita usa 'posta' solo se c'e': nessuno la offre e va bene lo stesso
        self.assertEqual(self.errori(stack_buono()), [])

    def test_dipendenze_in_giro(self):
        st = stack_buono()
        st["moduli"]["ingresso"]["richiede"] = ["identita"]
        errori = self.errori(st)
        self.assert_un_errore_con(errori, "dipendenze in giro", "identita", "ingresso")
        self.assertEqual(len([e for e in errori if "in giro" in e]), 1)

    def test_modulo_che_richiede_se_stesso(self):
        st = stack_buono()
        st["moduli"]["copie"]["richiede"] = ["copie"]
        self.assert_un_errore_con(self.errori(st), "copie", "richiede se stesso")

    def test_il_valore_di_un_segreto_viene_rifiutato(self):
        st = stack_buono()
        st["moduli"]["copie"]["segreti"] = ["COPIE_CHIAVE", "s3cr3t-vero!"]
        errori = self.errori(st)
        self.assert_un_errore_con(errori, "copie", "solo il NOME del segreto")
        self.assertEqual(len([e for e in errori if "NOME del segreto" in e]), 1)

    def test_porta_fuori_misura_e_sottodominio_sbagliato(self):
        st = stack_buono()
        st["moduli"]["ingresso"]["indirizzi"] = [
            {"tipo": "porta", "valore": 70000, "accesso": "pubblico"},
            {"tipo": "sottodominio", "valore": "Admin.takit.org", "accesso": "login"},
            {"tipo": "porta", "valore": 80, "accesso": "tutti"},
        ]
        errori = self.errori(st)
        self.assert_un_errore_con(errori, "indirizzo 1", "tra 1 e 65535")
        self.assert_un_errore_con(errori, "indirizzo 2", "sottodominio")
        self.assert_un_errore_con(errori, "indirizzo 3", "'accesso'")

    def test_dato_senza_spiegazione(self):
        st = stack_buono()
        st["moduli"]["identita"]["dati"] = [{"nome": "database", "tipo": "database"}]
        self.assert_un_errore_con(self.errori(st), "identita", "dato 1", "cosa si perde")

    def test_controllo_senza_bersaglio(self):
        st = stack_buono()
        st["moduli"]["ingresso"]["controllo"] = {"tipo": "tcp"}
        self.assert_un_errore_con(self.errori(st), "ingresso", "controllo.bersaglio")

    def test_profilo_con_un_modulo_che_non_esiste(self):
        st = stack_buono()
        st["profili"]["centrale"]["moduli"].append("fantasma")
        self.assert_un_errore_con(self.errori(st), "profili/centrale.json", "'fantasma' non esiste")

    def test_profilo_senza_un_modulo_richiesto(self):
        st = stack_buono()
        st["profili"]["centrale"]["moduli"] = ["identita", "copie"]
        errori = self.errori(st)
        self.assert_un_errore_con(errori, "centrale", "'identita' richiede 'ingresso'")
        self.assert_un_errore_con(errori, "centrale", "'identita' usa 'https'")

    def test_profilo_senza_il_servizio_esterno(self):
        st = stack_buono()
        st["profili"]["centrale"]["esterni"] = []
        self.assert_un_errore_con(self.errori(st), "centrale", "'copie' usa il servizio esterno 'archivio-s3'")

    def test_profilo_con_un_esterno_che_non_lo_e(self):
        st = stack_buono()
        st["profili"]["centrale"]["esterni"] = ["archivio-s3", "https"]
        self.assert_un_errore_con(self.errori(st), "centrale", "'https' non e' un'interfaccia esterna")

    def test_stesso_indirizzo_usato_da_due_moduli(self):
        st = stack_buono()
        st["moduli"]["identita"]["indirizzi"] = [{"tipo": "porta", "valore": 443, "accesso": "login"}]
        self.assert_un_errore_con(self.errori(st), "centrale", "porta '443'", "'ingresso'", "'identita'")

    def test_nome_del_profilo_diverso_dal_file(self):
        st = stack_buono()
        st["profili"]["centrale"]["id"] = "altro"
        self.assert_un_errore_con(self.errori(st), "profili/centrale.json", "uguale al nome del file")

    def test_json_rovinato_non_ferma_il_controllo(self):
        st = stack_buono()
        radice = self.scrivi(st, grezzi={"moduli/rotto/modulo.json": "{ non e' json",
                                         "profili/rotto.json": "[1, 2"})
        errori = controlla.carica(radice).errori
        self.assert_un_errore_con(errori, "moduli/rotto/modulo.json", "non si legge")
        self.assert_un_errore_con(errori, "profili/rotto.json", "non si legge")

    def test_interfaccia_scritta_due_volte(self):
        doppie = copy.deepcopy(INTERFACCE)
        doppie["interfacce"].append({"id": "https", "nome": "Di nuovo", "descrizione": "Doppia."})
        self.assert_un_errore_con(self.errori(stack_buono(), interfacce=doppie), "'https'", "due volte")

    def test_avvisi_licenza_e_modulo_fuori_dai_profili(self):
        st = stack_buono()
        st["moduli"]["identita"]["origine"]["licenza"] = "da verificare"
        st["moduli"]["solitario"] = modulo("solitario")
        s = controlla.carica(self.scrivi(st))
        self.assertEqual(s.errori, [])
        self.assertIn("identita: licenza da verificare", s.avvisi)
        self.assertIn("solitario: non e' in nessun profilo", s.avvisi)

    def test_quadro_dice_chi_offre_e_chi_usa(self):
        testo = controlla.quadro(controlla.carica(self.scrivi(stack_buono())))
        self.assertIn("| HTTPS (`https`) | Pubblica una pagina. | ingresso | identita |", testo)
        self.assertIn("| Posta (`posta`) | Email. | nessuno | identita (se c'è) |", testo)
        self.assertIn("| Archivio (`archivio-s3`) | Fuori dal server. | servizio esterno | copie |", testo)

    def test_comando_esce_con_errore_e_lo_dice(self):
        st = stack_buono()
        st["moduli"]["copie"]["tipo"] = "plugin"
        uscita = io.StringIO()
        with redirect_stdout(uscita):
            codice = controlla.main(["--radice", self.scrivi(st)])
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE", uscita.getvalue())

    def test_verifica_quadro_si_accorge_se_e_vecchio(self):
        radice = self.scrivi(stack_buono())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(controlla.main(["--radice", radice, "--verifica-quadro"]), 1)
            self.assertEqual(controlla.main(["--radice", radice, "--scrivi-quadro"]), 0)
            self.assertEqual(controlla.main(["--radice", radice, "--verifica-quadro"]), 0)
            with open(os.path.join(radice, "moduli", "copie", "modulo.json"), encoding="utf-8") as f:
                dati = json.load(f)
            dati["descrizione"] = "Fa un'altra cosa."
            with open(os.path.join(radice, "moduli", "copie", "modulo.json"), "w", encoding="utf-8") as f:
                json.dump(dati, f)
            self.assertEqual(controlla.main(["--radice", radice, "--verifica-quadro"]), 1)


class RepositoryVero(unittest.TestCase):
    """Le schede e i profili veri di questo repository."""

    @classmethod
    def setUpClass(cls):
        cls.stack = controlla.carica(RADICE)

    def test_nessun_errore(self):
        self.assertEqual(self.stack.errori, [])

    def test_i_due_profili_ci_sono(self):
        self.assertEqual(sorted(self.stack.profili), ["campo", "centrale"])

    def test_il_nodo_da_campo_non_dipende_da_internet(self):
        self.assertEqual(self.stack.profili["campo"]["esterni"], [])

    def test_il_centrale_copre_quello_che_c_e_oggi(self):
        # ogni modulo che oggi esiste (infra-TAK, takit, esterno) sta nel profilo centrale,
        # tranne il video, lasciato fuori di proposito (vedi domande aperte del profilo)
        oggi = {mid for mid, m in self.stack.moduli.items() if m["oggi"]["fornitore"] != "nessuno"}
        self.assertEqual(oggi - set(self.stack.profili["centrale"]["moduli"]), {"video"})

    def test_il_quadro_e_aggiornato(self):
        with open(os.path.join(RADICE, "docs", "quadro.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), controlla.quadro(self.stack),
                             "lancia: python3 strumenti/controlla.py --scrivi-quadro")


if __name__ == "__main__":
    unittest.main()
