"""Prove della console: formato 2 delle schede, stato, lavori, servizio web, anteprima.

Tutto gira in cartelle temporanee, con moduli finti e file .sh finti: non serve nessun servizio vero.
"""
import contextlib
import http.client
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402
import takit_console as c  # noqa: E402

ESEMPIO = os.path.join(RADICE, "esempi", "estensione-di-esempio")
FILE_AZIONE = """#!/bin/bash
echo "== Prova"
echo "  argomenti: $*"
echo "  modulo: $TAKIT_MODULO"
echo "  utente: $TAKIT_UTENTE"
echo "  qui: $(pwd)"
printf '\\033[32mverde\\033[0m\\n'
echo fatto > "$TAKIT_CARTELLA_MODULO/segno.txt"
"""


def azione(aid="fai", **cambi):
    base = {"id": aid, "nome": "Fai la cosa", "descrizione": "La fa.", "file": "azioni/fai.sh",
            "argomenti": ["--uno", "--due=2"]}
    base.update(cambi)
    return base


def stack_con_azione(**cambi_modulo):
    """Lo stack buono, con il modulo 'copie' che ha un pulsante."""
    stack = finto.stack_buono()
    dati = {"formato": 2, "azioni": [azione()]}
    dati.update(cambi_modulo)
    stack["moduli"]["copie"] = finto.modulo("copie", tipo="strumento", usa=["archivio-s3"], **dati)
    return stack


def repository(prova, stack=None, grezzi=None):
    grezzi = {"moduli/copie/azioni/fai.sh": FILE_AZIONE} if grezzi is None else grezzi
    return finto.scrivi_repository(prova, stack or stack_con_azione(), grezzi=grezzi)


def impianto(prova, radice, estensioni=(), profilo="centrale", dominio="esempio.org"):
    imp = c.Impianto(profilo, radice=radice, estensioni=tuple(estensioni), dominio=dominio,
                     lavoro=finto.cartella_temporanea(prova))
    for d in (c.LAVORI, c.TMP, c.ESITI):
        os.makedirs(imp.p(*d))
    return imp


def lavoro(mid="copie", aid="fai", lid="0123456789abcdef", utente="anna"):
    return {"tipo": "azione", "id": lid, "utente": utente, "modulo": mid, "azione": aid}


class Formato2(unittest.TestCase):
    """Le schede con i pulsanti: che cosa passa il controllo e che cosa no."""

    def errori(self, stack=None, grezzi=None):
        return controlla.carica(repository(self, stack, grezzi)).errori

    def test_una_scheda_con_un_pulsante_passa(self):
        self.assertEqual(self.errori(), [])

    def test_le_schede_di_formato_1_restano_valide(self):
        s = controlla.carica(finto.scrivi_repository(self, finto.stack_buono()))
        self.assertEqual(s.errori, [])
        self.assertEqual([m["formato"] for m in s.moduli.values()], [1, 1, 1])

    def test_in_una_scheda_di_formato_1_i_pulsanti_non_valgono(self):
        s = controlla.carica(repository(self, stack_con_azione(formato=1)))
        self.assertEqual(s.errori, [])
        self.assertTrue([a for a in s.avvisi if "'azioni'" in a and "formato 1" in a])
        self.assertEqual(controlla.azioni_di(s.moduli["copie"]), [])

    def test_il_file_del_pulsante_deve_esserci(self):
        self.assertTrue([e for e in self.errori(grezzi={}) if "manca il file azioni/fai.sh" in e])

    def test_il_file_deve_stare_nella_cartella_del_modulo(self):
        for file in ("../ingresso/fai.sh", "/bin/sh", "azioni/../../x.sh", "azioni/fai.py", "azioni/fai", ""):
            with self.subTest(file=file):
                errori = self.errori(stack_con_azione(azioni=[azione(file=file)]))
                self.assertTrue([e for e in errori if "'file' deve essere" in e], errori)

    def test_un_collegamento_al_posto_del_file_non_passa(self):
        radice = repository(self, grezzi={"fuori.sh": FILE_AZIONE})
        os.makedirs(os.path.join(radice, "moduli", "copie", "azioni"))
        os.symlink(os.path.join(radice, "fuori.sh"), os.path.join(radice, "moduli", "copie", "azioni", "fai.sh"))
        self.assertTrue([e for e in controlla.carica(radice).errori if "niente collegamenti" in e])

    def test_gli_argomenti_sono_solo_parole_fisse(self):
        for argomenti in (["; rm -rf /"], ["-x"], ["--ok", "$(id)"], ["--a b"], "--uno", ["--x"] * 9):
            with self.subTest(argomenti=argomenti):
                errori = self.errori(stack_con_azione(azioni=[azione(argomenti=argomenti)]))
                self.assertTrue([e for e in errori if "'argomenti'" in e], errori)

    def test_una_voce_sconosciuta_in_un_pulsante_e_un_errore(self):
        errori = self.errori(stack_con_azione(azioni=[azione(comando="rm -rf /")]))
        self.assertTrue([e for e in errori if "voce 'comando' non prevista" in e], errori)

    def test_due_pulsanti_con_lo_stesso_nome_non_passano(self):
        errori = self.errori(stack_con_azione(azioni=[azione(), azione()]))
        self.assertTrue([e for e in errori if "scritta due volte" in e], errori)

    def test_la_pagina_del_modulo(self):
        indirizzi = [{"tipo": "sottodominio", "valore": "copie", "accesso": "login"}]
        buone = ({"nome": "Apri", "sottodominio": "copie"}, {"nome": "Apri", "indirizzo": "https://esempio.org/x"})
        cattive = ({"nome": "Apri", "sottodominio": "altro"}, {"nome": "Apri", "indirizzo": "http://esempio.org"},
                   {"nome": "Apri", "indirizzo": "javascript:alert(1)"}, {"nome": "Apri"},
                   {"nome": "Apri", "sottodominio": "copie", "indirizzo": "https://esempio.org"},
                   {"nome": "", "sottodominio": "copie"}, "copie")
        for pagina in buone:
            with self.subTest(pagina=pagina):
                self.assertEqual(self.errori(stack_con_azione(indirizzi=indirizzi, pagina=pagina)), [])
        for pagina in cattive:
            with self.subTest(pagina=pagina):
                self.assertTrue(self.errori(stack_con_azione(indirizzi=indirizzi, pagina=pagina)))


class FileImpianto(unittest.TestCase):
    def leggi(self, dati):
        percorso = os.path.join(finto.cartella_temporanea(self), "impianto.json")
        with open(percorso, "w", encoding="utf-8") as f:
            f.write(dati if isinstance(dati, str) else json.dumps(dati))
        return c.leggi_impianto(percorso)

    def test_un_impianto_scritto_bene(self):
        imp = self.leggi({"formato": 1, "profilo": "centrale", "dominio": "takit.org",
                          "estensioni": ["/opt/estensioni/meteo_1"], "lavoro": "/tmp/prova", "porta": 20000})
        self.assertEqual((imp.profilo, imp.dominio, imp.estensioni, imp.lavoro, imp.porta),
                         ("centrale", "takit.org", ("/opt/estensioni/meteo_1",), "/tmp/prova", 20000))
        self.assertEqual(imp.radice, RADICE)

    def test_gli_errori_si_dicono(self):
        base = {"formato": 1, "profilo": "centrale"}
        cattivi = ("{", {"formato": 9, "profilo": "centrale"}, {"formato": 1}, dict(base, profilo="Centrale"),
                   dict(base, dominio="non un dominio"), dict(base, estensioni=["relativa/cartella"]),
                   dict(base, estensioni=["/a/../b"]), dict(base, estensioni=["/con spazio"]),
                   dict(base, estensioni=["/a:/b"]), dict(base, lavoro="qui"), dict(base, porta=80),
                   dict(base, porta=True), dict(base, sconosciuta=1))
        for dati in cattivi:
            with self.subTest(dati=dati):
                with self.assertRaises(ValueError):
                    self.leggi(dati)

    def test_un_file_che_manca(self):
        with self.assertRaises(ValueError):
            c.leggi_impianto("/non/esiste/impianto.json")


class Stato(unittest.TestCase):
    """Quello che la pagina mostra viene dalle schede."""

    def test_i_moduli_del_profilo_con_i_loro_pulsanti(self):
        stato = c.genera_stato(impianto(self, repository(self)))
        self.assertFalse(stato["fermo"])
        self.assertEqual([m["id"] for m in stato["moduli"]], ["ingresso", "identita", "copie"])
        copie = stato["moduli"][2]
        self.assertEqual(copie["azioni"], [{"id": "fai", "nome": "Fai la cosa", "descrizione": "La fa.",
                                             "evidenza": False, "conferma": "", "scorciatoia": None, "chiede": [],
                                             "consegna": None, "ogni_notte": False, "riceve": None, "minuti": 0,
                                             "da_solo": False}])
        self.assertEqual(stato["moduli"][0]["azioni"], [])
        self.assertEqual(stato["moduli"][0]["indirizzi"], [{"tipo": "porta", "mostra": "porta 443", "accesso": "pubblico"}])

    def test_il_file_e_gli_argomenti_non_arrivano_alla_pagina(self):
        testo = json.dumps(c.genera_stato(impianto(self, repository(self))))
        self.assertNotIn("fai.sh", testo)
        self.assertNotIn("--uno", testo)

    def test_il_disegno_scelto_nella_scheda_arriva_alla_pagina(self):
        stato = c.genera_stato(impianto(self, repository(self, stack_con_azione(icona="archivio"))))
        self.assertEqual([m["icona"] for m in stato["moduli"]], ["", "", "archivio"])
        self.assertTrue(controlla.carica(repository(self, stack_con_azione(icona="inventata"))).errori)
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        for nome in controlla.ICONE:
            self.assertIn(f" {nome}:'<", pagina, f"la pagina non sa disegnare '{nome}'")

    def test_la_pagina_propria_ha_bisogno_del_dominio(self):
        stack = stack_con_azione(indirizzi=[{"tipo": "sottodominio", "valore": "copie", "accesso": "login"}],
                                 pagina={"nome": "Apri le copie", "sottodominio": "copie"})
        radice = repository(self, stack)
        con = c.genera_stato(impianto(self, radice))["moduli"][2]
        senza = c.genera_stato(impianto(self, radice, dominio=""))["moduli"][2]
        self.assertEqual(con["apri"], {"nome": "Apri le copie", "url": "https://copie.esempio.org/"})
        self.assertEqual(con["indirizzi"][0]["mostra"], "copie.esempio.org")
        self.assertIsNone(senza["apri"])

    def test_un_modulo_aggiunto_da_un_estensione_compare_da_solo(self):
        estensione = finto.scrivi_estensione(self, "mia-estensione", {
            "moduli": {"radar": finto.modulo("radar", formato=2, azioni=[azione(file="azioni/vai.sh")])},
            "profili": {"centrale-piu": finto.profilo("centrale-piu", ["radar"], estende="centrale")}})
        os.makedirs(os.path.join(estensione, "moduli", "radar", "azioni"))
        with open(os.path.join(estensione, "moduli", "radar", "azioni", "vai.sh"), "w") as f:
            f.write(FILE_AZIONE)
        stato = c.genera_stato(impianto(self, repository(self), [estensione], "centrale-piu"))
        self.assertEqual(stato["errori"], [])
        radar = stato["moduli"][-1]
        self.assertEqual((radar["id"], radar["estensione"], len(radar["azioni"])), ("radar", "mia-estensione", 1))

    def test_con_le_schede_sbagliate_la_console_si_ferma(self):
        stato = c.genera_stato(impianto(self, repository(self, grezzi={})))
        self.assertTrue(stato["fermo"])
        self.assertTrue(stato["errori"])

    def test_un_profilo_che_non_esiste_si_dice(self):
        stato = c.genera_stato(impianto(self, repository(self), profilo="inventato"))
        self.assertTrue(stato["fermo"])
        self.assertIn("inventato", stato["errori"][0])
        self.assertEqual(stato["moduli"], [])


class Lavori(unittest.TestCase):
    """Chi lavora ricontrolla tutto prima di lanciare un file."""

    def setUp(self):
        self.radice = repository(self)
        self.imp = impianto(self, self.radice)
        self.segno = os.path.join(self.radice, "moduli", "copie", "segno.txt")

    def test_un_pulsante_lancia_il_suo_file_con_gli_argomenti_fissi(self):
        esito = c.esegui_lavoro(self.imp, lavoro())
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertEqual(esito["nome"], "Copie: Fai la cosa")
        self.assertIn("argomenti: --uno --due=2", esito["uscita"])
        self.assertIn("modulo: copie", esito["uscita"])
        self.assertIn("utente: anna", esito["uscita"])
        self.assertIn("qui: " + os.path.realpath(os.path.join(self.radice, "moduli", "copie")), esito["uscita"])
        self.assertIn("verde\n", esito["uscita"])
        self.assertNotIn("\x1b", esito["uscita"])
        self.assertTrue(os.path.exists(self.segno))

    def test_il_risultato_resta_e_compare_nello_stato(self):
        c.esegui_lavoro(self.imp, lavoro())
        stato = c.genera_stato(self.imp)
        self.assertEqual(stato["esiti"][0]["nome"], "Copie: Fai la cosa")
        self.assertNotIn("uscita", stato["esiti"][0])
        self.assertEqual(stato["moduli"][2]["ultimo"]["id"], "0123456789abcdef")
        self.assertIsNone(stato["moduli"][0]["ultimo"])

    def test_l_ambiente_di_chi_lavora_non_passa_al_file(self):
        os.environ["SEGRETO_DI_PROVA"] = "non-deve-passare"
        self.addCleanup(os.environ.pop, "SEGRETO_DI_PROVA")
        with open(os.path.join(self.radice, "moduli", "copie", "azioni", "fai.sh"), "w") as f:
            f.write("#!/bin/bash\nenv\n")
        esito = c.esegui_lavoro(self.imp, lavoro())
        self.assertNotIn("non-deve-passare", esito["uscita"])
        self.assertIn("TAKIT_PROFILO=centrale", esito["uscita"])

    def rifiutato(self, richiesta, parola):
        esito = c.esegui_lavoro(self.imp, richiesta)
        self.assertEqual(esito["codice"], 2)
        self.assertIn(parola, esito["uscita"])
        self.assertFalse(os.path.exists(self.segno), "il file e' stato lanciato lo stesso")

    def test_un_modulo_fuori_dal_profilo_non_si_lancia(self):
        stack = stack_con_azione()
        stack["profili"]["centrale"]["moduli"] = ["ingresso", "identita"]
        stack["profili"]["altro"] = finto.profilo("altro", ["copie"], esterni=["archivio-s3"])
        self.radice = repository(self, stack)
        self.imp = impianto(self, self.radice)
        self.segno = os.path.join(self.radice, "moduli", "copie", "segno.txt")
        self.rifiutato(lavoro(), "non fa parte del profilo")

    def test_un_pulsante_che_la_scheda_non_ha_non_si_lancia(self):
        self.rifiutato(lavoro(aid="altro"), "non ha l'azione")

    def test_con_le_schede_sbagliate_non_si_lancia_nulla(self):
        with open(os.path.join(self.radice, "moduli", "ingresso", "modulo.json"), "w") as f:
            f.write("{")
        self.rifiutato(lavoro(), "le schede hanno errori")

    def test_un_file_che_altri_possono_cambiare_non_si_lancia(self):
        os.chmod(os.path.join(self.radice, "moduli", "copie", "azioni", "fai.sh"), 0o666)
        self.rifiutato(lavoro(), "puo' essere modificato da altri")

    def test_una_cartella_che_altri_possono_cambiare_non_si_lancia(self):
        os.chmod(os.path.join(self.radice, "moduli", "copie", "azioni"), 0o777)
        self.rifiutato(lavoro(), "puo' essere modificato da altri")

    def test_le_richieste_scritte_male_si_buttano(self):
        cattive = ({"tipo": "azione"}, lavoro(lid="corto"), lavoro(mid="../copie"), lavoro(aid="fai;id"),
                   lavoro(utente="uno due"), dict(lavoro(), tipo="comando"), dict(lavoro(), modulo=7))
        for richiesta in cattive:
            with self.subTest(richiesta=richiesta):
                self.assertIsNone(c.esegui_lavoro(self.imp, richiesta))
        self.assertEqual(os.listdir(self.imp.p(*c.ESITI)), [])
        self.assertFalse(os.path.exists(self.segno))

    def test_la_coda_si_svuota_anche_con_file_strani(self):
        coda = self.imp.p(*c.LAVORI)
        with open(os.path.join(coda, "001-rotto.json"), "w") as f:
            f.write("{")
        with open(os.path.join(coda, "002-enorme.json"), "w") as f:
            f.write(json.dumps(dict(lavoro(), x="y" * (c.LAVORO_MAX + 100))))
        os.symlink(os.path.join(self.radice, "moduli", "copie", "modulo.json"), os.path.join(coda, "003-finto.json"))
        with open(os.path.join(coda, "004-buono.json"), "w") as f:
            json.dump(lavoro(), f)
        self.assertEqual(c.cmd_lavora(self.imp), 0)
        self.assertEqual(os.listdir(coda), [])
        stato = c.leggi_json(self.imp.p(*c.STATO))
        self.assertEqual([e["nome"] for e in stato["esiti"]], ["Copie: Fai la cosa"])
        self.assertFalse(os.path.exists(self.imp.p(*c.IN_CORSO)))

    def test_un_file_che_non_finisce_viene_fermato(self):
        codice, uscita = c.lancia_e_segui(["/bin/bash", "-c", "echo parto; sleep 30"], self.radice,
                                          {"PATH": "/usr/bin:/bin"}, os.path.join(self.imp.lavoro, "vivo.txt"), attesa=1)
        self.assertEqual(codice, 124)
        self.assertIn("parto", uscita)
        self.assertIn("ERRORE: fermato", uscita)

    def test_di_un_testo_lunghissimo_restano_l_inizio_e_la_fine(self):
        """Trovato sul server di prova: una costruzione fallita stampava migliaia di righe e il motivo,
        che stava in fondo, veniva tagliato via."""
        comando = ["/bin/bash", "-c", "echo PRIMA RIGA; for i in $(seq 1 6000); do echo riga numero $i di riempimento; done; "
                                      "echo 'ERRORE: il motivo vero sta qui in fondo'; exit 7"]
        codice, uscita = c.lancia_e_segui(comando, self.radice, {"PATH": "/usr/bin:/bin"}, None)
        self.assertEqual(codice, 7)
        self.assertTrue(uscita.startswith("PRIMA RIGA"))
        self.assertIn("ERRORE: il motivo vero sta qui in fondo", uscita[-200:])
        self.assertIn("riga numero 6000 di riempimento", uscita)
        self.assertIn("sono state tolte", uscita)
        self.assertLess(len(uscita), 62000)

    def test_si_tengono_solo_gli_ultimi_risultati(self):
        for i in range(c.ESITI_TENUTI + 3):
            c.salva_esito(self.imp, {"id": f"{i:016x}", "codice": 0})
        self.assertEqual(len(os.listdir(self.imp.p(*c.ESITI))), c.ESITI_TENUTI)


class ServizioWeb(unittest.TestCase):
    """Il servizio web non lancia nulla: controlla chi chiede e mette in coda."""

    def setUp(self):
        self.imp = impianto(self, repository(self))
        c.cmd_lavora(self.imp)      # scrive lo stato, come farebbe sul server
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), c.gestore_per(c.Servizio(self.imp)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def chiedi(self, metodo, percorso, corpo=None, **intestazioni):
        k = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=5)
        self.addCleanup(k.close)
        k.request(metodo, percorso, body=None if corpo is None else json.dumps(corpo), headers=intestazioni)
        r = k.getresponse()
        testo = r.read().decode("utf-8")
        return r.status, (json.loads(testo) if r.getheader("Content-Type", "").startswith("application/json") else testo)

    def premi(self, corpo, **intestazioni):
        base = {"X-Authentik-Username": "anna", "X-Takit-Console": "1"}
        base.update(intestazioni)
        return self.chiedi("POST", "/api/azione", corpo, **{k: v for k, v in base.items() if v is not None})

    def metti_un_riavvio(self, evento=1765567680):
        """Un riavvio non chiesto, come lo scrive la sorveglianza nello stato."""
        stato = c.leggi_json(self.imp.p(*c.STATO))
        stato["controlli"] = [{"id": "riavvio", "nome": "Riavvii del server", "tipo": "avviso", "testo": "Il server è ripartito.",
                               "evento": evento},
                              {"id": "disco", "nome": "Spazio sul disco", "tipo": "avviso", "testo": "Pieno all'85%."}]
        c.scrivi_json(self.imp.p(*c.STATO), stato)

    def test_un_fatto_della_sorveglianza_si_segna_come_visto(self):
        # (13/12/2026) Andrea: il riavvio restava tra le cose da fare "nonostante gli ulteriori controlli e aggiornamenti"
        self.metti_un_riavvio()
        def visto(corpo, **i):
            intestazioni = dict({"X-Authentik-Username": "anna", "X-Takit-Console": "1"}, **i)
            return self.chiedi("POST", "/api/visto", corpo, **{k: x for k, x in intestazioni.items() if x is not None})
        for cattivo in (None, [], {"id": "riavvio"}, {"id": "riavvio", "evento": "1765567680"}, {"id": "riavvio", "evento": True},
                        {"id": "riavvio", "evento": 1765567680, "altro": 1}):
            self.assertEqual(visto(cattivo)[0], 400, cattivo)
        self.assertEqual(visto({"id": "riavvio", "evento": 1})[0], 404)            # un fatto che non c'e'
        self.assertEqual(visto({"id": "disco", "evento": 1765567680})[0], 404)     # un controllo, non un fatto
        self.assertEqual(visto({"id": "riavvio", "evento": 1765567680}, **{"X-Takit-Console": None})[0], 403)
        self.assertEqual(visto({"id": "riavvio", "evento": 1765567680}), (200, {"ok": True}))
        stato = self.chiedi("GET", "/api/stato", **{"X-Authentik-Username": "anna"})[1]
        riavvio, disco = stato["controlli"]
        self.assertEqual(riavvio["visto"]["da"], "anna")
        self.assertNotIn("visto", disco)
        # un riavvio nuovo torna tra le cose da fare
        self.metti_un_riavvio(evento=1765600000)
        self.assertNotIn("visto", self.chiedi("GET", "/api/stato", **{"X-Authentik-Username": "anna"})[1]["controlli"][0])
        # il segno lo scrive il servizio web, nella sua cartella
        self.assertTrue(os.path.isfile(self.imp.p(*c.VISTI)))
        self.assertEqual(c.VISTI[0], "servizio")

    def test_senza_login_non_si_vede_nulla(self):
        for percorso in ("/", "/api/stato", "/api/esito?id=0123456789abcdef"):
            self.assertEqual(self.chiedi("GET", percorso)[0], 403)
        self.assertEqual(self.chiedi("GET", "/", **{"X-Authentik-Username": "uno due"})[0], 403)

    def test_con_il_login_si_vedono_pagina_e_stato(self):
        codice, pagina = self.chiedi("GET", "/", **{"X-Authentik-Username": "anna"})
        self.assertEqual(codice, 200)
        self.assertIn("Console takit", pagina)
        self.assertNotIn("@@VERSIONE@@", pagina)
        codice, stato = self.chiedi("GET", "/api/stato", **{"X-Authentik-Username": "anna"})
        self.assertEqual((codice, stato["utente"], stato["in_corso"], stato["in_coda"]), (200, "anna", None, False))
        self.assertEqual(len(stato["moduli"]), 3)

    def test_un_pulsante_mette_in_coda_e_basta(self):
        codice, risposta = self.premi({"modulo": "copie", "azione": "fai"})
        self.assertEqual(codice, 200)
        coda = os.listdir(self.imp.p(*c.LAVORI))
        self.assertEqual(len(coda), 1)
        richiesta = c.leggi_json(self.imp.p(*c.LAVORI, coda[0]))
        self.assertEqual({k: richiesta[k] for k in ("tipo", "id", "utente", "modulo", "azione")},
                         {"tipo": "azione", "id": risposta["id"], "utente": "anna", "modulo": "copie", "azione": "fai"})
        self.assertEqual(os.listdir(self.imp.p(*c.ESITI)), [])
        self.assertEqual(self.chiedi("GET", "/api/stato", **{"X-Authentik-Username": "anna"})[1]["in_coda"], True)
        self.assertEqual(self.premi({"modulo": "copie", "azione": "fai"})[0], 409)    # uno alla volta
        c.cmd_lavora(self.imp)
        codice, esito = self.chiedi("GET", "/api/esito?id=" + risposta["id"], **{"X-Authentik-Username": "anna"})
        self.assertEqual((codice, esito["codice"], esito["utente"]), (200, 0, "anna"))

    def test_le_richieste_che_non_vengono_dalla_pagina_si_rifiutano(self):
        buona = {"modulo": "copie", "azione": "fai"}
        self.assertEqual(self.premi(buona, **{"X-Takit-Console": None})[0], 403)
        self.assertEqual(self.premi(buona, **{"X-Authentik-Username": None})[0], 403)
        self.assertEqual(self.premi(buona, Origin="https://altro.esempio.org")[0], 403)
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])

    def test_si_puo_chiedere_solo_quello_che_c_e_nelle_schede(self):
        self.assertEqual(self.premi({"modulo": "copie", "azione": "altro"})[0], 404)
        self.assertEqual(self.premi({"modulo": "ingresso", "azione": "fai"})[0], 404)
        for corpo in ({"modulo": "../copie", "azione": "fai"}, {"modulo": "copie"}, ["copie", "fai"], "copie",
                      {"modulo": "copie", "azione": "fai; id"}):
            with self.subTest(corpo=corpo):
                self.assertEqual(self.premi(corpo)[0], 400)
        self.assertEqual(self.chiedi("POST", "/api/altro", {}, **{"X-Authentik-Username": "anna",
                                                                 "X-Takit-Console": "1"})[0], 404)
        self.assertEqual(self.chiedi("GET", "/api/esito?id=../../etc", **{"X-Authentik-Username": "anna"})[0], 400)
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])

    def test_con_le_schede_sbagliate_i_pulsanti_sono_fermi(self):
        os.unlink(os.path.join(self.imp.radice, "moduli", "copie", "azioni", "fai.sh"))
        c.cmd_lavora(self.imp)
        self.assertEqual(self.premi({"modulo": "copie", "azione": "fai"})[0], 409)


class Anteprima(unittest.TestCase):
    def test_e_un_file_solo_con_dentro_lo_stato(self):
        stack = stack_con_azione(descrizione="Chiude </script><b>male</b> la pagina.")
        imp = impianto(self, repository(self, stack))
        c.esegui_lavoro(imp, lavoro())
        pagina = c.anteprima(imp)
        self.assertIn("window.STATO_FINTO=", pagina)
        self.assertEqual(pagina.count("</script>"), 2)
        self.assertNotIn('"/icona.svg"', pagina)
        self.assertNotIn("@@VERSIONE@@", pagina)
        dentro = json.loads(re.search(r"window\.STATO_FINTO=(.*?);</script>", pagina, re.S).group(1))
        self.assertEqual(dentro["stato"]["moduli"][2]["descrizione"], "Chiude </script><b>male</b> la pagina.")
        self.assertIn("argomenti: --uno --due=2", dentro["esiti"]["0123456789abcdef"]["uscita"])

    @unittest.skipUnless(shutil.which("node"), "node non c'e': prova saltata")
    def test_la_pagina_non_ha_errori_di_scrittura(self):
        pezzi = re.findall(r"<script[^>]*>(.*?)</script>", c.leggi_pagina(), re.S)
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as f:
            f.write("\n".join(pezzi))
            f.flush()
            r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class ChiedonoIModuli(unittest.TestCase):
    """Il comando "chiedi": un programma di un modulo, da amministratore del server, mette in coda un pulsante della
    console. Oggi la rete radio (mesh2tak dalla 1.22.0): rileggere gli indirizzi quando cambiano i gateway, e
    aggiornarsi quando dalla sua pagina si preme "Aggiorna il server". Solo quei pulsanti, e solo per chi c'e'."""

    def setUp(self):
        self.lavoro = finto.cartella_temporanea(self)
        self.imp = c.Impianto("centrale", radice=RADICE, dominio="esempio.org", lavoro=self.lavoro)
        vecchio = os.environ.get("TAKIT_PROVA_CHIEDI")
        os.environ["TAKIT_PROVA_CHIEDI"] = "1"
        self.addCleanup(lambda: os.environ.pop("TAKIT_PROVA_CHIEDI", None) if vecchio is None
                        else os.environ.__setitem__("TAKIT_PROVA_CHIEDI", vecchio))

    def chiedi(self, modulo, azione, utente="andrea"):
        uscita, errori = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(errori):
            codice = c.cmd_chiedi(self.imp, modulo, azione, utente)
        return codice, uscita.getvalue() + errori.getvalue()

    def coda(self):
        try:
            nomi = sorted(os.listdir(self.imp.p(*c.LAVORI)))
        except OSError:
            return []
        lavori = []
        for nome in nomi:
            with open(self.imp.p(*c.LAVORI, nome)) as f:
                lavori.append(json.load(f))
        return lavori

    def test_rileggere_gli_indirizzi_e_cercare_gli_aggiornamenti(self):
        detti = []
        for azione in ("rileggi-indirizzi", "aggiornamenti"):
            codice, testo = self.chiedi("sistema", azione, "rete-radio")
            self.assertEqual(codice, 0, testo)
            detti.append(testo.strip())
        lavori = self.coda()
        self.assertEqual(sorted((x["tipo"], x["modulo"], x["azione"], x["utente"]) for x in lavori),
                         [("azione", "sistema", "aggiornamenti", "rete-radio"), ("azione", "sistema", "rileggi-indirizzi", "rete-radio")])
        self.assertEqual(sorted(x["id"] for x in lavori), sorted(detti))      # scrive il numero del lavoro
        for x in lavori:
            self.assertRegex(x["id"], r"^[0-9a-f]{16}$")

    def test_aggiornare_un_modulo_solo_se_e_installato(self):
        codice, testo = self.chiedi("rete-radio", "sistema-aggiorna")
        self.assertEqual(codice, 2)
        self.assertIn("da qui non si può richiedere sistema-aggiorna a rete-radio", testo)
        with open(self.imp.p("installati.json"), "w") as f:
            json.dump({"rete-radio": {"quando": 1, "acceso": True}}, f)
        codice, testo = self.chiedi("rete-radio", "sistema-aggiorna", "andrea")
        self.assertEqual(codice, 0, testo)
        self.assertEqual([(x["modulo"], x["azione"], x["utente"]) for x in self.coda()],
                         [("rete-radio", "sistema-aggiorna", "andrea")])

    def test_il_resto_non_si_puo_chiedere(self):
        with open(self.imp.p("installati.json"), "w") as f:
            json.dump({"rete-radio": {"quando": 1, "acceso": True}}, f)
        for modulo, azione, pezzo in (("sistema", "libera-spazio", "non si può richiedere"),
                                      ("sistema", "aggiorna-stack", "non si può richiedere"),
                                      ("sistema", "sistema-disinstalla", "non si può richiedere"),
                                      ("rete-radio", "sistema-disinstalla", "non si può richiedere"),
                                      ("rete-radio", "esporta", "non si può richiedere"),
                                      ("meteo", "prova", "non è presente su questo server")):
            with self.subTest(modulo=modulo, azione=azione):
                codice, testo = self.chiedi(modulo, azione)
                self.assertEqual(codice, 2)
                self.assertIn(pezzo, testo)
        for utente in ("", "a b", "../x", "-x", "x" * 65):
            with self.subTest(utente=utente):
                self.assertEqual(self.chiedi("sistema", "rileggi-indirizzi", utente)[0], 2)
        self.assertEqual(self.coda(), [])

    def test_solo_l_amministratore_del_server(self):
        if os.geteuid() == 0:
            self.skipTest("qui le prove girano da amministratore")
        os.environ.pop("TAKIT_PROVA_CHIEDI")
        codice, testo = self.chiedi("sistema", "rileggi-indirizzi")
        self.assertEqual(codice, 1)
        self.assertIn("solo l'amministratore del server", testo)
        self.assertEqual(self.coda(), [])

    def test_dal_programma_come_lo_chiama_la_rete_radio(self):
        file = os.path.join(finto.cartella_temporanea(self), "impianto.json")
        with open(file, "w") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "lavoro": self.lavoro}, f)
        r = subprocess.run([sys.executable, os.path.join(RADICE, "console", "takit_console.py"), "chiedi", "--impianto", file,
                            "--modulo", "sistema", "--azione", "rileggi-indirizzi", "--utente", "rete-radio"],
                           capture_output=True, text=True, timeout=60, env=dict(os.environ, TAKIT_PROVA_CHIEDI="1"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([x["id"] for x in self.coda()], [r.stdout.strip()])


class RepositoryVero(unittest.TestCase):
    """La prova di uscita della tappa: un modulo aggiunto da fuori compare con la sua linguetta e un suo
    pulsante, senza toccare la console."""

    def impianto(self, profilo, estensioni=()):
        return impianto(self, RADICE, estensioni, profilo, "lab.esempio.org")

    def test_il_modulo_di_esempio_porta_il_suo_pulsante(self):
        imp = self.impianto("centrale-con-meteo", [ESEMPIO])
        stato = c.genera_stato(imp)
        self.assertEqual(stato["errori"], [])
        meteo = next(m for m in stato["moduli"] if m["id"] == "meteo-esempio")
        self.assertEqual(meteo["estensione"], "estensione-di-esempio")
        self.assertEqual([a["id"] for a in meteo["azioni"]], ["prova"])
        self.assertEqual(meteo["apri"]["url"], "https://meteo.lab.esempio.org/")
        esito = c.esegui_lavoro(imp, lavoro("meteo-esempio", "prova"))
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertIn("modulo: meteo-esempio", esito["uscita"])
        self.assertIn("modo: breve", esito["uscita"])

    def test_la_console_non_sa_nulla_del_modulo_di_esempio(self):
        for file in ("takit_console.py", "pagina.html"):
            with open(os.path.join(RADICE, "console", file), encoding="utf-8") as f:
                self.assertNotIn("meteo", f.read().lower(), file)

    def test_senza_l_estensione_il_modulo_di_esempio_non_c_e(self):
        stato = c.genera_stato(self.impianto("centrale"))
        self.assertEqual(stato["errori"], [])
        self.assertNotIn("meteo-esempio", [m["id"] for m in stato["moduli"]])
        self.assertIn("sistema", [m["id"] for m in stato["moduli"]])
        self.assertNotIn("console", [m["id"] for m in stato["moduli"]])      # si chiamava cosi' fino al 19/11/2026

    def test_i_pulsanti_della_console_funzionano(self):
        imp = self.impianto("centrale-con-meteo", [ESEMPIO])
        controllo = c.esegui_lavoro(imp, lavoro("sistema", "controlla"))
        self.assertEqual(controllo["codice"], 0, controllo["uscita"])
        self.assertIn("Le schede stanno insieme", controllo["uscita"])
        piano = c.esegui_lavoro(imp, lavoro("sistema", "piano", lid="fedcba9876543210"))
        self.assertEqual(piano["codice"], 0, piano["uscita"])
        self.assertIn("meteo-esempio", piano["uscita"])       # il piano vede anche l'estensione

    def test_tutti_i_file_dei_pulsanti_sono_scritti_bene(self):
        s = controlla.carica(RADICE, [ESEMPIO])
        visti = 0
        for mid, m in s.moduli.items():
            for a in controlla.azioni_di(m):
                percorso, perche = c.file_sicuro(s.cartella_di[mid], a["file"])
                self.assertEqual(perche, "", f"{mid}/{a['file']}")
                r = subprocess.run(["bash", "-n", percorso], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                visti += 1
        self.assertGreaterEqual(visti, 3)


if __name__ == "__main__":
    unittest.main()
