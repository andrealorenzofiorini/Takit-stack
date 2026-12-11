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
import unittest
from contextlib import redirect_stdout

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
import controlla  # noqa: E402

from finto import INTERFACCE, scrivi_repository, stack_buono, modulo  # noqa: E402


class ConRepositoryFinto(unittest.TestCase):
    def scrivi(self, stack, interfacce=None, grezzi=None):
        return scrivi_repository(self, stack, interfacce, grezzi)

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

    def test_la_voce_oggi_non_serve_piu_e_una_scheda_di_prima_che_ce_l_ha_va_bene(self):
        """(10/12/2026) "oggi" diceva chi faceva quel lavoro sul server da cui lo stack e' nato (infra-TAK, takit...): in
        un prodotto per tutti non ha senso. Le schede non ce l'hanno piu'; un'estensione scritta prima puo' averla ancora."""
        s = controlla.carica(self.scrivi(stack_buono()))
        self.assertTrue(all("oggi" not in m for m in s.moduli.values()))
        st = stack_buono()
        st["moduli"]["copie"]["oggi"] = {"fornitore": "infra-TAK", "nota": "Scritta prima del 10/12/2026."}
        s = controlla.carica(self.scrivi(st))
        self.assertEqual(s.errori, [])
        self.assertEqual([a for a in s.avvisi if "oggi" in a], [])
        self.assertNotIn("Oggi lo fornisce", controlla.quadro(s))
        self.assertIn("| Modulo | Cosa fa | Viene da | Stato nello stack |", controlla.quadro(s))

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

    def con_servizi_di_sistema(self, formato=8, **servizi):
        st = stack_buono()
        st["moduli"]["copie"].update(formato=formato, servizi=dict({"sistema": ["copie.service", "copie.path"],
                                                                    "prepara": "servizi/installa.sh",
                                                                    "togli": "servizi/togli.sh"}, **servizi))
        grezzi = {"moduli/copie/servizi/installa.sh": "#!/bin/sh\n", "moduli/copie/servizi/togli.sh": "#!/bin/sh\n"}
        return st, grezzi

    def test_formato_8_servizi_di_sistema(self):
        st, grezzi = self.con_servizi_di_sistema()
        self.assertEqual(self.errori(st, grezzi=grezzi), [])

    def test_servizi_di_sistema_vogliono_chi_installa_e_chi_toglie(self):
        st, grezzi = self.con_servizi_di_sistema()
        del st["moduli"]["copie"]["servizi"]["togli"]
        self.assert_un_errore_con(self.errori(st, grezzi=grezzi), "copie", "'servizi.togli'")

    def test_servizi_di_sistema_non_sono_di_docker(self):
        st, grezzi = self.con_servizi_di_sistema(file="servizi/compose.yaml")
        self.assert_un_errore_con(self.errori(st, grezzi=grezzi), "copie", "non ha ne' 'file'")

    def test_servizi_di_sistema_nomi_delle_unita(self):
        for unita in ([], ["Copie.service"], ["copie"], ["../x.service"], ["a.service", "a.service"],
                      [f"u{i}.service" for i in range(7)], "copie.service"):
            st, grezzi = self.con_servizi_di_sistema(sistema=unita)
            self.assert_un_errore_con(self.errori(st, grezzi=grezzi), "copie", "'servizi.sistema'")

    def test_servizi_di_sistema_solo_dal_formato_8(self):
        st, grezzi = self.con_servizi_di_sistema(formato=7)
        self.assert_un_errore_con(self.errori(st, grezzi=grezzi), "copie", "dal formato 8")

    def test_formato_12_registri(self):
        """I file di registro di un modulo, dentro la cartella dei suoi dati: li legge "Mostra solo gli errori"."""
        st, grezzi = self.con_servizi_di_sistema(formato=12, registri=["logs/*.log", "programma/registro-?.txt"])
        self.assertEqual(self.errori(st, grezzi=grezzi), [])
        for sbagliati in (["/var/log/syslog"], ["../fuori.log"], ["logs/../../x.log"], [], ["a.log", "a.log"], "logs/*.log",
                          ["x.log"] * 11):
            st, grezzi = self.con_servizi_di_sistema(formato=12, registri=sbagliati)
            self.assert_un_errore_con(self.errori(st, grezzi=grezzi), "copie", "'servizi.registri' (dal formato 12)")
        st, grezzi = self.con_servizi_di_sistema(formato=11, registri=["logs/*.log"])
        self.assert_un_errore_con(self.errori(st, grezzi=grezzi), "copie", "'servizi' con 'sistema'")
        # anche nei servizi di Docker, e solo dal formato 12
        st = stack_buono()
        st["moduli"]["copie"].update(formato=11, servizi={"file": "servizi/compose.yaml", "registri": ["logs/*.log"]})
        self.assert_un_errore_con(self.errori(st, grezzi={"moduli/copie/servizi/compose.yaml": "services: {}\n"}), "copie",
                                  "('registri' c'e' dal formato 12)")
        st["moduli"]["copie"]["formato"] = 12
        self.assertEqual(self.errori(st, grezzi={"moduli/copie/servizi/compose.yaml": "services: {}\n"}), [])

    def con_un_elenco(self, formato=8, **voce):
        """Formato 8: un sottodominio per ogni voce di un elenco che il modulo installato tiene aggiornato."""
        st, grezzi = self.con_servizi_di_sistema(formato=formato)
        st["moduli"]["copie"]["indirizzi"] = [dict({"tipo": "sottodomini", "valore": "radio-*", "accesso": "login-amministratori",
                                                    "elenco": "pagine.json"}, **voce)]
        return st, grezzi

    def test_formato_8_sottodomini_di_un_elenco(self):
        st, grezzi = self.con_un_elenco()
        self.assertEqual(self.errori(st, grezzi=grezzi), [])
        st, grezzi = self.con_un_elenco(accesso="login")
        self.assertEqual(self.errori(st, grezzi=grezzi), [])

    def test_sottodomini_di_un_elenco_scritti_male(self):
        for voce, pezzo in (({"valore": "radio"}, "con un asterisco"), ({"valore": "radio*"}, "con un asterisco"),
                            ({"valore": "Radio-*"}, "con un asterisco"), ({"valore": "*"}, "con un asterisco"),
                            ({"accesso": "pubblico"}, "dietro al login"), ({"accesso": "certificato"}, "dietro al login"),
                            ({"elenco": "../pagine.json"}, "'elenco'"), ({"elenco": "pagine.txt"}, "'elenco'"),
                            ({"elenco": None}, "'elenco'"), ({"porta_locale": 19400}, "porta_locale"),
                            ({"aperti": ["/x"]}, "aperti")):
            with self.subTest(voce=voce):
                st, grezzi = self.con_un_elenco(**voce)
                self.assert_un_errore_con(self.errori(st, grezzi=grezzi), "copie", pezzo)

    def test_sottodomini_di_un_elenco_solo_dal_formato_8_e_con_i_servizi(self):
        st, grezzi = self.con_un_elenco(formato=7)
        self.assert_un_errore_con(self.errori(st, grezzi=grezzi), "copie", "'sottodomini' c'e' dal formato 8")
        st, grezzi = self.con_un_elenco()
        del st["moduli"]["copie"]["servizi"]
        self.assert_un_errore_con(self.errori(st, grezzi=grezzi), "copie", "servono i suoi 'servizi'")

    def test_sottodomini_di_un_elenco_che_potrebbero_coincidere_con_altri(self):
        st, grezzi = self.con_un_elenco()
        st["moduli"]["identita"]["indirizzi"] = [{"tipo": "sottodominio", "valore": "radio-casa", "accesso": "pubblico"}]
        self.assert_un_errore_con(self.errori(st, grezzi=grezzi), "'radio-casa' di 'identita'", "'radio-*'")
        # "radio" da solo non puo' coincidere con radio-NOME: va bene
        st["moduli"]["identita"]["indirizzi"] = [{"tipo": "sottodominio", "valore": "radio", "accesso": "pubblico"}]
        self.assertEqual(self.errori(st, grezzi=grezzi), [])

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

    def test_un_interfaccia_usata_da_fuori_non_e_una_nota(self):
        """(21/11) L'arruolamento lo usano i telefoni, la federazione gli altri server TAK: che nessun modulo dello stack
        le usi e' normale, e non va detto. Le altre interfacce senza nessuno che le usa restano tra le note."""
        import copy
        interfacce = copy.deepcopy(INTERFACCE)
        interfacce["interfacce"] += [{"id": "federa", "nome": "Federazione", "descrizione": "Con altri server.", "usata_da_fuori": True},
                                     {"id": "video", "nome": "Video", "descrizione": "Flussi video."}]
        st = stack_buono()
        st["moduli"]["identita"]["offre"] = ["ldap", "federa", "video"]
        s = controlla.carica(self.scrivi(st, interfacce=interfacce))
        self.assertEqual(s.errori, [])
        self.assertNotIn("interfaccia 'federa': nessun modulo la usa ancora", s.avvisi)
        self.assertIn("interfaccia 'video': nessun modulo la usa ancora", s.avvisi)
        self.assertIn("| Federazione (`federa`) | Con altri server. | identita | fuori dallo stack |", controlla.quadro(s))
        interfacce["interfacce"][-2]["usata_da_fuori"] = "si"
        self.assertIn("nell'interfaccia 'federa' 'usata_da_fuori' deve essere true o false",
                      " ".join(controlla.carica(self.scrivi(st, interfacce=interfacce)).errori))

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

    def test_schede_profili_e_pagina_non_parlano_del_server_da_cui_lo_stack_e_nato(self):
        """(10/12/2026, Andrea: "dentro ci sono continui raffronti e rimandi con infra tak, che non hanno senso su una
        release pubblica"). Quello che la console mostra di un modulo (scheda, dettagli tecnici) e di un profilo viene da
        questi file: non nominano infra-TAK, la console di prima, ne' le persone e le date delle decisioni."""
        import glob
        import re
        vietate = re.compile(r"infra-?tak|takit-admin|guard dog|andrea|deciso con|sul server takit|server in funzione", re.I)
        for percorso in sorted(glob.glob(os.path.join(RADICE, "moduli", "*", "modulo.json"))
                               + glob.glob(os.path.join(RADICE, "profili", "*.json"))
                               + [os.path.join(RADICE, "docs", "quadro.md")]):
            with open(percorso, encoding="utf-8") as f:
                for numero, riga in enumerate(f, 1):
                    # gli indirizzi dei progetti su GitHub restano: dicono da dove viene un programma
                    pulita = re.sub(r"andrealorenzofiorini/[A-Za-z0-9_.-]+", "", riga)
                    self.assertIsNone(vietate.search(pulita), f"{os.path.relpath(percorso, RADICE)}:{numero}: {riga.strip()[:160]}")
        for mid, m in self.stack.moduli.items():
            self.assertNotIn("oggi", m, mid)
        # la pagina: la riga "Oggi" dei dettagli tecnici non c'e' piu' (le note di chi l'ha scritta, nei commenti, restano)
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        self.assertIsNone(re.search(r"infra-?tak|Oggi lo fa|m\.oggi", pagina, re.I))
        self.assertIn('vt("Da dove viene",', pagina)                    # la provenienza e la licenza restano

    def test_il_nodo_da_campo_non_dipende_da_internet(self):
        self.assertEqual(self.stack.profili["campo"]["esterni"], [])

    def test_il_centrale_copre_i_moduli_che_fanno_un_server(self):
        # i moduli con un programma di altri dentro (login, TAK Server, portale...) stanno nel profilo centrale, tranne
        # il video, lasciato fuori di proposito (vedi domande aperte del profilo)
        di_altri = {mid for mid, m in self.stack.moduli.items() if m["origine"]["uso"].endswith("-ufficiale")}
        self.assertEqual(di_altri - set(self.stack.profili["centrale"]["moduli"]), {"video"})
        self.assertNotIn("mappa-web", self.stack.moduli)                # CloudTAK: tolto dallo stack (Andrea, 24/11/2026)

    def test_il_quadro_e_aggiornato(self):
        with open(os.path.join(RADICE, "docs", "quadro.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), controlla.quadro(self.stack),
                             "lancia: python3 strumenti/controlla.py --scrivi-quadro")


if __name__ == "__main__":
    unittest.main()
