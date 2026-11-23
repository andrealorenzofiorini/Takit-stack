"""Prove degli aggiornamenti: un GitHub finto, un Docker finto, un fornitore di posta finto."""
import contextlib
import http.server
import io
import json
import os
import sys
import threading
import unittest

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
        prova = self

        class GitHubFinto(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                rilasci = prova.rilascio if isinstance(prova.rilascio, list) else [prova.rilascio]
                corpo = json.dumps(rilasci).encode() if self.path == "/repos/progetto/login/releases?per_page=30" else b"{}"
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

    def test_quale_versione_e_piu_nuova(self):
        for nuova, vecchia, attesa in (("2026.10.1", "2026.8.3", True), ("1.2.0", "1.2.0", False), ("1.2", "1.10", False),
                                       ("1.2.1", "1.2", True), ("abc", "1.0", False), ("1.0", "abc", False)):
            with self.subTest(nuova=nuova, vecchia=vecchia):
                self.assertEqual(aggiornamenti.piu_nuova(nuova, vecchia), attesa)

    def test_il_controllo_trova_la_versione_nuova_e_avvisa_una_volta_sola(self):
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
        self.zitto(aggiornamenti.controlla, self.imp)
        self.assertFalse(os.path.exists(self.chiamate), "il controllo ha chiamato Docker")
        self.assertFalse(os.path.exists(self.imp.p("versioni.json")))

    def test_se_github_non_risponde_o_dice_cose_strane_non_succede_nulla(self):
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

    def test_una_versione_non_ancora_controllata_si_vede_ma_non_si_propone(self):
        """(23/11/2026) Andrea: "l'ideale sarebbe un sistema che si autoregola". La console propone tra le cose da fare
        solo le versioni che chi cura lo stack ha controllato (la scheda le da' come provate); le altre si vedono."""
        self.motore("installa")
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn("è uscita la 1.3.0 (non ancora controllata con lo stack: per ora non installarla)", testo)
        import quopri
        self.assertIn("non ancora controllata con lo stack", quopri.decodestring(self.posta.arrivate[0].encode()).decode())
        versione = {m["id"]: m for m in c.genera_stato(self.imp)["moduli"]}["login"]["versione"]
        self.assertEqual({k: versione[k] for k in ("nuova", "provata", "controllata")},
                         {"nuova": True, "provata": "1.2.0", "controllata": False})
        # chi cura lo stack la legge e aggiorna la scheda: con l'aggiornamento dello stack diventa una cosa da fare
        self.cambia_la_versione_provata("1.3.0")
        versione = {m["id"]: m for m in c.genera_stato(self.imp)["moduli"]}["login"]["versione"]
        self.assertEqual((versione["nuova"], versione["controllata"]), (True, True))
        codice, testo = self.zitto(aggiornamenti.controlla, self.imp)
        self.assertNotIn("non ancora controllata", testo)
        # e nella pagina: nel Riepilogo solo le controllate; nella pagina del modulo l'altra si vede, con una conferma che dice il rischio
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        self.assertIn("x.versione.nuova&&x.versione.controllata!==false&&eInstallato(x)", pagina)
        self.assertIn('", non ancora controllata."', pagina)
        self.assertIn("tornare indietro può non riuscire", pagina)

    def test_si_aggiorna_solo_con_il_pulsante_e_solo_se_c_e_una_versione_nuova(self):
        self.assertEqual(self.motore("aggiorna")[0], 2)                  # non e' installato
        self.assertEqual(self.motore("installa")[0], 0)
        self.assertIn("LOGIN_VERSIONE=1.2.0", self.ambiente())
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 2)                                       # nessun controllo fatto: nessuna versione nuova
        self.zitto(aggiornamenti.controlla, self.imp)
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
                                                          "novita": {"github": "caddyserver/caddy"}})
        with open(os.path.join(RADICE, "moduli", "ingresso", "servizi", "compose.yaml"), encoding="utf-8") as f:
            testo = f.read()
        self.assertIn("image: docker.io/library/caddy:${INGRESSO_VERSIONE:-2.11.9}", testo)
        self.assertNotIn("caddy:2\n", testo)
        with open(os.path.join(RADICE, "moduli", "portale", "servizi", "versioni-provate.txt"), encoding="utf-8") as f:
            codici = dict(r.split() for r in f.read().split("\n") if r and not r.startswith("#"))
        self.assertEqual(sorted(codici), ["2.0.36", "2.0.37", "2.0.40"])
        self.assertEqual(codici["2.0.37"], "0b9d5781d430c97e9718c8e03b89009c1f780fec")
        self.assertEqual(codici["2.0.40"], "f2a784f8aefd8d27e46fae0c9b18142f1f0fa1c0")
        with open(os.path.join(RADICE, "moduli", "identita", "servizi", "compose.yaml"), encoding="utf-8") as f:
            testo = f.read()
        self.assertEqual(testo.count("${IDENTITA_VERSIONE:-2026.8.6}"), 3)
        self.assertNotIn("${IDENTITA_VERSIONE:-2026.8.3}", testo)
        self.assertNotIn("${IDENTITA_VERSIONE:-2026.8.5}", testo)

    def test_se_l_aggiornamento_non_riesce_si_torna_alla_versione_di_prima(self):
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)
        open(self.guasto, "w").close()
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 1)
        self.assertIn("rimessa la versione 1.2.0", testo)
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
        os.unlink(self.chiamate)
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 0, testo)
        # il file che prepara vede gia' la versione nuova (e' li' che un modulo costruito sul server la scarica), poi si accende
        self.assertEqual(self.passi(), ["passo prepara 1.3.0", "docker up -d", "passo dopo 1.3.0"])

    def test_se_la_preparazione_della_versione_nuova_non_riesce_non_si_accende_nulla(self):
        self.con_i_passi()
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)
        os.unlink(self.chiamate)
        open(self.guasto + "-prepara", "w").close()
        codice, testo = self.motore("aggiorna")
        self.assertEqual(codice, 1)
        self.assertIn("rimessa la versione 1.2.0", testo)
        self.assertEqual(self.passi(), ["passo prepara 1.3.0"])               # Docker non e' stato chiamato
        self.assertIn("LOGIN_VERSIONE=1.2.0", self.ambiente())
        self.assertEqual(aggiornamenti.installata(self.imp, "login", lib.carica_stack(self.imp).moduli["login"]), "1.2.0")

    def test_se_l_ultima_parte_non_riesce_la_versione_nuova_resta_e_lo_si_dice(self):
        self.con_i_passi()
        self.motore("installa")
        self.zitto(aggiornamenti.controlla, self.imp)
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


if __name__ == "__main__":
    unittest.main()
