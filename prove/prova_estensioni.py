#!/usr/bin/env python3
"""Prove dell'espandibilita': estensioni, profili che ne estendono altri, modulo nuovo, piano.

    python3 -m unittest discover -s prove -p "prova_*.py" -v

La domanda a cui rispondono: si puo' aggiungere un modulo senza toccare takit-stack?
"""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
import controlla  # noqa: E402
import nuovo_modulo  # noqa: E402
import piano  # noqa: E402

from finto import (cartella_temporanea, modulo, profilo, scrivi_estensione,  # noqa: E402
                   scrivi_repository, stack_buono)

ESEMPIO = os.path.join(RADICE, "esempi", "estensione-di-esempio")
INTERFACCIA_NUOVA = {"formato": 1, "interfacce": [
    {"id": "meteo-dati", "nome": "Meteo", "descrizione": "Previsioni per zona."}]}


def estensione_buona():
    """Un modulo nuovo, con un'interfaccia nuova e un profilo che estende quello di base."""
    return {
        "moduli": {"meteo": modulo("meteo", richiede=["ingresso"], offre=["meteo-dati"], usa=["https"],
                                   indirizzi=[{"tipo": "sottodominio", "valore": "meteo", "accesso": "login"}],
                                   segreti=["METEO_CHIAVE"])},
        "profili": {"centrale-meteo": profilo("centrale-meteo", ["meteo"], estende="centrale")},
    }


class Estensioni(unittest.TestCase):
    def carica(self, base=None, estensioni=()):
        radice = scrivi_repository(self, base or stack_buono())
        cartelle = [scrivi_estensione(self, nome, stack, interfacce) for nome, stack, interfacce in estensioni]
        return controlla.carica(radice, cartelle)

    def assert_un_errore_con(self, errori, *pezzi):
        self.assertTrue(errori, "doveva esserci un errore")
        for e in errori:
            if all(p in e for p in pezzi):
                return
        self.fail(f"nessun errore contiene {pezzi}: {errori}")

    def test_un_modulo_nuovo_entra_senza_toccare_la_base(self):
        s = self.carica(estensioni=[("mia", estensione_buona(), INTERFACCIA_NUOVA)])
        self.assertEqual(s.errori, [])
        self.assertIn("meteo", s.moduli)
        self.assertEqual(s.estensione_di["meteo"], "mia")
        self.assertEqual(s.estensione_di["ingresso"], "")
        self.assertIn("meteo-dati", s.interfacce)
        self.assertEqual(s.effettivi["centrale-meteo"],
                         (["ingresso", "identita", "copie", "meteo"], ["archivio-s3"]))
        # il profilo di base resta com'era
        self.assertEqual(s.effettivi["centrale"][0], ["ingresso", "identita", "copie"])

    def test_la_base_da_sola_non_vede_l_estensione(self):
        s = self.carica()
        self.assertNotIn("meteo", s.moduli)
        self.assertEqual(list(s.profili), ["centrale"])

    def test_due_estensioni_insieme(self):
        seconda = {"moduli": {"droni": modulo("droni", richiede=["meteo"], usa=["meteo-dati"])}, "profili": {}}
        s = self.carica(estensioni=[("mia", estensione_buona(), INTERFACCIA_NUOVA), ("altra", seconda, None)])
        self.assertEqual(s.errori, [])
        self.assertEqual(s.estensione_di["droni"], "altra")

    def test_un_estensione_non_puo_ridefinire_un_interfaccia(self):
        doppia = {"formato": 1, "interfacce": [{"id": "https", "nome": "Mia", "descrizione": "Diversa."}]}
        s = self.carica(estensioni=[("mia", estensione_buona(), doppia)])
        self.assert_un_errore_con(s.errori, "[mia]", "'https' esiste gia'", "non puo' ridefinirla")

    def test_un_estensione_non_puo_sostituire_un_modulo(self):
        est = {"moduli": {"identita": modulo("identita")}, "profili": {}}
        s = self.carica(estensioni=[("mia", est, None)])
        self.assert_un_errore_con(s.errori, "[mia] moduli/identita/modulo.json", "esiste gia'")
        self.assertEqual(s.estensione_di["identita"], "")  # resta quello di base

    def test_un_estensione_non_puo_sostituire_un_profilo(self):
        est = {"moduli": {}, "profili": {"centrale": profilo("centrale", [])}}
        s = self.carica(estensioni=[("mia", est, None)])
        self.assert_un_errore_con(s.errori, "[mia] profili/centrale.json", "esiste gia'")

    def test_errore_di_un_estensione_dice_da_dove_viene(self):
        est = estensione_buona()
        est["moduli"]["meteo"]["usa"] = ["https", "posta"]  # nessuno offre la posta
        s = self.carica(estensioni=[("mia", est, INTERFACCIA_NUOVA)])
        self.assert_un_errore_con(s.errori, "[mia] moduli/meteo/modulo.json", "usa 'posta'")

    def test_estensione_che_non_c_e_vuota_o_con_lo_stesso_nome(self):
        radice = scrivi_repository(self, stack_buono())
        vuota = os.path.join(cartella_temporanea(self), "vuota")
        os.makedirs(vuota)
        una = scrivi_estensione(self, "mia", estensione_buona(), INTERFACCIA_NUOVA)
        altra = scrivi_estensione(self, "mia", {"moduli": {"droni": modulo("droni")}, "profili": {}})
        errori = controlla.carica(radice, ["/non/esiste", vuota, una, altra]).errori
        self.assert_un_errore_con(errori, "/non/esiste", "la cartella non esiste")
        self.assert_un_errore_con(errori, "vuota", "non contiene moduli ne' profili")
        self.assert_un_errore_con(errori, "stesso nome (mia)")

    def test_profilo_che_estende_uno_che_non_esiste(self):
        est = estensione_buona()
        est["profili"]["centrale-meteo"]["estende"] = "fantasma"
        s = self.carica(estensioni=[("mia", est, INTERFACCIA_NUOVA)])
        self.assert_un_errore_con(s.errori, "[mia] profili/centrale-meteo.json", "estende 'fantasma'", "non esiste")
        self.assertNotIn("centrale-meteo", s.effettivi)

    def test_profili_che_si_estendono_in_giro(self):
        base = stack_buono()
        base["profili"]["alfa"] = profilo("alfa", [], estende="beta")
        base["profili"]["beta"] = profilo("beta", [], estende="alfa")
        base["profili"]["gamma"] = profilo("gamma", [], estende="alfa")
        s = self.carica(base)
        in_giro = [e for e in s.errori if "si estendono in giro" in e]
        self.assertEqual(len(in_giro), 1, s.errori)
        self.assertIn("alfa -> beta -> alfa", in_giro[0])
        self.assertEqual(sorted(s.effettivi), ["centrale"])  # alfa, beta e chi li estende restano fuori

    def test_profilo_che_estende_se_stesso(self):
        base = stack_buono()
        base["profili"]["centrale"]["estende"] = "centrale"
        self.assert_un_errore_con(self.carica(base).errori, "centrale", "estende se stesso")

    def test_catena_di_tre_profili(self):
        base = stack_buono()
        base["moduli"]["uno"] = modulo("uno")
        base["moduli"]["due"] = modulo("due")
        base["profili"]["medio"] = profilo("medio", ["uno"], estende="centrale")
        base["profili"]["largo"] = profilo("largo", ["due", "uno"], estende="medio")
        s = self.carica(base)
        self.assertEqual(s.errori, [])
        self.assertEqual(s.effettivi["largo"][0], ["ingresso", "identita", "copie", "uno", "due"])

    def test_il_profilo_esteso_deve_restare_chiuso(self):
        est = estensione_buona()
        est["moduli"]["meteo"]["richiede"] = ["ingresso", "radar"]
        est["moduli"]["radar"] = modulo("radar")
        s = self.carica(estensioni=[("mia", est, INTERFACCIA_NUOVA)])
        self.assert_un_errore_con(s.errori, "centrale-meteo", "'meteo' richiede 'radar'", "non e' nel profilo")

    def test_indirizzo_gia_usato_da_un_modulo_di_base(self):
        est = estensione_buona()
        est["moduli"]["meteo"]["indirizzi"] = [{"tipo": "porta", "valore": 443, "accesso": "login"}]
        s = self.carica(estensioni=[("mia", est, INTERFACCIA_NUOVA)])
        self.assert_un_errore_con(s.errori, "centrale-meteo", "porta '443'", "'ingresso'", "'meteo'")

    def test_voci_libere_e_voci_sconosciute(self):
        base = stack_buono()
        base["moduli"]["copie"]["x-appunti"] = {"qualsiasi": "cosa"}
        base["moduli"]["copie"]["usa_se_presnte"] = ["posta"]  # errore di battitura
        base["profili"]["centrale"]["domande_aprte"] = ["?"]   # errore di battitura
        s = self.carica(base)
        self.assertEqual(s.errori, [])
        self.assertFalse([a for a in s.avvisi if "x-appunti" in a])
        self.assertTrue([a for a in s.avvisi if "copie" in a and "'usa_se_presnte'" in a and "ignorata" in a])
        self.assertTrue([a for a in s.avvisi if "centrale.json" in a and "'domande_aprte'" in a])

    def test_il_quadro_segna_i_moduli_delle_estensioni(self):
        s = self.carica(estensioni=[("mia", estensione_buona(), INTERFACCIA_NUOVA)])
        testo = controlla.quadro(s)
        self.assertIn("| Meteo (`meteo`) — estensione mia |", testo)
        self.assertIn("Estende `centrale` e aggiunge: meteo.", testo)
        self.assertIn("Moduli: ingresso, identita, copie, meteo.", testo)

    def test_il_quadro_del_repository_non_si_scrive_con_un_estensione(self):
        radice = scrivi_repository(self, stack_buono())
        est = scrivi_estensione(self, "mia", estensione_buona(), INTERFACCIA_NUOVA)
        uscita = io.StringIO()
        with redirect_stdout(uscita):
            self.assertEqual(controlla.main(["--radice", radice, "--estensione", est, "--scrivi-quadro"]), 1)
            self.assertEqual(controlla.main(["--radice", radice, "--estensione", est]), 0)
        self.assertFalse(os.path.exists(os.path.join(radice, "docs", "quadro.md")))
        self.assertIn("4 moduli, 5 interfacce, 2 profili, 1 estensione.", uscita.getvalue())


class ModuloNuovo(unittest.TestCase):
    def test_la_scheda_creata_passa_il_controllo(self):
        radice = scrivi_repository(self, stack_buono())
        percorso = nuovo_modulo.crea("droni", "Droni", "servizio", radice)
        self.assertEqual(percorso, os.path.join(radice, "moduli", "droni", "modulo.json"))
        s = controlla.carica(radice)
        self.assertEqual(s.errori, [])
        self.assertEqual(s.moduli["droni"]["nome"], "Droni")
        self.assertIn("droni: non e' in nessun profilo", s.avvisi)

    def test_nasce_in_un_estensione_che_ancora_non_esiste(self):
        radice = scrivi_repository(self, stack_buono())
        est = os.path.join(cartella_temporanea(self), "mia-estensione")
        nuovo_modulo.crea("droni", "Droni", "strumento", est)
        s = controlla.carica(radice, [est])
        self.assertEqual(s.errori, [])
        self.assertEqual(s.estensione_di["droni"], "mia-estensione")
        self.assertFalse(os.path.exists(os.path.join(radice, "moduli", "droni")))

    def test_nome_sbagliato_tipo_sbagliato_o_modulo_che_esiste(self):
        radice = scrivi_repository(self, stack_buono())
        for mid, nome, tipo in (("Droni!", "Droni", "servizio"), ("d", "Droni", "servizio"),
                                ("droni", "  ", "servizio"), ("droni", "Droni", "plugin"),
                                ("copie", "Copie", "servizio")):
            with self.assertRaises(ValueError, msg=(mid, nome, tipo)):
                nuovo_modulo.crea(mid, nome, tipo, radice)
        self.assertEqual(sorted(os.listdir(os.path.join(radice, "moduli"))),
                         ["copie", "identita", "ingresso", "interfacce.json"])

    def test_il_comando_dice_cosa_fare_dopo(self):
        est = os.path.join(cartella_temporanea(self), "mia")
        uscita = io.StringIO()
        with redirect_stdout(uscita):
            self.assertEqual(nuovo_modulo.main(["droni", "--nome", "Droni", "--in", est]), 0)
            self.assertEqual(nuovo_modulo.main(["droni", "--nome", "Droni", "--in", est]), 1)
        testo = uscita.getvalue()
        self.assertIn(f"--estensione {est}", testo)
        self.assertIn("ERRORE", testo)
        with open(os.path.join(est, "moduli", "droni", "modulo.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["id"], "droni")


class Piano(unittest.TestCase):
    def test_ogni_modulo_parte_dopo_quelli_che_richiede(self):
        moduli = {
            "a": modulo("a", richiede=["c"]),
            "b": modulo("b"),
            "c": modulo("c", richiede=["b"]),
            "d": modulo("d", richiede=["fuori"]),  # 'fuori' non e' nel profilo: non blocca l'ordine
        }
        self.assertEqual(piano.ordine(["a", "b", "c", "d"], moduli), ["b", "c", "a", "d"])
        self.assertEqual(piano.ordine(["d", "b"], moduli), ["d", "b"])  # a parita', l'ordine del profilo

    def test_piano_di_un_profilo_finto(self):
        base = stack_buono()
        base["moduli"]["identita"]["segreti"] = ["IDENTITA_PASSWORD"]
        base["moduli"]["identita"]["dati"] = [{"nome": "database", "tipo": "database", "nota": "Gli utenti."}]
        base["moduli"]["ingresso"]["controllo"] = {"tipo": "tcp", "bersaglio": "443"}
        s = controlla.carica(scrivi_repository(self, base))
        pl = piano.piano(s, "centrale")
        self.assertEqual([v["modulo"] for v in pl["ordine"]], ["ingresso", "identita", "copie"])
        self.assertEqual(pl["porte"], [{"valore": 443, "modulo": "ingresso", "accesso": "pubblico"}])
        self.assertEqual(pl["segreti"], [{"nome": "IDENTITA_PASSWORD", "modulo": "identita"}])
        self.assertEqual(pl["dati"][0]["modulo"], "identita")
        self.assertEqual(pl["controlli"], [{"modulo": "ingresso", "tipo": "tcp", "bersaglio": "443"}])
        self.assertEqual(pl["esterni"], [{"interfaccia": "archivio-s3", "nome": "Archivio", "usato_da": ["copie"]}])
        # identita userebbe la posta se ci fosse: nel profilo non c'e'
        self.assertEqual(pl["funzioni_spente"], [{"modulo": "identita", "interfaccia": "posta", "nome": "Posta"}])
        self.assertEqual(pl["non_pronti"], ["ingresso", "identita", "copie"])
        testo = piano.testo(pl)
        self.assertIn("  1. ingresso: Ingresso [servizio, previsto]", testo)
        self.assertIn("! Non si puo' ancora accendere: 3 moduli non sono pronti", testo)

    def test_profilo_che_non_esiste(self):
        radice = scrivi_repository(self, stack_buono())
        uscita = io.StringIO()
        with redirect_stdout(uscita):
            self.assertEqual(piano.main(["fantasma", "--radice", radice]), 1)
            self.assertEqual(piano.main(["centrale", "--radice", radice]), 0)
        self.assertIn("il profilo 'fantasma' non esiste. Ci sono: centrale.", uscita.getvalue())

    def test_tutti_pronti(self):
        base = stack_buono()
        for m in base["moduli"].values():
            m["stato"] = "pronto"
        pl = piano.piano(controlla.carica(scrivi_repository(self, base)), "centrale")
        self.assertEqual(pl["non_pronti"], [])
        self.assertIn("✔ Tutti i moduli sono pronti.", piano.testo(pl))


class RepositoryVero(unittest.TestCase):
    """Lo stack vero insieme all'estensione di esempio."""

    @classmethod
    def setUpClass(cls):
        cls.base = controlla.carica(RADICE)
        cls.con_esempio = controlla.carica(RADICE, [ESEMPIO])

    def test_l_estensione_di_esempio_sta_insieme_allo_stack(self):
        self.assertEqual(self.con_esempio.errori, [])
        self.assertEqual(self.con_esempio.estensione_di["meteo-esempio"], "estensione-di-esempio")
        self.assertFalse([a for a in self.con_esempio.avvisi if "x-nota" in a])

    def test_l_esempio_non_entra_nello_stack_vero(self):
        self.assertNotIn("meteo-esempio", self.base.moduli)
        self.assertNotIn("meteo-dati", self.base.interfacce)
        self.assertNotIn("centrale-con-meteo", self.base.profili)

    def test_il_profilo_di_esempio_ha_tutto_il_centrale_piu_il_modulo(self):
        centrale = self.base.effettivi["centrale"][0]
        self.assertEqual(self.con_esempio.effettivi["centrale-con-meteo"][0], centrale + ["meteo-esempio"])

    def test_ordine_di_accensione_dei_profili_veri(self):
        for pid in ("centrale", "campo", "centrale-con-meteo"):
            pl = piano.piano(self.con_esempio, pid)
            visti = []
            nel_profilo = [v["modulo"] for v in pl["ordine"]]
            for mid in nel_profilo:
                for dip in self.con_esempio.moduli[mid]["richiede"]:
                    self.assertIn(dip, visti, f"{pid}: {mid} parte prima di {dip}")
                visti.append(mid)
            self.assertEqual(sorted(nel_profilo), sorted(self.con_esempio.effettivi[pid][0]))

    def test_piano_del_centrale(self):
        pl = piano.piano(self.base, "centrale")
        self.assertEqual([v["valore"] for v in pl["sottodomini"]],
                         ["admin", "aprs", "authentik", "flussi", "icaro", "mcp", "meshtastic", "meshtastic-*",
                          "revisione", "takportal", "takserver"])
        self.assertIn({"nome": "TAK_CERT_PASSWORD", "modulo": "nucleo-tak"}, pl["segreti"])
        self.assertEqual(sorted(v["interfaccia"] for v in pl["esterni"]), ["archivio-s3", "smtp-esterno"])
        self.assertEqual(pl["funzioni_spente"], [])  # sul centrale la posta c'e': niente resta spento

    def test_piano_del_nodo_da_campo(self):
        pl = piano.piano(self.base, "campo")
        self.assertEqual(pl["esterni"], [])
        self.assertIn("nessuno: questo profilo non dipende da internet", piano.testo(pl))
        self.assertEqual(sorted((v["modulo"], v["interfaccia"]) for v in pl["funzioni_spente"]),
                         [("identita", "posta"), ("rete-radio", "posta")])

    def test_il_modulo_di_esempio_compare_nel_piano(self):
        pl = piano.piano(self.con_esempio, "centrale-con-meteo")
        self.assertEqual(pl["ordine"][-1]["modulo"], "meteo-esempio")
        self.assertEqual(pl["ordine"][-1]["estensione"], "estensione-di-esempio")
        self.assertIn({"valore": "meteo", "modulo": "meteo-esempio", "accesso": "login"}, pl["sottodomini"])
        self.assertIn({"nome": "METEO_CHIAVE_FORNITORE", "modulo": "meteo-esempio"}, pl["segreti"])


if __name__ == "__main__":
    unittest.main()
