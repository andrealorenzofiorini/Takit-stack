"""L'allarme da fuori (il "campanello") impostato dalla console, e gli avvisi trattenuti mentre lo stack rifa' da solo
delle installazioni (alfa.41, 24/11/2026).

La sorveglianza gira sul server che sorveglia: se il server si spegne o resta senza rete non puo' scrivere a nessuno.
Il meccanismo per farsi sentire da un servizio esterno c'era, ma si impostava solo scrivendo due file a mano."""
import http.server
import json
import os
import stat
import sys
import threading
import time
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import impianto as lib  # noqa: E402
import salute  # noqa: E402
import takit_console as c  # noqa: E402
from prova_salute_copie import Banco, modulo3, porta_chiusa, servizio_finto  # noqa: E402


def servizio_esterno(prova):
    """Il servizio fuori dal server, finto: risponde 200 a /ping/<codice giusto>, 404 al resto; conta le chiamate."""
    class Gestore(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            prova.chiamate.append(self.path)
            self.send_response(200 if self.path == "/ping/codice-giusto" else 404)
            self.end_headers()
            self.wfile.write(b"OK")

        def log_message(self, *a):
            pass

    prova.chiamate = []
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gestore)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    prova.addCleanup(s.server_close)
    prova.addCleanup(s.shutdown)
    return f"http://127.0.0.1:{s.server_address[1]}/ping/codice-giusto"


class Indirizzo(unittest.TestCase):
    def test_solo_un_indirizzo_https_fuori_da_questo_server(self):
        buoni = ("https://hc-ping.com/1b2c3d4e-0000-4000-8000-123456789abc", "https://heartbeat.uptimerobot.com/m123-abc",
                 "https://uptime.betterstack.com/api/v1/heartbeat/AbC123", "https://esempio.org:8443/ping/x")
        for x in buoni:
            self.assertEqual(salute.difetto_del_campanello(x, "takit.example"), "", x)
        for x in ("", "hc-ping.com/abc", "http://hc-ping.com/abc", "https://localhost/abc", "https://hc-ping.com/a b",
                  "https://hc-ping.com/abc?x=1", "https://hc-ping.com/a$b", "https://hc-ping.com/" + "a" * 200,
                  "ftp://hc-ping.com/abc", "https://hc-ping.com/abc\nALTRO=1", "http://127.0.0.1:8000/ping/x"):
            self.assertIn("deve cominciare con https://", salute.difetto_del_campanello(x, "takit.example"), x)
        # un indirizzo di questo stesso server non serve a niente
        for x in ("https://takit.example/ping", "https://admin.takit.example/ping", "https://ADMIN.Takit.Example/ping"):
            self.assertIn("questo stesso server", salute.difetto_del_campanello(x, "takit.example"), x)
        self.assertEqual(salute.difetto_del_campanello("https://nontakit.example/ping", "takit.example"), "")


class DallaConsole(Banco):
    def setUp(self):
        self.imp = self.prepara({"uno": modulo3("uno")})
        self.buono = servizio_esterno(self)
        os.environ["TAKIT_PROVA_CAMPANELLO"] = "1"
        self.addCleanup(os.environ.pop, "TAKIT_PROVA_CAMPANELLO", None)

    def riletto(self):
        return lib.leggi_impianto(self.file_impianto)

    def test_si_imposta_solo_se_il_servizio_risponde(self):
        os.chmod(self.file_impianto, 0o640)
        os.chmod(self.imp.segreti, 0o600)
        # un indirizzo scritto male, uno di questo server, uno che il servizio non conosce: non cambia niente
        for indirizzo, detto in (("hc-ping.com/abc", "deve cominciare con https://"),
                                 ("https://admin.esempio.org/ping", "questo stesso server"),
                                 (self.buono.replace("codice-giusto", "codice-sbagliato"), "ha risposto 404")):
            codice, testo = self.zitto(salute.imposta_il_campanello, self.file_impianto, self.imp, indirizzo + "\n")
            self.assertEqual(codice, 1, testo)
            self.assertIn(detto, testo)
            self.assertIn("Non ho cambiato niente", testo)
            self.assertFalse(self.riletto().campanello)
            self.assertNotIn(salute.SEGRETO_DEL_CAMPANELLO, lib.leggi_segreti(self.imp))
        self.assertEqual(self.chiamate, ["/ping/codice-sbagliato"])                 # i primi due non sono nemmeno partiti
        # quello giusto: prima lo chiama, poi lo salva
        codice, testo = self.zitto(salute.imposta_il_campanello, self.file_impianto, self.imp, "  " + self.buono + "\n")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Allarme da fuori impostato: la prima chiamata a 127.0.0.1 è riuscita.", testo)
        self.assertIn("ogni quanto aspettarsi la chiamata, 5 minuti; quanto aspettare prima di avvisare, 15 minuti", testo)
        self.assertNotIn("codice-giusto", testo)                                    # l'indirizzo e' un segreto: non si ripete
        imp = self.riletto()
        self.assertTrue(imp.campanello)
        self.assertEqual(lib.leggi_segreti(imp)[salute.SEGRETO_DEL_CAMPANELLO], self.buono)
        self.assertIn("PORTALE_TOKEN", lib.leggi_segreti(imp))                      # gli altri segreti restano
        self.assertEqual(lib.leggi_json(self.file_impianto)["posta"]["mittente"], "takit@esempio.org")
        # i due file tengono i permessi che avevano: l'impianto lo legge il servizio web, i segreti solo l'amministratore
        self.assertEqual(stat.S_IMODE(os.stat(self.file_impianto).st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(os.stat(imp.segreti).st_mode), 0o600)
        # la console lo sa, senza mostrare l'indirizzo
        stato = c.genera_stato(imp)
        self.assertEqual(stato["campanello"], {"impostato": True, "ultimo": ""})
        self.assertNotIn("codice-giusto", json.dumps(stato))

    def test_si_prova_e_si_toglie(self):
        codice, testo = self.zitto(salute.prova_il_campanello, self.imp)
        self.assertEqual(codice, 1)
        self.assertIn("non è impostato", testo)
        self.assertEqual(self.zitto(salute.togli_il_campanello, self.file_impianto, self.imp)[0], 0)
        self.zitto(salute.imposta_il_campanello, self.file_impianto, self.imp, self.buono)
        imp = self.riletto()
        codice, testo = self.zitto(salute.prova_il_campanello, imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ 127.0.0.1 ha risposto: la chiamata arriva.", testo)
        self.assertEqual(self.chiamate, ["/ping/codice-giusto"] * 2)
        codice, testo = self.zitto(salute.togli_il_campanello, self.file_impianto, imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Allarme da fuori tolto", testo)
        self.assertIn("nessuno viene avvisato", testo)
        imp = self.riletto()
        self.assertFalse(imp.campanello)
        self.assertNotIn(salute.SEGRETO_DEL_CAMPANELLO, lib.leggi_segreti(imp))
        self.assertNotIn("campanello", lib.leggi_json(self.file_impianto))
        self.assertEqual(c.genera_stato(imp)["campanello"], {"impostato": False, "ultimo": ""})

    def test_dai_comandi_l_indirizzo_arriva_sull_ingresso(self):
        with mock.patch.object(sys, "stdin", __import__("io").StringIO(self.buono + "\n")):
            codice, testo = self.zitto(salute.main, ["campanello-imposta", "--impianto", self.file_impianto])
        self.assertEqual(codice, 0, testo)
        self.assertEqual(self.zitto(salute.main, ["campanello-prova", "--impianto", self.file_impianto])[0], 0)
        self.assertEqual(self.zitto(salute.main, ["campanello-togli", "--impianto", self.file_impianto])[0], 0)
        self.assertFalse(self.riletto().campanello)


class NelGiro(Banco):
    def setUp(self):
        self.acceso = servizio_finto(self)
        self.imp = self.prepara({"web": modulo3("web", controllo={"tipo": "http", "bersaglio": "pagina",
                                                                 "porta": self.acceso.server_address[1]})})
        self.buono = servizio_esterno(self)
        os.environ["TAKIT_PROVA_CAMPANELLO"] = "1"
        self.addCleanup(os.environ.pop, "TAKIT_PROVA_CAMPANELLO", None)
        self.zitto(salute.imposta_il_campanello, self.file_impianto, self.imp, self.buono)
        self.imp = lib.leggi_impianto(self.file_impianto)
        self.chiamate.clear()

    def ultimo(self):
        return lib.leggi_json(self.imp.p(*salute.FILE))["campanello"]

    def test_suona_quando_tutto_risponde_e_tace_quando_un_modulo_e_fermo(self):
        self.zitto(salute.giro, self.imp)
        self.assertEqual((self.chiamate, self.ultimo()), (["/ping/codice-giusto"], "suonato"))
        self.assertEqual(c.genera_stato(self.imp)["campanello"], {"impostato": True, "ultimo": "suonato"})
        self.acceso.shutdown()
        self.acceso.server_close()
        self.zitto(salute.giro, self.imp)                        # un giro fallito non basta a dirlo fermo: suona ancora
        self.assertEqual(len(self.chiamate), 2)
        self.zitto(salute.giro, self.imp)                        # fermo: non suona, e il servizio fuori se ne accorgera'
        self.assertEqual((len(self.chiamate), self.ultimo()), (2, ""))
        # durante una pausa degli avvisi (lavori in corso, moduli fermi apposta) suona lo stesso: il server c'e'
        self.zitto(salute.pausa, self.imp, 30)
        self.zitto(salute.giro, self.imp)
        self.assertEqual((len(self.chiamate), self.ultimo()), (3, "suonato"))

    def test_se_il_servizio_non_si_raggiunge_resta_scritto(self):
        lib.cambia_segreti(self.imp, {salute.SEGRETO_DEL_CAMPANELLO: f"http://127.0.0.1:{porta_chiusa()}/ping/x"})
        codice, testo = self.zitto(salute.giro, self.imp)
        self.assertEqual((codice, self.ultimo()), (0, "non raggiunto"))             # il giro non si ferma per questo
        self.assertEqual(c.genera_stato(self.imp)["campanello"]["ultimo"], "non raggiunto")
        codice, testo = self.zitto(salute.prova_il_campanello, self.imp)
        self.assertEqual(codice, 1)
        self.assertIn("non si raggiunge", testo)


class SchedaEPagina(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(RADICE, "moduli", "sorveglianza", "modulo.json"), encoding="utf-8") as f:
            self.scheda = json.load(f)
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            self.pagina = f.read()

    def test_i_tre_pulsanti_sono_nella_scheda_della_sorveglianza(self):
        azioni = {a["id"]: a for a in self.scheda["azioni"]}
        imposta = azioni["campanello"]
        # l'indirizzo e' un segreto: non compare nel risultato e la pagina non lo ricorda
        self.assertEqual([(x["id"], x["tipo"]) for x in imposta["chiede"]], [("indirizzo", "password")])
        self.assertIn("password", c.TIPI_SEGRETI)
        self.assertTrue(azioni["campanello-togli"]["conferma"])
        self.assertFalse(azioni["campanello-prova"].get("conferma") or azioni["campanello-prova"].get("chiede"))
        for a in ("campanello", "campanello-prova", "campanello-togli"):
            percorso = os.path.join(RADICE, "moduli", "sorveglianza", azioni[a]["file"])
            self.assertTrue(os.access(percorso, os.X_OK), percorso)
        self.assertEqual(controlla.carica(RADICE).errori, [])

    def test_la_pagina_lo_dice_finche_non_e_impostato(self):
        t = self.pagina
        self.assertIn('if(!stato.campanello.impostato)cose.push({tipo:"avviso",titolo:"Se il server si spegne, nessuno ti avvisa",', t)
        self.assertIn('azione:{nome:"Apri Sorveglianza",vai:"sorveglianza"}});', t)
        self.assertIn('else if(stato.campanello.ultimo==="non raggiunto")cose.push({tipo:"avviso",titolo:"L\'allarme da fuori non si raggiunge",', t)
        # "Prova" e "Togli" si vedono solo quando e' impostato
        self.assertIn('(stato.campanello&&stato.campanello.impostato)||(a.id!=="campanello-prova"&&a.id!=="campanello-togli")', t)
        self.assertIn('"Allarme da fuori: non impostato. Se il server si spegne o resta senza rete, nessuno viene avvisato."', t)


class ConLaConsoleVera(unittest.TestCase):
    """Il pulsante vero, premuto come dalla pagina: l'indirizzo scritto nel campo arriva al comando, e non resta nel
    risultato."""

    def test_il_campo_arriva_al_comando_e_non_compare_nel_risultato(self):
        import tempfile
        base = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, base, True)
        file = os.path.join(base, "impianto.json")
        with open(file, "w", encoding="utf-8") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.it", "estensioni": [], "radice": RADICE,
                       "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
                       "dati": os.path.join(base, "dati"), "docker": "/bin/true", "github": "http://127.0.0.1:19"}, f)
        imp = lib.leggi_impianto(file)
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(imp.p(*d), exist_ok=True)
        os.makedirs(os.path.dirname(imp.p(*c.STATO)), exist_ok=True)
        # un indirizzo di questo stesso server: il comando lo rifiuta prima di chiamare chiunque
        lavoro = {"tipo": "azione", "id": "0123456789abcdef", "utente": "andrea", "modulo": "sorveglianza", "azione": "campanello",
                  "campi": {"indirizzo": "https://admin.esempio.it/ping/codice-da-non-mostrare"}}
        self.assertTrue(c.lavoro_valido(lavoro))
        esito = c.esegui_lavoro(imp, lavoro)
        self.assertEqual(esito["codice"], 1, esito["uscita"])
        self.assertIn("questo stesso server", esito["uscita"])
        self.assertNotIn("codice-da-non-mostrare", json.dumps(esito))
        self.assertFalse(lib.leggi_impianto(file).campanello)
        # "Prova" senza averlo impostato lo dice
        esito = c.esegui_lavoro(imp, {"tipo": "azione", "id": "0123456789abcdee", "utente": "andrea", "modulo": "sorveglianza",
                                      "azione": "campanello-prova"})
        self.assertEqual(esito["codice"], 1)
        self.assertIn("l'allarme da fuori non è impostato", esito["uscita"])


class AvvisiTrattenuti(Banco):
    """Mentre lo stack rifa' da solo delle installazioni, i moduli si fermano apposta: niente allarmi falsi."""

    def setUp(self):
        self.imp = self.prepara({"uno": modulo3("uno")})
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d), exist_ok=True)

    def pausa(self):
        return lib.leggi_json(self.imp.p(*salute.PAUSA))

    def in_coda(self, modulo):
        c.metti_in_coda(self.imp, {"tipo": "azione", "id": os.urandom(8).hex(), "utente": c.UTENTE_DOPO_L_AGGIORNAMENTO,
                                   "modulo": modulo, "azione": "sistema-installa"})

    def svuota(self):
        for n in os.listdir(self.imp.p(*c.LAVORI)):
            os.unlink(self.imp.p(*c.LAVORI, n))

    def test_la_pausa_dura_quanto_i_lavori_e_poco_di_piu(self):
        adesso = int(time.time())
        c.trattieni_gli_avvisi(self.imp, 2)
        p = self.pausa()
        self.assertEqual(p["chi"], c.PAUSA_DEI_LAVORI_DA_SOLI)
        self.assertAlmostEqual(p["fino"], adesso + 2 * c.MINUTI_PER_INSTALLAZIONE * 60, delta=5)
        self.assertTrue(c.pausa_da_sola(self.imp))
        stato = c.genera_stato(self.imp)
        self.assertTrue(stato["pausa_avvisi"] and stato["pausa_da_sola"])
        # finche' un'installazione e' ancora in coda la pausa resta com'e'
        self.in_coda("uno")
        c.lascia_gli_avvisi(self.imp)
        self.assertEqual(self.pausa(), p)
        # finita l'ultima: si accorcia a pochi minuti (un giro di sorveglianza), una volta sola
        self.svuota()
        c.lascia_gli_avvisi(self.imp)
        dopo = self.pausa()
        self.assertAlmostEqual(dopo["fino"], int(time.time()) + c.MINUTI_DOPO_L_ULTIMA * 60, delta=5)
        self.assertTrue(dopo["chiusa"])
        with mock.patch.object(c.time, "time", return_value=time.time() + 120):
            c.lascia_gli_avvisi(self.imp)                           # un altro lavoro, due minuti dopo: non la allunga
        self.assertEqual(self.pausa(), dopo)
        # tante installazioni: mai piu' del massimo della sorveglianza
        os.unlink(self.imp.p(*salute.PAUSA))
        c.trattieni_gli_avvisi(self.imp, 50)
        self.assertAlmostEqual(self.pausa()["fino"], int(time.time()) + salute.PAUSA_MASSIMA * 60, delta=5)

    def test_la_pausa_di_chi_amministra_non_si_perde(self):
        # piu' lunga della nostra: non si tocca, ne' all'inizio ne' alla fine
        self.zitto(salute.pausa, self.imp, 240)
        sua = self.pausa()
        c.trattieni_gli_avvisi(self.imp, 1)
        c.lascia_gli_avvisi(self.imp)
        self.assertEqual(self.pausa(), sua)
        self.assertFalse(c.pausa_da_sola(self.imp))
        # piu' corta: la nostra la copre, e alla fine torna la sua se dura ancora
        self.zitto(salute.pausa, self.imp, 20)
        sua = self.pausa()
        c.trattieni_gli_avvisi(self.imp, 1)
        self.assertEqual((self.pausa()["chi"], self.pausa()["di_prima"]), (c.PAUSA_DEI_LAVORI_DA_SOLI, sua))
        c.lascia_gli_avvisi(self.imp)
        self.assertEqual(self.pausa(), sua)
        # se chi amministra riaccende gli avvisi durante i lavori, restano accesi
        c.trattieni_gli_avvisi(self.imp, 1)
        self.zitto(salute.pausa, self.imp, 0)
        c.lascia_gli_avvisi(self.imp)
        self.assertIsNone(self.pausa())

    def test_parte_con_le_installazioni_rifatte_dopo_un_aggiornamento_dello_stack(self):
        with mock.patch.object(c, "servizi_cambiati", return_value=["compose.yaml"]), \
                mock.patch.object(c, "leggi_installati", return_value={"uno": {"quando": 1, "acceso": True, "servizi": {"a": "b"}}}), \
                mock.patch.object(c, "ha_servizi", return_value=True):
            with open(self.imp.p(*c.STACK_AL_LAVORO), "w") as f:
                f.write("aaaaaaa\n")
            self.assertEqual(c.dopo_l_aggiornamento(self.imp, "bbbbbbb"), ["uno"])
        self.assertEqual(self.pausa()["chi"], c.PAUSA_DEI_LAVORI_DA_SOLI)
        # senza installazioni da rifare non si mette nessuna pausa
        os.unlink(self.imp.p(*salute.PAUSA))
        self.svuota()
        self.assertEqual(c.dopo_l_aggiornamento(self.imp, "ccccccc"), [])
        self.assertIsNone(self.pausa())

    def test_nel_riepilogo_la_pausa_messa_dallo_stack_non_e_una_cosa_da_fare(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            t = f.read()
        self.assertIn('if(stato.pausa_avvisi&&!stato.pausa_da_sola)cose.push({tipo:"avviso",titolo:"Gli avvisi per posta sono sospesi",', t)
        self.assertIn('+(stato.pausa_da_sola?" Intanto la sorveglianza trattiene gli avvisi per posta', t)


if __name__ == "__main__":
    unittest.main()
