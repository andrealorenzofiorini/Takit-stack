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

    def test_dei_pezzi_dello_stack_solo_posta_backup_icaro_e_federazione_possono_essere_aggiuntivi(self):
        """Fanno parte dello stack e non si installano, ma se ne puo' fare a meno. Degli altri pezzi no. ICARO dal
        20/11/2026: l'Hub sta altrove, qui c'e' solo il collegamento con il login. La federazione dallo stesso giorno: e'
        una parte del TAK Server che si accende e si spegne."""
        def interni(stack):
            for mid in ("copie", "meteo"):
                stack["moduli"][mid]["origine"]["uso"] = "interno"
        self.assertEqual(self.carica(interni, aggiuntivi=["copie"]).errori, [])
        self.assert_un_errore_con(self.carica(interni, aggiuntivi=["meteo"]).errori,
                                  "'meteo' fa parte dello stack e non se ne fa a meno: non puo' essere aggiuntivo")
        self.assertEqual(controlla.SI_PUO_FARE_SENZA, ("posta", "copie", "federazione", "collegamento"))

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
                                    "sistema": ["sistema", "sorveglianza", "accesso-server"],
                                    "aggiuntivo": ["copie", "posta", "rete-radio", "hub-icaro", "flussi", "federazione",
                                                   "collegamento", "revisione", "aprs", "assistente", "voce",
                                                   "video"]})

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
        # prima quello che serve a chi amministra, in fondo gli attrezzi di chi cura lo stack; nessuno in evidenza:
        # sono tutte righe uguali (4/12/2026: il pulsante grande di "Aggiorna tutto" era "in uno stile
        # completamente diverso dagli altri")
        self.assertEqual([a["id"] for a in m["azioni"]], ["aggiorna-tutto", "aggiorna-stack", "aggiornamenti", "collaudo", "rapporto", "memoria-di-scambio", "libera-spazio",
                                                         "rileggi-indirizzi", "collegamento", "controlla", "piano", "riavvia-server"])
        self.assertFalse([a["id"] for a in m["azioni"] if a.get("evidenza")])
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        # "Aggiorna tutto" chiede conferma ma non sta tra le azioni delicate, in fondo e chiuso: e' la prima riga, e
        # conferma con il pulsante di sempre, non con quello rosso
        self.assertEqual(m["azioni"][0]["id"], "aggiorna-tutto")
        self.assertTrue(m["azioni"][0]["conferma"])
        self.assertIn('const inCima=a=>m.id==="sistema"&&a.id==="aggiorna-tutto";', pagina)
        self.assertIn("delicate=azioni.filter(a=>a.conferma&&!principali.includes(a)&&!inCima(a));", pagina)
        self.assertIn("const altre=azioni.filter(a=>(!a.conferma||inCima(a))&&!grande(a)&&!daSolo(a)&&!inFondo(a))", pagina)
        self.assertIn('pulsante("Sì, procedi",classe==="pericolo"?"pericolo":"deciso"', pagina)
        # i passi che "Aggiorna tutto" fa gia' e gli strumenti di chi cura lo stack: in un elenco chiuso, e sono pulsanti veri
        chiusi = ["aggiorna-stack", "aggiornamenti", "controlla", "piano", "rileggi-indirizzi"]
        self.assertIn('const inFondo=a=>m.id==="sistema"&&' + json.dumps(chiusi, separators=(",", ":")) + ".includes(a.id);", pagina)
        self.assertLessEqual(set(chiusi), {a["id"] for a in m["azioni"]})
        self.assertIn('elencoChiuso("Strumenti",strumenti.length,"strumenti")', pagina)
        for a in m["azioni"]:
            self.assertTrue(os.path.isfile(os.path.join(RADICE, "moduli", "sistema", a["file"])), a["file"])

    def test_nel_login_la_pagina_della_console_tiene_il_nome_di_prima(self):
        """Con una sigla nuova Authentik creerebbe una seconda applicazione per lo stesso indirizzo."""
        s = controlla.carica(RADICE)
        pagine = {p["indirizzo"]: p for p in motore.pagine_protette(s, self.impianto())}
        admin = pagine["https://admin.lab.esempio.org"]
        self.assertEqual((admin["sigla"], admin["nome"], admin["solo_amministratori"]), ("takit-console-admin", "Console takit", True))
        self.assertEqual(pagine["https://takportal.lab.esempio.org"]["sigla"], "takit-portale-takportal")

    def test_sullo_stack_vero_la_pagina_della_rete_radio_esce_dal_login_se_non_e_installata(self):
        """Dal 19/11 sera la rete radio e' il primo aggiuntivo con una pagina protetta: su un server dove non e'
        installata, il file per il login dice di togliere la sua pagina se c'e'. Authentik 2026.8.3 salta le voci da
        togliere che non trova (authentik/blueprints/v1/importer.py: "Entry to delete with no instance, skipping")."""
        s = controlla.carica(RADICE)
        imp = self.impianto()
        solo = {"ingresso", "identita", "sistema"}
        tolte = motore.pagine_tolte(s, imp, solo)
        self.assertEqual([p["sigla"] for p in tolte], ["takit-rete-radio-meshtastic", "takit-flussi-flussi",
                                                         "takit-revisione-revisione", "takit-aprs-aprs"])
        testo = motore.blueprint_del_login(motore.pagine_protette(s, imp, solo), "https://authentik.lab.esempio.org", tolte)
        self.assertEqual(testo.count("state: absent"), 8)              # applicazione e fornitore, per ognuna
        self.assertIn('slug: "takit-rete-radio-meshtastic"', testo)
        self.assertIn('slug: "takit-flussi-flussi"', testo)
        # installata, la sua pagina c'e' ed e' solo per gli amministratori
        pagine = {p["indirizzo"]: p for p in motore.pagine_protette(s, imp)}
        self.assertTrue(pagine["https://meshtastic.lab.esempio.org"]["solo_amministratori"])
        self.assertEqual(motore.pagine_tolte(s, imp, {"ingresso", "identita", "sistema", "rete-radio", "flussi", "revisione",
                                                      "aprs"}), [])
        self.assertTrue(pagine["https://flussi.lab.esempio.org"]["solo_amministratori"])      # anche l'editor di Node-RED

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


class PostaEBackup(unittest.TestCase):
    """Posta e backup fanno parte dello stack, ma il sistema si usa anche senza: sul server centrale sono moduli
    aggiuntivi. Non si installano: sono "in uso" quando nel file dell'impianto c'e' la loro voce."""

    def impianto(self, **voci):
        base = finto.cartella_temporanea(self)
        self.file = os.path.join(base, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
             "dati": os.path.join(base, "dati")}
        d.update(voci)
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.chmod(self.file, 0o640)
        with open(d["segreti"], "w", encoding="utf-8") as f:
            f.write("ALTRO_SEGRETO=resta-dov-e\nPOSTA_UTENTE=utente@fornitore\nPOSTA_PASSWORD=chiave-del-fornitore\n")
        os.chmod(d["segreti"], 0o600)
        imp = lib.leggi_impianto(self.file)
        for x in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(imp.p(*x))
        return imp

    POSTA = {"server": "smtp.esempio.org", "porta": 587, "mittente": "takit@esempio.org", "destinatari": ["anna@esempio.org"]}

    def lancia(self, programma, *argomenti):
        import contextlib
        import io
        testo = io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = programma.main(list(argomenti) + ["--impianto", self.file])
        return codice, testo.getvalue()

    def per_id(self, imp):
        return {m["id"]: m for m in c.genera_stato(imp)["moduli"]}

    def test_la_posta_e_in_uso_quando_e_impostata(self):
        senza = self.per_id(self.impianto())
        self.assertEqual((senza["posta"]["classe"], senza["posta"]["in_uso"]), ("aggiuntivo", False))
        self.assertEqual(senza["posta"]["senza"]["titolo"], "Posta non in uso")
        self.assertIn("non viene inviata alcuna email", senza["posta"]["senza"]["testo"])
        self.assertEqual(senza["posta"]["salute"]["tipo"], "ignoto", "non in uso: non si misura e non si segna in rosso")
        con = self.per_id(self.impianto(posta=self.POSTA))
        self.assertTrue(con["posta"]["in_uso"])
        self.assertIsNone(con["posta"]["senza"])
        self.assertNotEqual(con["posta"]["salute"]["tipo"], "ignoto")

    def test_i_backup_sono_in_uso_finche_non_vengono_spenti(self):
        mai = self.per_id(self.impianto())
        self.assertFalse(mai["copie"]["in_uso"])
        self.assertEqual(mai["copie"]["senza"]["titolo"], "Backup automatici non attivi")
        accesi = self.per_id(self.impianto(copie={"cartella": "/var/lib/takit-stack/copie"}))
        self.assertEqual((accesi["copie"]["nome"], accesi["copie"]["in_uso"], accesi["copie"]["senza"]), ("Backup", True, None))
        spenti = self.per_id(self.impianto(copie={"cartella": "/var/lib/takit-stack/copie", "attive": False}))
        self.assertFalse(spenti["copie"]["in_uso"])
        self.assertEqual(spenti["copie"]["salute"]["tipo"], "ignoto")
        with self.assertRaises(ValueError):
            self.impianto(copie={"cartella": "/var/lib/takit-stack/copie", "attive": "no"})

    def test_dove_non_sono_aggiuntivi_restano_sempre_in_uso(self):
        """Lo decide il profilo: in uno che non li mette tra gli aggiuntivi fanno parte del sistema, come prima."""
        stack = finto.stack_buono()
        for mid in ("posta", "copie"):
            stack["moduli"][mid] = finto.modulo(mid, tipo="strumento", origine={"progetto": "x", "indirizzo": "", "licenza": "GPL-3.0", "uso": "interno"})
        stack["profili"]["centrale"] = finto.profilo("centrale", ["ingresso", "identita", "copie", "posta"])
        radice = finto.scrivi_repository(self, stack)
        imp = c.Impianto("centrale", radice=radice, dominio="esempio.org", lavoro=finto.cartella_temporanea(self))
        s = controlla.carica(radice)
        self.assertEqual(s.errori, [])
        for mid in ("posta", "copie"):
            self.assertEqual((lib.classe_del_modulo(s, imp, mid), lib.in_uso(s, imp, mid)), ("sistema", True))

    def test_spegnere_e_riaccendere_i_backup_non_perde_le_impostazioni(self):
        import copie
        archivio = {"indirizzo": "https://esempio.r2.cloudflarestorage.com", "contenitore": "takit-copie"}
        self.impianto(copie={"cartella": "/var/lib/takit-stack/copie", "tieni": 14, "archivio": archivio})
        codice, testo = self.lancia(copie, "disattiva")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ I backup automatici sono disattivati", testo)
        self.assertIn("! Senza backup, un guasto del disco di questo server", testo)
        self.assertIn("\"Esegui un backup ora\" resta disponibile, manualmente.", testo)
        with open(self.file, encoding="utf-8") as f:
            voce = json.load(f)["copie"]
        self.assertEqual(voce, {"cartella": "/var/lib/takit-stack/copie", "tieni": 14, "archivio": archivio, "attive": False})
        self.assertEqual(os.stat(self.file).st_mode & 0o777, 0o640, "il file dell'impianto tiene i permessi che aveva")
        self.assertFalse(lib.copie_attive(lib.leggi_impianto(self.file)))
        self.assertIn("erano già disattivati", self.lancia(copie, "disattiva")[1])
        # il giro di ogni notte, a backup spenti, non fa nulla e non e' un errore
        codice, testo = self.lancia(copie, "copia", "--da-solo")
        self.assertEqual(codice, 0)
        self.assertIn("Backup automatici non attivi su questo server", testo)
        codice, testo = self.lancia(copie, "attiva")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ I backup automatici sono attivi.", testo)
        self.assertNotIn("restano solo su questo server", testo)        # qui l'archivio fuori dal server c'e'
        with open(self.file, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["copie"], {"cartella": "/var/lib/takit-stack/copie", "tieni": 14, "archivio": archivio})
        self.assertTrue(lib.copie_attive(lib.leggi_impianto(self.file)))

    def test_i_backup_si_attivano_anche_dove_non_sono_mai_stati_impostati(self):
        import copie
        imp = self.impianto()
        codice, testo = self.lancia(copie, "copia", "--da-solo")
        self.assertEqual(codice, 0, "mai impostati: per il giro di notte non e' un guasto")
        self.assertIn("erano già disattivati", self.lancia(copie, "disattiva")[1])
        codice, testo = self.lancia(copie, "attiva")
        self.assertEqual(codice, 0, testo)
        attesa = os.path.join(os.path.dirname(imp.dati), "copie")          # accanto ai dati, come fa installa.sh
        self.assertIn(f"cifrati, in {attesa}.", testo)
        self.assertIn("! I backup restano solo su questo server", testo)
        self.assertEqual(lib.leggi_impianto(self.file).copie["cartella"], attesa)

    def test_il_giro_di_ogni_notte_parte_dicendo_che_e_lui(self):
        imp = self.impianto()
        self.assertIn("strumenti/copie.py copia --da-solo --impianto", motore.unita_di_sistema(imp)["takit-copie.service"])
        with open(os.path.join(RADICE, "moduli", "copie", "azioni", "copia.sh"), encoding="utf-8") as f:
            self.assertNotIn("--da-solo", f.read(), "il pulsante fa la copia anche a backup automatici spenti")

    def test_togliere_la_posta_toglie_anche_la_chiave_del_fornitore(self):
        import posta
        self.impianto(posta=self.POSTA, copie={"cartella": "/var/lib/takit-stack/copie"})
        codice, testo = self.lancia(posta, "togli")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ La posta è stata disattivata", testo)
        self.assertIn("✔ Nome utente e chiave del fornitore non sono più su questo server.", testo)
        self.assertIn("sono visibili solo aprendo la console", testo)
        imp = lib.leggi_impianto(self.file)
        self.assertIsNone(imp.posta)
        self.assertEqual(imp.copie["cartella"], "/var/lib/takit-stack/copie", "il resto del file non si tocca")
        with open(imp.segreti, encoding="utf-8") as f:
            self.assertEqual(f.read(), "ALTRO_SEGRETO=resta-dov-e\n")
        self.assertEqual(os.stat(imp.segreti).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.file).st_mode & 0o777, 0o640)
        self.assertNotIn("chiave-del-fornitore", testo)
        codice, testo = self.lancia(posta, "togli")
        self.assertEqual(codice, 0)
        self.assertIn("non era configurata: nulla da rimuovere", testo)

    def test_dopo_il_pulsante_la_pagina_dice_subito_com_e_adesso(self):
        """Il pulsante cambia il file dell'impianto; chi lavora lo aveva letto prima. Lo stato che scrive subito dopo
        deve venire dal file com'e' adesso: altrimenti "Attiva i backup" riesce e la pagina dice ancora "spenti"."""
        imp = self.impianto(copie={"cartella": "/var/lib/takit-stack/copie"}, posta=self.POSTA)
        servizio = c.Servizio(imp)

        def premi(modulo, azione):
            codice, risposta = servizio.azione({"modulo": modulo, "azione": azione}, "anna")
            self.assertEqual(codice, 200, risposta)
            c.cmd_lavora(imp)                                   # lo stesso programma: esegue e poi scrive lo stato
            esito = servizio.esito(risposta["id"])[1]
            self.assertEqual(esito["codice"], 0, esito["uscita"])
            return {m["id"]: m for m in c.leggi_json(imp.p(*c.STATO))["moduli"]}
        c.cmd_lavora(imp)
        prima = {m["id"]: m for m in c.leggi_json(imp.p(*c.STATO))["moduli"]}
        self.assertEqual((prima["copie"]["in_uso"], prima["posta"]["in_uso"]), (True, True))
        dopo = premi("copie", "disattiva")
        self.assertFalse(dopo["copie"]["in_uso"])
        self.assertEqual(dopo["copie"]["senza"]["titolo"], "Backup automatici non attivi")
        dopo = premi("copie", "attiva")
        self.assertTrue(dopo["copie"]["in_uso"])
        self.assertIsNone(dopo["copie"]["senza"])
        dopo = premi("posta", "disattiva")
        self.assertFalse(dopo["posta"]["in_uso"])
        self.assertEqual(dopo["posta"]["senza"]["titolo"], "Posta non in uso")

    def test_se_il_file_dell_impianto_non_si_legge_piu_resta_quello_di_prima(self):
        imp = self.impianto(copie={"cartella": "/var/lib/takit-stack/copie"})
        self.assertEqual(c.riletto(imp).copie, imp.copie)
        with open(self.file, "w", encoding="utf-8") as f:
            f.write("{ rovinato")
        self.assertIs(c.riletto(imp), imp)
        senza_file = c.Impianto("centrale", radice=RADICE)             # un impianto costruito a mano, come nelle prove
        self.assertIs(c.riletto(senza_file), senza_file)

    def test_le_schede_hanno_i_pulsanti_per_entrare_e_uscire_dall_uso(self):
        def scheda(mid):
            with open(os.path.join(RADICE, "moduli", mid, "modulo.json"), encoding="utf-8") as f:
                return json.load(f)
        backup, posta, sorveglianza = scheda("copie"), scheda("posta"), scheda("sorveglianza")
        self.assertEqual(backup["nome"], "Backup")
        self.assertEqual([(a["id"], a["nome"]) for a in backup["azioni"]],
                         [("attiva", "Attiva i backup"), ("copia", "Esegui un backup ora"),
                          ("verifica", "Verifica l'ultimo backup"),
                          ("archivio", "Configura l'archivio esterno"), ("chiave", "Scarica la chiave dei backup"),
                          ("elenco", "Mostra i backup"), ("scarica", "Scarica un backup"), ("carica", "Carica un backup"),
                          ("rimetti", "Ripristina un backup"), ("disattiva", "Disattiva i backup")])
        self.assertEqual([a["id"] for a in posta["azioni"]], ["imposta", "prova", "disattiva"])
        self.assertEqual(posta["azioni"][2]["nome"], "Disattiva la posta")
        for m in (backup, posta):
            togli = next(a for a in m["azioni"] if a["id"] == "disattiva")
            self.assertTrue(togli.get("conferma"), "uscire dall'uso e' un'azione delicata")
            for a in m["azioni"]:
                self.assertTrue(os.path.isfile(os.path.join(RADICE, "moduli", m["id"], a["file"])), a["file"])
        # la sorveglianza lavora anche senza posta: misura e mostra, solo non avvisa per email
        self.assertEqual((sorveglianza["usa"], sorveglianza["usa_se_presente"]), ([], ["posta"]))

    def test_la_pagina_mostra_i_pulsanti_secondo_l_uso(self):
        t = pagina()
        self.assertIn('const delloStack=m=>classe(m)==="aggiuntivo"&&!m.sistema&&m.stato!=="previsto";', t)
        # (15/12/2026) le azioni che si vedono le sceglie una funzione sola: la pagina del modulo e la ricerca del telefono
        self.assertIn('return (delloStack(m)?m.azioni.filter(a=>a.id!==(fuori?"disattiva":"attiva")):m.azioni)', t)
        self.assertIn("const tutte=azioniVisibili(m), tessere=", t)
        self.assertIn('if(delloStack(m)&&!inUso(m))return {tipo:"",testo:"Non in uso",perche:""};', t)
        self.assertIn("const siPuoAggiungere=m=>!inUso(m)&&(!!m.sistema||delloStack(m));", t)
        # e il Riepilogo dice che cosa si perde, come avviso tra le cose da fare (prova_riepilogo.py)
        self.assertIn("for(const m of stato.moduli.filter(x=>x.senza)){", t)
        self.assertIn('cose.push({tipo:"avviso",titolo:m.senza.titolo,dettaglio:m.senza.testo,', t)


class Pagina(unittest.TestCase):
    """La pagina: le sezioni per famiglia, la pagina degli aggiuntivi, il pulsante che toglie."""

    def test_il_menu_e_il_riepilogo_sono_divisi_per_famiglia(self):
        t = pagina()
        self.assertIn('famiglia("Sistema",stato.moduli.filter(m=>classe(m)==="sistema"));', t)
        self.assertIn('famiglia("Moduli",stato.moduli.filter(m=>classe(m)==="necessario"));', t)
        self.assertIn('voce("aggiuntivi","Catalogo dei moduli"', t)
        self.assertIn('famiglia("Moduli aggiuntivi",inPiu.filter(inUso));', t)
        self.assertIn('gruppo("Sistema",della("sistema"))', t)
        # (11/12/2026) i moduli necessari stanno nella cordata; tra le tessere resta solo chi nella cordata non sta
        self.assertIn('const fuoriCordata=della("necessario").filter(x=>!daAvere.includes(x.m)||stato.errori.length);', t)
        self.assertIn('if(fuoriCordata.length)gruppo("Moduli",fuoriCordata);', t)
        self.assertNotIn('gruppo("Moduli",della("necessario"))', t)
        for vecchio in ('"In uso su questo server":"Moduli"', "Non ancora disponibili (", 'gruppo("Da installare"'):
            self.assertNotIn(vecchio, t)

    def test_un_aggiuntivo_non_installato_non_pesa_sul_verdetto(self):
        t = pagina()
        self.assertIn('const conta=m=>classe(m)!=="aggiuntivo"||inUso(m);', t)
        self.assertIn("const stati=stato.moduli.filter(conta).map(", t)

    def test_la_prima_installazione_ha_la_sua_strada(self):
        t = pagina()
        self.assertIn('k.id="prima-installazione"', t)
        self.assertIn("Mancano \"+mancano.length+\" moduli necessari", t)
        self.assertIn("Il prossimo da installare: aprire la sua pagina e premere Installa", t)

    def test_c_e_la_pagina_dei_moduli_aggiuntivi(self):
        t = pagina()
        self.assertIn("function pannelloAggiuntivi(p){", t)
        # "Catalogo dei moduli" dal 20/11/2026 (richiesta: "la dicitura aggiungi o togli deve essere cambiata")
        self.assertIn('else if(scheda==="aggiuntivi"){p.append(el("h1",null,"Catalogo dei moduli"));pannelloAggiuntivi(p);}', t)
        for vecchio in ('null,"Aggiungi o togli"', '"aggiuntivi","Aggiungi o togli"', 'da \\"Aggiungi o togli\\"'):
            self.assertNotIn(vecchio, t)
        for titolo in ("In uso su questo server", "Si possono aggiungere", "Non ancora disponibili"):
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
        self.assertIn("Pulsanti disattivati, moduli non controllati", t)
        self.assertIn("I moduli attivi continuano a funzionare", t)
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
