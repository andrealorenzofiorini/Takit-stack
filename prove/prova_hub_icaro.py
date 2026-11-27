"""Prove del modulo dell'Hub di ICARO: la scheda, il file dei servizi, la preparazione con un repository finto
(scaricato davvero con git), un Docker finto e un Authentik finto, i controlli con un Hub finto, il backup."""
import hashlib
import http.server
import json
import os
import subprocess
import sys
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402
import finto_authentik  # noqa: E402
import impianto as lib  # noqa: E402

MODULO = os.path.join(RADICE, "moduli", "hub-icaro")
COMPOSE_DI_ICARO = "services:\n  api:\n    build: .\n"       # il compose.takit.yml del repository finto


def lancia(*comando, cwd=None):
    r = subprocess.run(list(comando), cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def scrivi(percorso, testo):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo)


def scheda():
    with open(os.path.join(MODULO, "modulo.json"), encoding="utf-8") as f:
        return json.load(f)


def servizi_senza_commenti():
    with open(os.path.join(MODULO, "servizi", "compose.yaml"), encoding="utf-8") as f:
        return "\n".join(r for r in f.read().split("\n") if not r.strip().startswith("#"))


class Scheda(unittest.TestCase):
    def test_e_un_modulo_aggiuntivo_del_server_centrale_e_le_schede_stanno_insieme(self):
        s = controlla.carica(RADICE)
        self.assertEqual(s.errori, [])
        with open(os.path.join(RADICE, "profili", "centrale.json"), encoding="utf-8") as f:
            profilo = json.load(f)
        self.assertIn("hub-icaro", profilo["moduli"])
        self.assertIn("hub-icaro", profilo["aggiuntivi"])

    def test_dice_di_chi_e_il_codice_e_che_la_licenza_va_verificata(self):
        origine = scheda()["origine"]
        self.assertEqual((origine["indirizzo"], origine["licenza"], origine["uso"]),
                         ("https://github.com/drmauro82/icaro", "da verificare", "sorgente-ufficiale"))
        # nel repository dello stack non c'e' codice di ICARO: solo i file scritti qui
        presenti = sorted(os.path.relpath(os.path.join(c, f), MODULO) for c, _, ff in os.walk(MODULO) for f in ff)
        self.assertEqual(presenti, sorted(["azioni/controlla.sh", "copie/esporta-db.sh", "copie/rimetti-db.sh", "modulo.json",
                                           "servizi/comune.sh", "servizi/compose.yaml", "servizi/dopo.sh", "servizi/github-chiavi.txt",
                                           "servizi/prepara.sh", "servizi/servizi-conosciuti.txt"]))

    def test_la_pagina_e_pubblica_perche_il_login_lo_fa_l_hub_e_le_app_devono_raggiungerlo(self):
        (indirizzo,) = scheda()["indirizzi"]
        self.assertEqual((indirizzo["valore"], indirizzo["accesso"], indirizzo["porta_locale"]), ("icaro", "pubblico", 19520))
        self.assertEqual(scheda()["controllo"], {"tipo": "http", "bersaglio": "stato dell'Hub di ICARO", "porta": 19520,
                                                  "percorso": "/api/health"})

    def test_dalla_console_si_aprono_icaro_e_la_sua_gestione(self):
        sys.path.insert(0, os.path.join(RADICE, "console"))
        import takit_console as c
        base = finto.cartella_temporanea(self)
        scrivi(os.path.join(base, "impianto.json"), json.dumps({"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org",
               "radice": RADICE, "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
               "dati": os.path.join(base, "dati")}))
        imp = lib.leggi_impianto(os.path.join(base, "impianto.json"))
        self.assertEqual(c._apri(imp, scheda()), {"nome": "Apri ICARO", "url": "https://icaro.lab.esempio.org/", "altre": [
            {"nome": "Apri la gestione di ICARO", "url": "https://icaro.lab.esempio.org/hub-admin.html"}]})

    def test_gli_altri_pulsanti_apri_scritti_male_non_passano(self):
        def errori(altre, formato=17, **pagina):
            m = dict(scheda(), formato=formato)
            m["pagina"] = dict({"nome": "Apri", "sottodominio": "icaro", "altre": altre}, **pagina)
            return [e for e in controlla.controlla_pagina("x", m) if "altre" in e]
        buona = [{"nome": "Gestione", "percorso": "/hub-admin.html"}]
        self.assertEqual(errori(buona), [])
        self.assertTrue(any("formato 17" in e for e in errori(buona, formato=16)))
        for cattive in ([], "x", [{}], [{"nome": "G"}], [{"nome": "G", "percorso": "gestione"}], [{"nome": "G", "percorso": "/"}],
                        [{"nome": "G", "percorso": "//altro.example/x"}], [{"nome": "G", "percorso": "/a/../b"}],
                        [{"nome": "G", "percorso": "/a b"}], [{"nome": "", "percorso": "/a"}], [{"nome": "G", "percorso": "/a", "url": "x"}],
                        buona * 2, [{"nome": "G", "percorso": f"/p{i}"} for i in range(5)], [{"nome": "G", "percorso": "/a\"onclick"}]):
            self.assertTrue(errori(cattive), cattive)

    def test_nei_backup_entrano_dati_e_database_non_carte_e_meteo(self):
        dati = {d["nome"]: d for d in scheda()["dati"]}
        self.assertEqual(sorted(dati), ["database", "dati"])
        self.assertEqual(dati["dati"]["percorso"], "dati")
        self.assertEqual((dati["database"]["esporta"], dati["database"]["rimetti"]), ("copie/esporta-db.sh", "copie/rimetti-db.sh"))
        with open(os.path.join(MODULO, "servizi", "comune.sh"), encoding="utf-8") as f:
            comune = f.read()
        for tabelle in ("osm_*", "dem_rasters", "overpass_cache"):
            self.assertIn(f"--exclude-table-data='{tabelle}'", comune)

    def test_all_installazione_chiede_versione_e_ruolo(self):
        self.assertEqual([c["id"] for c in scheda()["servizi"]["chiede"]], ["versione", "ruolo"])

    def test_la_chiave_di_github_e_quella_pubblicata_da_github(self):
        with open(os.path.join(MODULO, "servizi", "github-chiavi.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read().strip(),
                             "github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl")


class FileDeiServizi(unittest.TestCase):
    def test_apre_una_porta_sola_e_solo_su_questo_server(self):
        testo = servizi_senza_commenti()
        self.assertEqual(testo.count("ports:"), 1)
        self.assertIn('- "127.0.0.1:19520:80"', testo)

    def test_le_immagini_di_icaro_hanno_il_nome_dello_stack_e_non_si_cercano_fuori(self):
        testo = servizi_senza_commenti()
        for nome in ("api", "worker", "edge"):
            self.assertEqual(testo.count(f"image: takit/hub-icaro-{nome}:corrente"), 1)
        self.assertEqual(testo.count("pull_policy: never"), 3)

    def test_niente_di_quello_che_lo_stack_ha_deciso_di_non_dare(self):
        testo = servizi_senza_commenti()
        for vietato in ("ICARO_ADMIN_", "ICARO_TAK_TLS", "ICARO_WEKEO", "privileged", "network_mode", "docker.sock", "raspberry"):
            self.assertNotIn(vietato, testo)
        self.assertIn('ICARO_ALLOW_REGISTER: "0"', testo)
        self.assertIn("ICARO_DB_PASSWORD: ${HUB_ICARO_DB_PASSWORD:?}", testo)
        self.assertIn("/hub-icaro/tak-vuota:/home/pi/icaro-server/data/tak-tls:ro", testo)

    def test_ogni_contenitore_ha_un_limite_di_memoria_e_nessun_privilegio_in_piu(self):
        testo = servizi_senza_commenti()
        self.assertEqual(testo.count("mem_limit:"), 4)
        self.assertEqual(testo.count("no-new-privileges:true"), 4)
        self.assertEqual(testo.count('user: "1000:1000"'), 2)       # programma e lavoratore

    def test_il_login_arriva_da_un_file_che_puo_non_esserci_ancora(self):
        testo = servizi_senza_commenti()
        self.assertIn("- path: ${TAKIT_DATI:?}/hub-icaro/login.env\n        required: false", testo)

    def test_le_pagine_di_icaro_trovano_il_programma_con_il_nome_che_si_aspettano(self):
        self.assertIn("aliases:\n          - api", servizi_senza_commenti())      # nginx-edge.conf di ICARO chiama "api:5000"


class Preparazione(unittest.TestCase):
    """servizi/prepara.sh con un repository finto di ICARO, un Docker finto e un Authentik finto."""

    def setUp(self):
        self.ak = finto_authentik.Authentik()
        self.addCleanup(self.ak.chiudi)
        base = self.base = finto.cartella_temporanea(self)
        self.progetto = os.path.join(base, "progetto")
        os.makedirs(self.progetto)
        self.git("init", "-q", "-b", "main")
        self.codice = self.versione("9.9.1")
        self.conosciuti = os.path.join(base, "conosciuti.txt")
        scrivi(self.conosciuti, hashlib.sha256(COMPOSE_DI_ICARO.encode()).hexdigest() + "\n")
        self.file = os.path.join(base, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
             "dati": os.path.join(base, "dati"), "copie": {"cartella": os.path.join(base, "copie")}}
        scrivi(self.file, json.dumps(d))
        scrivi(d["segreti"], f"IDENTITA_TOKEN_GESTIONE={finto_authentik.TOKEN}\nHUB_ICARO_DB_PASSWORD=segreto-del-database\n")
        os.chmod(d["segreti"], 0o600)
        lib.scrivi_json(os.path.join(d["lavoro"], "installati.json"),
                        {m: {"quando": 1, "acceso": True} for m in ("ingresso", "identita", "nucleo-tak", "portale")})
        scrivi(os.path.join(d["dati"], "portale", "dati", "settings.json"), json.dumps({"PORTAL_AUTH_REQUIRED_GROUP": "authentik Admins"}))
        self.dati, self.segreti = d["dati"], d["segreti"]
        self.hub = os.path.join(self.dati, "hub-icaro")
        self.registro = os.path.join(base, "docker.txt")
        self.docker = os.path.join(base, "docker")
        scrivi(self.docker, f"""#!/bin/bash
echo "$*" >> {self.registro}
case "$1 $2" in
  "image inspect") grep -qx "$3" {base}/immagini 2>/dev/null; exit $? ;;
  "buildx version") [ ! -f {base}/senza-buildx ]; exit $? ;;
  "build "*) [ -f {base}/costruzione-rotta ] && {{ echo "pip ERRORE rete"; exit 1; }}
             for ((i=1; i<=$#; i++)); do [ "${{!i}}" = "-t" ] && {{ j=$((i+1)); echo "${{!j}}" >> {base}/immagini; }}; done ;;
  "tag "*) echo "$3" >> {base}/immagini ;;
  "inspect -f") [ -f {base}/acceso ] && echo true || echo false ;;
  "exec takit-hub-icaro-db-1") [ -f {base}/database-rotto ] && exit 1; echo "-- copia del database: $*" ;;
esac
exit 0
""")
        os.chmod(self.docker, 0o755)
        self.risposte = {"TAKIT_RISPOSTA_VERSIONE": "9.9.1", "TAKIT_RISPOSTA_RUOLO": "user"}
        # dove ssh-keygen non c'e' (un banco di prova ridotto) ne fa le veci uno finto, che scrive i due file
        self.attrezzi = os.path.join(base, "attrezzi")
        os.makedirs(self.attrezzi)
        import shutil
        if not shutil.which("ssh-keygen"):
            scrivi(os.path.join(self.attrezzi, "ssh-keygen"), """#!/bin/bash
while [ $# -gt 0 ]; do [ "$1" = "-f" ] && f=$2; shift; done
printf -- '-----BEGIN OPENSSH PRIVATE KEY-----\nparte-privata-finta\n-----END OPENSSH PRIVATE KEY-----\n' > "$f"
chmod 600 "$f"
echo "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFintaFintaFintaFintaFintaFintaFintaFintaFinta prova" > "$f.pub"
""")
            os.chmod(os.path.join(self.attrezzi, "ssh-keygen"), 0o755)

    def git(self, *argomenti):
        return lancia("git", "-c", "user.name=Prova", "-c", "user.email=prova@esempio.org", "-c", "commit.gpgsign=false",
                      "-c", "tag.gpgsign=false", *argomenti, cwd=self.progetto).strip()

    def versione(self, numero, compose=COMPOSE_DI_ICARO, scritta=None, senza=()):
        """Una versione etichettata del repository finto. Restituisce il suo codice."""
        for nome, testo in (("VERSION", (scritta or numero) + "\n"), ("icaro-app-hems.py", "print('hub')\n"),
                            ("deploy/docker/Dockerfile.api", "FROM debian:bookworm-slim AS api\nFROM api AS worker\n"),
                            ("deploy/docker/Dockerfile.edge", "FROM nginx:1.27-alpine\n"),
                            ("deploy/docker/compose.takit.yml", compose)):
            percorso = os.path.join(self.progetto, nome)
            if nome in senza:
                if os.path.exists(percorso):
                    os.unlink(percorso)
                continue
            scrivi(percorso, testo)
        scrivi(os.path.join(self.progetto, "nota.txt"), numero)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", f"versione {numero}")
        self.git("tag", "-f", f"v{numero}")
        return self.git("rev-parse", "HEAD")

    def prepara(self, **in_piu):
        ambiente = {"PATH": self.attrezzi + os.pathsep + os.environ["PATH"], "HOME": self.base, "TAKIT_DATI": self.dati, "TAKIT_SEGRETI": self.segreti,
                    "TAKIT_DOMINIO": "lab.esempio.org", "TAKIT_IMPIANTO": self.file, "TAKIT_RADICE": RADICE,
                    "TAKIT_DOCKER": self.docker, "TAKIT_HUB_ICARO_PROGETTO": self.progetto,
                    "TAKIT_HUB_ICARO_CONOSCIUTI": self.conosciuti, "TAKIT_PROVA_SENZA_CHOWN": "1",
                    "TAKIT_PROVA_AUTHENTIK": f"127.0.0.1:{self.ak.porta}", "TAKIT_PROVA_SENZA_INTERNET": "1"}
        ambiente.update(self.risposte)
        ambiente.update(in_piu)
        r = subprocess.run(["bash", os.path.join(MODULO, "servizi", "prepara.sh")], capture_output=True, text=True, env=ambiente)
        return r.returncode, r.stdout + r.stderr

    def docker_ha_fatto(self):
        try:
            with open(self.registro, encoding="utf-8") as f:
                return f.read().split("\n")
        except FileNotFoundError:
            return []

    def login_env(self):
        with open(os.path.join(self.hub, "login.env"), encoding="utf-8") as f:
            return dict(r.split("=", 1) for r in f.read().split("\n") if r)

    def test_la_prima_volta_scarica_costruisce_prepara_le_cartelle_e_collega_il_login(self):
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        for atteso in ("creata la chiave di questo server", "versione 9.9.1 scaricata (codice " + self.codice[:12],
                       "fatto come questo stack lo conosce", "api, versione 9.9.1: costruita", "worker, versione 9.9.1: costruita",
                       "edge, versione 9.9.1: costruita", "cartelle pronte", "La cartella delle carte e' vuota",
                       "l'Hub entra nel login di questo server come https://icaro.lab.esempio.org"):
            self.assertIn(atteso, testo)
        # la chiave: privata solo per l'amministratore, e non finisce sullo schermo
        chiave = os.path.join(self.hub, "chiave", "id_ed25519")
        self.assertEqual(os.stat(chiave).st_mode & 0o777, 0o600)
        with open(chiave, encoding="utf-8") as f:
            self.assertNotIn(f.read().split("\n")[1], testo)
        # il codice sta sul server senza la cartella di git, con il suo codice annotato
        self.assertTrue(os.path.isfile(os.path.join(self.hub, "sorgente", "9.9.1", "icaro-app-hems.py")))
        self.assertFalse(os.path.exists(os.path.join(self.hub, "sorgente", "9.9.1", ".git")))
        with open(os.path.join(self.hub, "sorgente", "9.9.1.commit")) as f:
            self.assertEqual(f.read().strip(), self.codice)
        # tre costruzioni, con il file e il bersaglio giusti, la versione passata a ICARO, poi "corrente"
        costruzioni = [r for r in self.docker_ha_fatto() if r.startswith("build ")]
        self.assertEqual(len(costruzioni), 3)
        self.assertIn("Dockerfile.api --target api --build-arg ICARO_VERSION=9.9.1", costruzioni[0])
        self.assertIn("Dockerfile.api --target worker --build-arg ICARO_VERSION=9.9.1", costruzioni[1])
        self.assertIn("Dockerfile.edge --build-arg ICARO_VERSION=9.9.1", costruzioni[2])
        self.assertIn(f"org.takit.codice={self.codice}", costruzioni[0])
        for nome in ("api", "worker", "edge"):
            self.assertIn(f"tag takit/hub-icaro-{nome}:9.9.1 takit/hub-icaro-{nome}:corrente", self.docker_ha_fatto())
        # le cartelle che il file dei servizi monta ci sono tutte
        for c in ("database", "dati", "tak-vuota", "carte/icaro-tiles", "carte/dem_data", "carte/www", "cache/icaro-meteo/grib-tmp",
                  "cache/www-meteo/gfs", "cache/www-meteo/openmeteo", "cache/www-meteo/snow"):
            self.assertTrue(os.path.isdir(os.path.join(self.hub, c)), c)
        self.assertEqual(os.listdir(os.path.join(self.hub, "tak-vuota")), [])        # nessun certificato condiviso
        # il login: creato in Authentik con l'indirizzo di questo server, e i codici in un file per il solo amministratore
        (prov,) = self.ak.stato["provider"].values()
        self.assertEqual(prov["redirect_uris"], [{"matching_mode": "strict", "url": "https://icaro.lab.esempio.org/api/auth/oidc/callback"}])
        env = self.login_env()
        self.assertEqual(os.stat(os.path.join(self.hub, "login.env")).st_mode & 0o777, 0o600)
        self.assertEqual(env["ICARO_OIDC_ISSUER"], "https://authentik.lab.esempio.org/application/o/icaro/")
        self.assertEqual((env["ICARO_OIDC_CLIENT_ID"], env["ICARO_OIDC_CLIENT_SECRET"]), (prov["client_id"], prov["client_secret"]))
        self.assertEqual(env["ICARO_OIDC_REDIRECT_URI"], "https://icaro.lab.esempio.org/api/auth/oidc/callback")
        self.assertEqual(env["ICARO_OIDC_DEFAULT_ROLE"], "user")
        self.assertTrue(env["ICARO_OIDC_GROUP_ROLES"].startswith("authentik Admins:admin,"))     # senza virgolette
        self.assertEqual(sorted(k for k in env if not k.startswith("ICARO_OIDC_")), [])
        self.assertNotIn(prov["client_secret"], testo)
        self.assertEqual(lib.leggi_impianto(self.file).icaro, {"hub": "https://icaro.lab.esempio.org", "ruolo": "user"})
        self.assertEqual([f for f in os.listdir(self.hub) if f.startswith(".codici")], [])      # niente codici lasciati in giro

    def test_la_seconda_volta_non_rifa_niente(self):
        self.assertEqual(self.prepara()[0], 0)
        prima = self.login_env()
        open(self.registro, "w").close()
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        for atteso in ("la chiave di questo server c'e' gia'", "versione 9.9.1: gia' scaricata", "api, versione 9.9.1: gia' costruita",
                       "collegamento con il login gia' a posto"):
            self.assertIn(atteso, testo)
        self.assertEqual([r for r in self.docker_ha_fatto() if r.startswith("build ")], [])
        self.assertEqual(self.login_env(), prima)

    def test_senza_permesso_su_github_dice_come_dare_la_chiave(self):
        codice, testo = self.prepara(TAKIT_HUB_ICARO_PROGETTO="git@127.0.0.1:nessuno/niente.git",
                                     GIT_SSH="/bin/false")
        self.assertEqual(codice, 1)
        self.assertNotIn("costruita", testo)
        with open(os.path.join(self.hub, "chiave", "id_ed25519.pub"), encoding="utf-8") as f:
            pubblica = " ".join(f.read().split()[:2])
        self.assertTrue(pubblica.startswith("ssh-ed25519 "))
        if "GitHub non lascia leggere" in testo:
            self.assertIn(pubblica, testo)
            self.assertIn("Deploy keys", testo)
            self.assertIn("SENZA \"Allow write", testo)
        else:      # su una macchina senza ssh il messaggio e' quello generico: resta un errore chiaro
            self.assertIn("ERRORE: non riesco a scaricare la versione 9.9.1 di ICARO", testo)

    def test_una_versione_che_non_c_e_o_scritta_male(self):
        self.risposte["TAKIT_RISPOSTA_VERSIONE"] = "9.9.7"
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("non c'e' la versione 9.9.7 (etichetta v9.9.7)", testo)
        for scritta in ("", "ultima", "9.9", "9.9.1; rm -rf /", "../9.9.1"):
            self.risposte["TAKIT_RISPOSTA_VERSIONE"] = scritta
            codice, testo = self.prepara()
            self.assertEqual(codice, 1, scritta)
            self.assertIn("va scritta come tre numeri", testo)
        self.risposte["TAKIT_RISPOSTA_VERSIONE"] = "v9.9.1"          # la v davanti si perdona
        self.assertEqual(self.prepara()[0], 0)

    def test_un_etichetta_spostata_non_si_installa(self):
        self.assertEqual(self.prepara()[0], 0)
        import shutil
        shutil.rmtree(os.path.join(self.hub, "sorgente", "9.9.1"))
        self.versione("9.9.1")                    # stessa etichetta, altro codice
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("non e' quello scaricato la prima volta", testo)
        self.assertIn("qualcuno ha spostato l'etichetta v9.9.1", testo)

    def test_un_pacchetto_fatto_in_un_altro_modo_non_si_installa(self):
        self.versione("9.9.2", compose=COMPOSE_DI_ICARO + "  nuovo:\n    image: altro\n")
        self.risposte["TAKIT_RISPOSTA_VERSIONE"] = "9.9.2"
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("prima va aggiornato lo stack", testo)
        self.assertRegex(testo, r"compose\.takit\.yml [0-9a-f]{64}")
        self.assertEqual([r for r in self.docker_ha_fatto() if r.startswith("build ")], [])

    def test_una_versione_senza_il_pacchetto_per_il_server_non_si_installa(self):
        self.versione("9.9.3", senza=("deploy/docker/compose.takit.yml",))
        self.risposte["TAKIT_RISPOSTA_VERSIONE"] = "9.9.3"
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("manca deploy/docker/compose.takit.yml", testo)

    def test_la_versione_scritta_dentro_diversa_e_un_avviso_e_non_blocca(self):
        self.versione("9.9.4", scritta="9.9.4-dev")
        self.risposte["TAKIT_RISPOSTA_VERSIONE"] = "9.9.4"
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        self.assertIn('la versione scritta e\' "9.9.4-dev", non 9.9.4', testo)

    def test_una_costruzione_che_non_riesce_lascia_tutto_com_era(self):
        open(os.path.join(self.base, "costruzione-rotta"), "w").close()
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("la costruzione di api non e' riuscita", testo)
        self.assertIn("pip ERRORE rete", testo)
        self.assertFalse(os.path.exists(os.path.join(self.hub, "login.env")))
        self.assertFalse(os.path.exists(os.path.join(self.hub, "versione-in-uso")))
        self.assertEqual([r for r in self.docker_ha_fatto() if r.startswith("tag ")], [])

    def test_passando_a_una_versione_nuova_mette_da_parte_il_database_senza_le_carte(self):
        self.assertEqual(self.prepara()[0], 0)
        self.versione("9.9.5")
        self.risposte["TAKIT_RISPOSTA_VERSIONE"] = "9.9.5"
        open(os.path.join(self.base, "acceso"), "w").close()
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        self.assertIn("database della versione 9.9.1 messo da parte", testo)
        copie = os.listdir(os.path.join(self.hub, "prima-di-aggiornare"))
        self.assertEqual(len(copie), 1)
        self.assertRegex(copie[0], r"^icaro-9\.9\.1-\d{8}-\d{6}\.sql\.gz$")
        (esportazione,) = [r for r in self.docker_ha_fatto() if r.startswith("exec takit-hub-icaro-db-1 pg_dump")]
        self.assertIn("--exclude-table-data=osm_* --exclude-table-data=dem_rasters --exclude-table-data=overpass_cache icaro_gis", esportazione)
        with open(os.path.join(self.hub, "versione-in-uso")) as f:
            self.assertEqual(f.read().strip(), "9.9.5")
        # se il database non si lascia copiare, la versione non cambia
        self.versione("9.9.6")
        self.risposte["TAKIT_RISPOSTA_VERSIONE"] = "9.9.6"
        open(os.path.join(self.base, "database-rotto"), "w").close()
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("non cambio versione", testo)
        with open(os.path.join(self.hub, "versione-in-uso")) as f:
            self.assertEqual(f.read().strip(), "9.9.5")

    def test_senza_login_o_portale_installati_si_ferma_e_non_lascia_codici(self):
        lib.scrivi_json(os.path.join(self.base, "lavoro", "installati.json"), {"ingresso": {"quando": 1, "acceso": True}})
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("non riesco a collegare l'Hub al login unico", testo)
        self.assertIn("prima vanno installati", testo.lower().replace("Prima", "prima"))
        self.assertFalse(os.path.exists(os.path.join(self.hub, "login.env")))
        self.assertEqual([f for f in os.listdir(self.hub) if f.startswith(".codici")], [])

    def test_un_ruolo_che_icaro_non_conosce_ferma_tutto(self):
        self.risposte["TAKIT_RISPOSTA_RUOLO"] = "capo"
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("il ruolo degli utenti deve essere uno tra", testo.lower())


class HubFinto(http.server.BaseHTTPRequestHandler):
    salute = {"ok": True, "version": "9.9.1"}
    login = {"enabled": True, "issuer": "https://authentik.lab.esempio.org/application/o/icaro/"}

    def log_message(self, *a):
        pass

    def do_GET(self):
        corpo = {"/api/health": self.salute, "/api/auth/oidc/status": self.login}.get(self.path)
        dati = json.dumps(corpo).encode() if corpo is not None else b"{}"
        self.send_response(200 if corpo is not None else 404)
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)


class Controlli(unittest.TestCase):
    """Il pulsante dei controlli e il passo dopo l'accensione, con un Hub finto."""

    def setUp(self):
        base = self.base = finto.cartella_temporanea(self)
        self.Hub = type("Hub", (HubFinto,), {"salute": dict(HubFinto.salute), "login": dict(HubFinto.login)})
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.Hub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.dati = os.path.join(base, "dati")
        hub = os.path.join(self.dati, "hub-icaro")
        scrivi(os.path.join(hub, "login.env"), "ICARO_OIDC_ISSUER=https://authentik.lab.esempio.org/application/o/icaro/\n"
                                               "ICARO_OIDC_CLIENT_SECRET=segreto-del-login\n")
        scrivi(os.path.join(hub, "versione-in-uso"), "9.9.1\n")
        os.makedirs(os.path.join(hub, "carte", "icaro-tiles"))
        scrivi(os.path.join(base, "segreti.env"), "HUB_ICARO_DB_PASSWORD=segreto-del-database\n")
        self.docker = os.path.join(base, "docker")
        scrivi(self.docker, f"""#!/bin/bash
case "$1 $2" in
  "inspect -f") [ -f {base}/spento-$4 ] && echo false || echo true ;;
  "logs "*) echo "riga del registro con segreto-del-database e segreto-del-login" ;;
esac
exit 0
""")
        os.chmod(self.docker, 0o755)

    def lancia(self, file):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.dati, "TAKIT_SEGRETI": os.path.join(self.base, "segreti.env"),
                    "TAKIT_DOMINIO": "lab.esempio.org", "TAKIT_DOCKER": self.docker,
                    "TAKIT_PORTA_HUB_ICARO": str(self.server.server_address[1]), "TAKIT_ATTESA_HUB": "2", "TAKIT_PAUSA_HUB": "0"}
        r = subprocess.run(["bash", os.path.join(MODULO, file)], capture_output=True, text=True, env=ambiente)
        return r.returncode, r.stdout + r.stderr

    def test_tutto_a_posto(self):
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 0, testo)
        for atteso in ("✔ risponde (versione 9.9.1)", "✔ usa il login di questo server", "✔ database: acceso",
                       "✔ lavoratore (meteo, radar, vento): acceso", "la cartella delle carte e' vuota",
                       "✔ L'Hub di ICARO funziona e usa il login di questo server."):
            self.assertIn(atteso, testo)
        codice, testo = self.lancia("servizi/dopo.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn("ICARO si apre da https://icaro.lab.esempio.org", testo)

    def test_un_hub_che_usa_un_altro_login_o_nessuno(self):
        self.Hub.login = {"enabled": True, "issuer": "https://authentik.altro.example/application/o/icaro/"}
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 1)
        self.assertIn("non usa il login di questo server (ALTRO https://authentik.altro.example/application/o/icaro)", testo)
        self.Hub.login = {"enabled": False, "issuer": None}
        codice, testo = self.lancia("servizi/dopo.sh")
        self.assertEqual(codice, 1)
        self.assertIn("non usa il login di questo server (SPENTO)", testo)

    def test_il_lavoratore_spento_si_vede(self):
        open(os.path.join(self.base, "spento-takit-hub-icaro-lavoratore-1"), "w").close()
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: lavoratore (meteo, radar, vento): non e' acceso.", testo)

    def test_un_hub_che_dice_di_non_stare_bene_o_che_non_risponde(self):
        self.Hub.salute = {"ok": False, "version": "9.9.1"}
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 1)
        self.assertIn("dice di non essere a posto", testo)
        self.server.shutdown()
        self.server.server_close()
        codice, testo = self.lancia("servizi/dopo.sh")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: l'Hub di ICARO non risponde", testo)
        # i registri mostrati non portano segreti
        self.assertNotIn("segreto-del-database", testo)
        self.assertNotIn("segreto-del-login", testo)
        self.assertIn("•••", testo)

    def test_una_versione_diversa_da_quella_installata_e_un_avviso(self):
        self.Hub.salute = {"ok": True, "version": "9.9.0"}
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn("lo stack ha installato la 9.9.1, l'Hub dice di essere la 9.9.0", testo)


class Backup(unittest.TestCase):
    def test_esporta_senza_le_carte_e_si_ferma_se_il_database_non_risponde(self):
        base = finto.cartella_temporanea(self)
        docker = os.path.join(base, "docker")
        scrivi(docker, f"""#!/bin/bash
[ -f {base}/rotto ] && exit 1
echo "-- $*"
""")
        os.chmod(docker, 0o755)
        scrivi(os.path.join(base, "segreti.env"), "HUB_ICARO_DB_PASSWORD=x\n")
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_COPIA_CARTELLA": base, "TAKIT_DOCKER": docker, "TAKIT_DATI": base,
                    "TAKIT_SEGRETI": os.path.join(base, "segreti.env")}
        r = subprocess.run(["bash", os.path.join(MODULO, "copie", "esporta-db.sh")], capture_output=True, text=True, env=ambiente)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(base, "icaro.sql")) as f:
            self.assertEqual(f.read().strip(), "-- exec takit-hub-icaro-db-1 pg_dump -U icaro_user --exclude-table-data=osm_* "
                                               "--exclude-table-data=dem_rasters --exclude-table-data=overpass_cache icaro_gis")
        open(os.path.join(base, "rotto"), "w").close()
        r = subprocess.run(["bash", os.path.join(MODULO, "copie", "esporta-db.sh")], capture_output=True, text=True, env=ambiente)
        self.assertEqual(r.returncode, 1)
        self.assertFalse(os.path.exists(os.path.join(base, "icaro.sql")))


if __name__ == "__main__":
    unittest.main()
