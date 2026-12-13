"""Le misure del server (carico, memoria, disco, chi lo usa), la versione dello stack e i due pulsanti della
console che non passano dal terminale: aggiornare lo stack e riavviare il server."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))

import aggiornamenti  # noqa: E402
import misure  # noqa: E402
import takit_console as c  # noqa: E402
from impianto import leggi_impianto, leggi_json, scrivi_json  # noqa: E402

ID1, ID2 = "a" * 64, "b" * 64


def scrivi(percorso, testo, modo=None):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo)
    if modo:
        os.chmod(percorso, modo)


class Misure(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.proc, self.gruppi, self.segno = (os.path.join(self.t, x) for x in ("proc", "gruppi", "riavvio"))
        scrivi(os.path.join(self.proc, "loadavg"), "11.66 12.59 13.92 9/812 4242\n")
        scrivi(os.path.join(self.proc, "meminfo"), "MemTotal:        8000000 kB\nMemFree: 100 kB\nMemAvailable:    2000000 kB\n"
                                                      "SwapTotal:             0 kB\nSwapFree:              0 kB\n")
        scrivi(os.path.join(self.proc, "uptime"), "93784.12 100.00\n")
        self.processori(1000, 9000)
        self.contenitore(ID1, 5_000_000, 600_000_000)
        self.contenitore(ID2, 1_000_000, 90_000_000)
        os.makedirs(os.path.join(self.gruppi, "ssh.service"))                      # non e' un contenitore: non si conta
        self.m = misure.Misuratore(self.proc, self.gruppi, self.segno)

    def processori(self, lavoro, fermo):
        scrivi(os.path.join(self.proc, "stat"), f"cpu  {lavoro} 0 0 {fermo} 0 0 0 0 0 0\ncpu0 1 1 1 1\n")

    def contenitore(self, cid, usato, memoria):
        base = os.path.join(self.gruppi, f"docker-{cid}.scope")
        scrivi(os.path.join(base, "cpu.stat"), f"usage_usec {usato}\nuser_usec 1\n")
        scrivi(os.path.join(base, "memory.current"), f"{memoria}\n")

    def test_carico_memoria_disco_e_da_quando_e_acceso(self):
        s = self.m.misura(self.t, adesso=100.0)
        self.assertEqual(s["carico"], [11.66, 12.59, 13.92])
        self.assertEqual(s["memoria"], {"totale": 8000000 * 1024, "libera": 2000000 * 1024, "scambio": 0, "scambio_libero": 0})
        self.assertEqual(s["acceso_da"], 93784)
        self.assertGreater(s["disco"]["totale"], s["disco"]["libero"])
        self.assertGreaterEqual(s["processori"], 1)
        # alla prima misura non si puo' dire quanto lavorano i processori ne' chi li usa: serve una differenza
        self.assertIsNone(s["uso"])
        self.assertEqual(s["chi"], [])
        self.assertIsNone(s["riavvio"])

    def test_quanto_lavorano_i_processori_e_i_contenitori_si_vede_dalla_differenza(self):
        self.m.misura(self.t, adesso=100.0)
        self.processori(1000 + 300, 9000 + 100)                                    # in 10 secondi: 300 tick di lavoro su 400
        self.contenitore(ID1, 5_000_000 + 24_000_000, 700_000_000)                 # 24 secondi di processore in 10: 240%
        self.contenitore(ID2, 1_000_000 + 500_000, 90_000_000)                     # mezzo secondo in 10: 5%
        nomi = {ID1: "takit-identita-db-1", ID2: "takit-nucleo-tak-server-1"}
        moduli = {"identita": "Login unico (Authentik)", "nucleo-tak": "TAK Server", "nucleo": "Un altro"}
        s = self.m.misura(self.t, nomi, moduli, adesso=110.0)
        self.assertEqual(s["uso"], 75)
        self.assertEqual(s["chi"], [
            {"modulo": "Login unico (Authentik)", "parte": "db", "memoria": 700_000_000, "processore": 240},
            {"modulo": "TAK Server", "parte": "server", "memoria": 90_000_000, "processore": 5}])
        # un contenitore senza nome (appena creato) si vede con l'inizio del suo identificativo
        self.contenitore(ID1, 5_000_000 + 30_000_000, 700_000_000)
        s = self.m.misura(self.t, {}, moduli, adesso=120.0)
        self.assertEqual((s["chi"][0]["modulo"], s["chi"][0]["processore"]), ("a" * 12, 60))

    def test_due_pagine_aperte_insieme_non_si_azzerano_la_misura_a_vicenda(self):
        self.m.misura(self.t, adesso=100.0)
        self.processori(1300, 9100)
        self.assertEqual(self.m.misura(self.t, adesso=110.0)["uso"], 75)
        self.processori(1310, 9190)
        s = self.m.misura(self.t, adesso=110.3)                                    # un'altra pagina, tre decimi dopo
        self.assertIsNone(s["uso"])                                                # troppo presto per una differenza
        self.processori(1400, 9300)
        self.assertEqual(self.m.misura(self.t, adesso=120.0)["uso"], 33)           # e la misura di prima e' rimasta quella di 110

    def test_dice_se_il_server_va_riavviato_e_per_che_cosa(self):
        scrivi(self.segno, "*** System restart required ***\n")
        scrivi(self.segno + ".pkgs", "linux-image-6.8.0-52-generic\nlinux-base\nlinux-base\n")
        self.assertEqual(self.m.misura(self.t, adesso=1.0)["riavvio"], {"pacchetti": ["linux-base", "linux-image-6.8.0-52-generic"], "quanti": 2})

    def test_su_un_sistema_diverso_mostra_quello_che_riesce_a_leggere(self):
        vuoto = misure.Misuratore(os.path.join(self.t, "manca"), os.path.join(self.t, "manca"), os.path.join(self.t, "manca"))
        s = vuoto.misura(os.path.join(self.t, "manca", "dati"), adesso=5.0)
        self.assertEqual((s["carico"], s["memoria"], s["disco"], s["acceso_da"], s["uso"], s["chi"]), (None, None, None, None, None, []))
        # una cartella dei dati che non c'e' ancora: vale il disco di quella che la conterra'
        self.assertIsNotNone(vuoto.misura(os.path.join(self.t, "dati-non-ancora"), adesso=9.0)["disco"])

    def test_il_nome_di_un_contenitore_diventa_modulo_e_parte(self):
        moduli = {"identita": "Login unico (Authentik)", "portale": "Portale"}
        self.assertEqual(misure.nome_leggibile("takit-identita-ldap-1", moduli), {"modulo": "Login unico (Authentik)", "parte": "ldap"})
        self.assertEqual(misure.nome_leggibile("takit-portale-1", moduli), {"modulo": "Portale", "parte": ""})
        self.assertEqual(misure.nome_leggibile("kind_mirzakhani", moduli), {"modulo": "kind_mirzakhani", "parte": ""})

    def test_la_versione_dello_stack_si_legge_dai_file_di_git(self):
        self.assertRegex(misure.versione_dello_stack(RADICE), r"^[0-9a-f]{7}$")
        r = os.path.join(self.t, "copia")
        scrivi(os.path.join(r, ".git", "HEAD"), "ref: refs/heads/main\n")
        self.assertEqual(misure.versione_dello_stack(r), "")                        # il ramo non si trova: non si inventa
        scrivi(os.path.join(r, ".git", "packed-refs"), "# pack-refs\n" + "c" * 40 + " refs/heads/altro\n" + "d" * 40 + " refs/heads/main\n")
        self.assertEqual(misure.versione_dello_stack(r), "d" * 7)
        scrivi(os.path.join(r, ".git", "refs", "heads", "main"), "e" * 40 + "\n")
        self.assertEqual(misure.versione_dello_stack(r), "e" * 7)
        scrivi(os.path.join(r, ".git", "HEAD"), "f" * 40 + "\n")                    # fermo su un commit preciso
        self.assertEqual(misure.versione_dello_stack(r), "f" * 7)
        scrivi(os.path.join(r, ".git", "HEAD"), "ref: ../../etc/passwd\n")
        self.assertEqual(misure.versione_dello_stack(r), "")


class NellaConsole(unittest.TestCase):
    """Le misure arrivano alla pagina a ogni richiesta; i nomi dei contenitori li scrive chi lavora."""

    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.docker = os.path.join(self.t, "docker")
        scrivi(self.docker, "#!/bin/sh\n[ \"$1\" = ps ] || exit 0\n"
                            f"echo '{ID1} takit-identita-db-1'\necho '{ID2} takit-nucleo-tak-server-1'\necho 'riga strana'\n"
                            "echo 'zz non-un-identificativo'\n", 0o755)
        impianto = os.path.join(self.t, "impianto.json")
        with open(impianto, "w") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.it", "estensioni": [], "radice": RADICE,
                       "lavoro": os.path.join(self.t, "lavoro"), "segreti": os.path.join(self.t, "segreti.env"),
                       "dati": os.path.join(self.t, "dati"), "docker": self.docker}, f)
        self.imp = leggi_impianto(impianto)

    def test_lo_stato_porta_misure_versione_e_dove_sta_lo_stack(self):
        c.scrivi_stato(self.imp)
        self.assertEqual(leggi_json(self.imp.p(*misure.CONTENITORI)), {ID1: "takit-identita-db-1", ID2: "takit-nucleo-tak-server-1"})
        self.assertEqual(stat.S_IMODE(os.stat(self.imp.p(*misure.CONTENITORI)).st_mode), 0o644)       # lo legge chi serve la pagina
        stato = c.Servizio(self.imp).stato("andrea")
        self.assertEqual(stato["stack"], {"versione": misure.versione_dello_stack(RADICE), "nuove": 0, "cambiano": [], "novita": {},
                                          "sorgente": misure.sorgente_dello_stack(RADICE)})
        self.assertEqual(stato["rifa_da_solo"], [])                    # nessuna installazione si sta rifacendo da sola
        self.assertEqual((stato["radice"], stato["impianto"]), (RADICE, self.imp.file))
        self.assertIn("carico", stato["server"])
        self.assertIn("processori", stato["server"])

    def test_se_docker_non_risponde_restano_i_nomi_di_prima(self):
        c.scrivi_i_nomi_dei_contenitori(self.imp)
        scrivi(self.docker, "#!/bin/sh\nexit 1\n", 0o755)
        c.scrivi_i_nomi_dei_contenitori(self.imp)
        self.assertEqual(len(leggi_json(self.imp.p(*misure.CONTENITORI))), 2)

    def test_una_misura_che_non_riesce_non_toglie_la_pagina(self):
        c.scrivi_stato(self.imp)
        s = c.Servizio(self.imp)
        s.misuratore = None                                                         # qualunque guasto
        self.assertIsNone(s.stato("andrea")["server"])


class Deposito(unittest.TestCase):
    """Un repository vero, piccolo: l'origine, e la copia che sta "sul server"."""

    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.origine, self.copia = os.path.join(self.t, "origine"), os.path.join(self.t, "copia")
        self.git(self.t, "init", "-q", "-b", "main", self.origine)
        scrivi(os.path.join(self.origine, "aggiorna.sh"), "#!/bin/sh\ncd \"$(dirname \"$0\")\" && git pull -q --ff-only && echo '  ✔ servizi di sistema al loro posto'\n")
        for mid, nome in (("identita", "Login unico (Authentik)"), ("portale", "Portale"), ("flussi", "Flussi di dati")):
            scrivi(os.path.join(self.origine, "moduli", mid, "modulo.json"), json.dumps({"nome": nome}))
        scrivi(os.path.join(self.origine, "moduli", "interfacce.json"), "{}")
        self.pubblica("primo")
        self.git(self.t, "clone", "-q", self.origine, self.copia)
        lavoro = os.path.join(self.t, "lavoro")
        scrivi(os.path.join(lavoro, "installati.json"), json.dumps({"identita": {"acceso": True}, "portale": {"acceso": True}}))
        self.impianto = os.path.join(self.t, "impianto.json")
        scrivi(self.impianto, json.dumps({"lavoro": lavoro}))

    def git(self, dove, *argomenti):
        ambiente = dict(os.environ, GIT_AUTHOR_NAME="prova", GIT_AUTHOR_EMAIL="prova@esempio.it", GIT_COMMITTER_NAME="prova",
                        GIT_COMMITTER_EMAIL="prova@esempio.it", GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        r = subprocess.run(["git", "-C", dove] + list(argomenti), capture_output=True, text=True, env=ambiente)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def pubblica(self, titolo):
        self.git(self.origine, "add", "-A")
        self.git(self.origine, "commit", "-q", "-m", titolo)

    def premi(self, file, da=None, **in_piu):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_RADICE": self.copia, "TAKIT_IMPIANTO": self.impianto, "HOME": self.t,
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
        ambiente.update(in_piu)
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "sistema", "azioni", file)], capture_output=True, text=True,
                              env=ambiente, cwd=da)


class AggiornaLoStack(Deposito):
    def test_se_e_gia_l_ultima_lo_dice_e_basta(self):
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ Lo stack era gia' all'ultima versione (" + self.git(self.copia, "rev-parse", "--short=7", "HEAD") + ")", r.stdout)

    def test_dice_i_numeri_di_versione_non_i_codici(self):
        """(4/12/2026) A chi amministra "dalla versione b2d7f4b alla ae50fc8" non dice niente: "dalla 2.0.0 alla 2.0.1" si'."""
        def numero(n):
            scrivi(os.path.join(self.origine, "console", "takit_console.py"), f'import os\nVERSIONE = "{n}"\n')
        numero("2.0.0")
        self.pubblica("la console con il suo numero")
        self.assertEqual(self.premi("aggiorna-stack.sh").returncode, 0)
        # gia' all'ultima: il numero
        r = self.premi("aggiorna-stack.sh")
        self.assertIn("✔ Lo stack era gia' all'ultima versione (2.0.0).", r.stdout)
        # una versione con il numero nuovo
        numero("2.0.1")
        self.pubblica("una correzione")
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ Stack aggiornato dalla versione 2.0.0 alla 2.0.1.\n", r.stdout)
        self.assertNotIn(self.git(self.copia, "rev-parse", "--short=7", "HEAD"), r.stdout.split("== In breve")[1].splitlines()[1])
        # una modifica senza numero nuovo (documenti, prove): lo dice com'e', con il codice per chi cura lo stack
        scrivi(os.path.join(self.origine, "docs", "diario.md"), "una riga\n")
        self.pubblica("diario")
        r = self.premi("aggiorna-stack.sh")
        dopo = self.git(self.copia, "rev-parse", "--short=7", "HEAD")
        self.assertIn(f"✔ Stack aggiornato: resta la versione 2.0.1, con le modifiche pubblicate dopo (codice {dopo}).", r.stdout)
        self.assertIn("  - diario", r.stdout)

    def test_con_un_numero_nuovo_dice_che_cosa_cambia_con_le_parole_delle_novita(self):
        """(12/12/2026) Alla fine dell'aggiornamento: le voci di docs/novita.md delle versioni nuove, non i titoli delle
        modifiche. Senza numero nuovo, o senza il file, i titoli come prima."""
        os.makedirs(os.path.join(self.origine, "strumenti"), exist_ok=True)
        shutil.copy(os.path.join(RADICE, "strumenti", "novita.py"), os.path.join(self.origine, "strumenti", "novita.py"))

        def versione(numero, voci):
            scrivi(os.path.join(self.origine, "console", "takit_console.py"), f'VERSIONE = "{numero}"\n')
            scrivi(os.path.join(self.origine, "docs", "novita.md"), "# Novità\n\n" + voci)
        versione("2.4.4", "## 2.4.4 (11/12/2026)\n\n- Quella di prima.\n")
        self.pubblica("2.4.4")
        self.assertEqual(self.premi("aggiorna-stack.sh").returncode, 0)
        versione("2.4.6", "## 2.4.6 (13/12/2026)\n\n- **Menu** in basso sul telefono.\n- Non fa ripartire il TAK Server.\n\n"
                          "## 2.4.5 (12/12/2026)\n\n- Solo pallini.\n\n## 2.4.4 (11/12/2026)\n\n- Quella di prima.\n")
        self.pubblica("2.4.6: un titolo per chi cura lo stack")
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ Stack aggiornato dalla versione 2.4.4 alla 2.4.6.\nChe cosa cambia:\n  2.4.6 (13/12/2026)\n"
                      "    - Menu in basso sul telefono.\n    - Non fa ripartire il TAK Server.\n  2.4.5 (12/12/2026)\n"
                      "    - Solo pallini.\n", r.stdout)
        self.assertNotIn("Quella di prima", r.stdout)
        self.assertNotIn("un titolo per chi cura lo stack", r.stdout)
        # una modifica senza numero nuovo: i titoli, come prima
        scrivi(os.path.join(self.origine, "docs", "diario.md"), "x\n")
        self.pubblica("diario")
        r = self.premi("aggiorna-stack.sh")
        self.assertIn("Che cosa e' cambiato:\n  - diario", r.stdout)
        # il file delle novita' rovinato o senza programma: i titoli, e l'aggiornamento riesce lo stesso
        os.remove(os.path.join(self.origine, "strumenti", "novita.py"))
        versione("2.4.7", "")
        self.pubblica("2.4.7 senza voci")
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Che cosa e' cambiato:\n  - 2.4.7 senza voci", r.stdout)

    def test_scarica_la_versione_nuova_e_dice_che_cosa_cambia_e_che_cosa_premere(self):
        prima = self.git(self.copia, "rev-parse", "--short=7", "HEAD")
        scrivi(os.path.join(self.origine, "moduli", "identita", "servizi", "compose.yaml"), "services: {}\n")
        self.pubblica("Login: l'elenco risponde dalla memoria")
        scrivi(os.path.join(self.origine, "moduli", "flussi", "servizi", "compose.yaml"), "services: {}\n")      # non installato
        scrivi(os.path.join(self.origine, "moduli", "interfacce.json"), '{"x": 1}')                               # non e' un modulo
        scrivi(os.path.join(self.origine, "console", "pagina.html"), "<html>")
        self.pubblica("Console: pagina di aiuto")
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        dopo = self.git(self.copia, "rev-parse", "--short=7", "HEAD")
        self.assertNotEqual(prima, dopo)
        self.assertIn(f"✔ Stack aggiornato dalla versione {prima} alla {dopo}.", r.stdout)
        self.assertIn("  - Console: pagina di aiuto\n  - Login: l'elenco risponde dalla memoria", r.stdout)
        self.assertIn("Questa versione cambia il modo in cui sono installati: Login unico (Authentik).", r.stdout)
        # dalla alfa.39 l'installazione la rifa' da sola la console, appena ripartita: non c'e' niente da premere
        self.assertIn("La console ne ripete automaticamente l'installazione, una dopo l'altra, appena riavviata", r.stdout)
        self.assertNotIn("! Questa versione", r.stdout)                  # non e' piu' un avviso: lo fa lo stack
        self.assertNotIn("Premi", r.stdout)
        self.assertNotIn("Flussi", r.stdout)
        # se di un modulo installato cambiano solo la scheda e i pulsanti non c'e' niente da premere: quelli si
        # leggono dal disco ogni volta (il 18/11 l'avviso e' comparso tre volte su tre senza che servisse)
        scrivi(os.path.join(self.origine, "moduli", "identita", "modulo.json"), "{}\n")
        scrivi(os.path.join(self.origine, "moduli", "identita", "azioni", "nuovo.sh"), "echo ciao\n")
        self.pubblica("Login: un pulsante nuovo")
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("L'installazione dei moduli non cambia: nessuna altra operazione richiesta.", r.stdout)
        self.assertNotIn("Aggiorna l'installazione", r.stdout)
        # una versione che non tocca moduli installati: non c'e' altro da premere
        scrivi(os.path.join(self.origine, "docs", "nota.md"), "x")
        self.pubblica("Documenti")
        r = self.premi("aggiorna-stack.sh")
        self.assertIn("L'installazione dei moduli non cambia: nessuna altra operazione richiesta.", r.stdout)

    def test_se_tocca_il_tak_server_la_prima_volta_lo_dice_e_non_aggiorna(self):
        """24/11/2026. Dopo l'aggiornamento la console rifa' da sola le installazioni cambiate: per il TAK Server sono
        minuti con i telefoni scollegati. La conferma nel Riepilogo si basava sul controllo del mattino, ma lo stack si
        aggiorna di solito appena esce una versione, che il controllo del mattino non ha visto: si guarda adesso."""
        scrivi(os.path.join(self.t, "lavoro", "installati.json"),
               json.dumps({"identita": {"acceso": True}, "nucleo-tak": {"acceso": True}, "portale": {"acceso": False}}))
        scrivi(os.path.join(self.origine, "moduli", "nucleo-tak", "modulo.json"), json.dumps({"nome": "TAK Server"}))
        self.pubblica("C'e' anche il TAK Server")
        self.assertEqual(self.premi("aggiorna-stack.sh").returncode, 0)               # la sola scheda: niente da rifare
        prima = self.git(self.copia, "rev-parse", "HEAD")
        scrivi(os.path.join(self.origine, "moduli", "nucleo-tak", "servizi", "compose.yaml"), "services: {}\n")
        scrivi(os.path.join(self.origine, "moduli", "identita", "servizi", "compose.yaml"), "services: {}\n")
        self.pubblica("TAK Server: una porta in piu'")
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("! Aggiornamento non ancora eseguito: questa versione cambia l'installazione del TAK Server.", r.stdout)
        self.assertIn("i telefoni si scollegano", r.stdout)
        self.assertIn("premere di nuovo \"Aggiorna lo stack all'ultima versione\"", r.stdout)
        self.assertEqual(self.git(self.copia, "rev-parse", "HEAD"), prima)             # non ha toccato niente
        self.assertNotIn("Stack aggiornato", r.stdout)
        # premuto di nuovo, per la stessa versione, parte
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ Stack aggiornato dalla versione", r.stdout)
        self.assertIn("Questa versione cambia il modo in cui sono installati: Login unico (Authentik), TAK Server.", r.stdout)
        # un'altra versione che lo tocca: si ridice (quello che si era accettato era la versione di prima)
        scrivi(os.path.join(self.origine, "moduli", "nucleo-tak", "servizi", "compose.yaml"), "services: {a: {}}\n")
        self.pubblica("TAK Server: un'altra modifica")
        self.assertEqual(self.premi("aggiorna-stack.sh").returncode, 1)
        scrivi(os.path.join(self.origine, "docs", "nota.md"), "x")
        self.pubblica("E intanto un documento")
        # una modifica uscita nel frattempo che non tocca il TAK Server non fa ripetere la domanda
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("  - E intanto un documento", r.stdout)
        # con il TAK Server spento non c'e' niente da dire: si rifara' quando lo si riaccende
        scrivi(os.path.join(self.t, "lavoro", "installati.json"), json.dumps({"nucleo-tak": {"acceso": False}}))
        scrivi(os.path.join(self.origine, "moduli", "nucleo-tak", "servizi", "compose.yaml"), "services: {b: {}}\n")
        self.pubblica("TAK Server: terza modifica")
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("L'installazione dei moduli non cambia: nessuna altra operazione richiesta.", r.stdout)

    def test_regge_una_versione_che_toglie_la_cartella_da_cui_e_stato_lanciato(self):
        """La console lancia il pulsante dalla cartella del suo modulo. Il 19/11/2026 il modulo ha cambiato nome:
        la cartella e' sparita mentre l'aggiornamento era in corso."""
        scrivi(os.path.join(self.origine, "moduli", "vecchio", "modulo.json"), json.dumps({"nome": "Vecchio"}))
        self.pubblica("C'e' un modulo che poi cambiera' nome")
        self.assertEqual(self.premi("aggiorna-stack.sh").returncode, 0)
        partenza = os.path.join(self.copia, "moduli", "vecchio")
        self.assertTrue(os.path.isdir(partenza))
        self.git(self.origine, "mv", "moduli/vecchio", "moduli/nuovo")
        self.pubblica("Il modulo cambia nome")
        r = self.premi("aggiorna-stack.sh", da=partenza)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(partenza))
        self.assertIn("✔ Stack aggiornato dalla versione", r.stdout)
        self.assertIn("  - Il modulo cambia nome", r.stdout)
        self.assertNotIn("getcwd", r.stdout + r.stderr)
        # e i due file si mettono da soli in una cartella che resta
        with open(os.path.join(RADICE, "moduli", "sistema", "azioni", "aggiorna-stack.sh"), encoding="utf-8") as f:
            self.assertIn('\ncd "$TAKIT_RADICE" 2>/dev/null || cd /\n', f.read())
        with open(os.path.join(RADICE, "aggiorna.sh"), encoding="utf-8") as f:
            self.assertIn('\ncd "$QUI"\n', f.read())

    def test_se_aggiorna_sh_non_riesce_lo_dice_come_errore(self):
        scrivi(os.path.join(self.copia, "aggiorna.sh"), "#!/bin/sh\necho 'ERRORE: non riesco a scaricare la versione nuova.' >&2\nexit 1\n")
        r = self.premi("aggiorna-stack.sh")
        self.assertEqual(r.returncode, 1)
        # il motivo detto da aggiorna.sh si ritrova nella riga che la pagina mostra per prima
        self.assertIn("== In breve\nERRORE: l'aggiornamento non e' riuscito: non riesco a scaricare la versione nuova.\n", r.stdout)

    def test_le_righe_escono_mentre_lavora_e_git_non_aspetta_nessuno(self):
        """Il pulsante non ha un terminale: git non deve mettersi ad aspettare un nome e una password, e la
        pagina deve poter mostrare a che punto e' il lavoro (prima le righe uscivano tutte alla fine)."""
        segno = os.path.join(self.t, "prima-riga-vista")
        scrivi(os.path.join(self.copia, "aggiorna.sh"),
               "#!/bin/sh\necho \"== Versione nuova (git chiede: ${GIT_TERMINAL_PROMPT:-si})\"\n"
               "i=0; while [ ! -e \"$SEGNO\" ] && [ $i -lt 100 ]; do sleep 0.1; i=$((i+1)); done\n"
               "[ -e \"$SEGNO\" ] && echo 'la prima riga era gia fuori'\nexit 0\n")
        provvisori = os.path.join(self.t, "provvisori")
        os.makedirs(provvisori)
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_RADICE": self.copia, "TAKIT_IMPIANTO": self.impianto, "HOME": self.t,
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "SEGNO": segno, "TMPDIR": provvisori}
        p = subprocess.Popen(["/bin/bash", os.path.join(RADICE, "moduli", "sistema", "azioni", "aggiorna-stack.sh")],
                             env=ambiente, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.kill)
        viste = []
        for riga in p.stdout:
            viste.append(riga)
            if "Versione nuova" in riga:
                scrivi(segno, "")                      # la riga e' arrivata mentre aggiorna.sh lavora ancora
        self.assertEqual(p.wait(timeout=30), 0, "".join(viste))
        testo = "".join(viste)
        self.assertIn("== Versione nuova (git chiede: 0)", testo)
        self.assertIn("la prima riga era gia fuori", testo)
        self.assertEqual(os.listdir(provvisori), [], "il file tenuto da parte non resta sul disco")

    def test_con_il_disco_pieno_non_comincia_nemmeno(self):
        scrivi(os.path.join(self.copia, "aggiorna.sh"), "#!/bin/sh\ntouch \"$(dirname \"$0\")/lanciato\"\n")
        r = self.premi("aggiorna-stack.sh", TAKIT_SPAZIO_MINIMO_MB="999999999")
        self.assertEqual(r.returncode, 1)
        self.assertIn("per scaricare la versione nuova ne servono almeno", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.copia, "lanciato")))

    def test_dove_lo_stack_non_viene_da_git_lo_dice(self):
        shutil.rmtree(os.path.join(self.copia, ".git"))
        r = self.premi("aggiorna-stack.sh", GIT_CEILING_DIRECTORIES=self.t)
        self.assertEqual(r.returncode, 1)
        self.assertIn("non e' stato scaricato con git", r.stdout)


class NovitaDelloStack(Deposito):
    """Il controllo di ogni mattina guarda anche se e' uscita una versione nuova dello stack. Non scarica i file."""

    def setUp(self):
        super().setUp()
        self.vecchio = (os.environ.get("GIT_CONFIG_GLOBAL"), os.environ.get("GIT_CONFIG_SYSTEM"))
        os.environ.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
                                 for k, v in zip(("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"), self.vecchio)])

    def test_conta_le_modifiche_uscite_senza_toccare_i_file(self):
        self.assertEqual(aggiornamenti.novita_dello_stack(self.copia), (0, ""))
        prima = self.git(self.copia, "rev-parse", "HEAD")
        for n in ("una", "due"):
            scrivi(os.path.join(self.origine, "docs", n), n)
            self.pubblica(n)
        self.assertEqual(aggiornamenti.novita_dello_stack(self.copia), (2, ""))
        self.assertEqual(self.git(self.copia, "rev-parse", "HEAD"), prima)                           # i file sono quelli di prima
        self.assertFalse(os.path.exists(os.path.join(self.copia, "docs", "una")))

    def test_il_controllo_di_ogni_mattina_lo_scrive_e_la_console_lo_mostra(self):
        import io
        from contextlib import redirect_stdout
        lavoro = os.path.join(self.t, "lavoro2")
        impianto = os.path.join(self.t, "impianto2.json")
        scrivi(impianto, json.dumps({"formato": 1, "profilo": "centrale", "dominio": "esempio.it", "estensioni": [], "radice": RADICE,
                                     "lavoro": lavoro, "segreti": os.path.join(self.t, "segreti.env"), "dati": os.path.join(self.t, "dati"),
                                     "docker": "/bin/true", "github": "http://127.0.0.1:19"}))
        imp = leggi_impianto(impianto)
        chiesto = []
        vero = aggiornamenti.novita_dello_stack
        self.addCleanup(setattr, aggiornamenti, "novita_dello_stack", vero)
        aggiornamenti.novita_dello_stack = lambda radice: chiesto.append(radice) or (3, "")
        vero_cambiano = aggiornamenti.moduli_che_cambiano
        self.addCleanup(setattr, aggiornamenti, "moduli_che_cambiano", vero_cambiano)
        aggiornamenti.moduli_che_cambiano = lambda radice: ["ingresso", "nucleo-tak", "portale"]
        vero_arrivo = aggiornamenti.novita_in_arrivo
        self.addCleanup(setattr, aggiornamenti, "novita_in_arrivo", vero_arrivo)
        arrivo = {"adesso": "2.4.4", "nuova": "2.4.5", "voci": [{"versione": "2.4.5", "data": "12/12/2026",
                                                                 "punti": ["Solo pallini.", "Il TAK Server riparte."]}]}
        aggiornamenti.novita_in_arrivo = lambda radice: arrivo
        scrivi_json(imp.p("installati.json"), {"ingresso": {"quando": 1, "acceso": True}, "nucleo-tak": {"quando": 1, "acceso": True},
                                               "portale": {"quando": 1, "acceso": False}})
        with redirect_stdout(io.StringIO()) as testo:
            aggiornamenti.controlla(imp)
        self.assertEqual(chiesto, [])                                              # con un GitHub finto non si cerca il repository vero
        self.assertEqual(c.genera_stato(imp)["stack"]["nuove"], 0)
        imp.github = aggiornamenti.GITHUB_VERO
        vero_github = aggiornamenti.ultima_su_github
        self.addCleanup(setattr, aggiornamenti, "ultima_su_github", vero_github)
        aggiornamenti.ultima_su_github = lambda *a, **k: ("", "GitHub non risponde")   # i moduli non c'entrano con questa prova
        with redirect_stdout(io.StringIO()) as testo:
            aggiornamenti.controlla(imp)
        self.assertEqual(chiesto, [RADICE])
        self.assertIn("! Stack: sono uscite 3 modifiche dopo la versione di questo server", testo.getvalue())
        self.assertIn("premere \"Aggiorna lo stack all'ultima versione\"", testo.getvalue())
        # di quelli accesi: il portale e' spento, si rifa' quando lo si riaccende
        self.assertIn("Successivamente viene ripetuta automaticamente l'installazione di Ingresso (Caddy) e TAK Server.", testo.getvalue())
        self.assertEqual(c.genera_stato(imp)["stack"]["nuove"], 3)
        # il conto e' scritto insieme alla versione per cui vale, e con i moduli di cui cambia l'installazione
        nota = leggi_json(imp.p(*aggiornamenti.FILE))
        self.assertEqual(nota["stack"], {"nuove": 3, "errore": "", "cambiano": ["ingresso", "nucleo-tak", "portale"],
                                         "novita": arrivo, "versione": misure.versione_dello_stack(RADICE)})
        # (12/12/2026) che cosa cambia: il controllo lo dice, e la pagina lo riceve
        self.assertIn("! Stack: sono uscite 3 modifiche dopo la versione di questo server (dalla 2.4.4 alla 2.4.5)", testo.getvalue())
        self.assertIn("    2.4.5: Solo pallini. Il TAK Server riparte.", testo.getvalue())
        self.assertEqual(c.genera_stato(imp)["stack"]["novita"], dict(arrivo, visto=nota["quando"]))
        self.assertTrue(nota["stack"]["versione"])
        # la pagina sa quali, tra quelli accesi su questo server: per il TAK Server chiede conferma prima di aggiornare
        self.assertEqual(c.genera_stato(imp)["stack"]["cambiano"], ["ingresso", "nucleo-tak"])

    def test_le_novita_rovinate_non_arrivano_alla_pagina(self):
        imp = c.Impianto("centrale", radice=RADICE, dominio="esempio.it", lavoro=os.path.join(self.t, "lavoro4"))
        os.makedirs(imp.lavoro)
        adesso = misure.versione_dello_stack(RADICE)

        def con(novita):
            scrivi_json(imp.p(*aggiornamenti.FILE), {"quando": 1795000000, "moduli": {},
                                                     "stack": {"nuove": 1, "errore": "", "versione": adesso, "novita": novita}})
            return c.genera_stato(imp)["stack"]["novita"]
        buona = {"adesso": "2.4.4", "nuova": "2.4.5", "voci": [{"versione": "2.4.5", "data": "12/12/2026", "punti": ["Uno."]}]}
        self.assertEqual(con(buona), dict(buona, visto=1795000000))
        for rotta in ("tante", [1], {"adesso": "2.4.4"}, {"adesso": "2.4.4", "nuova": "<b>"}, {"adesso": 2, "nuova": "2.4.5"}):
            self.assertEqual(con(rotta), {}, rotta)
        # voci e punti rovinati si saltano; quelli buoni restano, tagliati alla misura
        mista = dict(buona, voci=["x", {"versione": "../x"}, {"versione": "2.4.5", "data": 7, "punti": ["a" * 900, 3, "  ", "b"]}])
        self.assertEqual(con(mista)["voci"], [{"versione": "2.4.5", "data": "", "punti": ["a" * 600, "b"]}])
        # senza una versione nuova non si raccontano novita'
        scrivi_json(imp.p(*aggiornamenti.FILE), {"quando": 1, "moduli": {}, "stack": {"nuove": 0, "errore": "", "versione": adesso,
                                                                                      "novita": buona}})
        self.assertEqual(c.genera_stato(imp)["stack"]["novita"], {})

    def test_dopo_aver_aggiornato_lo_stack_l_avviso_della_versione_nuova_sparisce(self):
        """19/11/2026: Andrea aggiorna lo stack e il portale; la nota del portale sparisce, quella dello stack no.
        Il controllo che l'aveva scritta gira una volta al giorno, e nessuno la correggeva dopo l'aggiornamento."""
        imp = c.Impianto("centrale", radice=RADICE, dominio="esempio.it", lavoro=os.path.join(self.t, "lavoro3"))
        os.makedirs(imp.lavoro)
        adesso = misure.versione_dello_stack(RADICE)

        def con_la_nota(**stack):
            scrivi_json(imp.p(*aggiornamenti.FILE), {"quando": 1, "moduli": {}, "stack": stack})
            return c.genera_stato(imp)["stack"]["nuove"]
        self.assertEqual(con_la_nota(nuove=2, errore="", versione=adesso), 2)              # il controllo vale per questa versione
        self.assertEqual(con_la_nota(nuove=2, errore="", versione="0000000"), 0)           # lo stack e' stato aggiornato dopo
        self.assertEqual(con_la_nota(nuove=2, errore=""), 0)                               # una nota scritta da uno stack di prima
        self.assertEqual(con_la_nota(nuove=-1, errore="non so", versione=adesso), 0)       # non si e' riusciti a saperlo
        self.assertEqual(con_la_nota(nuove="tante", errore="", versione=adesso), 0)        # una nota rovinata non ferma la pagina

    def test_legge_che_cosa_cambia_dalla_versione_nuova_senza_installarla(self):
        """(12/12/2026) Le voci di docs/novita.md delle versioni tra quella del server e quella nuova, lette dalla
        versione scaricata (non ancora installata)."""
        def versione(numero, voci):
            scrivi(os.path.join(self.origine, "console", "takit_console.py"), f'VERSIONE = "{numero}"\n')
            scrivi(os.path.join(self.origine, "docs", "novita.md"), "# Novità\n\n" + voci)
            self.pubblica(numero)
        versione("2.4.4", "## 2.4.4 (11/12/2026)\n\n- Quella di prima.\n")
        self.git(self.copia, "pull", "-q", "--ff-only")
        self.assertEqual(aggiornamenti.novita_dello_stack(self.copia), (0, ""))
        versione("2.4.5", "## 2.4.5 (12/12/2026)\n\n- Solo pallini.\n\n## 2.4.4 (11/12/2026)\n\n- Quella di prima.\n")
        self.assertEqual(aggiornamenti.novita_dello_stack(self.copia), (1, ""))
        self.assertEqual(aggiornamenti.novita_in_arrivo(self.copia),
                         {"adesso": "2.4.4", "nuova": "2.4.5",
                          "voci": [{"versione": "2.4.5", "data": "12/12/2026", "punti": ["Solo pallini."]}]})
        # i file del server non cambiano
        with open(os.path.join(self.copia, "console", "takit_console.py"), encoding="utf-8") as f:
            self.assertEqual(f.read(), 'VERSIONE = "2.4.4"\n')
        # una modifica senza numero nuovo: niente da leggere, ma si sa che il numero resta
        scrivi(os.path.join(self.origine, "docs", "diario.md"), "x\n")
        self.pubblica("diario")
        self.git(self.copia, "pull", "-q", "--ff-only")
        scrivi(os.path.join(self.origine, "docs", "altro.md"), "y\n")
        self.pubblica("altro")
        self.assertEqual(aggiornamenti.novita_dello_stack(self.copia), (1, ""))
        self.assertEqual(aggiornamenti.novita_in_arrivo(self.copia), {"adesso": "2.4.5", "nuova": "2.4.5", "voci": []})
        # uno stack senza il numero (o non scaricato con git): non si sa
        self.assertEqual(aggiornamenti.novita_in_arrivo(os.path.join(self.t, "lavoro")), {})

    def test_dice_di_quali_moduli_la_versione_nuova_cambia_l_installazione(self):
        self.assertEqual(aggiornamenti.moduli_che_cambiano(self.copia), [])
        scrivi(os.path.join(self.origine, "moduli", "identita", "servizi", "compose.yaml"), "services: {}\n")
        scrivi(os.path.join(self.origine, "moduli", "portale", "azioni", "nuovo.sh"), "echo ciao\n")    # un pulsante: no
        scrivi(os.path.join(self.origine, "moduli", "flussi", "modulo.json"), "{}\n")                   # la scheda: no
        self.pubblica("Login: compose nuovo")
        self.assertEqual(aggiornamenti.novita_dello_stack(self.copia), (1, ""))                          # scarica l'elenco
        self.assertEqual(aggiornamenti.moduli_che_cambiano(self.copia), ["identita"])
        self.assertFalse(os.path.exists(os.path.join(self.copia, "moduli", "identita", "servizi")))   # i file restano quelli
        self.assertEqual(aggiornamenti.moduli_che_cambiano(os.path.join(self.t, "lavoro")), [])       # non viene da git

    def test_se_non_si_riesce_a_sapere_lo_dice_e_non_e_una_versione_nuova(self):
        self.assertEqual(aggiornamenti.novita_dello_stack(os.path.join(self.t, "lavoro"))[0], -1)    # non viene da git
        shutil.rmtree(self.origine)                                                                   # il repository non si raggiunge
        quante, perche = aggiornamenti.novita_dello_stack(self.copia)
        self.assertEqual(quante, -1)
        self.assertIn("impossibile verificare nel repository", perche)


class RiavviaIlServer(Deposito):
    def test_chiede_il_riavvio_tra_un_minuto_e_lo_dice(self):
        finto = os.path.join(self.t, "shutdown")
        scrivi(finto, f"#!/bin/sh\necho \"$@\" > '{self.t}/chiesto'\n", 0o755)
        r = self.premi("riavvia-server.sh", TAKIT_SPEGNI=finto)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.t, "chiesto")) as f:
            self.assertEqual(f.read().strip(), "-r +1 takit: riavvio chiesto dalla console")
        self.assertIn("✔ Il server si riavvia tra un minuto.", r.stdout)
        scrivi(finto, "#!/bin/sh\nexit 1\n", 0o755)
        r = self.premi("riavvia-server.sh", TAKIT_SPEGNI=finto)
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: impossibile richiedere il riavvio", r.stdout)

    def test_e_tra_le_azioni_delicate_con_una_conferma_che_dice_che_cosa_succede(self):
        with open(os.path.join(RADICE, "moduli", "sistema", "modulo.json"), encoding="utf-8") as f:
            azioni = {a["id"]: a for a in json.load(f)["azioni"]}
        self.assertIn("i telefoni si scollegano", azioni["riavvia-server"]["conferma"])
        self.assertNotIn("conferma", azioni["aggiorna-stack"])


class MemoriaDiScambio(unittest.TestCase):
    """Il pulsante che da' al server la memoria di scambio. I comandi del sistema qui sono finti; il file e' vero, piccolo."""

    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.bin = os.path.join(self.t, "bin")
        self.registro = os.path.join(self.t, "chiamate")
        for nome in ("mkswap", "swapon", "sysctl"):
            scrivi(os.path.join(self.bin, nome), f"#!/bin/sh\necho \"{nome} $*\" >> '{self.registro}'\nexit 0\n", 0o755)
        self.file, self.fstab = os.path.join(self.t, "scambio"), os.path.join(self.t, "fstab")
        self.meminfo, self.regola = os.path.join(self.t, "meminfo"), os.path.join(self.t, "regola.conf")
        scrivi(self.fstab, "UUID=abc / ext4 defaults 0 1\n")
        scrivi(self.meminfo, "MemTotal: 8000000 kB\nSwapTotal:       0 kB\n")

    def premi(self, **in_piu):
        ambiente = {"PATH": self.bin + ":" + os.environ["PATH"], "TAKIT_SCAMBIO_FILE": self.file, "TAKIT_SCAMBIO_MB": "1",
                    "TAKIT_SCAMBIO_MARGINE_MB": "1", "TAKIT_FSTAB": self.fstab, "TAKIT_MEMINFO": self.meminfo, "TAKIT_SCAMBIO_REGOLA": self.regola}
        ambiente.update(in_piu)
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "sistema", "azioni", "memoria-di-scambio.sh")],
                              capture_output=True, text=True, env=ambiente)

    def chiamate(self):
        try:
            with open(self.registro) as f:
                return f.read().strip().split("\n")
        except OSError:
            return []

    def test_la_crea_la_accende_e_la_fa_restare_dopo_un_riavvio(self):
        r = self.premi()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(os.path.getsize(self.file), 1024 * 1024)
        self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)             # dentro finiscono pezzi di memoria
        self.assertEqual(self.chiamate(), [f"mkswap {self.file}", f"swapon {self.file}", f"sysctl -q -p {self.regola}"])
        with open(self.fstab) as f:
            self.assertEqual(f.read(), f"UUID=abc / ext4 defaults 0 1\n{self.file} none swap sw 0 0\n")
        with open(self.regola) as f:
            self.assertIn("vm.swappiness=10\n", f.read())                            # si usa solo quando serve davvero
        self.assertIn("✔ Il server ha una memoria di scambio di 1 MB.", r.stdout)
        # premuto di nuovo quando il file c'e' ma non e' in uso (dopo un riavvio andato storto): lo riaccende, non lo rifa'
        r = self.premi()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.chiamate().count(f"mkswap {self.file}"), 1)
        self.assertEqual(self.chiamate().count(f"swapon {self.file}"), 2)
        with open(self.fstab) as f:
            self.assertEqual(f.read().count(self.file), 1)                              # nel file del sistema una riga sola

    def test_se_c_e_gia_non_tocca_nulla(self):
        scrivi(self.meminfo, "MemTotal: 8000000 kB\nSwapTotal:  2097148 kB\n")
        r = self.premi()
        self.assertEqual(r.returncode, 0)
        self.assertIn("✔ La memoria di scambio e' gia' presente (2047 MB). Nessuna modifica.", r.stdout)
        self.assertEqual(self.chiamate(), [])
        self.assertFalse(os.path.exists(self.file))

    def test_con_poco_disco_non_comincia(self):
        r = self.premi(TAKIT_SCAMBIO_MB="900000000")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: sul disco restano", r.stdout)
        self.assertIn("Nessuna modifica.", r.stdout)
        self.assertEqual(self.chiamate(), [])
        self.assertFalse(os.path.exists(self.file))

    def test_se_il_sistema_non_la_prepara_o_non_la_accende_lo_dice_e_non_scrive_nulla_per_il_riavvio(self):
        scrivi(os.path.join(self.bin, "mkswap"), "#!/bin/sh\nexit 1\n", 0o755)
        r = self.premi()
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: impossibile preparare il file", r.stdout)
        self.assertFalse(os.path.exists(self.file))                                     # tolto: non resta mezzo fatto
        scrivi(os.path.join(self.bin, "mkswap"), "#!/bin/sh\nexit 0\n", 0o755)
        scrivi(os.path.join(self.bin, "swapon"), "#!/bin/sh\nexit 1\n", 0o755)
        r = self.premi()
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: il sistema non accetta", r.stdout)
        with open(self.fstab) as f:
            self.assertNotIn(self.file, f.read())

    def test_la_regola_che_non_si_riesce_a_scrivere_non_e_un_errore(self):
        r = self.premi(TAKIT_SCAMBIO_REGOLA=os.path.join(self.t, "manca", "regola.conf"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("! impossibile limitarne l'uso ai soli casi necessari", r.stdout)
        self.assertIn("✔ Il server ha una memoria di scambio", r.stdout)

    def test_un_server_nuovo_la_riceve_all_installazione_e_c_e_il_pulsante(self):
        with open(os.path.join(RADICE, "installa.sh"), encoding="utf-8") as f:
            self.assertIn('bash "$QUI/moduli/sistema/azioni/memoria-di-scambio.sh"', f.read())
        with open(os.path.join(RADICE, "moduli", "sistema", "modulo.json"), encoding="utf-8") as f:
            azioni = {a["id"]: a for a in json.load(f)["azioni"]}
        self.assertEqual(azioni["memoria-di-scambio"]["file"], "azioni/memoria-di-scambio.sh")
        self.assertNotIn("conferma", azioni["memoria-di-scambio"])                      # non toglie nulla a nessuno


if __name__ == "__main__":
    unittest.main()
