"""Prove degli aggiornamenti: un GitHub finto, un Docker finto, un fornitore di posta finto."""
import contextlib
import http.server
import io
import json
import os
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

import aggiornamenti  # noqa: E402
import controlla  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402
import takit_console as c  # noqa: E402
from prova_salute_copie import PostaFinta, porta_chiusa  # noqa: E402

VERSIONE = {"variabile": "LOGIN_VERSIONE", "provata": "1.2.0", "novita": {"github": "progetto/login", "togli": "version/"}}


class Aggiornamenti(unittest.TestCase):
    def setUp(self):
        self.rilascio = {"tag_name": "version/1.3.0"}
        self.chieste = []
        prova = self

        class GitHubFinto(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                rilasci = prova.rilascio if isinstance(prova.rilascio, list) else [prova.rilascio]
                corpo = (json.dumps(rilasci).encode() if self.path in ("/repos/progetto/login/releases?per_page=30",
                                                                       "/repos/progetto/login/releases?per_page=100") else b"{}")
                prova.chieste.append(self.path)
                self.send_response(200 if corpo != b"{}" else 404)
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *a):
                pass

        github = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GitHubFinto)
        threading.Thread(target=github.serve_forever, daemon=True).start()
        self.posta = PostaFinta()
        for server in (github, self.posta):
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        moduli = {"login": finto.modulo("login", formato=3, stato="pronto", servizi={"file": "servizi/compose.yaml"}, versione=VERSIONE),
                  "altro": finto.modulo("altro", formato=3, stato="pronto")}
        radice = finto.scrivi_repository(self, {"moduli": moduli, "profili": {"centrale": finto.profilo("centrale", ["login", "altro"])}},
                                         grezzi={"moduli/login/servizi/compose.yaml": "services: {}\n"})
        base = finto.cartella_temporanea(self)
        self.chiamate, self.guasto = os.path.join(base, "chiamate.txt"), os.path.join(base, "guasto")
        with open(os.path.join(base, "docker"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {self.chiamate}\n[ -f {self.guasto} ] && exit 1\nexit 0\n')
        os.chmod(os.path.join(base, "docker"), 0o755)
        self.file = os.path.join(base, "impianto.json")
        self.dati = {"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "radice": radice, "lavoro": os.path.join(base, "lavoro"),
                     "segreti": os.path.join(base, "segreti.env"), "dati": os.path.join(base, "dati"), "motore": os.path.join(base, "motore"),
                     "docker": os.path.join(base, "docker"), "github": f"http://127.0.0.1:{github.server_address[1]}",
                     "posta": {"server": "127.0.0.1", "porta": self.posta.server_address[1], "sicurezza": "nessuna",
                               "mittente": "takit@esempio.org", "destinatari": ["anna@esempio.org"]}}
        self.imp = self.scrivi_impianto()
        os.makedirs(self.imp.lavoro)

    def test_la_versione_piu_nuova_tra_gli_ultimi_rilasci_non_quella_fatta_per_ultima(self):
        """Node-RED ripara ancora la 4.1 accanto alla 5.0; Authentik le versioni di prima: il rilascio fatto per
        ultimo puo' essere piu' vecchio di quello installato."""
        self.rilascio = [{"tag_name": "version/1.2.9"},                                  # correzione di una serie vecchia
                         {"tag_name": "version/1.9.0", "prerelease": True},              # una prova
                         {"tag_name": "version/2.0.0-rc1"},                              # anche se non e' segnata
                         {"tag_name": "version/1.8.0", "draft": True},                   # una bozza
                         {"tag_name": "version/1.4.0"}, {"tag_name": "version/1.3.5"}, "rotto", {"tag_name": 5}]
        self.assertEqual(aggiornamenti.ultima_su_github(self.dati["github"], "progetto/login", "version/"), ("1.4.0", ""))
        self.rilascio = [{"tag_name": "version/../../etc"}, {"tag_name": "nightly"}]
        self.assertEqual(aggiornamenti.ultima_su_github(self.dati["github"], "progetto/login", "version/"),
                         ("", "tra gli ultimi rilasci nessuno ha un nome che capisco"))
        self.assertEqual(aggiornamenti.versione_del_rilascio("v2.11.7"), "2.11.7")
        self.assertEqual(aggiornamenti.versione_del_rilascio("5.0.10"), "5.0.10")
        self.assertEqual(aggiornamenti.versione_del_rilascio("5.0.0-beta.6"), "")

    def scrivi_impianto(self, **cambi):
        self.dati.update(cambi)
        with open(self.file, "w") as f:
            json.dump(self.dati, f)
        return lib.leggi_impianto(self.file)

    def zitto(self, funzione, *argomenti):
        testo = io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = funzione(*argomenti)
        return codice, testo.getvalue()

    def motore(self, che_cosa):
        return self.zitto(motore.main, ["modulo", "--modulo", "login", "--fai", che_cosa, "--impianto", self.file])

    def ambiente(self):
        with open(os.path.join(self.imp.motore, "ambiente.env")) as f:
            return f.read()

    def test_una_versione_principale_alla_volta(self):
        """24/11/2026: con Authentik fermo alla 2026.8 e gia' uscite la 2026.11 e la 2027.2, il controllo proponeva la
        2027.2 ("non compatibile: si salta la 2026.11") e la 2026.11 mai: il server restava fermo. Con "passo" (formato
        14) propone la principale subito dopo quella in uso."""
        self.rilascio = [{"tag_name": "version/" + v} for v in ("2026.8.8", "2027.2.0", "2026.11.3", "2026.11.0", "2026.8.7")]
        github, progetto = self.imp.github, "progetto/login"
        for attuale, passo, attesa in (("2026.8.6", 2, "2026.11.3"),      # la principale dopo, alla sua ultima correzione
                                       ("2026.11.3", 2, "2027.2.0"), ("2027.2.0", 2, "2027.2.0"),
                                       ("2026.8.6", 0, "2027.2.0"),       # senza passo, come prima: la piu' alta
                                       ("2026.8.6", 1, "2027.2.0"),       # un numero solo: il 2027 e' la principale dopo
                                       ("2025.10.1", 2, "2026.8.8")):     # molto indietro: una alla volta, dalla prima
            with self.subTest(attuale=attuale, passo=passo):
                self.assertEqual(aggiornamenti.ultima_su_github(github, progetto, "version/", attuale, passo), (attesa, ""))
        self.assertEqual(self.chieste[0], "/repos/progetto/login/releases?per_page=100")     # con il passo serve piu' storia
        self.assertIn("/repos/progetto/login/releases?per_page=30", self.chieste)
        # nessuna principale nuova: le correzioni di quella in uso
        self.rilascio = [{"tag_name": "version/2026.8.7"}, {"tag_name": "version/2026.8.8"}]
        self.assertEqual(aggiornamenti.ultima_su_github(github, progetto, "version/", "2026.8.6", 2), ("2026.8.8", ""))
        # la scheda vera del login lo chiede, e le schede lo accettano solo dal formato 14
        with open(os.path.join(RADICE, "moduli", "identita", "modulo.json"), encoding="utf-8") as f:
            vera = json.load(f)
        self.assertEqual((vera["formato"], vera["versione"]["novita"]["passo"]), (15, 2))
        for formato, novita, va in ((14, {"github": "a/b", "passo": 2}, True), (13, {"github": "a/b", "passo": 2}, False),
                                    (14, {"github": "a/b", "passo": 0}, False), (14, {"github": "a/b", "passo": True}, False),
                                    (14, {"passo": 2}, False), (14, {"github": "a/b", "passo": 4}, False)):
            m = finto.modulo("login", formato=formato, stato="pronto", servizi={"file": "servizi/compose.yaml"},
                             versione=dict(VERSIONE, novita=novita))
            errori = [e for e in controlla.controlla_formato_3("modulo login", m, None) if "'versione'" in e]
            self.assertEqual(not errori, va, (formato, novita, errori))

    def test_github_che_non_risponde_non_fa_dimenticare_la_versione_trovata(self):
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)
        self.assertEqual(len(self.posta.arrivate), 1)
        self.rilascio = ["GitHub oggi risponde un'altra cosa"]
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertIn("impossibile verificare oggi la presenza di un'altra versione", testo)
        v = self.stato_della_versione()
        self.assertEqual((v["ultima"], v["nuova"], bool(v["errore"])), ("1.3.0", True, True))    # resta, con il suo pulsante
        self.rilascio = {"tag_name": "version/1.3.0"}
        self.zitto(aggiornamenti.controlla, self.imp)
        self.assertEqual(len(self.posta.arrivate), 1, "tornato GitHub non si annuncia due volte la stessa versione")
        self.assertEqual(self.stato_della_versione()["errore"], "")
        # una volta installata, quello che GitHub non dice non la fa ricomparire
        self.zitto(aggiornamenti.scrivi_la_prova, self.imp, "login", "1.3.0", "compatibile", "prova finta",
                   os.path.join(self.imp.radice, "moduli", "login"))
        self.assertEqual(self.motore("aggiorna")[0], 0)
        self.rilascio = ["GitHub oggi risponde un'altra cosa"]
        self.zitto(aggiornamenti.controlla, self.imp)
        self.assertFalse(self.stato_della_versione()["nuova"])

    def test_quale_versione_e_piu_nuova(self):
        for nuova, vecchia, attesa in (("2026.10.1", "2026.8.3", True), ("1.2.0", "1.2.0", False), ("1.2", "1.10", False),
                                       ("1.2.1", "1.2", True), ("abc", "1.0", False), ("1.0", "abc", False)):
            with self.subTest(nuova=nuova, vecchia=vecchia):
                self.assertEqual(aggiornamenti.piu_nuova(nuova, vecchia), attesa)

    def test_il_controllo_trova_la_versione_nuova_e_avvisa_una_volta_sola(self):
        # (4/12/2026) un modulo non installato non ha niente da aggiornare: il controllo non lo guarda nemmeno
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertEqual((codice, lib.leggi_json(self.imp.p("aggiornamenti.json"))["moduli"], self.posta.arrivate, self.chieste),
                         (0, {}, [], []), testo)
        self.motore("installa")
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertEqual(codice, 0, testo)
        trovato = lib.leggi_json(self.imp.p("aggiornamenti.json"))["moduli"]
        self.assertEqual(list(trovato), ["login"])
        self.assertEqual((trovato["login"]["installata"], trovato["login"]["ultima"], trovato["login"]["nuova"]), ("1.2.0", "1.3.0", True))
        self.assertEqual(len(self.posta.arrivate), 1)
        self.assertIn("installata 1.2.0", self.posta.arrivate[0])
        self.assertIn("Non =C3=A8 stato installato nulla".replace("=C3=A8", "è"), self.posta.arrivate[0].replace("=C3=A8", "è"))
        self.zitto(aggiornamenti.controlla, self.imp)
        self.assertEqual(len(self.posta.arrivate), 1, "la stessa versione non si annuncia due volte")
        self.rilascio = {"tag_name": "version/1.4.0"}
        self.zitto(aggiornamenti.controlla, self.imp)
        self.assertEqual(len(self.posta.arrivate), 2)

    def test_il_controllo_non_installa_nulla(self):
        self.motore("installa")
        chiamate = self.chiamato()
        self.zitto(aggiornamenti.controlla, self.imp)
        self.assertEqual(self.chiamato(), chiamate, "il controllo ha chiamato Docker")
        self.assertEqual(lib.leggi_json(self.imp.p("versioni.json")), {"login": "1.2.0"})
        self.assertTrue(lib.leggi_json(self.imp.p("aggiornamenti.json"))["moduli"]["login"]["nuova"])

    def test_se_github_non_risponde_o_dice_cose_strane_non_succede_nulla(self):
        self.motore("installa")
        for cambio, rilascio in (({"github": f"http://127.0.0.1:{porta_chiusa()}"}, None), ({}, {"tag_name": "../../etc"}),
                                 ({}, {"tag_name": 7}), ({}, {"altro": "x"})):
            with self.subTest(cambio=cambio, rilascio=rilascio):
                self.rilascio = rilascio or self.rilascio
                codice, _ = self.zitto(aggiornamenti.controlla, self.scrivi_impianto(**cambio))
                voce = lib.leggi_json(self.imp.p("aggiornamenti.json"))["moduli"]["login"]
                self.assertEqual((codice, voce["nuova"], voce["ultima"]), (0, False, ""))
                self.assertTrue(voce["errore"])
        self.assertEqual(self.posta.arrivate, [])

    def test_la_console_mostra_la_versione_nuova(self):
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)
        per_id = {m["id"]: m for m in c.genera_stato(self.imp)["moduli"]}
        self.assertEqual({k: per_id["login"]["versione"][k] for k in ("installata", "ultima", "nuova")},
                         {"installata": "1.2.0", "ultima": "1.3.0", "nuova": True})
        self.assertIsNone(per_id["altro"]["versione"])

    # ---- il controllo di compatibilita' di una versione nuova (23/11/2026) -------------------------------------------
    # Richiesta: "le nuove versioni che vengono pubblicate passino attraverso un controllo di compatibilita' con lo
    # stack e se sono compatibili si puo' procedere all'installazione. Se non sono compatibili compare un messaggio di
    # avviso che dice nuova versione disponibile ma non compatibile." E alle 13:15: "un modo in cui non vengono consumate
    # un sacco di risorse da parte del server e fa solo un controllo di compatibilita' senza prove particolari".

    def con_la_prova(self, codice=0, motivo="la versione nuova e' compatibile", attesa=0, a_fondo=None, codice_a_fondo=0):
        """La scheda del modulo dice come si controlla una versione nuova; il file di controllo annota l'ambiente che vede.
        Con TAKIT_PROVA_A_FONDO=1 (la prova su una copia, solo a mano) esce con codice_a_fondo."""
        cartella = os.path.join(self.imp.radice, "moduli", "login")
        with open(os.path.join(cartella, "modulo.json")) as f:
            scheda = json.load(f)
        scheda["formato"] = 13
        scheda["versione"]["prova"] = {"file": "prova/prova.sh", "minuti": 1}
        if a_fondo:
            scheda["versione"]["prova"]["a_fondo"] = a_fondo
        with open(os.path.join(cartella, "modulo.json"), "w") as f:
            json.dump(scheda, f)
        os.makedirs(os.path.join(cartella, "prova"), exist_ok=True)
        with open(os.path.join(cartella, "prova", "prova.sh"), "w") as f:
            f.write(f"""echo "prova $TAKIT_VERSIONE_DA_PROVARE $LOGIN_VERSIONE $TAKIT_VERSIONE_IN_USO $TAKIT_VERSIONE_PROVATA a_fondo=${{TAKIT_PROVA_A_FONDO:-no}} $TAKIT_PROVA" >> {self.chiamate}
echo "github $TAKIT_GITHUB" >> {self.chiamate}
[ -d "$TAKIT_PROVA" ] && [ -z "$(ls -A "$TAKIT_PROVA")" ] || exit 9
if [ "${{TAKIT_PROVA_A_FONDO:-}}" = 1 ]; then echo "la copia risponde" > "$TAKIT_PROVA/esito.txt"; exit {codice_a_fondo}; fi
sleep {attesa}
echo "{motivo}" > "$TAKIT_PROVA/esito.txt"
exit {codice}
""")
        with open(os.path.join(self.dati["lavoro"], "..", "meminfo"), "w") as f:
            f.write("MemTotal: 8000000 kB\nMemAvailable: 1048576 kB\nSwapFree: 1048576 kB\n")
        os.environ["TAKIT_PROVA_MEMINFO"] = os.path.join(self.dati["lavoro"], "..", "meminfo")
        self.addCleanup(os.environ.pop, "TAKIT_PROVA_MEMINFO", None)

    def chiamato(self):
        """Quello che Docker e il file di controllo hanno annotato; niente se nessuno e' stato chiamato."""
        if not os.path.exists(self.chiamate):
            return ""
        with open(self.chiamate) as f:
            return f.read()

    def stato_della_versione(self):
        return {m["id"]: m for m in c.genera_stato(self.imp)["moduli"]}["login"]["versione"]

    def posta_arrivata(self):
        import quopri
        return [quopri.decodestring(x.encode()).decode() for x in self.posta.arrivate]

    def test_il_controllo_si_fa_subito_e_solo_le_versioni_compatibili_si_installano(self):
        self.con_la_prova(motivo="si accende come lo stack si aspetta")
        self.motore("installa")
        self.assertEqual(self.motore("aggiorna")[0], 2)                   # non c'e' ancora nessuna versione nuova
        os.unlink(self.chiamate)
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        # il controllo e' leggero: si fa subito, dopo quello degli aggiornamenti, e il verdetto sta gia' nel risultato
        self.assertIn("verifica della compatibilità di Login 1.3.0 con lo stack...", testo)
        self.assertIn("Login: è uscita la 1.3.0, compatibile con lo stack: si può installare (installata 1.2.0)", testo)
        cartella = os.path.join(self.dati["dati"], ".prova-versione", "login")
        chiamate = self.chiamato().split("\n")
        self.assertIn(f"prova 1.3.0 1.3.0 1.2.0 1.2.0 a_fondo=no {cartella}", chiamate)
        self.assertIn(f"github {self.imp.github}", chiamate)
        self.assertFalse(os.path.exists(cartella))                         # la cartella del controllo non resta
        # una sola email, con il verdetto
        arrivate = self.posta_arrivata()
        self.assertEqual(len(arrivate), 1)
        self.assertIn("Login: è uscita la 1.3.0, compatibile con lo stack: si può installare (installata 1.2.0)", arrivate[0])
        v = self.stato_della_versione()
        self.assertEqual((v["nuova"], v["si_prova"], v["a_fondo"], v["compatibilita"]["esito"]), (True, True, None, "compatibile"))
        self.assertEqual(v["compatibilita"]["perche"], "si accende come lo stack si aspetta")
        # il giorno dopo non si rifa' e non si riscrive
        os.unlink(self.chiamate)
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertNotIn("prova 1.3.0", self.chiamato())
        self.assertEqual(len(self.posta.arrivate), 1)
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 0, testo)
        self.assertIn("dalla 1.2.0 alla 1.3.0", testo)

    def test_una_versione_non_compatibile_si_annuncia_e_non_si_installa(self):
        self.con_la_prova(codice=1, motivo="si accende in un modo diverso da quello che lo stack conosce")
        self.motore("installa")
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertIn("Login: nuova versione 1.3.0 disponibile, ma non compatibile (si accende in un modo diverso da quello "
                      "che lo stack conosce) (installata 1.2.0)", testo)
        self.assertIn("ma non compatibile", self.posta_arrivata()[-1])
        v = self.stato_della_versione()
        self.assertEqual((v["compatibilita"]["esito"], v["compatibilita"]["perche"]),
                         ("non-compatibile", "si accende in un modo diverso da quello che lo stack conosce"))
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 2)
        self.assertIn("non è compatibile con lo stack (si accende in un modo diverso", testo)
        self.assertIn("Resta la 1.2.0.", testo)
        # "Ricontrolla" dalla console: stesso verdetto, nessuna email in piu'
        codice, testo = self.motore("prova-versione")
        self.assertIn("! Login: nuova versione 1.3.0 disponibile, ma non compatibile (si accende in un modo diverso da quello "
                      "che lo stack conosce). Resta la 1.2.0.", testo)
        self.assertEqual(len(self.posta.arrivate), 1)
        # se un aggiornamento dello stack cambia i file del modulo, il controllo vale piu': si rifa'
        with open(os.path.join(self.imp.radice, "moduli", "login", "servizi", "compose.yaml"), "a") as f:
            f.write("# preparato per la 1.3.0\n")
        self.assertEqual(self.stato_della_versione()["compatibilita"]["esito"], "da-provare")

    def test_quello_che_il_controllo_leggero_non_sa_dire_si_prova_su_una_copia_solo_a_mano(self):
        self.con_la_prova(codice=4, motivo="è una versione principale nuova", a_fondo={"memoria_mb": 100, "minuti": 1})
        self.motore("installa")
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertIn("Login: nuova versione 1.3.0 disponibile, da provare su una copia prima di installarla (è una versione "
                      "principale nuova) (installata 1.2.0)", testo)
        self.assertNotIn("a_fondo=1", self.chiamato())                    # da sola, la copia non parte mai
        v = self.stato_della_versione()
        self.assertEqual((v["compatibilita"]["esito"], v["a_fondo"]), ("da-verificare", {"memoria_mb": 100, "minuti": 1, "di_notte": False}))
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 2)
        self.assertIn("è da verificare prima di installarla (è una versione principale nuova): non viene installata", testo)
        # nemmeno di notte
        lavori = self.imp.p(*c.LAVORI)
        self.zitto(c.cmd_notte, self.imp)
        self.assertEqual(os.listdir(lavori) if os.path.isdir(lavori) else [], [])
        # poca memoria: la copia non parte, e il verdetto di prima resta
        with open(os.environ["TAKIT_PROVA_MEMINFO"], "w") as f:
            f.write("MemAvailable: 40960 kB\nSwapFree: 10240 kB\n")
        os.unlink(self.chiamate)
        codice, testo = self.motore("prova-a-fondo")
        self.assertEqual(codice, 2)
        self.assertIn("memoria libera 50 MB, ne servono 100: la copia non viene avviata", testo)
        self.assertNotIn("a_fondo=1", self.chiamato())
        self.assertEqual(self.stato_della_versione()["compatibilita"]["esito"], "da-verificare")
        # con la memoria: la prova su una copia, e il suo verdetto
        with open(os.environ["TAKIT_PROVA_MEMINFO"], "w") as f:
            f.write("MemAvailable: 2097152 kB\nSwapFree: 0 kB\n")
        codice, testo = self.motore("prova-a-fondo")
        self.assertEqual(codice, 0, testo)
        self.assertIn("== Prova su una copia: Login 1.3.0", testo)
        self.assertIn("a_fondo=1", self.chiamato())
        self.assertIn("ps -aq --filter label=com.docker.compose.project=takit-prova-login", self.chiamato())
        self.assertIn("volume ls -q --filter label=com.docker.compose.project=takit-prova-login", self.chiamato())
        self.assertIn("✔ Login: è uscita la 1.3.0, compatibile con lo stack: si può installare.", testo)
        self.assertIn("Login 1.3.0 compatibile", self.posta_arrivata()[-1])
        self.assertEqual(self.motore("aggiorna")[0], 0)

    def test_di_notte_il_server_prova_da_solo_su_una_copia_ma_solo_se_e_libero(self):
        # Richiesta: "Il server deve essere autonomo, una volta installato lo stack non deve dipendere da te per i
        # controlli e gli aggiustamenti da fare per installare un aggiornamento"
        self.con_la_prova(codice=4, motivo="è una versione principale nuova",
                          a_fondo={"memoria_mb": 100, "minuti": 1, "di_notte": True})
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)
        v = self.stato_della_versione()
        self.assertEqual((v["compatibilita"]["esito"], v["a_fondo"]), ("da-verificare", {"memoria_mb": 100, "minuti": 1, "di_notte": True}))
        self.assertNotIn("a_fondo=1", self.chiamato())                    # di giorno, con il controllo, non parte
        lavori = self.imp.p(*c.LAVORI)
        codice, testo = self.zitto(c.cmd_notte, self.imp)
        self.assertIn("in coda: Login, prova su una copia della 1.3.0", testo)
        with open(os.path.join(lavori, os.listdir(lavori)[0])) as f:
            lavoro = json.load(f)
        self.assertEqual((lavoro["azione"], lavoro["utente"], lavoro["di_notte"]), ("sistema-prova-a-fondo", c.UTENTE_DI_NOTTE, True))
        # la console dice al motore che e' notte
        os.environ["TAKIT_DI_NOTTE"] = "1"
        self.addCleanup(os.environ.pop, "TAKIT_DI_NOTTE", None)
        carico = os.path.join(self.dati["lavoro"], "..", "loadavg")
        os.environ["TAKIT_PROVA_LOADAVG"] = carico
        self.addCleanup(os.environ.pop, "TAKIT_PROVA_LOADAVG", None)
        with open(carico, "w") as f:
            f.write("0.10 0.10 0.10 1/100 1234\n")
        # di notte la memoria di scambio non conta, e serve un margine: 1024 MB liberi non bastano per 100
        os.unlink(self.chiamate)
        codice, testo = self.motore("prova-a-fondo")
        self.assertEqual(codice, motore.RIMANDATA, testo)                  # non e' un risultato: si riprova
        self.assertIn("la prova su una copia rimandata alla notte successiva (memoria libera 1024 MB, ne servono 1124 senza "
                      "toccare quella di scambio)", testo)
        self.assertNotIn("a_fondo=1", self.chiamato())
        c1 = self.stato_della_versione()["compatibilita"]
        self.assertEqual((c1["esito"], c1["rimandata"]), ("da-verificare", 1))
        # (24/11/2026) dalla console, di notte: una notte rimandata non lascia un'operazione e non manda un'email.
        # Prima ogni notte restava tra le "Ultime operazioni" e partiva "giro di notte: da guardare"
        email, operazioni = len(self.posta.arrivate), len(c.elenco_esiti(self.imp))
        with mock.patch.object(c, "lancia_e_segui", return_value=(motore.RIMANDATA, testo)) as lanciato:
            esito = c.esegui_lavoro(self.imp, lavoro)
        self.assertEqual(lanciato.call_args.args[2]["TAKIT_DI_NOTTE"], "1")
        c.avvisa_per_posta(self.imp, esito)
        self.assertEqual((esito["codice"], esito["uscita"]), (0, ""))
        self.assertEqual((len(self.posta.arrivate), len(c.elenco_esiti(self.imp))), (email, operazioni))
        # lo stesso codice a mano (non di notte) e' un risultato come gli altri
        with mock.patch.object(c, "lancia_e_segui", return_value=(motore.RIMANDATA, testo)):
            a_mano = c.esegui_lavoro(self.imp, dict(lavoro, id="0123456789abcdef", utente="mario", di_notte=False))
        self.assertEqual((a_mano["codice"], len(c.elenco_esiti(self.imp))), (motore.RIMANDATA, operazioni + 1))
        # server occupato: si rimanda; dopo 14 notti, un'email (una sola)
        with open(os.environ["TAKIT_PROVA_MEMINFO"], "w") as f:
            f.write("MemAvailable: 4194304 kB\nSwapFree: 0 kB\n")
        with open(carico, "w") as f:
            f.write(f"{9 * (os.cpu_count() or 1)}.00 {9 * (os.cpu_count() or 1)}.00 1.00 1/100 1234\n")
        email = len(self.posta.arrivate)
        for _ in range(14):
            codice, testo = self.motore("prova-a-fondo")
        self.assertIn("la prova su una copia rimandata alla notte successiva (server occupato, carico 9,0 per processore)", testo)
        self.assertEqual(self.stato_della_versione()["compatibilita"]["rimandata"], 15)
        self.assertEqual(len(self.posta.arrivate), email + 1)
        self.assertIn("da 14 notti la prova su una copia viene rimandata", self.posta_arrivata()[-1])
        # libero: la prova parte, e il suo verdetto vale
        with open(carico, "w") as f:
            f.write("0.10 0.10 0.10 1/100 1234\n")
        email = len(self.posta.arrivate)
        codice, testo = self.motore("prova-a-fondo")
        self.assertEqual(codice, 0, testo)
        self.assertIn("a_fondo=1", self.chiamato())
        self.assertIn("✔ Login: è uscita la 1.3.0, compatibile con lo stack: si può installare.", testo)
        self.assertNotIn("rimandata", self.stato_della_versione()["compatibilita"])
        # il verdetto per posta arriva una volta sola: lo scrive il motore, e la console non lo ripete
        self.assertEqual(len(self.posta.arrivate), email + 1)
        self.assertIn("Login 1.3.0 compatibile", self.posta_arrivata()[-1])
        c.avvisa_per_posta(self.imp, {"id": "fedcba9876543210", "tipo": "azione", "modulo": "login", "azione": "sistema-prova-a-fondo",
                                      "nome": "Login: Prova la versione nuova su una copia", "utente": c.UTENTE_DI_NOTTE,
                                      "inizio": 1, "fine": 2, "codice": 0, "uscita": testo})
        self.assertEqual(len(self.posta.arrivate), email + 1)
        # una prova di notte che si ferma con un errore vero, invece, si scrive
        c.avvisa_per_posta(self.imp, {"id": "fedcba9876543211", "tipo": "azione", "modulo": "login", "azione": "sistema-prova-a-fondo",
                                      "nome": "Login: Prova la versione nuova su una copia", "utente": c.UTENTE_DI_NOTTE,
                                      "inizio": 1, "fine": 2, "codice": 2, "uscita": "ERRORE: le schede hanno errori\n"})
        self.assertEqual(len(self.posta.arrivate), email + 2)
        for x in os.listdir(lavori):
            os.unlink(os.path.join(lavori, x))
        self.zitto(c.cmd_notte, self.imp)
        self.assertEqual(os.listdir(lavori), [])                          # la notte dopo non c'e' piu' niente da provare

    def test_un_controllo_che_non_si_puo_fare_si_riprova_di_notte(self):
        self.con_la_prova(codice=3, motivo="l'immagine non si scarica")
        self.motore("installa")
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertIn("Login: disponibile la 1.3.0: il controllo di compatibilità con lo stack non è ancora stato possibile "
                      "(l'immagine non si scarica): nuovo tentativo stanotte (installata 1.2.0)", testo)
        v = self.stato_della_versione()["compatibilita"]
        self.assertEqual((v["esito"], v["perche"]), ("da-provare", "l'immagine non si scarica"))
        self.assertEqual(v["tentativi"], 1)                     # un guasto passeggero: la pagina non lo mostra come avviso
        self.assertEqual(self.motore("aggiorna")[0], 2)
        lavori = self.imp.p(*c.LAVORI)
        codice, testo = self.zitto(c.cmd_notte, self.imp)
        self.assertIn("in coda: Login, controllo di compatibilità della 1.3.0", testo)
        with open(os.path.join(lavori, os.listdir(lavori)[0])) as f:
            lavoro = json.load(f)
        self.assertEqual((lavoro["modulo"], lavoro["azione"], lavoro["utente"]), ("login", "sistema-prova-versione", c.UTENTE_DI_NOTTE))
        for x in os.listdir(lavori):
            os.unlink(os.path.join(lavori, x))
        # un controllo che non finisce si ferma, e la sua cartella si toglie lo stesso
        self.con_la_prova(attesa=30)
        vero = motore.SECONDI_PER_MINUTO
        self.addCleanup(setattr, motore, "SECONDI_PER_MINUTO", vero)
        motore.SECONDI_PER_MINUTO = 1
        inizio = time.time()
        codice, testo = self.motore("prova-versione")
        self.assertLess(time.time() - inizio, 25)
        self.assertIn("il controllo di compatibilità non è stato possibile (non ha finito in tempo): nuovo tentativo stanotte", testo)
        self.assertFalse(os.path.exists(os.path.join(self.dati["dati"], ".prova-versione", "login")))
        self.assertEqual(self.stato_della_versione()["compatibilita"]["tentativi"], 2)    # due di fila: adesso si
        # quando poi riesce, la notte dopo non c'e' piu' niente da fare
        motore.SECONDI_PER_MINUTO = vero
        self.con_la_prova()
        self.assertEqual(self.motore("prova-versione")[0], 0)
        self.assertNotIn("tentativi", self.stato_della_versione()["compatibilita"])
        self.zitto(c.cmd_notte, self.imp)
        self.assertEqual(os.listdir(lavori), [])

    def test_di_notte_quello_che_non_riesce_si_riprova_in_silenzio_e_si_scrive_una_volta_sola(self):
        """24/11/2026: ogni notte in cui il controllo o la prova su una copia non riuscivano restava un'operazione nella
        console e partiva un'email del giro di notte. Ora il motore esce con RIMANDATA, conta, e scrive una volta."""
        self.con_la_prova(codice=3, motivo="GitHub non risponde")
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)                      # primo tentativo, di giorno: nessuna email
        self.assertEqual(self.stato_della_versione()["compatibilita"]["tentativi"], 1)
        email = len(self.posta.arrivate)
        os.environ["TAKIT_DI_NOTTE"] = "1"
        self.addCleanup(os.environ.pop, "TAKIT_DI_NOTTE", None)
        codice, testo = self.motore("prova-versione")                      # secondo, di notte
        self.assertEqual(codice, motore.RIMANDATA, testo)
        self.assertEqual(len(self.posta.arrivate), email)
        codice, testo = self.motore("prova-versione")                      # terzo: adesso si scrive
        self.assertEqual((codice, self.stato_della_versione()["compatibilita"]["tentativi"]), (motore.RIMANDATA, 3))
        self.assertEqual(len(self.posta.arrivate), email + 1)
        self.assertIn("il controllo di compatibilità con lo stack non è riuscito 3 volte di fila (l'ultima volta: GitHub non "
                      "risponde)", self.posta_arrivata()[-1].replace("\n", " "))
        self.motore("prova-versione")                                      # quarto: non si riscrive
        self.assertEqual(len(self.posta.arrivate), email + 1)
        # la prova su una copia che di notte parte ma non arriva in fondo (le immagini non si scaricano): contata e
        # rimandata come quando il server e' occupato; a mano resta un errore da leggere
        self.con_la_prova(codice=4, motivo="è una versione principale nuova", codice_a_fondo=3,
                          a_fondo={"memoria_mb": 0, "minuti": 1, "di_notte": True})
        carico = os.path.join(self.dati["lavoro"], "..", "loadavg")
        with open(carico, "w") as f:
            f.write("0.10 0.10 0.10 1/100 1234\n")
        os.environ["TAKIT_PROVA_LOADAVG"] = carico
        self.addCleanup(os.environ.pop, "TAKIT_PROVA_LOADAVG", None)
        codice, testo = self.motore("prova-versione")
        self.assertEqual((codice, self.stato_della_versione()["compatibilita"]["esito"]), (0, "da-verificare"))
        codice, testo = self.motore("prova-a-fondo")
        self.assertEqual(codice, motore.RIMANDATA, testo)
        self.assertIn("la prova su una copia non eseguita, nuovo tentativo la notte successiva (la copia risponde)", testo)
        v = self.stato_della_versione()["compatibilita"]
        self.assertEqual((v["esito"], v["rimandata"]), ("da-verificare", 1))
        os.environ.pop("TAKIT_DI_NOTTE")
        codice, testo = self.motore("prova-a-fondo")
        self.assertEqual(codice, 1, testo)
        self.assertEqual(self.stato_della_versione()["compatibilita"]["rimandata"], 1)

    def test_una_versione_gia_provata_da_chi_cura_lo_stack_non_ha_bisogno_del_controllo(self):
        self.con_la_prova(codice=1)
        self.motore("installa")
        self.cambia_la_versione_provata("1.3.0")
        os.unlink(self.chiamate)
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertIn("Login: è uscita la 1.3.0, compatibile con lo stack: si può installare", testo)
        self.assertNotIn("prova 1.3.0", self.chiamato())
        self.assertEqual(self.stato_della_versione()["compatibilita"]["esito"], "compatibile")
        # senza un file di controllo, e mai provata da chi cura lo stack: resta da controllare, e non si installa
        self.cambia_la_versione_provata("1.2.0")
        cartella = os.path.join(self.imp.radice, "moduli", "login")
        with open(os.path.join(cartella, "modulo.json")) as f:
            scheda = json.load(f)
        del scheda["versione"]["prova"]
        with open(os.path.join(cartella, "modulo.json"), "w") as f:
            json.dump(scheda, f)
        lib.scrivi_json(self.imp.p(*aggiornamenti.COMPATIBILITA), {}, 0o644)
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertIn("per questo modulo il controllo automatico non è previsto, sarà installabile dopo la verifica dei manutentori dello stack", testo)
        v = self.stato_della_versione()
        self.assertEqual((v["si_prova"], v["compatibilita"]["esito"]), (False, "da-provare"))
        self.assertEqual(self.motore("aggiorna")[0], 2)
        self.assertEqual(self.motore("prova-a-fondo")[0], 2)

    def test_la_pagina_propone_solo_le_versioni_compatibili(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        self.assertIn('const esitoDi=ver=>(ver&&ver.compatibilita&&ver.compatibilita.esito)||"compatibile";', pagina)
        self.assertIn('titolo:m.nome+": nuova versione "+ver.ultima+" disponibile, ma non compatibile"', pagina)
        self.assertIn('titolo:"Nuova versione "+ver.ultima+" disponibile, ma non compatibile"', pagina)
        self.assertIn('titolo:m.nome+": nuova versione "+ver.ultima+" disponibile, da verificare"', pagina)
        self.assertIn('lancia({modulo:m.id,azione:"sistema-prova-versione"},null,"Controlla la "+ver.ultima)', pagina)
        self.assertIn('azione:ver.a_fondo?provaSuUnaCopia(m,ver,di("prova-a-fondo","Prova la "+ver.ultima+" su una copia")):null', pagina)
        # il pulsante che installa c'e' solo per quelle compatibili; quello della copia solo nella pagina del modulo
        riepilogo = pagina[pagina.index("una versione nuova si installa solo se e' compatibile"):]
        riepilogo = riepilogo[:riepilogo.index("if(stato.server&&stato.server.riavvio)")]
        self.assertEqual(riepilogo.count('azione:"sistema-aggiorna"'), 1)
        self.assertLess(riepilogo.index('if(e==="compatibile")'), riepilogo.index('azione:"sistema-aggiorna"'))
        self.assertLess(riepilogo.index('azione:"sistema-aggiorna"'), riepilogo.index('else if(e==="non-compatibile")'))
        self.assertNotIn("prova-a-fondo", riepilogo)
        self.assertIn("sistema-prova-a-fondo", c.AZIONI_DI_SISTEMA)

    def test_nel_riepilogo_e_un_avviso_solo_quello_che_non_va(self):
        """24/11/2026: "Il controllo della compatibilita' di nuove versioni dei moduli deve essere fatto in
        automatico e mostrare un avviso solo se c'e' un problema"."""
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        riepilogo = pagina[pagina.index("una versione nuova si installa solo se e' compatibile"):]
        riepilogo = riepilogo[:riepilogo.index("if(stato.server&&stato.server.riavvio)")]
        # la versione compatibile e' una riga normale, con il pulsante
        compatibile = riepilogo[riepilogo.index('if(e==="compatibile")'):riepilogo.index('else if(e==="non-compatibile")')]
        self.assertIn('tipo:"neutro"', compatibile)
        self.assertNotIn('tipo:"avviso"', compatibile)
        riepilogo = riepilogo[riepilogo.index("for(const m of stato.moduli"):]                  # il codice, senza la nota
        # (2.12.0: "oggi non vengo avvisato sul riepilogo se c'è qualcosa di nuovo") quello che il server fa da solo
        # si annuncia anche qui, ma come riga normale, senza pulsanti che installano o provano: la versione da
        # controllare, e quella che stanotte si prova su una copia (l'Hub di ICARO passa sempre di li')
        in_verifica = riepilogo[riepilogo.index('else if(e==="da-verificare")\n'):riepilogo.index('else if(e==="da-provare"')]
        da_controllare = riepilogo[riepilogo.rindex("    else\n"):]
        for riga, titolo in ((in_verifica, '": disponibile la versione "+ver.ultima+", in verifica"'),
                             (da_controllare, '": disponibile la versione "+ver.ultima+", da controllare"')):
            self.assertIn("titolo:m.nome+" + titolo, riga)
            self.assertIn('tipo:"neutro"', riga)
            self.assertNotIn('tipo:"avviso"', riga)
            self.assertIn('dentro,azione:{nome:"Apri",vai:m.id}', riga)
            self.assertNotIn("lancia(", riga)
        self.assertIn("provaDiNotte(ver,c)", in_verifica)
        # le due righe vengono dopo gli avvisi dello stesso esito: la prova rimandata da tre notti resta un avviso
        self.assertLess(riepilogo.index('else if(e==="da-verificare"&&(c.rimandata||0)>=NOTTI_PER_DIRLO)'),
                        riepilogo.index('else if(e==="da-verificare")\n'))
        # ogni riga di una versione nuova ha le novita' da leggere prima di procedere
        self.assertEqual(riepilogo.count("cose.push({"), riepilogo.count("dentro,"))
        self.assertIn("dentro=novitaDelModulo(m);", riepilogo)
        # ci sono, come avviso, il controllo che non riesce due volte di seguito e la prova rimandata per tre notti
        self.assertIn('const TENTATIVI_PER_DIRLO=2, NOTTI_PER_DIRLO=3;', pagina)
        self.assertIn('else if(e==="da-provare"&&ver.si_prova&&(c.tentativi||0)>=TENTATIVI_PER_DIRLO)', riepilogo)
        self.assertIn('titolo:m.nome+": il controllo della versione "+ver.ultima+" non è riuscito"', riepilogo)
        self.assertIn('else if(e==="da-verificare"&&(c.rimandata||0)>=NOTTI_PER_DIRLO)', riepilogo)
        self.assertIn('" su una copia è rimandata da "+c.rimandata+" notti"', riepilogo)
        # la versione nuova dello stack non e' un problema
        stack = pagina[pagina.index("if(stato.stack&&stato.stack.nuove>0)"):pagina.index("const inCoda=new Set(")]
        self.assertIn('cose.push({tipo:"neutro",titolo:nv.nuova&&nv.nuova!==nv.adesso?"Disponibile la versione "+nv.nuova+" dello stack":"Nuova versione dello stack disponibile",', stack)
        # (12/12/2026) che cosa cambia, prima di premere: le voci delle novita', con il momento del controllo
        self.assertIn("dentro:novitaDelloStack(nv),", stack)
        f = pagina[pagina.index("function novitaDelloStack(nv){"):pagina.index("function cosaDaFare(")]
        self.assertIn('"Che cosa cambia nella "+nv.nuova', f)
        self.assertIn('for(const x of v.punti||[])l.append(el("li",null,x));', f)
        self.assertIn('"Dal controllo degli aggiornamenti di "+quando(nv.visto)', f)
        self.assertNotIn("innerHTML", f)
        self.assertIn('if(c.dentro){t.append(c.dentro);riga.classList.add("con-dentro");}', pagina)

    # ---- (2.12.0) le novita' della versione nuova di un modulo -------------------------------------------------------
    # Richiesta: "sarebbe bello se per ogni aggiornamento si potesse consultare una scheda novità prima di procedere".
    # Per lo stack c'era gia' (docs/novita.md). Per un programma con i rilasci su GitHub e' il testo del rilascio.

    RILASCI_CON_LE_NOTE = [
        {"tag_name": "version/1.4.0", "published_at": "2026-12-30T10:00:00Z",
         "body": "<!-- generato -->\n## What's Changed\n* Fix the **login** page when `x` is set by @uno in https://github.com/p/l/pull/3\n"
                 "* See [the guide](https://esempio.org/guida) <script>alert(1)</script>\n\n## New Contributors\n* @due made their first "
                 "contribution in https://github.com/p/l/pull/9\n\n**Full Changelog**: https://github.com/p/l/compare/1.3.0...1.4.0\n"},
        {"tag_name": "version/1.3.0", "published_at": "2026-12-20T10:00:00Z", "body": "\n".join(f"- voce numero {n}" for n in range(14))},
        {"tag_name": "version/1.2.0", "body": "- quella installata"},
        {"tag_name": "version/1.5.0-rc1", "body": "- una prova"},
        {"tag_name": "version/1.6.0", "draft": True, "body": "- una bozza"}]

    def test_le_novita_di_un_modulo_sono_le_note_dei_rilasci_tra_la_sua_versione_e_quella_nuova(self):
        self.motore("installa")
        self.rilascio, self.chieste[:] = self.RILASCI_CON_LE_NOTE, []
        self.zitto(aggiornamenti.controlla, self.imp)
        self.assertEqual(self.chieste, ["/repos/progetto/login/releases?per_page=30"], "la versione e le note in una domanda sola")
        scritte = lib.leggi_json(self.imp.p("aggiornamenti.json"))["moduli"]["login"]["novita"]
        self.assertEqual(scritte["indirizzo"], "https://github.com/progetto/login/releases")
        self.assertEqual([v["versione"] for v in scritte["voci"]], ["1.4.0", "1.3.0"])
        prima, seconda = scritte["voci"]
        # solo testo semplice: via i segni della scrittura, i rimandi, i ringraziamenti e la riga "Full Changelog"
        self.assertEqual(prima, {"versione": "1.4.0", "data": "30/12/2026", "altri": 0,
                                 "punti": ["Fix the login page when x is set", "See the guide alert(1)"],
                                 "indirizzo": "https://github.com/progetto/login/releases/tag/version/1.4.0"})
        self.assertEqual((seconda["data"], len(seconda["punti"]), seconda["altri"]), ("20/12/2026", 10, 4))
        # la console le da' alla pagina accanto alla versione nuova
        self.assertEqual(self.stato_della_versione()["novita"], scritte)
        # GitHub che oggi non risponde non le fa dimenticare
        self.zitto(aggiornamenti.controlla, self.scrivi_impianto(github=f"http://127.0.0.1:{porta_chiusa()}"))
        self.assertEqual(self.stato_della_versione()["novita"], scritte)

    def test_un_rilascio_senza_testo_ha_la_sua_voce_e_nient_altro(self):
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)                     # {"tag_name": "version/1.3.0"}, senza altro
        self.assertEqual(self.stato_della_versione()["novita"]["voci"],
                         [{"versione": "1.3.0", "data": "", "punti": [], "altri": 0,
                           "indirizzo": "https://github.com/progetto/login/releases/tag/version/1.3.0"}])
        # senza versione nuova non ci sono novita'
        lib.scrivi_json(self.imp.p("versioni.json"), {"login": "1.3.0"}, 0o644)
        self.zitto(aggiornamenti.controlla, self.imp)
        self.assertIsNone(self.stato_della_versione()["novita"])

    def test_alla_pagina_arriva_solo_testo_corto_e_solo_un_rimando_ai_rilasci_su_github(self):
        buona = {"versione": "1.3.0", "data": "1/1/2027", "punti": ["una"], "altri": 2,
                 "indirizzo": "https://github.com/progetto/login/releases/tag/v1.3.0"}
        pulite = c.novita_di_un_modulo({"indirizzo": "https://github.com/progetto/login/releases", "voci": [
            buona, {"versione": "1.3.1", "punti": ["x" * 900, 7, ""], "altri": "tanti", "indirizzo": "https://altrove.example/x"},
            {"versione": "<b>", "punti": ["no"]}, "rotta"]})
        self.assertEqual(pulite["voci"][0], buona)
        self.assertEqual(pulite["voci"][1], {"versione": "1.3.1", "data": "", "punti": ["x" * 300], "altri": 0, "indirizzo": ""})
        self.assertEqual(len(pulite["voci"]), 2)
        for cattivo in ("javascript:alert(1)", "https://github.com.altrove.example/a/b/releases", "http://github.com/a/b/releases",
                        "https://github.com/a/b/releases/../../settings", "https://github.com/a/b/issues"):
            self.assertEqual(c.novita_di_un_modulo({"indirizzo": cattivo, "voci": [buona]})["indirizzo"], "", cattivo)
        for niente in (None, {}, {"voci": []}, {"voci": "x"}, "testo"):
            self.assertIsNone(c.novita_di_un_modulo(niente))

    def test_le_novita_che_il_controllo_di_un_modulo_lascia_nella_sua_cartella(self):
        """Un programma che non ha i rilasci su GitHub (l'Hub di ICARO, da un registro privato): le novita' le legge il
        controllo di compatibilita' del modulo, da dove il programma le pubblica, e le lascia in novita.txt."""
        self.motore("installa")
        self.con_la_prova(codice=4, motivo="da provare su una copia")
        percorso = os.path.join(self.imp.radice, "moduli", "login", "prova", "prova.sh")
        with open(percorso) as f:
            testo = f.read()
        with open(percorso, "w") as f:
            f.write(testo.replace("sleep 0\n", 'printf "data: 31/12/2026\\n- Prima **cosa**\\n- Seconda cosa\\n" > "$TAKIT_PROVA/novita.txt"\n'))
        self.zitto(aggiornamenti.controlla, self.imp)
        ver = self.stato_della_versione()
        self.assertEqual(ver["compatibilita"]["esito"], "da-verificare")
        self.assertEqual(ver["novita"], {"indirizzo": "", "voci": [{"versione": "1.3.0", "data": "31/12/2026", "altri": 0, "indirizzo": "",
                                                                    "punti": ["Prima cosa", "Seconda cosa"]}]})
        # valgono per quella versione: per la successiva non si mostrano
        self.assertEqual(aggiornamenti.novita_del_modulo(self.imp, "login", "1.4.0"), {})

    def test_la_pagina_fa_leggere_le_novita_accanto_a_ogni_annuncio(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        f = pagina[pagina.index("function novitaDelModulo(m){"):pagina.index("async function segnaVisto(")]
        self.assertIn('"Novità, dalla "+ver.installata+" alla "+ver.ultima:"Novità della "+ver.ultima', f)
        self.assertIn('for(const x of v.punti||[])l.append(el("li",null,x));', f)
        self.assertIn("Le novità di questa versione non sono disponibili", f)
        self.assertIn('a.target="_blank";a.rel="noopener noreferrer"', f)
        self.assertNotIn("innerHTML", f)
        # chiusa finche' non la si apre, e resta com'e' quando la pagina si ridisegna
        self.assertIn('d.open=!!aperti[chiave];d.addEventListener("toggle",()=>{aperti[chiave]=d.open;});', f)
        # anche nella pagina del modulo, in tutte e quattro le righe di una versione nuova
        modulo = pagina[pagina.index("if(ver&&ver.nuova&&sis&&sis.installato){"):pagina.index("if(tessere.length)scorciatoie(")]
        self.assertIn("dentro=novitaDelModulo(m);", modulo)
        self.assertEqual(modulo.count("cosaDaFare(k,{"), 4)
        self.assertEqual(modulo.count("dentro,"), 4)

    def test_si_aggiorna_solo_con_il_pulsante_e_solo_se_c_e_una_versione_nuova(self):
        self.assertEqual(self.motore("aggiorna")[0], 2)                  # non e' installato
        self.assertEqual(self.motore("installa")[0], 0)
        self.assertIn("LOGIN_VERSIONE=1.2.0", self.ambiente())
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 2)                                       # nessun controllo fatto: nessuna versione nuova
        self.zitto(aggiornamenti.controlla, self.imp)
        codice, testo = self.motore("aggiorna")                         # (23/11) non ancora provata: non si installa
        self.assertEqual(codice, 2)
        self.assertIn("la 1.3.0 di Login non ha ancora passato il controllo di compatibilità con lo stack: non viene installata. "
                      "Resta la 1.2.0.", testo)
        self.segna_compatibile()
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 0, testo)
        self.assertIn("dalla 1.2.0 alla 1.3.0", testo)
        self.assertIn("LOGIN_VERSIONE=1.3.0", self.ambiente())
        with open(self.chiamate) as f:
            self.assertTrue(f.read().strip().split("\n")[-1].endswith("up -d"))
        versione = {m["id"]: m for m in c.genera_stato(self.imp)["moduli"]}["login"]["versione"]
        self.assertEqual((versione["installata"], versione["nuova"]), ("1.3.0", False))
        self.assertEqual(self.motore("aggiorna")[0], 2)                  # adesso e' l'ultima

    # ---- un server nuovo parte dalle versioni piu' recenti; uno gia' installato resta alla sua (19/11/2026)

    def segna_compatibile(self, versione="1.3.0"):
        """Come se la prova di compatibilita' su una copia del modulo fosse passata."""
        aggiornamenti.scrivi_la_prova(self.imp, "login", versione, "compatibile", "prova finta",
                                      os.path.join(self.imp.radice, "moduli", "login"))

    def cambia_la_versione_provata(self, nuova):
        """Lo stack viene aggiornato e la scheda del modulo passa a una versione provata piu' recente."""
        percorso = os.path.join(self.imp.radice, "moduli", "login", "modulo.json")
        with open(percorso, encoding="utf-8") as f:
            scheda = json.load(f)
        scheda["versione"]["provata"] = nuova
        with open(percorso, "w", encoding="utf-8") as f:
            json.dump(scheda, f)

    def versioni(self):
        return lib.leggi_json(self.imp.p(*aggiornamenti.VERSIONI))

    def test_all_installazione_la_versione_viene_annotata(self):
        self.assertIsNone(self.versioni())
        codice, testo = self.motore("installa")
        self.assertEqual(codice, 0, testo)
        self.assertIn("  versione: 1.2.0", testo)
        self.assertEqual(self.versioni(), {"login": "1.2.0"})

    def test_un_modulo_gia_installato_non_cambia_versione_quando_cambia_la_scheda(self):
        """Senza l'annotazione, portare la scheda all'ultima versione cambierebbe quella di tutti i server alla prima
        "Aggiorna l'installazione", senza che nessuno l'abbia chiesto."""
        self.assertEqual(self.motore("installa")[0], 0)
        self.cambia_la_versione_provata("1.4.0")
        codice, testo = self.motore("installa")                       # e' "Aggiorna l'installazione"
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("versione: 1.4.0", testo)
        self.assertIn("LOGIN_VERSIONE=1.2.0", self.ambiente())
        self.assertEqual(self.versioni(), {"login": "1.2.0"})
        versione = {m["id"]: m for m in c.genera_stato(self.imp)["moduli"]}["login"]["versione"]
        self.assertEqual(versione["installata"], "1.2.0")
        # e la versione nuova gli viene proposta come a tutti: la installa chi amministra, con il pulsante
        self.rilascio = {"tag_name": "version/1.4.0"}
        self.zitto(aggiornamenti.controlla, self.imp)
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 0, testo)
        self.assertIn("dalla 1.2.0 alla 1.4.0", testo)
        self.assertEqual(self.versioni(), {"login": "1.4.0"})

    def test_un_server_nuovo_parte_dalla_versione_provata_di_adesso(self):
        self.cambia_la_versione_provata("1.4.0")
        codice, testo = self.motore("installa")
        self.assertEqual(codice, 0, testo)
        self.assertIn("  versione: 1.4.0", testo)
        self.assertIn("LOGIN_VERSIONE=1.4.0", self.ambiente())
        self.assertEqual(self.versioni(), {"login": "1.4.0"})

    def test_un_server_di_prima_si_annota_la_versione_che_aveva_davvero(self):
        """Fino al 19/11/2026 lo stack non annotava niente. Il primo aggiornamento dello stack lo fa per lui, con la
        versione che lo stack installava allora, anche se nel frattempo la scheda e' andata avanti."""
        self.assertEqual(self.motore("installa")[0], 0)
        os.unlink(self.imp.p(*aggiornamenti.VERSIONI))                 # com'era un server installato prima
        self.cambia_la_versione_provata("1.4.0")
        vere = aggiornamenti.PROVATE_PRIMA
        self.addCleanup(setattr, aggiornamenti, "PROVATE_PRIMA", vere)
        aggiornamenti.PROVATE_PRIMA = {"login": "1.2.0"}
        codice, testo = self.zitto(motore.main, ["sistema", "--impianto", self.file])       # lo lancia aggiorna.sh
        self.assertEqual(codice, 0, testo)
        self.assertIn("  versione annotata: Login 1.2.0", testo)
        self.assertEqual(self.versioni(), {"login": "1.2.0"})
        codice, testo = self.zitto(motore.main, ["sistema", "--impianto", self.file])
        self.assertNotIn("versione annotata", testo)                   # una volta sola
        self.assertEqual(self.motore("installa")[0], 0)
        self.assertIn("LOGIN_VERSIONE=1.2.0", self.ambiente())
        # una versione gia' scritta non si tocca mai, nemmeno se e' diversa da quella di allora
        lib.scrivi_json(self.imp.p(*aggiornamenti.VERSIONI), {"login": "1.3.0"})
        self.zitto(motore.main, ["sistema", "--impianto", self.file])
        self.assertEqual(self.versioni(), {"login": "1.3.0"})

    def test_anche_senza_passare_da_aggiorna_sh_un_server_di_prima_non_cambia_versione(self):
        self.assertEqual(self.motore("installa")[0], 0)
        os.unlink(self.imp.p(*aggiornamenti.VERSIONI))
        self.cambia_la_versione_provata("1.4.0")
        vere = aggiornamenti.PROVATE_PRIMA
        self.addCleanup(setattr, aggiornamenti, "PROVATE_PRIMA", vere)
        aggiornamenti.PROVATE_PRIMA = {"login": "1.2.0"}
        self.assertEqual(self.motore("riavvia")[0], 0)                  # qualunque pulsante del modulo annota prima di fare
        self.assertEqual(self.versioni(), {"login": "1.2.0"})

    def test_le_righe_di_avanzamento_di_docker_non_riempiono_il_risultato(self):
        """(4/12/2026) "Container takit-portale-db-1  Recreate" e simili si vedono solo se Docker non riesce."""
        docker = self.dati["docker"]
        with open(docker, "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {self.chiamate}\n'
                    'case " $* " in *" up "*)\n'
                    '  echo " Container takit-login-db-1  Running"\n  echo " Container takit-login-1  Recreate"\n'
                    '  echo " Container takit-login-1  Recreated"\n  echo " WARN una cosa che Docker vuole dire" >&2\n'
                    '  echo " Container takit-login-1  Started";;\nesac\n'
                    f'[ -f {self.guasto} ] && exit 1\nexit 0\n')
        codice, testo = self.motore("installa")
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("Container takit-login", testo)
        self.assertIn(" WARN una cosa che Docker vuole dire\n", testo)
        self.assertNotIn("che cosa stava facendo Docker", testo)
        # se Docker non riesce, quelle righe servono: si vedono tutte, dopo
        open(self.guasto, "w").close()
        codice, testo = self.motore("installa")
        self.assertNotEqual(codice, 0, testo)
        self.assertIn("  ---- che cosa stava facendo Docker:\n  Container takit-login-db-1  Running\n  Container takit-login-1  Recreate\n", testo)

    # ---- (4/12/2026) un modulo che si installa per la prima volta parte dall'ultima versione pubblicata e assestata

    @staticmethod
    def uscita(versione, giorni_fa, adesso=None):
        quando = (adesso or time.time()) - giorni_fa * 86400
        return {"tag_name": "version/" + versione, "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(quando))}

    def test_la_versione_assestata_non_e_la_piu_nuova_con_tre_giorni(self):
        """TAK Portal, 1-3/12/2026: cinque versioni in tre giorni, ognuna per correggere la precedente. Il 4/12 la piu'
        nuova con almeno tre giorni sarebbe stata la 2.1.0, quella con i difetti: assestata e' la 2.0.43, e la 2.1.4
        lo diventa dopo tre giorni senza altre uscite."""
        adesso = 1_800_000_000.0
        serie = [("2.1.4", adesso - 0.55 * 86400), ("2.1.3", adesso - 1.55 * 86400), ("2.1.2", adesso - 1.66 * 86400),
                 ("2.1.1", adesso - 2.8 * 86400), ("2.1.0", adesso - 3.05 * 86400), ("2.0.43", adesso - 8 * 86400),
                 ("2.0.42", adesso - 9 * 86400)]
        self.assertEqual(aggiornamenti.assestata(serie, adesso=adesso), "2.0.43")
        self.assertEqual(aggiornamenti.assestata(serie, adesso=adesso + 2.4 * 86400), "2.0.43")
        self.assertEqual(aggiornamenti.assestata(serie, adesso=adesso + 2.5 * 86400), "2.1.4")
        # senza le date non si puo' dire: nessuna
        self.assertEqual(aggiornamenti.assestata([(v, 0.0) for v, _ in serie], adesso=adesso), "")
        self.assertEqual(aggiornamenti.assestata([], adesso=adesso), "")
        # una versione principale nuova non e' la correzione di quella di prima (Authentik, "passo": 2)
        due = [("2026.11.0", adesso - 9 * 86400), ("2026.8.6", adesso - 10 * 86400), ("2026.8.5", adesso - 30 * 86400)]
        self.assertEqual(aggiornamenti.assestata(due, passo=2, adesso=adesso), "2026.11.0")
        self.assertEqual(aggiornamenti.assestata([x for x in due if x[0].startswith("2026.8")], passo=2, adesso=adesso), "2026.8.6")
        self.assertEqual(aggiornamenti.assestata(due, adesso=adesso), "2026.11.0")       # senza passo la 2026.8.6 e' "corretta"
        self.assertEqual(aggiornamenti.quando_pubblicato({"published_at": "2026-12-03T20:09:00Z"}), 1796328540.0)
        for rotto in ({}, {"published_at": None}, {"published_at": "ieri"}, {"published_at": 5}):
            self.assertEqual(aggiornamenti.quando_pubblicato(rotto), 0.0)

    def test_le_candidate_per_una_installazione_nuova(self):
        scheda = {"versione": {"variabile": "V", "provata": "2026.8.5",
                               "novita": {"github": "progetto/login", "togli": "version/", "passo": 2}}}
        self.rilascio = [self.uscita("2027.2.0", 1), self.uscita("2026.11.3", 20), self.uscita("2026.8.8", 21),
                         self.uscita("2026.8.7", 40)]
        self.assertEqual(aggiornamenti.per_una_installazione_nuova(self.dati["github"], scheda), (["2026.11.3", "2026.8.8"], ""))
        self.assertEqual(self.chieste[-1], "/repos/progetto/login/releases?per_page=100")
        scheda["versione"]["provata"] = "2026.11.3"                                 # niente di piu' nuovo e assestato
        self.assertEqual(aggiornamenti.per_una_installazione_nuova(self.dati["github"], scheda), ([], ""))
        scheda["versione"]["novita"] = {}                                           # non c'e' dove guardare
        self.assertEqual(aggiornamenti.per_una_installazione_nuova(self.dati["github"], scheda), ([], ""))
        scheda["versione"]["novita"] = {"github": "progetto/login", "togli": "version/"}
        self.assertEqual(aggiornamenti.per_una_installazione_nuova(f"http://127.0.0.1:{porta_chiusa()}", scheda),
                         ([], "ultima versione pubblicata sconosciuta (GitHub non risponde)"))

    def versioni_annotate(self):
        with open(self.imp.p("versioni.json")) as f:
            return json.load(f)

    def test_una_installazione_nuova_parte_dall_ultima_versione_assestata(self):
        self.con_la_prova(motivo="si accende come lo stack si aspetta")
        self.rilascio = [self.uscita("1.5.0", 1), self.uscita("1.4.0", 6), self.uscita("1.3.0", 20)]
        with mock.patch.dict(os.environ, {"TAKIT_SENZA_ULTIME": "0"}):
            codice, testo = self.motore("installa")
        self.assertEqual(codice, 0, testo)
        self.assertIn("  disponibile la 1.4.0: verifica della compatibilità con lo stack...", testo)
        self.assertIn("  versione: 1.4.0 (l'ultima pubblicata rimasta senza correzioni per 3 giorni: il controllo di "
                      "compatibilità è passato)", testo)
        self.assertNotIn("1.5.0", testo)                                             # uscita ieri: non ancora
        self.assertIn("LOGIN_VERSIONE=1.4.0", self.ambiente())
        self.assertEqual(self.versioni_annotate(), {"login": "1.4.0"})
        self.assertEqual(aggiornamenti.installata(self.imp, "login", lib.carica_stack(self.imp).moduli["login"]), "1.4.0")
        # una seconda installazione (o "Aggiorna l'installazione") non cambia versione e non chiede niente
        quante = len(self.chieste)
        with mock.patch.dict(os.environ, {"TAKIT_SENZA_ULTIME": "0"}):
            codice, testo = self.motore("installa")
        self.assertEqual((codice, len(self.chieste)), (0, quante), testo)
        self.assertNotIn("versione:", testo)
        self.assertEqual(self.versioni_annotate(), {"login": "1.4.0"})

    def test_una_installazione_nuova_ripiega_sulla_versione_di_riserva_e_dice_perche(self):
        self.rilascio = [self.uscita("1.4.0", 6), self.uscita("1.3.0", 20)]
        # 1. il controllo di compatibilita' dice di no
        self.con_la_prova(codice=1, motivo="si accende in un altro modo")
        with mock.patch.dict(os.environ, {"TAKIT_SENZA_ULTIME": "0"}):
            codice, testo = self.motore("installa")
        self.assertEqual(codice, 0, testo)
        self.assertIn("  versione: 1.2.0 (quella di riserva: la 1.4.0 non ha passato il controllo di compatibilità, "
                      "si accende in un altro modo)", testo)
        self.assertIn("LOGIN_VERSIONE=1.2.0", self.ambiente())
        self.assertEqual(self.versioni_annotate(), {"login": "1.2.0"})
        # la console lo sa gia': la 1.4.0 non e' compatibile
        self.assertEqual(lib.leggi_json(self.imp.p("compatibilita.json"))["login"]["esito"], "non-compatibile")

    def test_una_installazione_nuova_senza_github_o_senza_niente_di_assestato(self):
        self.con_la_prova()
        for rilasci, github, atteso in (
                ([self.uscita("1.4.0", 1)], None, "  versione: 1.2.0\n"),                          # uscita ieri: si aspetta
                ([{"tag_name": "version/1.4.0"}], None, "  versione: 1.2.0\n"),                    # GitHub non dice quando
                ([self.uscita("1.4.0", 9)], f"http://127.0.0.1:{porta_chiusa()}",
                 "  versione: 1.2.0 (quella di riserva: ultima versione pubblicata sconosciuta (GitHub non risponde))\n")):
            with self.subTest(atteso=atteso):
                self.rilascio = rilasci
                for resto in ("versioni.json", "installati.json"):
                    try:
                        os.unlink(self.imp.p(resto))
                    except OSError:
                        pass
                if github:
                    self.dati["github"] = github
                    self.imp = self.scrivi_impianto()
                with mock.patch.dict(os.environ, {"TAKIT_SENZA_ULTIME": "0"}):
                    codice, testo = self.motore("installa")
                self.assertEqual(codice, 0, testo)
                self.assertIn(atteso, testo)
                self.assertNotIn("controllo che vada d'accordo", testo)

    def test_le_prove_non_chiedono_a_github_e_un_ripristino_tiene_la_versione_del_backup(self):
        self.con_la_prova()
        self.rilascio = [self.uscita("1.4.0", 6)]
        self.assertEqual(os.environ.get("TAKIT_SENZA_ULTIME"), "1")                 # lo mette prove/finto.py
        codice, testo = self.motore("installa")
        self.assertEqual((codice, self.chieste), (0, []), testo)
        self.assertIn("  versione: 1.2.0\n", testo)

    def test_lo_stack_vero_parte_dalle_ultime_versioni_e_ricorda_quelle_di_prima(self):
        def scheda(mid):
            with open(os.path.join(RADICE, "moduli", mid, "modulo.json"), encoding="utf-8") as f:
                return json.load(f)
        self.assertEqual(scheda("identita")["versione"]["provata"], "2026.8.6")
        self.assertEqual(scheda("portale")["versione"]["provata"], "2.0.40")
        self.assertEqual(aggiornamenti.PROVATE_PRIMA, {"identita": "2026.8.3", "portale": "2.0.36", "ingresso": "2.11.7"})
        for mid in ("identita", "portale", "ingresso"):
            self.assertTrue(aggiornamenti.piu_nuova(scheda(mid)["versione"]["provata"], aggiornamenti.PROVATE_PRIMA[mid]), mid)
        # l'ingresso: da "caddy:2" a una versione precisa (sul laboratorio la 2.11.7; dal 23/11 si parte dalla 2.11.9)
        self.assertEqual(scheda("ingresso")["versione"], {"variabile": "INGRESSO_VERSIONE", "provata": "2.11.9",
                                                          "novita": {"github": "caddyserver/caddy"},
                                                          "prova": {"file": "prova/prova-versione.sh", "minuti": 5}})
        with open(os.path.join(RADICE, "moduli", "ingresso", "servizi", "compose.yaml"), encoding="utf-8") as f:
            testo = f.read()
        self.assertIn("image: docker.io/library/caddy:${INGRESSO_VERSIONE:-2.11.9}", testo)
        self.assertNotIn("caddy:2\n", testo)
        with open(os.path.join(RADICE, "moduli", "portale", "servizi", "versioni-provate.txt"), encoding="utf-8") as f:
            codici = dict(r.split() for r in f.read().split("\n") if r and not r.startswith("#"))
        self.assertEqual(sorted(codici), ["2.0.36", "2.0.37", "2.0.40", "2.1.4"])
        self.assertEqual(codici["2.0.37"], "0b9d5781d430c97e9718c8e03b89009c1f780fec")
        self.assertEqual(codici["2.0.40"], "f2a784f8aefd8d27e46fae0c9b18142f1f0fa1c0")
        # la 2.1.4: provata sul laboratorio il 4/12/2026 come aggiornamento dalla 2.0.43; la scheda parte ancora dalla 2.0.40
        self.assertEqual(codici["2.1.4"], "5f3efeb564949f4c77e0e09e1c785178a385e751")
        with open(os.path.join(RADICE, "moduli", "identita", "servizi", "compose.yaml"), encoding="utf-8") as f:
            testo = f.read()
        self.assertEqual(testo.count("${IDENTITA_VERSIONE:-2026.8.6}"), 3)
        self.assertNotIn("${IDENTITA_VERSIONE:-2026.8.3}", testo)
        self.assertNotIn("${IDENTITA_VERSIONE:-2026.8.5}", testo)

    def test_se_l_aggiornamento_non_riesce_si_torna_alla_versione_di_prima(self):
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)
        self.segna_compatibile()
        open(self.guasto, "w").close()
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 1)
        self.assertIn("ripristinata la versione 1.2.0", testo)
        self.assertIn("LOGIN_VERSIONE=1.2.0", self.ambiente())
        self.assertEqual(aggiornamenti.installata(self.imp, "login", lib.carica_stack(self.imp).moduli["login"]), "1.2.0")

    def con_i_passi(self):
        """Il modulo ha i suoi due file, da eseguire prima e dopo l'accensione: segnano la versione che vedono."""
        cartella = os.path.join(self.dati["radice"], "moduli", "login")
        with open(os.path.join(cartella, "modulo.json")) as f:
            scheda = json.load(f)
        scheda["servizi"].update(prepara="servizi/prepara.sh", dopo="servizi/dopo.sh")
        with open(os.path.join(cartella, "modulo.json"), "w") as f:
            json.dump(scheda, f)
        for nome in ("prepara", "dopo"):
            with open(os.path.join(cartella, "servizi", nome + ".sh"), "w") as f:
                f.write(f'echo "passo {nome} $LOGIN_VERSIONE" >> {self.chiamate}\n[ -f {self.guasto}-{nome} ] && exit 1\nexit 0\n')

    def passi(self):
        with open(self.chiamate) as f:
            return [r if r.startswith("passo ") else "docker " + " ".join(r.split()[-2:]) for r in f.read().strip().split("\n")]

    def test_un_aggiornamento_passa_dai_file_del_modulo_come_una_installazione(self):
        self.con_i_passi()
        self.assertEqual(self.motore("installa")[0], 0)
        self.assertEqual(self.passi()[:1] + self.passi()[-1:], ["passo prepara 1.2.0", "passo dopo 1.2.0"])
        self.zitto(aggiornamenti.controlla, self.imp)
        self.segna_compatibile()
        os.unlink(self.chiamate)
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 0, testo)
        # il file che prepara vede gia' la versione nuova (e' li' che un modulo costruito sul server la scarica), poi si accende
        self.assertEqual(self.passi(), ["passo prepara 1.3.0", "docker up -d", "passo dopo 1.3.0"])

    def test_se_la_preparazione_della_versione_nuova_non_riesce_non_si_accende_nulla(self):
        self.con_i_passi()
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)
        self.segna_compatibile()
        os.unlink(self.chiamate)
        open(self.guasto + "-prepara", "w").close()
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 1)
        self.assertIn("ripristinata la versione 1.2.0", testo)
        self.assertEqual(self.passi(), ["passo prepara 1.3.0"])               # Docker non e' stato chiamato
        self.assertIn("LOGIN_VERSIONE=1.2.0", self.ambiente())
        self.assertEqual(aggiornamenti.installata(self.imp, "login", lib.carica_stack(self.imp).moduli["login"]), "1.2.0")

    def test_se_l_ultima_parte_non_riesce_la_versione_nuova_resta_e_lo_si_dice(self):
        self.con_i_passi()
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)
        self.segna_compatibile()
        open(self.guasto + "-dopo", "w").close()
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 1)
        self.assertIn("è passato alla versione 1.3.0 ed è acceso, ma l'ultima parte dell'aggiornamento non è riuscita", testo)
        self.assertIn("LOGIN_VERSIONE=1.3.0", self.ambiente())

    def test_la_voce_versione_scritta_male_non_passa(self):
        cattive = ({"variabile": "minuscola", "provata": "1.0"}, {"variabile": "UNA_VAR"}, {"variabile": "UNA_VAR", "provata": "1 0"},
                   {"variabile": "UNA_VAR", "provata": "1.0", "novita": {"github": "senza-barra"}},
                   {"variabile": "UNA_VAR", "provata": "1.0", "novita": {"github": "a/b", "comando": "x"}}, "1.0")
        for versione in cattive:
            with self.subTest(versione=versione):
                m = finto.modulo("uno", formato=3, versione=versione)
                self.assertTrue([e for e in controlla.controlla_modulo("uno", m, {}) if "'versione'" in e])
        self.assertEqual(controlla.controlla_modulo("uno", finto.modulo("uno", formato=3, versione=VERSIONE), {}), [])



UTENTE_REGISTRO, TOKEN_REGISTRO = "chi-legge", "ghp_" + "t" * 36
REGISTRO = {"variabile": "IMMAGINI_VERSIONE", "provata": "0.3.0",
            "novita": {"registro": "ghcr.io/esempio/programma-api", "accesso": ["IMMAGINI_UTENTE", "IMMAGINI_TOKEN"]}}


class RegistroFinto(http.server.BaseHTTPRequestHandler):
    """Un registro di immagini come ghcr.io: /token (con utente e token) e poi l'elenco delle etichette."""
    etichette = ["0.3.0", "0.3.1", "0.4.0", "latest", "sha256-abc", "0.10.0-rc1"]
    leggibili = True
    chieste: list = []

    def log_message(self, *a):
        pass

    def manda(self, codice, corpo):
        dati = json.dumps(corpo).encode()
        self.send_response(codice)
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)

    def do_GET(self):  # noqa: N802
        type(self).chieste.append(self.path)
        auth = self.headers.get("Authorization") or ""
        if self.path == "/token?service=ghcr.io&scope=repository:esempio/programma-api:pull":
            import base64
            if auth != "Basic " + base64.b64encode(f"{UTENTE_REGISTRO}:{TOKEN_REGISTRO}".encode()).decode():
                return self.manda(401, {"errors": [{"code": "UNAUTHORIZED"}]})
            return self.manda(200, {"token": "dal-registro"})
        if self.path == "/v2/esempio/programma-api/tags/list?n=1000":
            if auth != "Bearer dal-registro" or not self.leggibili:
                return self.manda(403, {"errors": [{"code": "DENIED"}]})
            return self.manda(200, {"name": "esempio/programma-api", "tags": self.etichette})
        self.manda(404, {})


class RegistroPrivato(unittest.TestCase):
    """(formato 18, revisione dell'Hub di ICARO del 9/12/2026) Un modulo le cui versioni sono le etichette di
    un'immagine in un registro privato, letto con l'accesso di sola lettura che l'amministratore da' al modulo."""

    def setUp(self):
        self.R = type("R", (RegistroFinto,), {"etichette": list(RegistroFinto.etichette), "chieste": []})
        registro = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.R)
        threading.Thread(target=registro.serve_forever, daemon=True).start()
        self.posta = PostaFinta()
        for server in (registro, self.posta):
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        ambiente = mock.patch.dict(os.environ, {"TAKIT_REGISTRO_DI_PROVA": f"http://127.0.0.1:{registro.server_address[1]}"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.registro = registro
        moduli = {"immagini": finto.modulo("immagini", formato=18, stato="pronto", servizi={"file": "servizi/compose.yaml"},
                                           segreti=["IMMAGINI_UTENTE", "IMMAGINI_TOKEN"],
                                           segreti_forniti=["IMMAGINI_UTENTE", "IMMAGINI_TOKEN"], versione=REGISTRO)}
        radice = finto.scrivi_repository(self, {"moduli": moduli, "profili": {"centrale": finto.profilo("centrale", ["immagini"])}},
                                         grezzi={"moduli/immagini/servizi/compose.yaml": "services: {}\n"})
        base = finto.cartella_temporanea(self)
        self.file = os.path.join(base, "impianto.json")
        dati = {"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "radice": radice, "lavoro": os.path.join(base, "lavoro"),
                "segreti": os.path.join(base, "segreti.env"), "dati": os.path.join(base, "dati"), "motore": os.path.join(base, "motore"),
                "github": f"http://127.0.0.1:{porta_chiusa()}",
                "posta": {"server": "127.0.0.1", "porta": self.posta.server_address[1], "sicurezza": "nessuna",
                          "mittente": "takit@esempio.org", "destinatari": ["anna@esempio.org"]}}
        with open(self.file, "w") as f:
            json.dump(dati, f)
        self.imp = lib.leggi_impianto(self.file)
        os.makedirs(self.imp.lavoro)
        lib.scrivi_json(self.imp.p("installati.json"), {"immagini": {"quando": 1, "acceso": True}}, 0o644)
        lib.scrivi_json(self.imp.p(*aggiornamenti.VERSIONI), {"immagini": "0.3.0"}, 0o644)
        self.dai_accesso()

    def dai_accesso(self, token=TOKEN_REGISTRO):
        with open(self.imp.segreti, "w") as f:
            f.write(f"IMMAGINI_UTENTE={UTENTE_REGISTRO}\nIMMAGINI_TOKEN={token}\n")
        os.chmod(self.imp.segreti, 0o600)

    def test_la_voce_si_scrive_cosi_e_non_altrimenti(self):
        def errori(versione, formato=18, segreti=("IMMAGINI_UTENTE", "IMMAGINI_TOKEN")):
            m = finto.modulo("uno", formato=formato, segreti=list(segreti), versione=versione)
            return [e for e in controlla.controlla_modulo("uno", m, {}) if "'versione'" in e]
        self.assertEqual(errori(REGISTRO), [])
        novita = REGISTRO["novita"]
        for formato, cambio in ((17, {}),                                                           # prima del formato 18
                                (18, {"github": "a/b"}), (18, {"togli": "v"}),                       # o l'uno o l'altro
                                (18, {"accesso": None}), (18, {"accesso": ["IMMAGINI_UTENTE"]}),
                                (18, {"accesso": ["IMMAGINI_UTENTE", "IMMAGINI_UTENTE"]}),
                                (18, {"accesso": ["IMMAGINI_UTENTE", "NON_DEL_MODULO"]}),
                                (18, {"registro": "esempio/programma"}), (18, {"registro": "GHCR.io/a/b"}),
                                (18, {"registro": "ghcr.io/a/../b"}), (18, {"registro": "ghcr.io/a/b c"})):
            with self.subTest(formato=formato, cambio=cambio):
                nuova = {k: v for k, v in dict(novita, **cambio).items() if v is not None}
                self.assertTrue(errori(dict(REGISTRO, novita=nuova), formato=formato))
        self.assertTrue(errori(dict(REGISTRO, novita={"accesso": novita["accesso"]})))           # accesso senza registro

    def test_l_ultima_versione_e_la_piu_alta_tra_le_etichette_di_tre_numeri(self):
        dove = REGISTRO["novita"]
        self.assertEqual(aggiornamenti.ultima_nel_registro(self.imp, dove), ("0.4.0", ""))
        self.R.etichette.append("0.10.0")
        self.assertEqual(aggiornamenti.ultima_nel_registro(self.imp, dove), ("0.10.0", ""))

    def test_quando_non_si_sa_lo_dice_e_il_token_non_compare(self):
        dove = REGISTRO["novita"]
        for prepara, atteso in ((lambda: self.dai_accesso(token=""), "manca l'accesso alle immagini"),
                                (lambda: self.dai_accesso(token="ghp_" + "x" * 36), "il registro non fa leggere le immagini"),
                                (lambda: setattr(self.R, "leggibili", False), "il registro non fa leggere le immagini"),
                                (lambda: setattr(self.R, "etichette", ["latest"]), "nel registro non c'è ancora nessuna versione")):
            with self.subTest(atteso=atteso):
                self.dai_accesso()
                self.R.leggibili, self.R.etichette = True, list(RegistroFinto.etichette)
                prepara()
                ultima, perche = aggiornamenti.ultima_nel_registro(self.imp, dove)
                self.assertEqual(ultima, "")
                self.assertIn(atteso, perche)
                self.assertNotIn("ghp_", perche)
        with mock.patch.dict(os.environ, {"TAKIT_REGISTRO_DI_PROVA": f"http://127.0.0.1:{porta_chiusa()}"}):
            self.dai_accesso()
            self.assertEqual(aggiornamenti.ultima_nel_registro(self.imp, dove)[0], "")
            self.assertIn("registro delle immagini non raggiungibile", aggiornamenti.ultima_nel_registro(self.imp, dove)[1])

    def test_il_controllo_degli_aggiornamenti_lo_annuncia_ma_non_lo_fa_installare_se_lo_stack_non_lo_conosce(self):
        codice, testo = Aggiornamenti.zitto(self, aggiornamenti.controlla, self.imp)
        self.assertEqual(codice, 0, testo)
        voce = lib.leggi_json(self.imp.p(*aggiornamenti.FILE))["moduli"]["immagini"]
        self.assertEqual((voce["installata"], voce["ultima"], voce["nuova"], voce["errore"]), ("0.3.0", "0.4.0", True, ""))
        self.assertIn("per questo modulo il controllo automatico non è previsto, sarà installabile dopo la verifica dei manutentori dello stack",
                      voce["riga"])
        # un avviso per email, una volta sola
        self.assertEqual(len(self.posta.arrivate), 1)
        self.assertIn("ci sono aggiornamenti", self.posta.arrivate[0])
        Aggiornamenti.zitto(self, aggiornamenti.controlla, self.imp)
        self.assertEqual(len(self.posta.arrivate), 1)
        # e non e' "compatibile": nella console niente "Aggiorna", e il motore non la installerebbe
        s = lib.carica_stack(self.imp)
        c_ = aggiornamenti.compatibilita(self.imp, "immagini", s.moduli["immagini"], "0.4.0", s.cartella_di["immagini"])
        self.assertEqual(c_["esito"], "da-provare")
        # un'installazione nuova parte da quella che lo stack conosce: il registro non dice quando e' uscita ogni versione
        self.assertEqual(aggiornamenti.per_una_installazione_nuova(self.imp.github, s.moduli["immagini"]), ([], ""))

    def test_il_registro_che_oggi_non_risponde_non_fa_dimenticare_la_versione_trovata_ieri(self):
        Aggiornamenti.zitto(self, aggiornamenti.controlla, self.imp)
        self.dai_accesso(token="ghp_" + "x" * 36)          # per esempio il token appena scaduto
        Aggiornamenti.zitto(self, aggiornamenti.controlla, self.imp)
        voce = lib.leggi_json(self.imp.p(*aggiornamenti.FILE))["moduli"]["immagini"]
        self.assertEqual((voce["ultima"], voce["nuova"]), ("0.4.0", True))
        self.assertIn("il registro non fa leggere le immagini", voce["errore"])
        self.assertEqual(len(self.posta.arrivate), 1)


if __name__ == "__main__":
    unittest.main()
