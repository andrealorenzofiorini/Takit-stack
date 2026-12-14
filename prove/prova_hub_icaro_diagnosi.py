"""Prove del pulsante "Diagnosi per il gestore di ICARO" (13/12/2026): lo stesso file di "icaro-setup.sh diagnosi" del
pacchetto di ICARO, fatto dall'Hub dello stack, con un Docker finto i cui registri sono pieni di segreti finti, e un Hub
finto. Nessun segreto deve restare nel file o nel risultato; i registri devono restare leggibili."""
import http.server
import json
import os
import subprocess
import sys
import tarfile
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, QUI)

import finto  # noqa: E402
import prova_hub_icaro as hub  # noqa: E402

AZIONE = os.path.join(hub.MODULO, "azioni", "diagnosi.sh")
API, LAVORATORE, PAGINE, DB = (f"takit-hub-icaro-{n}-1" for n in ("api", "lavoratore", "pagine", "db"))
TOKEN_GITHUB = "ghp_TokenDelRegistro1234567890abcdefXYZ"
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhbmRyZWEifQ.firmafirmafirma"
CHIAVE_PRIVATA = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7"
MD5 = "md5" + "0123456789abcdef" * 2
# tutto quello che non deve uscire dal server, da ogni posto in cui sta
SEGRETI = ("segreto-del-database", TOKEN_GITHUB, "segreto-certificati-77", "segreto-del-login-555", "segreto-smtp-777",
           "chiave-openaip-888", "valore-in-elenco-999", "chiave-flask-0123456789", "ya29.tokendrive000000",
           "codice-di-ritorno-42", "stato-del-login-43", JWT, "biscotto0123456789", CHIAVE_PRIVATA, MD5)
FILE_DEL_GESTORE = ("env-senza-segreti.txt", "sistema.txt", "docker.txt", "compose-config.txt", "ps.txt",
                    "immagini.txt", "log-api.txt", "log-worker.txt", "log-db.txt", "log-edge.txt", "health.json",
                    "cartelle.txt")

DOCKER = r"""#!/bin/bash
B="@BASE@"
case "$1" in
  inspect)
    formato=""
    [ "$2" = "-f" ] && formato=$3
    c=${@: -1}
    case "$c" in takit-hub-icaro-api-1|takit-hub-icaro-lavoratore-1|takit-hub-icaro-pagine-1|takit-hub-icaro-db-1) ;;
      *) echo "Error: No such object: $c" >&2; exit 1 ;; esac
    case "$formato" in
      *Config.Env*) cat "$B/ambiente-api" ;;
      *Config.Image*)
        case "$c" in
          *-api-1) echo takit/hub-icaro-api:corrente ;; *-lavoratore-1) echo takit/hub-icaro-worker:corrente ;;
          *-pagine-1) echo takit/hub-icaro-edge:corrente ;; *) echo docker.io/postgis/postgis:15-3.4 ;;
        esac ;;
      *State.Running*) [ -f "$B/spento-$c" ] && echo false || echo true ;;
      *RestartCount*) echo "/$c stato=running riavvii=0 uscita=0 memoria-finita=false" ;;
      *) echo "{}" ;;
    esac ;;
  image)
    # come il Docker vero (13/12/2026, prima diagnosi su takit lab): in "image inspect -f" gli elenchi arrivano come
    # []interface {}, e "join" non li accetta
    case "$4" in *join*) echo 'template parsing error: template: :2:17: executing "" at <.RepoTags>: wrong type for value; expected []string; got []interface {}' >&2; exit 1 ;; esac
    echo "id sha256:1234"; echo "etichette ${@: -1} ghcr.io/drmauro82/icaro-hub-api:0.3.1"; echo "versione dichiarata 0.3.1" ;;
  ps) printf 'NAMES\tIMAGE\tSTATUS\n%s\ttakit/hub-icaro-api:corrente\tUp 2 hours (healthy)\n' takit-hub-icaro-api-1 ;;
  logs) cat "$B/registro-${@: -1}" 2>/dev/null || echo "nessuna riga" ;;
  version) echo "Client: Docker Engine - Community 27.0.0" ;;
  compose) echo "Docker Compose version v2.29.0" ;;
  info) echo "Server Version: 27.0.0" ;;
  *) echo "comando non previsto dal Docker finto: $*" >&2; exit 1 ;;
esac
"""


class DiagnosiPerIlGestore(unittest.TestCase):
    def setUp(self):
        base = self.base = finto.cartella_temporanea(self)
        self.dati = os.path.join(base, "dati")
        h = self.hub = os.path.join(self.dati, "hub-icaro")
        hub.scrivi(os.path.join(h, "versione-in-uso"), "0.3.1\n")
        self.segreti = os.path.join(base, "segreti.env")
        hub.scrivi(self.segreti, f"HUB_ICARO_DB_PASSWORD=segreto-del-database\nHUB_ICARO_REGISTRO_TOKEN={TOKEN_GITHUB}\n"
                                 "TAK_CERT_PASSWORD=segreto-certificati-77\n")
        hub.scrivi(os.path.join(h, "login.env"), "ICARO_OIDC_ISSUER=https://authentik.lab.esempio.org/application/o/icaro/\n"
                                                 "ICARO_OIDC_CLIENT_ID=icaro-hub\nICARO_OIDC_CLIENT_SECRET=segreto-del-login-555\n")
        hub.scrivi(os.path.join(h, "hub.env"), "ICARO_CONTACT_EMAIL=privacy@lab.esempio.org\n")
        hub.scrivi(os.path.join(h, "dati", "hub_secrets.json"),
                   json.dumps({"smtp": {"password": "segreto-smtp-777"}, "openaip_api_key": "chiave-openaip-888",
                               "elenco": ["valore-in-elenco-999"]}))
        hub.scrivi(os.path.join(h, "dati", "flask_secret_key"), "chiave-flask-0123456789\n")
        hub.scrivi(os.path.join(h, "dati", "rclone.conf"), '[gdrive]\ntype = drive\ntoken = {"access_token":"ya29.tokendrive000000"}\n')
        for c in ("carte/icaro-tiles/local-topo", "carte/maps", "tak", "database"):
            os.makedirs(os.path.join(h, c), exist_ok=True)
        lavori = os.path.join(h, "cache", "icaro-meteo", "cron-logs")
        hub.scrivi(os.path.join(lavori, "ecmwf.log"), "".join(f"riga {i}\n" for i in range(250))
                   + "scarico https://api.esempio.org/dati?apikey=chiave-openaip-888&giorno=13\n"
                   # (14/12/2026) una barra di avanzamento come nel registro vero: riscritta con "\r" sulla stessa riga
                   + "".join(f"campo.grib2: {p:3d}%|\r" for p in range(0, 100, 5)) + "campo.grib2: 100%|fatto\n")
        hub.scrivi(os.path.join(base, "ambiente-api"),
                   "PATH=/usr/local/bin:/usr/bin\nICARO_DB_HOST=hub-icaro-db\nICARO_DB_PASSWORD=segreto-del-database\n"
                   "ICARO_OIDC_CLIENT_ID=icaro-hub\nICARO_OIDC_CLIENT_SECRET=segreto-del-login-555\n"
                   "ICARO_TAK_TLS_CERT=/home/pi/icaro-server/data/tak-tls/client.pem\n"
                   "ICARO_TAK_TLS_KEY=/home/pi/icaro-server/data/tak-tls/client.key\n"
                   "ICARO_EDGE_URL=http://hub-icaro-pagine:80\nICARO_CONTACT_EMAIL=privacy@lab.esempio.org\n"
                   "ICARO_TAK_DEST_GROUPS=off\nICARO_HUB_SECRETS_FILE=/home/pi/icaro-server/data/hub_secrets.json\n"
                   "ICARO_SECRET_KEY_FILE=/home/pi/icaro-server/data/flask_secret_key\n")
        hub.scrivi(os.path.join(base, "registro-" + API), "\n".join((
            "2026-12-13T21:00:00Z GET /api/auth/oidc/callback?code=codice-di-ritorno-42&state=stato-del-login-43 200",
            f"2026-12-13T21:00:01Z Authorization: Bearer {JWT}",
            "2026-12-13T21:00:02Z connessione al database con password=segreto-del-database",
            "2026-12-13T21:00:03Z richiesta https://api.openaip.net/api/airspaces?apiKey=chiave-openaip-888&page=1",
            "2026-12-13T21:00:04Z invio email con segreto-smtp-777",
            "2026-12-13T21:00:05Z Traceback (most recent call last):",
            "2026-12-13T21:00:06Z -----BEGIN PRIVATE KEY-----", CHIAVE_PRIVATA, "-----END PRIVATE KEY-----",
            "2026-12-13T21:00:07Z Cookie: sessione=biscotto0123456789",
            f"2026-12-13T21:00:08Z token {TOKEN_GITHUB}",
            "2026-12-13T21:00:09Z utente andrea@lab.esempio.org entrato")) + "\n")
        hub.scrivi(os.path.join(base, "registro-" + LAVORATORE),
                   "lavoro con valore-in-elenco-999\ndrive ya29.tokendrive000000\nflask chiave-flask-0123456789\n"
                   "certificati segreto-certificati-77\n")
        hub.scrivi(os.path.join(base, "registro-" + DB),
                   f'FATAL:  password authentication failed for user "icaro_user"\nruolo con {MD5}\n')
        self.docker = os.path.join(base, "docker")
        hub.scrivi(self.docker, DOCKER.replace("@BASE@", base))
        os.chmod(self.docker, 0o755)
        self.Hub = type("Hub", (hub.HubFinto,), {"salute": {"ok": True, "version": "0.3.1", "overall": "ok"},
                                                 "login": dict(hub.HubFinto.login)})
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.Hub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.consegna = os.path.join(base, "consegna", "file.dato")
        self.nome = os.path.join(base, "consegna", "file.nome")
        os.makedirs(os.path.dirname(self.consegna))
        self.ambiente = {"PATH": os.environ["PATH"], "TAKIT_RADICE": RADICE, "TAKIT_DATI": self.dati,
                         "TAKIT_SEGRETI": self.segreti, "TAKIT_DOMINIO": "lab.esempio.org", "TAKIT_DOCKER": self.docker,
                         "TAKIT_PORTA_HUB_ICARO": str(self.server.server_address[1]), "TAKIT_ATTESA_HUB": "2",
                         "TAKIT_PAUSA_HUB": "0", "TAKIT_CONSEGNA": self.consegna, "TAKIT_CONSEGNA_NOME": self.nome}

    def premi(self, **in_piu):
        ambiente = dict(self.ambiente, **in_piu)
        ambiente = {k: v for k, v in ambiente.items() if v is not None}
        r = subprocess.run(["bash", AZIONE], capture_output=True, text=True, env=ambiente, timeout=300, stdin=subprocess.DEVNULL)
        testo = r.stdout + r.stderr
        for s in SEGRETI:
            self.assertNotIn(s, testo)
        return r.returncode, testo

    def apri(self):
        """Il file consegnato, aperto: (nome della cartella, {percorso dentro la cartella: testo})."""
        with tarfile.open(self.consegna) as t:
            membri = t.getmembers()
            cime = {m.name.split("/")[0] for m in membri}
            self.assertEqual(len(cime), 1, cime)
            for m in membri:
                self.assertTrue(m.isdir() or m.isfile(), m.name)
            contenuti = {m.name.split("/", 1)[1]: t.extractfile(m).read().decode("utf-8") for m in membri if m.isfile()}
        return cime.pop(), contenuti

    def test_crea_il_file_con_i_nomi_che_il_gestore_conosce(self):
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        cartella, contenuti = self.apri()
        self.assertRegex(cartella, r"^icaro-diagnosi-\d{8}-\d{6}$")
        for f in FILE_DEL_GESTORE + ("LEGGIMI.txt", "tak-status.json", "controllo-dello-stack.txt", "log-lavori/ecmwf.log.txt"):
            self.assertIn(f, contenuti)
        # il nome con cui si scarica: quello della cartella, e la console lo accetta
        nome = hub.leggi(self.nome)
        self.assertEqual(nome, cartella + ".tgz")
        self.assertEqual(hub.c_.nome_scelto("icaro-diagnosi-*.tgz", nome), nome)
        self.assertEqual(os.stat(self.consegna).st_mode & 0o777, 0o600)
        self.assertIn(f"✔ File pronto: {nome}", testo)
        self.assertIn("restano nomi degli utenti e indirizzi nei registri", testo)
        # quello che dice l'Hub, e la versione
        self.assertEqual(json.loads(contenuti["health.json"])["version"], "0.3.1")
        self.assertIn('"ingress"', contenuti["tak-status.json"])
        self.assertIn("Versione dell'Hub in uso (secondo lo stack): 0.3.1", contenuti["immagini.txt"])
        self.assertIn("ghcr.io/drmauro82/icaro-hub-api:0.3.1", contenuti["immagini.txt"])
        self.assertIn("Up 2 hours (healthy)", contenuti["ps.txt"])
        # il file dei servizi dello stack al posto di compose.takit.yml
        self.assertIn("hub-icaro-api:", contenuti["compose-config.txt"])
        self.assertIn(f"# TAKIT_DATI={self.dati}", contenuti["compose-config.txt"])
        self.assertIn("Docker Compose version", contenuti["docker.txt"])
        self.assertIn("$ df -h", contenuti["sistema.txt"])
        self.assertIn(f"== ICARO_DIR_CARTE ({self.hub}/carte)", contenuti["cartelle.txt"])
        self.assertIn("== carte, maps", contenuti["cartelle.txt"])
        # un registro nei registri dei contenitori ha un Traceback: il risultato lo dice
        self.assertIn("! Nei registri dei contenitori c'è 1 errore di Python (Traceback): è nel file.", testo)

    def test_nessun_segreto_nel_file(self):
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        _, contenuti = self.apri()
        for nome, contenuto in contenuti.items():
            for s in SEGRETI:
                self.assertNotIn(s, contenuto, f"{s} in {nome}")

    def test_le_impostazioni_tengono_quello_che_non_e_segreto(self):
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        env = self.apri()[1]["env-senza-segreti.txt"]
        for atteso in ("ICARO_DB_PASSWORD=***", "ICARO_OIDC_CLIENT_SECRET=***", "ICARO_OIDC_CLIENT_ID=icaro-hub",
                       "ICARO_TAK_TLS_KEY=/home/pi/icaro-server/data/tak-tls/client.key",
                       "ICARO_TAK_TLS_CERT=/home/pi/icaro-server/data/tak-tls/client.pem",
                       "ICARO_EDGE_URL=http://hub-icaro-pagine:80", "ICARO_CONTACT_EMAIL=privacy@lab.esempio.org",
                       "ICARO_TAK_DEST_GROUPS=off", "ICARO_DB_HOST=hub-icaro-db",
                       "ICARO_HUB_SECRETS_FILE=/home/pi/icaro-server/data/hub_secrets.json",
                       "ICARO_SECRET_KEY_FILE=/home/pi/icaro-server/data/flask_secret_key"):
            self.assertIn(atteso + "\n", env)
        # il file dei servizi resta com'e': solo nomi di variabili, nessun valore
        compose = self.apri()[1]["compose-config.txt"]
        for atteso in ("ICARO_DB_PASSWORD: ${HUB_ICARO_DB_PASSWORD:?}", "POSTGRES_PASSWORD: ${HUB_ICARO_DB_PASSWORD:?}",
                       "ICARO_HUB_SECRETS_FILE: /home/pi/icaro-server/data/hub_secrets.json"):
            self.assertIn(atteso, compose)

    def test_i_registri_restano_leggibili(self):
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        contenuti = self.apri()[1]
        api = contenuti["log-api.txt"]
        for atteso in ("GET /api/auth/oidc/callback?code=***&state=*** 200", "Authorization: Bearer ***", "password=***",
                       "/api/airspaces?apiKey=***&page=1", "invio email con ***", "Traceback (most recent call last):",
                       "*** chiave tolta ***", "Cookie: ***", "token ***", "utente andrea@lab.esempio.org entrato"):
            self.assertIn(atteso, api)
        self.assertIn('password authentication failed for user "icaro_user"', contenuti["log-db.txt"])
        self.assertIn("ruolo con ***", contenuti["log-db.txt"])
        for atteso in ("lavoro con ***", "drive ***", "flask ***", "certificati ***"):
            self.assertIn(atteso, contenuti["log-worker.txt"])
        self.assertIn("nessuna riga", contenuti["log-edge.txt"])
        # dei registri dei lavori, le ultime 200 righe; di una barra di avanzamento resta solo l'ultimo stato
        lavori = contenuti["log-lavori/ecmwf.log.txt"]
        self.assertNotIn("riga 51\n", lavori)
        self.assertIn("riga 52\n", lavori)
        self.assertIn("\ncampo.grib2: 100%|fatto\n", lavori)
        self.assertNotIn("campo.grib2:  50%", lavori)
        self.assertNotIn("\r", lavori)
        self.assertEqual(len(lavori.splitlines()), 200)
        self.assertIn("?apikey=***&giorno=13", lavori)

    def test_leggimi_dice_dove_sono_le_cose(self):
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        leggimi = self.apri()[1]["LEGGIMI.txt"]
        for atteso in (f"api = {API}", f"worker = {LAVORATORE}", f"edge = {PAGINE}", f"db = {DB}", "Niente telegram",
                       f"ICARO_DIR_CARTE = {self.hub}/carte", f"ICARO_DIR_TAK = {self.hub}/tak",
                       "Versione dell'Hub in uso: 0.3.1", "sul server lab.esempio.org", 'Gli stessi file di "bash icaro-setup.sh diagnosi"'):
            self.assertIn(atteso, leggimi)
        self.assertRegex(leggimi, r"console dello stack\n\d+\.\d+\.\d+")

    def test_anche_con_l_hub_spento_il_file_c_e(self):
        porta = self.server.server_address[1]
        self.server.shutdown()
        self.server.server_close()
        hub.scrivi(os.path.join(self.base, "spento-" + API), "")
        codice, testo = self.premi(TAKIT_PORTA_HUB_ICARO=str(porta))
        self.assertEqual(codice, 0, testo)
        contenuti = self.apri()[1]
        self.assertIn("nessuna risposta", contenuti["health.json"])
        self.assertIn("! L'Hub non risponde: il file contiene comunque i registri dei contenitori.", testo)
        self.assertIn(f"! Contenitori non accesi: {API}.", testo)

    def test_senza_la_console_non_parte(self):
        codice, testo = self.premi(TAKIT_CONSEGNA=None)
        self.assertNotEqual(codice, 0)
        self.assertEqual(os.listdir(os.path.dirname(self.consegna)), [])

    def test_senza_le_chiavi_dell_hub_va_lo_stesso(self):
        for f in ("hub_secrets.json", "flask_secret_key", "rclone.conf"):
            os.unlink(os.path.join(self.hub, "dati", f))
        hub.scrivi(os.path.join(self.hub, "dati", "hub_secrets.json"), "non e' json")
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        self.assertIn("env-senza-segreti.txt", self.apri()[1])

    def test_la_scheda(self):
        (a,) = [a for a in hub.scheda()["azioni"] if a["id"] == "diagnosi"]
        self.assertEqual(a["file"], "azioni/diagnosi.sh")
        self.assertEqual(a["consegna"]["nome"], "icaro-diagnosi-*.tgz")
        self.assertIn('"icaro-setup.sh diagnosi"', a["descrizione"])
        self.assertIn("senza password né chiavi", a["descrizione"])
        self.assertIn("Non cambia nulla", a["descrizione"])
        for chiave in ("chiede", "conferma", "collaudo", "ogni_notte"):
            self.assertNotIn(chiave, a)
        self.assertTrue(os.access(AZIONE, os.X_OK))


if __name__ == "__main__":
    unittest.main()
