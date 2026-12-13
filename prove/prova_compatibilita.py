"""Il controllo di compatibilita' di una versione nuova, modulo per modulo (23/11/2026): Ingresso (Caddy), Login
(Authentik), Portale (TAK Portal). Leggero: non accende nulla. Per il Login anche la prova su una copia, solo a mano
(TAKIT_PROVA_A_FONDO=1). I file di controllo girano davvero; Docker e GitHub sono finti e rispondono quello che gli si
dice; il codice di TAK Portal e' un repository git locale. Il motore che li lancia, la memoria, il tempo e la pulizia
stanno in prova_aggiornamenti.py."""
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, QUI)

import finto  # noqa: E402

SEGRETI = ("IDENTITA_CHIAVE_SEGRETA=chiave-segreta-del-login\nIDENTITA_DB_PASSWORD=password-del-database\n"
           "IDENTITA_TOKEN_LDAP=chiave-dell-avamposto\nIDENTITA_TOKEN_GESTIONE=chiave-della-gestione\n"
           "LDAP_SERVIZIO_PASSWORD=password-dell-elenco\nPORTALE_DB_PASSWORD=password-del-portale\n"
           "FLUSSI_CHIAVE_CREDENZIALI=chiave-dei-flussi\n")

DOCKER = """#!/bin/bash
B={base}
echo "$*" >> $B/registro
case "$1" in
  compose)
    if [[ " $* " == *" pull "* ]]; then [ -f $B/scarico-fallisce ] && exit 1; exit 0; fi
    if [[ " $* " == *" up "* ]]; then [ -f $B/accensione-fallisce ] && exit 1; exit 0; fi
    exit 0 ;;
  pull) [ -f $B/scarico-fallisce ] && exit 1; exit 0 ;;
  manifest) [ -f $B/manifest-manca ] && exit 1; exit 0 ;;
  run) cat $B/uscita 2>/dev/null; exit "$(cat $B/codice 2>/dev/null || echo 0)" ;;
  inspect) cat $B/acceso 2>/dev/null || echo true ;;
  logs) cat $B/registro-della-copia 2>/dev/null ;;
  exec)
    if [[ "$*" == *pg_dump* ]]; then [ -f $B/copia-fallisce ] && exit 1; echo "CREATE TABLE prova (x int);"; exit 0; fi
    # pronto solo se lo si chiede dalla rete: dalla porta interna risponde anche il PostgreSQL provvisorio (10/12/2026)
    if [[ "$*" == *pg_isready* ]]; then [[ "$*" == *"-h 127.0.0.1"* ]] && exit 0; exit 1; fi
    if [[ "$*" == *psql* ]]; then cat > /dev/null; exit 0; fi
    if [[ "$*" == *"node -e"* ]]; then cat $B/salute 2>/dev/null || echo "DB FERMO"; exit 0; fi
    programma=$(cat)
    case "$programma" in
      *health/ready*) [ -f $B/non-pronto ] && exit 1; exit 0 ;;
      *managed/blueprints*) echo "ambiente: CHIAVE=${{CHIAVE:+c-e}} ATTESO=$ATTESO" >> $B/registro; cat $B/domande 2>/dev/null || echo OK ;;
      *takldap*) cat $B/elenco 2>/dev/null || echo "PRONTO 3 tak_Varese" ;;
    esac
    exit 0 ;;
esac
exit 0
"""


class GitHubFinto(http.server.BaseHTTPRequestHandler):
    rilasci: list = []
    chieste: list = []
    file: dict = {}            # i file delle release: percorso -> contenuto

    def do_GET(self):  # noqa: N802
        GitHubFinto.chieste.append(self.path)
        if self.path.startswith("/andrealorenzofiorini/"):
            if self.path not in GitHubFinto.file:
                self.send_response(404)
                self.end_headers()
                return
            corpo = GitHubFinto.file[self.path]
        else:
            corpo = json.dumps(GitHubFinto.rilasci).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *_):
        pass


class Banco(unittest.TestCase):
    MODULO = ""

    def setUp(self):
        GitHubFinto.rilasci, GitHubFinto.chieste, GitHubFinto.file = [], [], {}
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GitHubFinto)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.github = f"http://127.0.0.1:{server.server_address[1]}"
        self.base = finto.cartella_temporanea(self)
        self.docker = os.path.join(self.base, "docker")
        with open(self.docker, "w") as f:
            f.write(DOCKER.format(base=self.base))
        os.chmod(self.docker, 0o755)
        self.prova = os.path.join(self.base, "copia")
        os.makedirs(self.prova)
        self.segreti = os.path.join(self.base, "segreti.env")
        with open(self.segreti, "w") as f:
            f.write(SEGRETI)
        self.motore = os.path.join(self.base, "motore")
        os.makedirs(os.path.join(self.motore, "login"))
        with open(os.path.join(self.motore, "Caddyfile"), "w") as f:
            f.write("authentik.lab.esempio.it {\n  reverse_proxy 127.0.0.1:9000\n}\n")
        self.cartella = os.path.join(RADICE, "moduli", self.MODULO)

    def scrivi(self, nome, testo=""):
        with open(os.path.join(self.base, nome), "w") as f:
            f.write(testo)

    def registro(self):
        try:
            with open(os.path.join(self.base, "registro")) as f:
                return f.read()
        except OSError:
            return ""

    def lancia(self, versione, in_uso, file=None, **in_piu):
        # come fa il motore: ogni volta una cartella vuota, solo sua
        shutil.rmtree(self.prova, ignore_errors=True)
        os.makedirs(self.prova)
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_VERSIONE_DA_PROVARE": versione, "TAKIT_VERSIONE_IN_USO": in_uso,
                    "TAKIT_PROVA": self.prova, "TAKIT_PROVA_PROGETTO": f"takit-prova-{self.MODULO}",
                    "TAKIT_SEGRETI": self.segreti, "TAKIT_DOMINIO": "lab.esempio.it", "TAKIT_MOTORE": self.motore,
                    "TAKIT_DATI": os.path.join(self.base, "dati"), "TAKIT_DOCKER": self.docker, "TAKIT_GITHUB": self.github,
                    "TAKIT_PROVA_GITHUB": self.github,
                    "TAKIT_PROVA_ATTESA_AVVIO": "2", "TAKIT_PROVA_ATTESA_FILE": "2", "TAKIT_PROVA_ATTESA_ELENCO": "1",
                    "TAKIT_PROVA_PAUSA": "0"}
        ambiente.update(in_piu)
        r = subprocess.run(["bash", file or os.path.join(self.cartella, "prova", "prova-versione.sh")],
                           capture_output=True, text=True, env=ambiente, timeout=120)
        try:
            with open(os.path.join(self.prova, "esito.txt")) as f:
                esito = f.read().strip()
        except OSError:
            esito = ""
        for segreto in ("chiave-segreta-del-login", "password-del-database", "chiave-della-gestione", "password-dell-elenco",
                        "password-del-portale", "chiave-dei-flussi"):
            self.assertNotIn(segreto, r.stdout + r.stderr + esito + self.registro())
        return r.returncode, esito, r.stdout


class Ingresso(Banco):
    MODULO = "ingresso"

    def test_caddy_nuovo_legge_il_file_dell_ingresso_senza_rete(self):
        codice, esito, uscita = self.lancia("2.12.0", "2.11.9")
        self.assertEqual(codice, 0, uscita)
        self.assertEqual(esito, "Caddy 2.12.0 legge senza errori il file dell'ingresso scritto dallo stack")
        registro = self.registro()
        self.assertIn("pull -q docker.io/library/caddy:2.12.0", registro)
        self.assertIn(f"run --rm --network none -v {self.motore}/Caddyfile:/etc/caddy/Caddyfile:ro", registro)
        self.assertIn("caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile", registro)

    def test_un_file_che_la_versione_nuova_non_capisce_non_e_compatibile(self):
        self.scrivi("codice", "1")
        self.scrivi("uscita", "{\"level\":\"info\"}\nError: adapting config using caddyfile: unrecognized directive: forward_auth\n")
        codice, esito, _ = self.lancia("2.12.0", "2.11.9")
        self.assertEqual(codice, 1)
        self.assertEqual(esito, "Caddy 2.12.0 non accetta il file dell'ingresso scritto dallo stack: "
                                "Error: adapting config using caddyfile: unrecognized directive: forward_auth")

    def test_quando_la_prova_non_si_puo_fare_lo_dice_e_non_giudica(self):
        self.scrivi("scarico-fallisce")
        self.assertEqual(self.lancia("2.12.0", "2.11.9")[:2], (3, "impossibile scaricare l'immagine caddy:2.12.0: forse non è ancora pubblicata"))
        os.unlink(os.path.join(self.base, "scarico-fallisce"))
        self.scrivi("codice", "125")
        self.assertEqual(self.lancia("2.12.0", "2.11.9")[:2], (3, "Docker non è riuscito a lanciare la prova (codice 125)"))
        os.unlink(os.path.join(self.motore, "Caddyfile"))
        self.assertEqual(self.lancia("2.12.0", "2.11.9")[0], 3)


class Login(Banco):
    MODULO = "identita"
    USCITE = ("2026.2.0", "2026.2.3", "2026.5.0", "2026.5.2", "2026.8.0", "2026.8.6", "2026.11.0")

    def setUp(self):
        super().setUp()
        GitHubFinto.rilasci = [{"tag_name": f"version/{v}", "draft": False, "prerelease": False} for v in self.USCITE] + [
            {"tag_name": "version/2027.2.0-rc1", "draft": False, "prerelease": True}]

    def regola(self, versione, in_uso, provata="2026.8.6", **in_piu):
        return self.lancia(versione, in_uso, TAKIT_VERSIONE_PROVATA=provata, **in_piu)

    # ---- le regole: il controllo leggero, che parte da solo
    def test_le_correzioni_della_versione_in_uso_sono_compatibili_senza_chiedere_niente_a_nessuno(self):
        codice, esito, _ = self.regola("2026.8.7", "2026.8.6")
        self.assertEqual((codice, esito), (0, "correzione della 2026.8 in uso: le correzioni di Authentik contengono solo riparazioni"))
        self.assertEqual((self.registro(), GitHubFinto.chieste), ("", []))      # niente Docker, niente rete

    def test_una_versione_principale_nuova_e_da_verificare(self):
        codice, esito, _ = self.regola("2026.11.0", "2026.8.6")
        self.assertEqual(codice, 4)
        self.assertEqual(esito, "è una nuova versione principale: può modificare le funzioni usate dallo stack")
        self.assertEqual(self.registro(), "")
        self.assertEqual(GitHubFinto.chieste, ["/repos/goauthentik/authentik/releases?per_page=100"])
        # gia' verificata da chi cura lo stack: le sue correzioni sono compatibili
        GitHubFinto.rilasci.append({"tag_name": "version/2026.11.3", "draft": False, "prerelease": False})
        codice, esito, _ = self.regola("2026.11.3", "2026.8.6", provata="2026.11.1")
        self.assertEqual((codice, esito), (0, "la versione principale 2026.11 è già stata verificata dai manutentori dello stack e questa è "
                                              "una sua correzione"))

    def test_si_sale_una_versione_principale_alla_volta(self):
        codice, esito, _ = self.regola("2026.11.0", "2026.5.2")
        self.assertEqual((codice, esito), (1, "dalla 2026.5.2 alla 2026.11.0 verrebbe saltata la 2026.8: Authentik si aggiorna una "
                                              "versione principale alla volta"))
        self.assertEqual(self.registro(), "")                             # nemmeno un'immagine scaricata
        # quali principali sono uscite lo dice l'elenco dei rilasci, non un calendario: se Authentik cambia ritmo
        # (2026.11 -> 2027.3) la 2027.3 e' la principale dopo, non un salto. Le versioni di prova non contano.
        self.assertEqual(self.regola("2027.3.0", "2026.11.4")[0], 4)
        self.assertEqual(self.regola("2027.3.0", "2026.11.4", provata="2027.3.0")[0], 0)

    def test_senza_l_elenco_dei_rilasci_non_giudica(self):
        codice, esito, _ = self.regola("2026.11.0", "2026.8.6", TAKIT_GITHUB="http://127.0.0.1:1")
        self.assertEqual((codice, esito), (3, "elenco dei rilasci di Authentik non leggibile (URLError)"))
        self.assertEqual(self.regola("2026.8.7", "2026.8.6", TAKIT_GITHUB="http://127.0.0.1:1")[0], 0)
        self.assertEqual(self.regola("ultima", "2026.8.6")[:2], (3, "numeri di versione non interpretabili"))

    # ---- a fondo: la copia, solo a mano
    def a_fondo(self, versione="2026.11.0", in_uso="2026.8.6"):
        return self.regola(versione, in_uso, TAKIT_PROVA_A_FONDO="1")

    def test_la_versione_nuova_parte_sulla_copia_e_fa_quello_che_lo_stack_le_chiede(self):
        codice, esito, uscita = self.a_fondo()
        self.assertEqual(codice, 0, uscita)
        self.assertEqual(esito, "Authentik 2026.11.0 si avvia con una copia dei dati di questo server ed esegue tutte le operazioni richieste dallo stack")
        righe = [r for r in self.registro().split("\n") if r]
        progetto = "compose --project-name takit-prova-identita"
        passi = [next(i for i, r in enumerate(righe) if x in r) for x in (
            f"{progetto} --project-directory {self.cartella}/prova --env-file {self.segreti} -f {self.cartella}/prova/compose.yaml pull -q identita-server identita-ldap",
            "exec takit-identita-db-1 pg_dump -U authentik authentik",          # la copia si prende dal database vero
            "compose.yaml up -d identita-db", "exec -i takit-prova-identita-identita-db-1 psql",  # e si carica nella copia
            "compose.yaml up -d identita-server identita-worker identita-ldap",
            "exec -i -e CHIAVE -e ATTESO -e ATTESA takit-prova-identita-identita-server-1",
            "exec -i -e P takit-prova-identita-identita-server-1")]
        self.assertEqual(passi, sorted(passi))
        self.assertIn("ambiente: CHIAVE=c-e ATTESO=https://authentik.lab.esempio.it", righe)
        # il database vero si legge e basta: nessuna scrittura, nessun comando di compose sul progetto vero
        self.assertFalse(any("takit-identita-db-1" in r and "psql" in r for r in righe))
        self.assertFalse(any(r.startswith("compose") and "takit-prova-identita" not in r for r in righe))
        self.assertFalse(os.path.exists(os.path.join(self.prova, "authentik.sql")))
        # anche una correzione, se la si chiede a mano, si prova sulla copia
        self.assertEqual(self.a_fondo("2026.8.7")[0], 0)
        self.assertIn("pull -q identita-server identita-ldap", self.registro())
        # un salto resta un salto: niente copia
        os.unlink(os.path.join(self.base, "registro"))
        self.assertEqual(self.a_fondo("2026.11.0", "2026.5.2")[0], 1)
        self.assertEqual(self.registro(), "")

    def test_la_copia_e_chiusa_e_ricalca_il_login_vero(self):
        with open(os.path.join(self.cartella, "prova", "compose.yaml")) as f:
            copia = f.read()
        with open(os.path.join(self.cartella, "servizi", "compose.yaml")) as f:
            vero = f.read()
        self.assertIn("networks:\n  prova:\n    internal: true", copia)
        self.assertNotIn("ports:", copia)
        self.assertNotIn("${TAKIT_DATI", copia)                          # i dati veri non si montano: solo la copia
        for voce in ("AUTHENTIK_SECRET_KEY: ${IDENTITA_CHIAVE_SEGRETA:?}", "AUTHENTIK_WEB__BASE_URL: https://authentik.${TAKIT_DOMINIO:?}",
                     "TAKIT_GESTIONE_CHIAVE: ${IDENTITA_TOKEN_GESTIONE:?}", "${TAKIT_MOTORE:?}/login:/blueprints/takit:ro",
                     "docker.io/library/postgres:16-alpine", "- takit-elenco"):
            self.assertIn(voce, copia)
            self.assertIn(voce, vero)

    def test_una_versione_che_non_parte_o_non_risponde_come_serve_non_e_compatibile(self):
        self.scrivi("acceso", "false")
        self.scrivi("registro-della-copia", "{\"event\":\"Base URL is required\",\"level\":\"error\"}\n")
        codice, esito, _ = self.a_fondo()
        self.assertEqual(codice, 1)
        self.assertEqual(esito, "Authentik 2026.11.0 non si avvia con i dati di questo server: {\"event\":\"Base URL is required\",\"level\":\"error\"}")
        os.unlink(os.path.join(self.base, "acceso"))
        self.scrivi("domande", "NO non applica i file dello stack (takit/takit-elenco.yaml error)\n")
        codice, esito, _ = self.a_fondo()
        self.assertEqual((codice, esito), (1, "Authentik 2026.11.0: non applica i file dello stack (takit/takit-elenco.yaml error)"))
        os.unlink(os.path.join(self.base, "domande"))
        self.scrivi("elenco", "RIFIUTATO invalidCredentials\n")
        codice, esito, _ = self.a_fondo()
        self.assertEqual((codice, esito), (1, "l'elenco LDAP di Authentik 2026.11.0 non risponde all'utente di servizio come al TAK "
                                              "Server (RIFIUTATO invalidCredentials)"))

    def test_una_versione_con_cui_l_elenco_non_risponde_dalla_memoria_non_e_compatibile(self):
        """(9/12/2026) Authentik 2026.11 ha lasciato l'impostazione "cached" com'era e ha cambiato quando la memoria si
        usa: la prova guardava l'impostazione, ha detto compatibile, e sul server di prova ogni domanda del TAK Server e'
        tornata a costare un accesso completo. Ora la prova misura un controllo rifatto (riga TEMPO di prova.py)."""
        self.scrivi("elenco", "TEMPO 912\nPRONTO 3 tak_Varese\n")
        codice, esito, _ = self.a_fondo()
        self.assertEqual((codice, esito), (1, "con Authentik 2026.11.0 l'elenco LDAP non risponde dalla sua memoria (un controllo ripetuto "
                                              "dura 912 millesimi di secondo): con il TAK Server acceso il login andrebbe in sovraccarico"))
        self.scrivi("elenco", "TEMPO 4\nPRONTO 3 tak_Varese\n")
        codice, esito, uscita = self.a_fondo()
        self.assertEqual(codice, 0, uscita)
        self.assertIn("  ✔ l'elenco risponde: 3 tak_Varese\n  ✔ l'elenco risponde dalla sua memoria (un controllo ripetuto: 4 millesimi di secondo)", uscita)
        # una prova che non ha misurato non giudica la memoria (resta il controllo sull'impostazione, tra le domande)
        self.scrivi("elenco", "PRONTO 3 tak_Varese\n")
        codice, _, uscita = self.a_fondo()
        self.assertEqual(codice, 0, uscita)
        self.assertNotIn("dalla sua memoria", uscita)

    def test_quando_la_prova_non_si_puo_fare_non_giudica_la_versione(self):
        for guasto, atteso in (("scarico-fallisce", "impossibile scaricare le immagini di Authentik 2026.11.0: forse non sono ancora pubblicate"),
                               ("copia-fallisce", "impossibile copiare il database del login in uso (risponde?)"),
                               ("accensione-fallisce", "la copia del database non si avvia")):
            with self.subTest(guasto=guasto):
                self.scrivi(guasto)
                self.assertEqual(self.a_fondo()[:2], (3, atteso))
                os.unlink(os.path.join(self.base, guasto))
        self.scrivi("domande", "ASPETTA il login non risponde (URLError)\n")
        self.assertEqual(self.a_fondo()[:2],
                         (3, "la copia di Authentik 2026.11.0 non ha risposto alle domande dello stack (il login non risponde (URLError))"))

    def test_le_domande_alla_copia_sono_quelle_dello_stack(self):
        with open(os.path.join(self.cartella, "prova", "controlla.py")) as f:
            domande = f.read()
        for percorso in ("managed/blueprints/", "core/users/me/", "admin/settings/", "providers/ldap/"):
            self.assertIn(percorso, domande)
        self.assertIn('"successful", "warning"', domande)
        self.assertIn('("cached", "cached")', domande)


class Portale(Banco):
    MODULO = "portale"
    COMPOSE = "services:\n  web:\n    build: .\n"

    def setUp(self):
        super().setUp()
        # il file di controllo legge accanto a se' le impronte conosciute e i codici provati del modulo
        modulo = os.path.join(self.base, "portale")
        shutil.copytree(os.path.join(RADICE, "moduli", "portale", "prova"), os.path.join(modulo, "prova"))
        os.makedirs(os.path.join(modulo, "servizi"))
        import hashlib
        with open(os.path.join(modulo, "servizi", "servizi-conosciuti.txt"), "w") as f:
            f.write("# impronte\n" + hashlib.sha256(self.COMPOSE.encode()).hexdigest() + "\n")
        with open(os.path.join(modulo, "servizi", "versioni-provate.txt"), "w") as f:
            f.write("# versione codice\n")
        self.file = os.path.join(modulo, "prova", "prova-versione.sh")
        # il "progetto ufficiale": un repository con una versione per etichetta
        self.progetto = os.path.join(self.base, "TAK-Portal")
        os.makedirs(self.progetto)
        self.git("init", "-q")

    def git(self, *comando, dove=None):
        return subprocess.run(["git", "-c", "user.name=prova", "-c", "user.email=prova@esempio.it", "-c", "init.defaultBranch=main",
                               "-C", dove or self.progetto, *comando], capture_output=True, text=True, check=True).stdout.strip()

    def pubblica(self, versione, dice=None, compose=COMPOSE):
        with open(os.path.join(self.progetto, "package.json"), "w") as f:
            json.dump({"name": "tak-portal", "version": dice or versione}, f)
        percorso = os.path.join(self.progetto, "docker-compose.yml")
        if compose is None:
            if os.path.exists(percorso):
                os.unlink(percorso)
        else:
            with open(percorso, "w") as f:
                f.write(compose)
        self.pubblicate = getattr(self, "pubblicate", 0) + 1
        with open(os.path.join(self.progetto, "server.js"), "w") as f:
            f.write(f"// {versione} n. {self.pubblicate}\n" + "x" * 200000)  # il resto del codice: non si scarica
        self.git("add", "-A")
        self.git("commit", "-q", "-m", versione)
        self.git("tag", versione)
        return self.git("rev-parse", "HEAD")

    def controlla(self, versione):
        return self.lancia(versione, "2.0.40", file=self.file, TAKIT_PORTALE_PROGETTO="file://" + self.progetto)

    def codice_annotato(self, versione):
        try:
            with open(os.path.join(self.base, "dati", "portale", "sorgente", f"{versione}.commit")) as f:
                return f.read().strip()
        except OSError:
            return ""

    def test_si_accende_come_lo_stack_si_aspetta_e_il_suo_codice_si_annota(self):
        codice_pubblicato = self.pubblica("2.0.41")
        codice, esito, uscita = self.controlla("2.0.41")
        self.assertEqual(codice, 0, uscita)
        self.assertEqual(esito, "TAK Portal 2.0.41 si avvia come previsto dallo stack (il suo file dei servizi non è cambiato)")
        self.assertEqual(self.registro(), "")                             # niente Docker, niente costruzione
        self.assertEqual(self.codice_annotato("2.0.41"), codice_pubblicato)
        # l'aggiornamento poi confronta con questo: se qualcuno sposta il nome su un altro codice, si ferma
        self.git("tag", "-d", "2.0.41")
        self.pubblica("2.0.41")
        codice, esito, _ = self.controlla("2.0.41")
        self.assertEqual(codice, 1)
        self.assertIn("sotto il nome 2.0.41 di TAK Portal ora c'è un codice diverso", esito)

    def test_un_modo_diverso_di_accendersi_non_e_compatibile(self):
        self.pubblica("2.0.41", compose=self.COMPOSE + "  lavoratore:\n    build: .\n")
        codice, esito, _ = self.controlla("2.0.41")
        self.assertEqual(codice, 1)
        self.assertTrue(esito.startswith("TAK Portal 2.0.41 si avvia in un modo diverso da quello previsto dallo stack "
                                         "(il suo file dei servizi è cambiato, docker-compose.yml "), esito)
        self.assertEqual(self.codice_annotato("2.0.41"), "")              # una versione non compatibile non si annota
        self.pubblica("2.0.42", compose=None)
        self.assertEqual(self.controlla("2.0.42")[:2], (1, "TAK Portal 2.0.42 non ha più il file di avvio "
                                                           "(docker-compose.yml): lo stack non può avviarlo"))
        self.pubblica("2.0.43", dice="2.0.42")
        self.assertEqual(self.controlla("2.0.43")[:2], (1, "il codice pubblicato come TAK Portal 2.0.43 dichiara la versione "
                                                           "\"2.0.42\": non viene installato"))

    def test_una_versione_che_non_si_legge_non_si_giudica(self):
        self.pubblica("2.0.41")
        self.assertEqual(self.controlla("2.0.44")[:2], (3, "impossibile leggere la versione 2.0.44 di TAK Portal dal progetto ufficiale: "
                                                           "forse non è ancora pubblicata"))


class Flussi(Banco):
    MODULO = "flussi"

    def setUp(self):
        super().setUp()
        dati = os.path.join(self.base, "dati", "flussi", "dati")
        os.makedirs(os.path.join(dati, "node_modules", "node-red-contrib-esempio"))
        with open(os.path.join(dati, "flows.json"), "w") as f:
            f.write("[]")

    def controlla(self, versione, in_uso="5.0.10", **in_piu):
        return self.lancia(versione, in_uso, TAKIT_VERSIONE_PROVATA="5.0.10", **in_piu)

    def test_dentro_la_stessa_versione_principale_e_compatibile(self):
        codice, esito, _ = self.controlla("5.1.0")
        self.assertEqual((codice, esito), (0, "Node-RED 5.1.0 resta nella versione principale 5 in uso: impostazioni, dati e "
                                              "flussi restano quelli che lo stack conosce"))
        self.assertEqual(self.registro(), "manifest inspect docker.io/nodered/node-red:5.1.0-24\n")   # solo la descrizione
        self.scrivi("manifest-manca")
        self.assertEqual(self.controlla("5.1.1")[:2], (3, "immagine docker.io/nodered/node-red:5.1.1-24 non trovata: "
                                                         "forse non è ancora pubblicata"))

    def test_una_versione_principale_nuova_si_prova_su_una_copia_dei_flussi(self):
        codice, esito, _ = self.controlla("6.0.0")
        self.assertEqual((codice, esito), (4, "è una nuova versione principale di Node-RED: può modificare le impostazioni o i "
                                              "nodi dei flussi"))
        self.assertNotIn("run", self.registro())
        self.scrivi("registro-della-copia", "23 Nov 04:31:02 - [info] Starting flows\n23 Nov 04:31:02 - [info] Started flows\n")
        codice, esito, uscita = self.controlla("6.0.0", TAKIT_PROVA_A_FONDO="1")
        self.assertEqual(codice, 0, uscita)
        self.assertEqual(esito, "Node-RED 6.0.0 si avvia con una copia dei flussi di questo server, carica tutti i nodi e "
                                "avvia i flussi")
        run = next(r for r in self.registro().split("\n") if r.startswith("run "))
        for voce in ("--name takit-prova-flussi-flussi", "--label com.docker.compose.project=takit-prova-flussi",
                     "--network none", "--user 1000:1000", "--cap-drop ALL", "-e NODE_RED_CREDENTIAL_SECRET ",
                     f"-v {self.prova}/dati:/data docker.io/nodered/node-red:6.0.0-24"):
            self.assertIn(voce, run)
        # la copia: i flussi di questo server e le impostazioni che lo stack scriverebbe
        self.assertTrue(os.path.isdir(os.path.join(self.prova, "dati", "node_modules", "node-red-contrib-esempio")))
        with open(os.path.join(self.prova, "dati", "settings.js")) as f, \
                open(os.path.join(RADICE, "moduli", "flussi", "servizi", "settings.js")) as g:
            self.assertEqual(f.read(), g.read())

    def test_i_nodi_che_la_versione_nuova_non_carica_la_rendono_non_compatibile(self):
        self.scrivi("registro-della-copia", "23 Nov 04:31:02 - [warn] Waiting for missing types to be registered:\n"
                                            "23 Nov 04:31:02 - [warn]  - tak-ingest\n23 Nov 04:31:02 - [warn]  - esempio-nodo\n")
        codice, esito, _ = self.controlla("6.0.0", TAKIT_PROVA_A_FONDO="1")
        self.assertEqual((codice, esito), (1, "Node-RED 6.0.0 non carica alcuni nodi dei flussi di questo server: tak-ingest, "
                                              "esempio-nodo"))
        self.scrivi("registro-della-copia", "23 Nov 04:31:02 - [error] Error loading settings file: /data/settings.js\n")
        self.scrivi("acceso", "false")
        codice, esito, _ = self.controlla("6.0.0", TAKIT_PROVA_A_FONDO="1")
        self.assertEqual((codice, esito), (1, "Node-RED 6.0.0 non si avvia con i flussi e le impostazioni di questo server: "
                                              "23 Nov 04:31:02 - [error] Error loading settings file: /data/settings.js"))
        os.unlink(os.path.join(self.base, "acceso"))
        self.scrivi("registro-della-copia", "23 Nov 04:31:02 - [info] Node-RED version: v6.0.0\n")
        self.assertEqual(self.controlla("6.0.0", TAKIT_PROVA_A_FONDO="1", TAKIT_PROVA_ATTESA_AVVIO="0")[:2],
                         (3, "la copia di Node-RED 6.0.0 non ha avviato i flussi entro 0 minuti"))


class ReteRadio(Banco):
    MODULO = "rete-radio"
    OPZIONI = "installa --takit-stack --dominio --takit-radice --takit-impianto --takit-pagine --takit-icone"

    def pubblica(self, versione, script=None, somme=None):
        if script is None:
            script = (f"#!/usr/bin/env python3\n#  Rete Meshtastic sul server infra-TAK  (mesh2tak {versione})\n"
                      f'VERSIONE = "{versione}"\n# {self.OPZIONI}\n').encode()
        import hashlib
        base = f"/andrealorenzofiorini/mesh2tak/releases/download/v{versione}"
        GitHubFinto.file[f"{base}/rete-meshtastic.sh"] = script
        GitHubFinto.file[f"{base}/SHA256SUMS"] = (somme if somme is not None else
                                                  f"{hashlib.sha256(script).hexdigest()}  rete-meshtastic.sh\n").encode()
        return hashlib.sha256(script).hexdigest()

    def viste(self):
        try:
            with open(os.path.join(self.base, "dati", "rete-radio", "versioni-viste.txt")) as f:
                return f.read()
        except OSError:
            return ""

    def test_una_release_integra_che_parla_con_lo_stack_e_compatibile_e_si_annota(self):
        impronta = self.pubblica("1.33.0")
        codice, esito, uscita = self.lancia("1.33.0", "1.22.0")
        self.assertEqual(codice, 0, uscita)
        self.assertEqual(esito, "mesh2tak 1.33.0 corrisponde alla sua release e supporta le funzioni richieste dallo stack")
        self.assertEqual(self.viste(), f"1.33.0 {impronta}\n")          # l'aggiornamento pretendera' questo file
        self.assertEqual(self.registro(), "")                             # nessun programma lanciato
        # se poi qualcuno cambia la release, non e' piu' quella annotata
        self.pubblica("1.33.0", script=b"#!/usr/bin/env python3\n# (mesh2tak 1.33.0)\nVERSIONE = \"1.33.0\"\n# " + self.OPZIONI.encode() + b" cambiato\n")
        codice, esito, _ = self.lancia("1.33.0", "1.22.0")
        self.assertEqual((codice, esito), (1, "rete-meshtastic.sh 1.33.0 e' diverso da quello scaricato la prima volta: non lo installo"))

    def test_quello_che_non_torna_non_e_compatibile(self):
        self.pubblica("1.33.0", script=b"#!/usr/bin/env python3\n# (mesh2tak 1.33.0)\nVERSIONE = \"1.33.0\"\n# installa --takit-stack --dominio\n")
        self.assertEqual(self.lancia("1.33.0", "1.22.0")[:2],
                         (1, "mesh2tak 1.33.0 non supporta più le funzioni richieste dallo stack (manca --takit-radice, "
                             "--takit-impianto, --takit-pagine, --takit-icone)"))
        self.assertEqual(self.viste(), "")
        self.pubblica("1.34.0", somme="0" * 64 + "  rete-meshtastic.sh\n")
        self.assertEqual(self.lancia("1.34.0", "1.22.0")[:2],
                         (1, "rete-meshtastic.sh non e' quello della release (impronta diversa da SHA256SUMS): scaricato male o cambiato"))
        self.pubblica("1.35.0", somme="")
        self.assertEqual(self.lancia("1.35.0", "1.22.0")[:2],
                         (1, "nella release 1.35.0 di mesh2tak manca l'impronta di rete-meshtastic.sh (SHA256SUMS)"))
        self.pubblica("1.36.0", script=b"#!/usr/bin/env python3\n# (mesh2tak 1.35.0)\n" + self.OPZIONI.encode() + b"\n")
        self.assertEqual(self.lancia("1.36.0", "1.22.0")[:2],
                         (1, "dentro rete-meshtastic.sh non c'e' scritta la versione 1.36.0: non e' quello giusto"))

    def test_una_release_che_non_si_legge_non_si_giudica(self):
        codice, esito, _ = self.lancia("1.37.0", "1.22.0")
        self.assertEqual(codice, 3)
        self.assertTrue(esito.startswith("impossibile leggere la release 1.37.0 di mesh2tak: GitHub risponde 404 per SHA256SUMS"), esito)


class Schede(unittest.TestCase):
    def test_ingresso_login_e_portale_dicono_come_si_controllano(self):
        for mid, a_fondo in (("ingresso", None), ("identita", {"memoria_mb": 1600, "minuti": 45, "di_notte": True}), ("portale", None),
                             ("flussi", {"memoria_mb": 600, "minuti": 10, "di_notte": True}), ("rete-radio", None)):
            with open(os.path.join(RADICE, "moduli", mid, "modulo.json")) as f:
                scheda = json.load(f)
            # collaudo: 15; richiesta di un account: 16; canali ricordati: 17
            self.assertEqual(scheda["formato"], {"ingresso": 13, "portale": 16, "rete-radio": 17}.get(mid, 15))
            prova = scheda["versione"]["prova"]
            self.assertEqual((prova["file"], prova.get("a_fondo")), ("prova/prova-versione.sh", a_fondo))
            self.assertLessEqual(prova["minuti"], 5)                      # il controllo e' leggero: tutti insieme stanno
            #                                                               nei 15 minuti di "Controlla gli aggiornamenti"
            self.assertTrue(os.access(os.path.join(RADICE, "moduli", mid, "prova", "prova-versione.sh"), os.X_OK))
        # il portale non accende piu' una copia: il suo file dei servizi di prova non c'e'
        self.assertFalse(os.path.exists(os.path.join(RADICE, "moduli", "portale", "prova", "compose.yaml")))
        with open(os.path.join(RADICE, "moduli", "portale", "servizi", "prepara.sh")) as f:
            self.assertNotIn("TAKIT_SOLO_IMMAGINE", f.read())


if __name__ == "__main__":
    unittest.main()
