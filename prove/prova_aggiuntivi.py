#!/usr/bin/env python3
"""Prove delle tre famiglie di moduli: quello che fa parte dello stack ("sistema"), i moduli necessari e
quelli aggiuntivi, che si installano su richiesta e si possono togliere.

    python3 -m unittest discover -s prove -p "prova_*.py" -v

Chi e' aggiuntivo lo dice il profilo (voce "aggiuntivi"). Le prove del motore sull'installare e il togliere
sono in prova_motore.py, classe ModuliAggiuntivi.
"""
import json
import os
import re
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402
import takit_console as c  # noqa: E402

ESEMPIO = os.path.join(RADICE, "esempi", "estensione-di-esempio")


def pagina():
    with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
        return f.read()


class Regole(unittest.TestCase):
    """Che cosa puo' essere aggiuntivo e che cosa no: lo decide il controllo delle schede."""

    def carica(self, cambia=None, **aggiunte):
        stack = finto.stack_buono()
        stack["moduli"]["meteo"] = finto.modulo("meteo", richiede=["ingresso"], usa=["https"], offre=["posta"])
        stack["profili"]["centrale"] = finto.profilo("centrale", ["ingresso", "identita", "copie", "meteo"],
                                                     esterni=["archivio-s3"], **aggiunte)
        if cambia:
            cambia(stack)
        return controlla.carica(finto.scrivi_repository(self, stack))

    def assert_un_errore_con(self, errori, *pezzi):
        self.assertTrue(any(all(p in e for p in pezzi) for e in errori), f"nessun errore contiene {pezzi}: {errori}")

    def test_un_profilo_dice_quali_dei_suoi_moduli_sono_aggiuntivi(self):
        s = self.carica(aggiuntivi=["meteo"])
        self.assertEqual(s.errori, [])
        self.assertEqual(s.aggiuntivi["centrale"], ["meteo"])
        self.assertEqual(s.effettivi["centrale"][0], ["ingresso", "identita", "copie", "meteo"])   # restano moduli del profilo
        self.assertFalse([a for a in s.avvisi if "aggiuntivi" in a], "la voce e' conosciuta")

    def test_senza_la_voce_sono_tutti_necessari(self):
        s = self.carica()
        self.assertEqual((s.errori, s.aggiuntivi["centrale"]), ([], []))

    def test_la_voce_deve_essere_un_elenco_di_moduli_del_profilo(self):
        self.assert_un_errore_con(self.carica(aggiuntivi="meteo").errori, "'aggiuntivi' deve essere un elenco di moduli")
        self.assert_un_errore_con(self.carica(aggiuntivi=["radar"]).errori, "'radar' e' tra gli aggiuntivi ma non tra i moduli del profilo")

    def test_un_modulo_necessario_non_puo_dipendere_da_uno_aggiuntivo(self):
        """Un modulo aggiuntivo su un server puo' non esserci: quelli necessari devono bastare a se stessi."""
        def lega(stack):
            stack["moduli"]["identita"]["richiede"] = ["ingresso", "meteo"]
        self.assert_un_errore_con(self.carica(lega, aggiuntivi=["meteo"]).errori,
                                  "'identita' e' necessario ma richiede 'meteo', che e' aggiuntivo")

        def usa(stack):
            stack["moduli"]["identita"].update(usa=["https", "posta"], usa_se_presente=[])
        self.assert_un_errore_con(self.carica(usa, aggiuntivi=["meteo"]).errori,
                                  "'identita' e' necessario ma usa 'posta', che offre solo un modulo aggiuntivo")
        self.assertEqual(self.carica(usa).errori, [], "finche' il meteo e' necessario, usarlo va bene")

    def test_due_aggiuntivi_possono_dipendere_uno_dall_altro(self):
        def due(stack):
            stack["moduli"]["radar"] = finto.modulo("radar", richiede=["meteo"], usa=["posta"])
            stack["profili"]["centrale"]["moduli"].append("radar")
        self.assertEqual(self.carica(due, aggiuntivi=["meteo", "radar"]).errori, [])

    def test_quello_che_fa_parte_dello_stack_non_puo_essere_aggiuntivo(self):
        def interno(stack):
            stack["moduli"]["copie"]["origine"]["uso"] = "interno"
        self.assert_un_errore_con(self.carica(interno, aggiuntivi=["copie"]).errori,
                                  "'copie' fa parte dello stack e c'e' sempre: non puo' essere aggiuntivo")

    def test_un_profilo_che_ne_estende_un_altro_ne_prende_anche_gli_aggiuntivi(self):
        def figlio(stack):
            stack["moduli"]["radar"] = finto.modulo("radar", richiede=["ingresso"])
            stack["profili"]["largo"] = finto.profilo("largo", ["radar"], estende="centrale", aggiuntivi=["radar"])
        s = self.carica(figlio, aggiuntivi=["meteo"])
        self.assertEqual(s.errori, [])
        self.assertEqual(s.aggiuntivi["largo"], ["meteo", "radar"])
        self.assertEqual(s.aggiuntivi["centrale"], ["meteo"])

    def test_il_quadro_li_tiene_distinti(self):
        testo = controlla.quadro(self.carica(aggiuntivi=["meteo"]))
        self.assertIn("Moduli necessari: ingresso, identita, copie.", testo)
        self.assertIn("Moduli aggiuntivi (si installano su richiesta e si possono togliere): meteo.", testo)
        self.assertIn("Moduli: ingresso, identita, copie, meteo.", controlla.quadro(self.carica()))


class RepositoryVero(unittest.TestCase):
    """Le famiglie dello stack vero, e che cosa ne resta di quando il modulo "sistema" si chiamava "console"."""

    def impianto(self, profilo="centrale", estensioni=()):
        imp = c.Impianto(profilo, radice=RADICE, estensioni=tuple(estensioni), dominio="lab.esempio.org",
                         lavoro=finto.cartella_temporanea(self))
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(imp.p(*d))
        return imp

    def test_le_famiglie_del_server_centrale(self):
        stato = c.genera_stato(self.impianto())
        self.assertEqual(stato["errori"], [])
        famiglie = {}
        for m in stato["moduli"]:
            famiglie.setdefault(m["classe"], []).append(m["id"])
        self.assertEqual(famiglie, {"necessario": ["ingresso", "identita", "nucleo-tak", "portale"],
                                    "sistema": ["sistema", "posta", "copie", "sorveglianza"],
                                    "aggiuntivo": ["rete-radio", "icaro", "flussi", "mappa-web"]})

    def test_i_moduli_necessari_sono_quelli_che_si_installano(self):
        """Necessario vuol dire "si installa con la prima installazione": ognuno deve avere i suoi servizi."""
        s = controlla.carica(RADICE)
        imp = self.impianto()
        for mid in lib.moduli_in_uso(s, imp):
            if lib.classe_del_modulo(s, imp, mid) == "necessario":
                self.assertTrue(lib.ha_servizi(s.moduli[mid]), mid)

    def test_un_modulo_portato_da_un_estensione_e_aggiuntivo(self):
        imp = self.impianto("centrale-con-meteo", [ESEMPIO])
        stato = c.genera_stato(imp)
        self.assertEqual(stato["errori"], [])
        per_id = {m["id"]: m["classe"] for m in stato["moduli"]}
        self.assertEqual(per_id["meteo-esempio"], "aggiuntivo")
        self.assertEqual(per_id["rete-radio"], "aggiuntivo")       # quelli del profilo esteso restano tali
        self.assertEqual(per_id["portale"], "necessario")

    def test_la_scheda_del_sistema(self):
        with open(os.path.join(RADICE, "moduli", "sistema", "modulo.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertEqual((m["id"], m["nome"]), ("sistema", "Sistema"))
        self.assertFalse(os.path.exists(os.path.join(RADICE, "moduli", "console")), "il modulo si chiama sistema")
        # prima quello che serve a chi amministra, in fondo gli attrezzi di chi cura lo stack; nessuno in evidenza
        self.assertEqual([a["id"] for a in m["azioni"]], ["aggiorna-stack", "aggiornamenti", "rapporto", "memoria-di-scambio",
                                                         "controlla", "piano", "riavvia-server"])
        self.assertFalse([a["id"] for a in m["azioni"] if a.get("evidenza")])
        for a in m["azioni"]:
            self.assertTrue(os.path.isfile(os.path.join(RADICE, "moduli", "sistema", a["file"])), a["file"])

    def test_nel_login_la_pagina_della_console_tiene_il_nome_di_prima(self):
        """Con una sigla nuova Authentik creerebbe una seconda applicazione per lo stesso indirizzo."""
        s = controlla.carica(RADICE)
        pagine = {p["indirizzo"]: p for p in motore.pagine_protette(s, self.impianto())}
        admin = pagine["https://admin.lab.esempio.org"]
        self.assertEqual((admin["sigla"], admin["nome"], admin["solo_amministratori"]), ("takit-console-admin", "Console takit", True))
        self.assertEqual(pagine["https://takportal.lab.esempio.org"]["sigla"], "takit-portale-takportal")

    def test_sullo_stack_vero_nessuna_pagina_viene_tolta_dal_login(self):
        """Oggi nessun modulo aggiuntivo ha una pagina protetta: il file per il login resta com'era."""
        s = controlla.carica(RADICE)
        imp = self.impianto()
        self.assertEqual(motore.pagine_tolte(s, imp, {"ingresso", "identita", "sistema"}), [])
        testo = motore.blueprint_del_login(motore.pagine_protette(s, imp), "https://authentik.lab.esempio.org",
                                           motore.pagine_tolte(s, imp, {"ingresso", "identita", "sistema"}))
        self.assertNotIn("state: absent", testo)

    def test_i_risultati_salvati_quando_si_chiamava_console_restano_suoi(self):
        imp = self.impianto()
        c.scrivi_json(imp.p(*c.ESITI, "1794900000-0123456789abcdef.json"),
                      {"id": "0123456789abcdef", "tipo": "azione", "modulo": "console", "azione": "aggiorna-stack",
                       "nome": "Console takit: Aggiorna lo stack all'ultima versione", "utente": "anna",
                       "inizio": 1794900000, "fine": 1794900004, "codice": 0, "uscita": "== In breve\n✔ Fatto."})
        stato = c.genera_stato(imp)
        sistema = next(m for m in stato["moduli"] if m["id"] == "sistema")
        self.assertEqual(sistema["ultimo"]["id"], "0123456789abcdef")
        self.assertEqual(stato["esiti"][0]["modulo"], "sistema")
        self.assertEqual(stato["esiti"][0]["nome"], "Console takit: Aggiorna lo stack all'ultima versione")   # la storia non si riscrive

    def test_i_comandi_del_terminale_trovano_i_file_dove_sono_adesso(self):
        with open(os.path.join(RADICE, "installa.sh"), encoding="utf-8") as f:
            testo = f.read()
        for percorso in re.findall(r'\$QUI/(moduli/[A-Za-z0-9_./-]+)', testo):
            self.assertTrue(os.path.isfile(os.path.join(RADICE, percorso)), percorso)
        self.assertIn("moduli/sistema/azioni/memoria-di-scambio.sh", testo)


class Pagina(unittest.TestCase):
    """La pagina: le sezioni per famiglia, la pagina degli aggiuntivi, il pulsante che toglie."""

    def test_il_menu_e_il_riepilogo_sono_divisi_per_famiglia(self):
        t = pagina()
        self.assertIn('famiglia("Sistema",stato.moduli.filter(m=>classe(m)==="sistema"));', t)
        self.assertIn('famiglia("Moduli",stato.moduli.filter(m=>classe(m)==="necessario"));', t)
        self.assertIn('voce("aggiuntivi","Aggiungi o togli"', t)
        self.assertIn('gruppo("Sistema",della("sistema"))', t)
        self.assertIn('gruppo("Moduli",della("necessario"))', t)
        for vecchio in ("In uso su questo server", "Non ancora disponibili (", 'gruppo("Da installare"'):
            self.assertNotIn(vecchio, t)

    def test_un_aggiuntivo_non_installato_non_pesa_sul_verdetto(self):
        t = pagina()
        self.assertIn('const conta=m=>classe(m)!=="aggiuntivo"||eInstallato(m);', t)
        self.assertIn("const stati=stato.moduli.filter(conta).map(", t)

    def test_la_prima_installazione_ha_la_sua_strada(self):
        t = pagina()
        self.assertIn('k.id="prima-installazione"', t)
        self.assertIn("Mancano \"+mancano.length+\" moduli necessari", t)
        self.assertIn("È il prossimo: apri la sua pagina e premi Installa", t)

    def test_c_e_la_pagina_dei_moduli_aggiuntivi(self):
        t = pagina()
        self.assertIn("function pannelloAggiuntivi(p){", t)
        self.assertIn('else if(scheda==="aggiuntivi"){p.append(el("h1",null,"Moduli aggiuntivi"));pannelloAggiuntivi(p);}', t)
        for titolo in ("Installati su questo server", "Si possono installare", "Non ancora disponibili"):
            self.assertIn(titolo, t)

    def test_disinstalla_c_e_solo_per_un_aggiuntivo_installato(self):
        t = pagina()
        self.assertIn('const siToglie=!!(sis&&sis.installato&&classe(m)==="aggiuntivo");', t)
        self.assertIn('if(siToglie)filaAzione(x,m,{id:"sistema-disinstalla",nome:"Disinstalla"', t)
        self.assertIn("I dati restano sul server.", t)
        self.assertEqual(c.AZIONI_DI_SISTEMA["sistema-disinstalla"], "Disinstalla")
        self.assertIn("disinstalla", motore.COSE_SU_UN_MODULO)

    def test_quando_i_pulsanti_sono_fermi_ogni_pagina_dice_perche(self):
        """Il 19/11/2026, per due minuti dopo un aggiornamento, le pagine dei moduli erano spente senza una parola."""
        t = pagina()
        self.assertIn("function cartelloFermo(p){", t)
        self.assertIn("I pulsanti sono fermi e i moduli non vengono misurati", t)
        self.assertIn("I moduli accesi continuano a funzionare", t)
        # nella pagina di ogni modulo e in quella degli aggiuntivi; nel Riepilogo c'e' gia' il verdetto
        self.assertEqual(t.count("cartelloFermo(p);"), 2)
        modulo = t.split("function pannelloModulo(p,m){")[1].split("\nfunction ")[0]
        self.assertIn("cartelloFermo(p);", modulo)
        # il pulsante che porta al Riepilogo non e' di quelli che si fermano
        cartello = t.split("function cartelloFermo(p){")[1].split("\n}")[0]
        self.assertNotIn("pulsante(", cartello)

    def test_gli_indirizzi_e_i_testi_di_prima_portano_alla_pagina_sistema(self):
        t = pagina()
        self.assertIn('const DI_PRIMA={"console":"sistema"};', t)
        self.assertEqual(t.count("schedaDaIndirizzo()"), 2)             # all'apertura e quando l'indirizzo cambia
        self.assertNotIn('vai("console"', t)
        self.assertNotIn("pagina Console takit", t)
        self.assertIn('vai("sistema",true)', t)
        self.assertIn("<title>Console takit</title>", t)                 # tutto l'insieme resta la console


if __name__ == "__main__":
    unittest.main()
