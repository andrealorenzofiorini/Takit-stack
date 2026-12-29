"""Prove del modulo dell'Hub di ICARO: la scheda, il file dei servizi, la preparazione con un registro di immagini
finto (dentro un Docker finto) e un Authentik finto, i pulsanti dell'accesso e delle versioni con un GitHub e un
registro finti, i controlli con un Hub finto, il backup."""
import base64
import http.server
import json
import os
import subprocess
import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
sys.path.insert(0, os.path.join(RADICE, "console"))
import takit_console as c_  # noqa: E402
import finto  # noqa: E402
import finto_authentik  # noqa: E402
import impianto as lib  # noqa: E402

MODULO = os.path.join(RADICE, "moduli", "hub-icaro")
REGISTRO = "ghcr.io/drmauro82"
TOKEN = "ghp_" + "T0kenDiProva" * 3            # 40 caratteri, come un token classic vero
UTENTE = "mario-prova"


def scrivi(percorso, testo):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo)


def leggi(percorso):
    with open(percorso, encoding="utf-8") as f:
        return f.read()


def scheda():
    with open(os.path.join(MODULO, "modulo.json"), encoding="utf-8") as f:
        return json.load(f)


def servizi_senza_commenti():
    with open(os.path.join(MODULO, "servizi", "compose.yaml"), encoding="utf-8") as f:
        return "\n".join(r for r in f.read().split("\n") if not r.strip().startswith("#"))


def impronta(nome, versione, variante=""):
    import hashlib
    return "sha256:" + hashlib.sha256(f"{nome}-{versione}{variante}".encode()).hexdigest()


class Scheda(unittest.TestCase):
    def test_e_un_modulo_aggiuntivo_del_server_centrale_e_le_schede_stanno_insieme(self):
        s = controlla.carica(RADICE)
        self.assertEqual(s.errori, [])
        with open(os.path.join(RADICE, "profili", "centrale.json"), encoding="utf-8") as f:
            profilo = json.load(f)
        self.assertIn("hub-icaro", profilo["moduli"])
        self.assertIn("hub-icaro", profilo["aggiuntivi"])

    def test_dice_di_chi_e_icaro_e_che_si_usa_con_un_permesso(self):
        origine = scheda()["origine"]
        self.assertEqual((origine["indirizzo"], origine["licenza"], origine["uso"]),
                         ("https://github.com/drmauro82/icaro", "proprietaria, con permesso d'uso scritto", "immagine-ufficiale"))
        # nel repository dello stack non c'e' niente di ICARO: solo i file scritti qui (icaro.py e' il collegamento
        # al login, scritto per lo stack: fino alla 2.5.0 stava nel modulo "ICARO")
        presenti = sorted(os.path.relpath(os.path.join(c, f), MODULO) for c, _, ff in os.walk(MODULO) for f in ff
                          if "__pycache__" not in c)
        self.assertEqual(presenti, sorted(["azioni/accesso.sh", "azioni/certificato-tak.sh", "azioni/controlla.sh",
                                           "azioni/diagnosi.sh", "azioni/versioni.sh", "copie/esporta-db.sh",
                                           "copie/rimetti-db.sh", "modulo.json", "prova/compose.yaml", "prova/domande.py",
                                           "prova/immagini.py", "prova/prova-versione.sh", "servizi/comune.sh",
                                           "servizi/compose.yaml", "servizi/dopo.sh", "servizi/icaro.py", "servizi/prepara.sh",
                                           "servizi/registro.py", "servizi/togli.sh", "servizi/versioni-provate.txt"]))

    def test_la_pagina_e_pubblica_perche_il_login_lo_fa_l_hub_e_le_app_devono_raggiungerlo(self):
        (indirizzo,) = scheda()["indirizzi"]
        self.assertEqual((indirizzo["valore"], indirizzo["accesso"], indirizzo["porta_locale"]), ("icaro", "pubblico", 19540))
        self.assertEqual(scheda()["controllo"], {"tipo": "http", "bersaglio": "stato dell'Hub di ICARO", "porta": 19540,
                                                  "percorso": "/api/health"})

    def test_nessun_altro_modulo_usa_la_stessa_porta(self):
        s = controlla.carica(RADICE)
        porte = {}
        for mid, m in s.moduli.items():
            for i in m.get("indirizzi", []):
                if i.get("porta_locale"):
                    porte.setdefault(i["porta_locale"], []).append(mid)
        self.assertEqual(porte[19540], ["hub-icaro"])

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
        def errori(altre, formato=18, **pagina):
            m = dict(scheda(), formato=formato)
            m["pagina"] = dict({"nome": "Apri", "sottodominio": "icaro", "altre": altre}, **pagina)
            return [e for e in controlla.controlla_pagina("x", m) if "altre" in e]
        buona = [{"nome": "Gestione", "percorso": "/hub-admin.html"}]
        self.assertEqual(errori(buona), [])
        self.assertTrue(any("formato 18" in e for e in errori(buona, formato=17)))
        for cattive in ([], "x", [{}], [{"nome": "G"}], [{"nome": "G", "percorso": "gestione"}], [{"nome": "G", "percorso": "/"}],
                        [{"nome": "G", "percorso": "//altro.example/x"}], [{"nome": "G", "percorso": "/a/../b"}],
                        [{"nome": "G", "percorso": "/a b"}], [{"nome": "", "percorso": "/a"}], [{"nome": "G", "percorso": "/a", "url": "x"}],
                        buona * 2, [{"nome": "G", "percorso": f"/p{i}"} for i in range(5)], [{"nome": "G", "percorso": "/a\"onclick"}]):
            self.assertTrue(errori(cattive), cattive)

    def test_nei_backup_entrano_dati_e_database_non_carte_meteo_e_osm(self):
        dati = {d["nome"]: d for d in scheda()["dati"]}
        self.assertEqual(sorted(dati), ["database", "dati"])
        self.assertEqual(dati["dati"]["percorso"], "dati")
        self.assertEqual((dati["database"]["esporta"], dati["database"]["rimetti"]), ("copie/esporta-db.sh", "copie/rimetti-db.sh"))
        comune = leggi(os.path.join(MODULO, "servizi", "comune.sh"))
        # le stesse tabelle che ICARO lascia fuori dal suo backup di ogni giorno: l'altimetria (dem_rasters) resta dentro
        self.assertIn("FUORI_DAL_BACKUP=(--exclude-table-data='osm_*' --exclude-table-data='overpass_cache')", comune)
        self.assertNotIn("dem_rasters", comune)

    def test_all_installazione_chiede_il_contatto_della_privacy_e_il_ruolo_non_la_versione(self):
        # (revisione del 9/12/2026) la versione la sceglie il motore, come per gli altri moduli con una versione; il
        # contatto serve perche' senza ICARO mette nella pagina della privacy l'indirizzo del suo autore
        chiede = {c["id"]: c for c in scheda()["servizi"]["chiede"]}
        self.assertEqual(list(chiede), ["contatto", "ruolo"])
        # (13/12/2026) "testo" non accetta la chiocciola: non si riusciva a scrivere l'indirizzo
        self.assertEqual(chiede["contatto"]["tipo"], "email")
        self.assertEqual(c_.difetto_dei_campi(scheda()["servizi"]["chiede"], {"contatto": "info@esempio.org", "ruolo": "user"}), "")
        self.assertIn("deve essere un indirizzo email",
                      c_.difetto_dei_campi(scheda()["servizi"]["chiede"], {"contatto": "info esempio.org", "ruolo": "user"}))
        # prima del formato 18 "email" tra i dati dell'installazione non c'era
        m = dict(scheda(), formato=17)
        m.pop("pagina", None)
        m["versione"] = {"variabile": "HUB_ICARO_VERSIONE", "provata": "0.3.0", "novita": {"github": "esempio/icaro"}}
        m["servizi"] = {k: v for k, v in m["servizi"].items() if k != "togli"}
        self.assertTrue(any("'email' tra i dati dell'installazione c'e' dal formato 18" in e
                            for e in controlla.controlla_modulo("hub-icaro", m, {})))
        self.assertIn("privacy", chiede["contatto"]["nome"].lower())

    def test_la_versione_arriva_dal_registro_con_l_accesso_dell_amministratore(self):
        m = scheda()
        self.assertEqual(m["versione"], {"variabile": "HUB_ICARO_VERSIONE", "provata": "0.3.0", "novita": {
            "registro": "ghcr.io/drmauro82/icaro-hub-api", "accesso": ["HUB_ICARO_REGISTRO_UTENTE", "HUB_ICARO_REGISTRO_TOKEN"]},
            # (13/12/2026) le versioni nuove si verificano da sole, come per il login e i flussi: leggera, poi su una copia,
            # anche di notte con il server libero
            "prova": {"file": "prova/prova-versione.sh", "minuti": 3,
                      "a_fondo": {"memoria_mb": 2048, "minuti": 45, "di_notte": True}}})
        self.assertTrue(set(m["versione"]["novita"]["accesso"]) <= set(m["segreti_forniti"]))
        self.assertTrue(os.access(os.path.join(MODULO, "prova", "prova-versione.sh"), os.X_OK))
        # la versione "provata" della scheda e' tra quelle che il modulo conosce, ed e' la piu' alta
        righe = [r.split()[0] for r in leggi(os.path.join(MODULO, "servizi", "versioni-provate.txt")).split("\n")
                 if r and not r.startswith("#")]
        self.assertEqual(max(righe, key=lambda v: tuple(map(int, v.split(".")))), m["versione"]["provata"])

    def test_l_accesso_alle_immagini_lo_da_l_amministratore_e_il_token_e_una_password(self):
        m = scheda()
        self.assertEqual(m["segreti_forniti"], ["HUB_ICARO_REGISTRO_UTENTE", "HUB_ICARO_REGISTRO_TOKEN"])
        self.assertTrue(set(m["segreti_forniti"]) <= set(m["segreti"]))
        azioni = {a["id"]: a for a in m["azioni"]}
        self.assertEqual([(c["id"], c["tipo"]) for c in azioni["accesso"]["chiede"]], [("utente", "riga"), ("token", "password")])
        self.assertIs(azioni["versioni"]["ogni_notte"], True)
        self.assertNotIn("chiede", azioni["versioni"])

    def test_la_prima_versione_conosciuta_e_la_0_3_0_senza_impronte_e_lo_dice(self):
        testo = leggi(os.path.join(MODULO, "servizi", "versioni-provate.txt"))
        righe = [r for r in testo.split("\n") if r and not r.startswith("#")]
        self.assertEqual(righe, ["0.3.0"])
        # (9/12/2026) "provata con lo stack" non era vero: e' stata letta, non accesa
        self.assertIn("Non ancora accesa su un server", testo)
        self.assertIn("85da868f", testo)


class FileDeiServizi(unittest.TestCase):
    def test_apre_una_porta_sola_e_solo_su_questo_server(self):
        testo = servizi_senza_commenti()
        self.assertEqual(testo.count("ports:"), 1)
        self.assertIn('- "127.0.0.1:19540:80"', testo)

    def test_le_immagini_di_icaro_hanno_il_nome_dello_stack_e_non_si_cercano_fuori(self):
        testo = servizi_senza_commenti()
        for nome in ("api", "worker", "edge"):
            self.assertEqual(testo.count(f"image: takit/hub-icaro-{nome}:corrente"), 1)
        self.assertEqual(testo.count("pull_policy: never"), 3)
        self.assertNotIn("ghcr.io", testo)

    def test_niente_di_quello_che_lo_stack_ha_deciso_di_non_dare(self):
        testo = servizi_senza_commenti()
        # (13/12/2026) il certificato TAK dell'Hub si', ma in tre file (certificato, chiave, autorita') che crea lo stack:
        # niente .p12 con la password, niente indirizzo del TAK Server scritto a mano
        for vietato in ("ICARO_ADMIN_", "ICARO_TAK_TLS_P12", "ICARO_TAK_TLS_PASSWORD", "ICARO_TAK_TLS_DIR", "ICARO_TAK_COT_URL",
                        "ICARO_WEKEO", "ICARO_CONTACT_EMAIL", "privileged", "network_mode", "docker.sock", "raspberry"):
            self.assertNotIn(vietato, testo)
        self.assertIn('ICARO_ALLOW_REGISTER: "0"', testo)
        self.assertIn('ICARO_REVIEW_LOGIN: "0"', testo)
        self.assertIn("ICARO_DB_PASSWORD: ${HUB_ICARO_DB_PASSWORD:?}", testo)
        self.assertIn("/hub-icaro/tak:/home/pi/icaro-server/data/tak-tls:ro", testo)
        self.assertNotIn("tak-vuota", testo)

    def test_il_certificato_tak_dell_hub_sta_nella_cartella_in_sola_lettura(self):
        testo = servizi_senza_commenti()
        for nome, file in (("CERT", "client.pem"), ("KEY", "client.key"), ("CA", "ca.pem")):
            self.assertIn(f"ICARO_TAK_TLS_{nome}: /home/pi/icaro-server/data/tak-tls/{file}\n", testo)
        # quello che l'Hub manda arriva nei canali scelti con il pulsante: nessun gruppo di serie ("CNSAS-Varese")
        self.assertIn('ICARO_TAK_DEST_GROUPS: "off"\n', testo)
        # la copia della prova di versione non si collega al TAK Server: la sua cartella e' vuota e non ha queste voci
        copia = leggi(os.path.join(MODULO, "prova", "compose.yaml"))
        self.assertNotIn("ICARO_TAK_TLS", copia)
        self.assertIn("${TAKIT_PROVA:?}/tak-vuota:/home/pi/icaro-server/data/tak-tls:ro", copia)

    def test_usa_il_tak_server_di_questo_stack(self):
        self.assertIn("ICARO_TAK_HOST: takserver.${TAKIT_DOMINIO:?}", servizi_senza_commenti())
        # e' il nome con cui il TAK Server risponde anche dentro lo stack
        self.assertIn("- takserver.${TAKIT_DOMINIO:?}", leggi(os.path.join(RADICE, "moduli", "nucleo-tak", "servizi", "compose.yaml")))

    def test_le_cartelle_nuove_della_0_3_0(self):
        testo = servizi_senza_commenti()
        self.assertIn("- ${TAKIT_DATI:?}/hub-icaro/backup-icaro:/mnt/nvme/icaro-backups", testo)
        self.assertIn("- ${TAKIT_DATI:?}/hub-icaro/carte/osm-pbf:/mnt/nvme/icaro-osm-pbf", testo)
        self.assertIn("ICARO_EDGE_URL: http://hub-icaro-pagine:80", testo)
        self.assertIn("RCLONE_CONFIG: /home/pi/icaro-server/data/rclone.conf", testo)

    def test_come_il_pacchetto_0_3_2(self):
        """(13/12/2026) Il pacchetto 0.3.2 di ICARO monta carte/maps (OpenFreeMap) e controlla le pagine a edge:80."""
        testo = servizi_senza_commenti()
        self.assertIn("- ${TAKIT_DATI:?}/hub-icaro/carte/maps:/home/pi/icaro-server/maps", testo)
        # nell'elenco delle cartelle comune a programma e lavoratore
        self.assertLess(testo.index("carte/maps:"), testo.index("services:"))
        pagine = testo[testo.index("  hub-icaro-pagine:"):]
        self.assertIn("    networks:\n      default:\n        aliases:\n          - edge\n", pagine)
        copia = leggi(os.path.join(MODULO, "prova", "compose.yaml"))
        self.assertIn("    networks:\n      prova:\n        aliases:\n          - edge", copia[copia.index("  hub-icaro-pagine:"):])

    def test_ogni_contenitore_ha_un_limite_di_memoria_e_nessun_privilegio_in_piu(self):
        testo = servizi_senza_commenti()
        self.assertEqual(testo.count("mem_limit:"), 4)
        self.assertEqual(testo.count("no-new-privileges:true"), 4)
        self.assertEqual(testo.count('user: "1000:1000"'), 2)       # programma e lavoratore

    def test_contatto_della_privacy_e_nome_pubblico_arrivano_da_un_file_scritto_dallo_stack(self):
        testo = leggi(os.path.join(MODULO, "servizi", "compose.yaml"))
        self.assertIn("      - path: ${TAKIT_DATI:?}/hub-icaro/hub.env\n        required: false\n", testo)
        # mai scritti nel file dei servizi: il contatto lo sceglie l'amministratore, il nome dipende dal server
        self.assertNotIn("ICARO_CONTACT_EMAIL:", testo)
        self.assertNotIn("ICARO_PUBLIC_HUB:", testo)
        # e il commento non dice piu' che la pagina della privacy resta senza contatto
        self.assertNotIn("pagina della privacy senza contatto", testo)

    def test_il_login_arriva_da_un_file_che_puo_non_esserci_ancora(self):
        testo = servizi_senza_commenti()
        self.assertIn("- path: ${TAKIT_DATI:?}/hub-icaro/login.env\n        required: false", testo)

    def test_le_pagine_di_icaro_trovano_il_programma_con_il_nome_che_si_aspettano(self):
        self.assertIn("aliases:\n          - api", servizi_senza_commenti())      # nginx-edge.conf di ICARO chiama "api:5000"


# Un Docker finto, in Python: tiene le immagini in un file JSON (nome:etichetta -> etichette e impronta) e segna in un
# registro i comandi ricevuti, senza mai il token. Il "registro" del gestore di ICARO e' fatto di file nella cartella
# della prova: "manca-<versione>", "negato", "accesso-rotto", "etichetta-<versione>", "patto", "variante-<nome>".
DOCKER_FINTO = r'''#!/usr/bin/env python3
import hashlib, json, os, sys
BASE = __BASE__
REG = "ghcr.io/drmauro82"
def c(nome): return os.path.join(BASE, nome)
def ce(nome): return os.path.exists(c(nome))
try:
    stato = json.load(open(c("docker.json")))
except OSError:
    stato = {"immagini": {}}
def salva(): json.dump(stato, open(c("docker.json"), "w"))
a = sys.argv[1:]
with open(c("docker.txt"), "a") as f:
    f.write(" ".join(a) + "\n")
conf = None
if a[:1] == ["--config"]:
    conf, a = a[1], a[2:]
if a[:1] == ["login"]:
    parola = sys.stdin.read()
    if ce("accesso-rotto") or parola != __TOKEN__:
        print("Error response from daemon: Get https://ghcr.io/v2/: unauthorized"); sys.exit(1)
    os.makedirs(conf, exist_ok=True)
    open(os.path.join(conf, "config.json"), "w").write('{"auths": {"ghcr.io": {}}}')
    print("Login Succeeded"); sys.exit(0)
if a[:1] == ["pull"]:
    nome = a[1]
    repo, _, v = nome.rpartition(":")
    breve = repo.rsplit("-", 1)[1]
    if not conf or not os.path.exists(os.path.join(conf, "config.json")):
        print("Error response from daemon: denied"); sys.exit(1)
    if ce("negato"):
        print("Error response from daemon: Head \"https://ghcr.io/v2/x/manifests/" + v + "\": denied"); sys.exit(1)
    if ce("manca-" + v):
        print("Error response from daemon: manifest unknown"); sys.exit(1)
    variante = open(c("variante-" + breve)).read().strip() if ce("variante-" + breve) else ""
    etichette = {"org.opencontainers.image.version": open(c("etichetta-" + v)).read().strip() if ce("etichetta-" + v) else v}
    if ce("patto"):
        etichette["org.icaro.patto-stack"] = open(c("patto")).read().strip()
    if ce("senza-etichette"):
        etichette = {}
    impronta = "sha256:" + hashlib.sha256(f"{breve}-{v}{variante}".encode()).hexdigest()
    stato["immagini"][nome] = {"etichette": etichette, "impronte": [f"{repo}@{impronta}"]}
    salva(); print("Status: Downloaded newer image for " + nome); sys.exit(0)
if a[:2] == ["image", "inspect"]:
    if a[2] == "--format":
        formato, nome = a[3], a[4]
        i = stato["immagini"].get(nome)
        if i is None: sys.exit(1)
        if "RepoDigests" in formato:
            print("\n".join(i["impronte"]))
        else:
            chiave = formato.split('"')[1]
            print(i["etichette"].get(chiave, "<no value>"))      # come Docker, per un'etichetta che non c'e'
        sys.exit(0)
    sys.exit(0 if a[2] in stato["immagini"] else 1)
if a[:2] == ["image", "ls"]:
    repo = a[-1]
    for nome in stato["immagini"]:
        r, _, t = nome.rpartition(":")
        if r == repo: print(t)
    sys.exit(0)
if a[:1] == ["tag"]:
    if a[1] not in stato["immagini"]: sys.exit(1)
    stato["immagini"][a[2]] = dict(stato["immagini"][a[1]]); salva(); sys.exit(0)
if a[:1] == ["rmi"]:
    for nome in a[1:]:
        stato["immagini"].pop(nome, None)
    salva(); sys.exit(0)
if a[:2] == ["inspect", "-f"]:
    print("true" if ce("acceso") else "false"); sys.exit(0)
if a[:2] == ["exec", "takit-hub-icaro-db-1"]:
    if ce("database-rotto"): sys.exit(1)
    print("-- copia del database: " + " ".join(a)); sys.exit(0)
sys.exit(0)
'''


class Preparazione(unittest.TestCase):
    """servizi/prepara.sh con un registro di immagini finto (dentro un Docker finto) e un Authentik finto."""

    def setUp(self):
        self.ak = finto_authentik.Authentik()
        self.addCleanup(self.ak.chiudi)
        base = self.base = finto.cartella_temporanea(self)
        self.file = os.path.join(base, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
             "dati": os.path.join(base, "dati"), "copie": {"cartella": os.path.join(base, "copie")}}
        scrivi(self.file, json.dumps(d))
        scrivi(d["segreti"], f"IDENTITA_TOKEN_GESTIONE={finto_authentik.TOKEN}\nHUB_ICARO_DB_PASSWORD=segreto-del-database\n"
                             f"HUB_ICARO_REGISTRO_UTENTE={UTENTE}\nHUB_ICARO_REGISTRO_TOKEN={TOKEN}\n")
        os.chmod(d["segreti"], 0o600)
        lib.scrivi_json(os.path.join(d["lavoro"], "installati.json"),
                        {m: {"quando": 1, "acceso": True} for m in ("ingresso", "identita", "nucleo-tak", "portale")})
        scrivi(os.path.join(d["dati"], "portale", "dati", "settings.json"), json.dumps({"PORTAL_AUTH_REQUIRED_GROUP": "authentik Admins"}))
        self.dati, self.segreti = d["dati"], d["segreti"]
        self.hub = os.path.join(self.dati, "hub-icaro")
        self.docker = os.path.join(base, "docker")
        scrivi(self.docker, DOCKER_FINTO.replace("__BASE__", repr(base)).replace("__TOKEN__", repr(TOKEN)))
        os.chmod(self.docker, 0o755)
        self.provate = os.path.join(base, "provate.txt")
        scrivi(self.provate, "# le versioni provate di questa prova\n9.9.1\n9.9.5\n9.9.6\n")
        self.risposte = {"HUB_ICARO_VERSIONE": "9.9.1", "TAKIT_RISPOSTA_RUOLO": "user", "TAKIT_RISPOSTA_CONTATTO": "privacy@esempio.org"}

    def segna(self, nome, testo=""):
        scrivi(os.path.join(self.base, nome), testo)

    def prepara(self, **in_piu):
        ambiente = {"PATH": os.environ["PATH"], "HOME": self.base, "TAKIT_DATI": self.dati, "TAKIT_SEGRETI": self.segreti,
                    "TAKIT_DOMINIO": "lab.esempio.org", "TAKIT_IMPIANTO": self.file, "TAKIT_RADICE": RADICE,
                    "TAKIT_DOCKER": self.docker, "TAKIT_HUB_ICARO_PROVATE": self.provate, "TAKIT_PROVA_SENZA_CHOWN": "1",
                    "TAKIT_PROVA_AUTHENTIK": f"127.0.0.1:{self.ak.porta}", "TAKIT_PROVA_SENZA_INTERNET": "1"}
        ambiente.update(self.risposte)
        ambiente.update(in_piu)
        r = subprocess.run(["bash", os.path.join(MODULO, "servizi", "prepara.sh")], capture_output=True, text=True, env=ambiente)
        return r.returncode, r.stdout + r.stderr

    def docker_ha_fatto(self):
        try:
            return leggi(os.path.join(self.base, "docker.txt")).split("\n")
        except FileNotFoundError:
            return []

    def immagini(self):
        try:
            return sorted(json.loads(leggi(os.path.join(self.base, "docker.json")))["immagini"])
        except FileNotFoundError:
            return []

    def login_env(self):
        with open(os.path.join(self.hub, "login.env"), encoding="utf-8") as f:
            return dict(r.split("=", 1) for r in f.read().split("\n") if r)

    def test_la_prima_volta_scarica_controlla_prepara_le_cartelle_e_collega_il_login(self):
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        for atteso in ("== Immagini di ICARO 9.9.1", "download dell'immagine api", "download dell'immagine worker",
                       "download dell'immagine edge", "immagini della versione 9.9.1 scaricate e verificate",
                       "cartelle pronte", "La cartella delle carte è vuota",
                       "l'Hub usa il login di questo server come https://icaro.lab.esempio.org"):
            self.assertIn(atteso, testo)
        # le immagini del registro, con il nome dello stack e "corrente"
        for nome in ("api", "worker", "edge"):
            for nome_completo in (f"{REGISTRO}/icaro-hub-{nome}:9.9.1", f"takit/hub-icaro-{nome}:9.9.1", f"takit/hub-icaro-{nome}:corrente"):
                self.assertIn(nome_completo, self.immagini())
        # il token passa solo dall'ingresso di "docker login", mai dalla riga di comando, e la configurazione se ne va
        fatto = self.docker_ha_fatto()
        self.assertTrue(any(r.startswith("--config ") and f"login ghcr.io -u {UTENTE} --password-stdin" in r for r in fatto), fatto)
        self.assertNotIn(TOKEN, "\n".join(fatto) + testo)
        self.assertEqual([f for f in os.listdir(self.hub) if f.startswith(".accesso")], [])
        self.assertFalse(os.path.exists(os.path.join(self.base, ".docker")))
        # le impronte annotate la prima volta
        (riga,) = leggi(os.path.join(self.hub, "versioni-viste.txt")).split("\n")[:1]
        self.assertEqual(riga, "9.9.1 " + " ".join(f"{n}={impronta(n, '9.9.1')}" for n in ("api", "worker", "edge")))
        with open(os.path.join(self.hub, "versione-in-uso")) as f:
            self.assertEqual(f.read().strip(), "9.9.1")
        # le cartelle che il file dei servizi monta ci sono tutte
        for c in ("database", "dati", "tak", "backup-icaro", "carte/icaro-tiles", "carte/dem_data", "carte/www", "carte/osm-pbf", "carte/maps",
                  "cache/icaro-meteo/grib-tmp", "cache/www-meteo/gfs", "cache/www-meteo/openmeteo", "cache/www-meteo/snow"):
            self.assertTrue(os.path.isdir(os.path.join(self.hub, c)), c)
        # (13/12/2026) la cartella del certificato TAK dell'Hub: vuota finche' non si preme "Certificato TAK dell'Hub"
        self.assertEqual(os.listdir(os.path.join(self.hub, "tak")), [])
        # (14/12/2026) i segreti solo per l'utente dei contenitori; carte e meteo leggibili anche dalle pagine (nginx),
        # come nel pacchetto di ICARO: fino alla 2.6.0 nascevano 700 e le pagine non le leggevano
        for c in ("dati", "tak", "backup-icaro"):
            self.assertEqual(os.stat(os.path.join(self.hub, c)).st_mode & 0o777, 0o700, c)
        for c in ("carte", "carte/icaro-tiles", "carte/dem_data", "carte/www", "carte/osm-pbf", "carte/maps", "cache",
                  "cache/icaro-meteo", "cache/icaro-meteo/grib-tmp", "cache/www-meteo", "cache/www-meteo/gfs",
                  "cache/www-meteo/openmeteo", "cache/www-meteo/snow"):
            self.assertEqual(os.stat(os.path.join(self.hub, c)).st_mode & 0o777, 0o755, c)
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
        # le impostazioni di questo server: il contatto della privacy e il nome pubblico che la gestione di ICARO controlla
        with open(os.path.join(self.hub, "hub.env"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "ICARO_CONTACT_EMAIL=privacy@esempio.org\nICARO_PUBLIC_HUB=icaro.lab.esempio.org\n"
                             # il pannello DRONI: i video stanno sotto l'indirizzo dell'Hub, {path} lo sostituisce ICARO
                             "ICARO_VIDEO_HOST=takserver.lab.esempio.org\n"
                             "ICARO_VIDEO_HLS=https://icaro.lab.esempio.org/video/hls/{path}/index.m3u8\n"
                             "ICARO_VIDEO_WHEP=https://icaro.lab.esempio.org/video/webrtc/{path}/whep\n")
        self.assertEqual(os.stat(os.path.join(self.hub, "hub.env")).st_mode & 0o777, 0o600)
        self.assertIn("contatto della privacy: privacy@esempio.org; indirizzo pubblico: icaro.lab.esempio.org", testo)
        self.assertIn("versione 9.9.1 nota allo stack (le impronte delle immagini restano annotate su questo server)", testo)

    def test_la_cartella_vuota_di_prima_diventa_quella_del_certificato_tak(self):
        """(13/12/2026) "tak-vuota", sempre vuota, lascia il posto a "tak", la cartella del certificato TAK dell'Hub."""
        os.makedirs(os.path.join(self.hub, "tak-vuota"))
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        self.assertFalse(os.path.exists(os.path.join(self.hub, "tak-vuota")))
        self.assertTrue(os.path.isdir(os.path.join(self.hub, "tak")))

    def test_la_seconda_volta_non_rifa_niente(self):
        self.assertEqual(self.prepara()[0], 0)
        prima = self.login_env()
        open(os.path.join(self.base, "docker.txt"), "w").close()
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        for atteso in ("immagini già scaricate e verificate", "collegamento con il login già configurato"):
            self.assertIn(atteso, testo)
        self.assertEqual([r for r in self.docker_ha_fatto() if "pull" in r or "login" in r], [])
        self.assertEqual(self.login_env(), prima)

    def test_senza_accesso_alle_immagini_dice_quale_pulsante_premere(self):
        scrivi(self.segreti, f"IDENTITA_TOKEN_GESTIONE={finto_authentik.TOKEN}\nHUB_ICARO_DB_PASSWORD=segreto-del-database\n")
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("manca l'accesso alle immagini di ICARO. Premere \"Accesso alle immagini di ICARO\"", testo)
        self.assertEqual(self.immagini(), [])

    def test_un_token_che_il_registro_non_accetta_piu(self):
        self.segna("accesso-rotto")
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn(f"il registro delle immagini non accetta l'accesso di {UTENTE}: token scaduto o revocato?", testo)
        self.assertIn("unauthorized", testo)
        self.assertNotIn(TOKEN, testo)
        self.assertEqual([f for f in os.listdir(self.hub) if f.startswith(".accesso")], [])

    def test_una_versione_che_non_c_e_o_che_non_si_puo_leggere(self):
        self.segna("manca-9.9.1")
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("nel registro di ICARO non c'è l'immagine api della versione 9.9.1", testo)
        os.unlink(os.path.join(self.base, "manca-9.9.1"))
        self.segna("negato")
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn(f"il registro non consente a {UTENTE} di scaricare la versione 9.9.1", testo)
        self.assertFalse(os.path.exists(os.path.join(self.hub, "versione-in-uso")))

    def test_senza_la_versione_del_motore_non_fa_niente(self):
        for scritta in ("", "ultima", "9.9", "9.9.1; rm -rf /", "../9.9.1", "v9.9.1"):
            self.risposte["HUB_ICARO_VERSIONE"] = scritta
            codice, testo = self.prepara()
            self.assertEqual(codice, 1, scritta)
            self.assertIn("il motore non ha indicato quale versione di ICARO installare", testo)
        self.assertEqual([r for r in self.docker_ha_fatto() if "pull" in r], [])

    def test_l_email_della_privacy_deve_essere_un_indirizzo(self):
        for scritta in ("", "nessuna", "a@b", "privacy@", "@esempio.org", "due@indirizzi.org,altro@esempio.org", "x@esempio.org\nY=1"):
            self.risposte["TAKIT_RISPOSTA_CONTATTO"] = scritta
            codice, testo = self.prepara()
            self.assertEqual(codice, 1, scritta)
            self.assertIn("l'email di contatto per la privacy non è un indirizzo valido", testo)
            self.assertFalse(os.path.exists(os.path.join(self.hub, "hub.env")))
        self.assertEqual([r for r in self.docker_ha_fatto() if "pull" in r], [])
        self.risposte["TAKIT_RISPOSTA_CONTATTO"] = " privacy@esempio.org "      # gli spazi copiati con l'indirizzo si perdonano
        self.assertEqual(self.prepara()[0], 0)

    def test_un_immagine_che_dice_un_altra_versione_non_si_installa(self):
        self.segna("etichetta-9.9.1", "9.9.0")
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("l'immagine api dichiara la versione \"9.9.0\", non la 9.9.1", testo)
        self.assertNotIn("takit/hub-icaro-api:9.9.1", self.immagini())
        self.segna("senza-etichette")                 # un'immagine fatta a mano, non dal rilascio di GitHub
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("l'immagine api dichiara la versione \"nessuna\", non la 9.9.1", testo)

    def test_immagini_cambiate_dietro_alla_stessa_versione_non_si_installano(self):
        # rispetto alle impronte scritte tra le versioni provate con lo stack
        scrivi(self.provate, "9.9.1 api=" + impronta("api", "9.9.1") + " worker=" + impronta("worker", "9.9.1", "altra") +
               " edge=" + impronta("edge", "9.9.1") + "\n")
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("l'immagine worker della versione 9.9.1 non è quella provata dai manutentori dello stack", testo)
        self.assertIn("con lo stesso numero di versione ci sono immagini diverse", testo)
        # rispetto a quelle annotate qui la prima volta
        scrivi(self.provate, "9.9.1\n")
        self.assertEqual(self.prepara()[0], 0)
        os.unlink(os.path.join(self.base, "docker.json"))          # le immagini se ne vanno dal server (una pulizia)
        self.segna("variante-edge", "ricostruita")
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("l'immagine edge della versione 9.9.1 non è quella scaricata su questo server la prima volta", testo)
        self.assertIn("impronta attesa:  " + impronta("edge", "9.9.1"), testo)

    def test_una_versione_che_lo_stack_non_conosce_non_si_scarica_nemmeno(self):
        self.risposte["HUB_ICARO_VERSIONE"] = "9.9.2"
        self.segna("patto", "1")             # nemmeno con un'etichetta del patto: il modulo non la legge piu'
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("la versione 9.9.2 di ICARO non è ancora stata verificata con questo stack: non viene installata", testo)
        self.assertIn("Nessuna modifica: l'Hub resta com'è.", testo)
        self.assertEqual([r for r in self.docker_ha_fatto() if "pull" in r or "login" in r], [])
        self.assertFalse(os.path.exists(os.path.join(self.hub, "versioni-viste.txt")))

    def test_con_le_impronte_scritte_dice_che_e_stata_provata(self):
        scrivi(self.provate, "9.9.1 " + " ".join(f"{n}={impronta(n, '9.9.1')}" for n in ("api", "worker", "edge")) + "\n")
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        self.assertIn("versione 9.9.1 provata dai manutentori dello stack", testo)

    def test_passando_a_una_versione_nuova_mette_da_parte_il_database_senza_le_carte_osm(self):
        self.assertEqual(self.prepara()[0], 0)
        self.risposte["HUB_ICARO_VERSIONE"] = "9.9.5"
        self.segna("acceso")
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        self.assertIn("database della versione 9.9.1 salvato", testo)
        copie = os.listdir(os.path.join(self.hub, "prima-di-aggiornare"))
        self.assertEqual(len(copie), 1)
        self.assertRegex(copie[0], r"^icaro-9\.9\.1-\d{8}-\d{6}\.sql\.gz$")
        (esportazione,) = [r for r in self.docker_ha_fatto() if r.startswith("exec takit-hub-icaro-db-1 pg_dump")]
        self.assertIn("--exclude-table-data=osm_* --exclude-table-data=overpass_cache icaro_gis", esportazione)
        self.assertNotIn("dem_rasters", esportazione)
        with open(os.path.join(self.hub, "versione-in-uso")) as f:
            self.assertEqual(f.read().strip(), "9.9.5")
        # la versione di prima resta sul server, per tornare indietro
        self.assertIn("takit/hub-icaro-api:9.9.1", self.immagini())
        # se il database non si lascia copiare, la versione non cambia
        self.risposte["HUB_ICARO_VERSIONE"] = "9.9.6"
        self.segna("database-rotto")
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("salvataggio del database dell'Hub non riuscito: la versione non viene cambiata. Nessuna modifica.", testo)
        with open(os.path.join(self.hub, "versione-in-uso")) as f:
            self.assertEqual(f.read().strip(), "9.9.5")
        # con il database a posto si passa alla 9.9.6: restano la 9.9.6 e la 9.9.5, la 9.9.1 se ne va
        os.unlink(os.path.join(self.base, "database-rotto"))
        codice, testo = self.prepara()
        self.assertEqual(codice, 0, testo)
        immagini = self.immagini()
        for nome in ("api", "worker", "edge"):
            self.assertIn(f"takit/hub-icaro-{nome}:9.9.6", immagini)
            self.assertIn(f"takit/hub-icaro-{nome}:9.9.5", immagini)
            self.assertNotIn(f"takit/hub-icaro-{nome}:9.9.1", immagini)
            self.assertNotIn(f"{REGISTRO}/icaro-hub-{nome}:9.9.1", immagini)

    def test_senza_login_o_portale_installati_si_ferma_e_non_lascia_codici(self):
        lib.scrivi_json(os.path.join(self.base, "lavoro", "installati.json"), {"ingresso": {"quando": 1, "acceso": True}})
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("collegamento dell'Hub al login unico non riuscito", testo)
        self.assertIn("prima vanno installati", testo.lower().replace("Prima", "prima"))
        self.assertFalse(os.path.exists(os.path.join(self.hub, "login.env")))
        self.assertEqual([f for f in os.listdir(self.hub) if f.startswith(".codici")], [])

    def test_alla_disinstallazione_si_scollega_dal_login(self):
        # (12/12/2026) il collegamento al login lo crea l'Hub (prepara.sh) e lo toglie l'Hub (togli.sh): il modulo
        # "ICARO" che lo faceva a mano non c'e' piu'
        self.assertEqual(self.prepara()[0], 0)
        self.assertTrue(self.ak.stato["app"])
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.dati, "TAKIT_IMPIANTO": self.file, "TAKIT_RADICE": RADICE,
                    "TAKIT_PROVA_AUTHENTIK": f"127.0.0.1:{self.ak.porta}", "TAKIT_PROVA_SENZA_INTERNET": "1"}
        r = subprocess.run(["bash", os.path.join(MODULO, "servizi", "togli.sh")], capture_output=True, text=True, env=ambiente)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("tolti l'icona e l'accesso dal login", r.stdout)
        S = self.ak.stato
        self.assertEqual((S["provider"], S["app"], S["politiche"]), ({}, {}, {}))
        self.assertIsNone(lib.leggi_impianto(self.file).icaro)
        self.assertFalse(os.path.exists(os.path.join(self.hub, "login.env")))
        self.assertTrue(os.path.isdir(os.path.join(self.hub, "dati")))           # i dati restano
        # con il login che non risponde si ferma, e lo dice: la disinstallazione si riprova
        self.ak.chiudi()
        r = subprocess.run(["bash", os.path.join(MODULO, "servizi", "togli.sh")], capture_output=True, text=True, env=ambiente)
        self.assertEqual(r.returncode, 1)
        self.assertIn("impossibile scollegare l'Hub di ICARO dal login", r.stdout)

    def test_un_ruolo_che_icaro_non_conosce_ferma_tutto(self):
        self.risposte["TAKIT_RISPOSTA_RUOLO"] = "capo"
        codice, testo = self.prepara()
        self.assertEqual(codice, 1)
        self.assertIn("il ruolo degli utenti deve essere uno tra", testo.lower())


class GitHubFinto(http.server.BaseHTTPRequestHandler):
    """L'API di GitHub (/user) e il registro delle immagini (/token, /v2/.../tags/list), per i pulsanti."""
    utente = UTENTE
    permessi = "read:packages"
    scade = ""
    versioni = ["0.3.0", "0.3.1", "0.4.0", "latest", "sha256-abc"]
    leggibili = True

    def log_message(self, *a):
        pass

    def manda(self, codice, corpo, testa=()):
        dati = json.dumps(corpo).encode()
        self.send_response(codice)
        for k, v in testa:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)

    def do_GET(self):
        auth = self.headers.get("Authorization") or ""
        if self.path == "/user":
            if auth != f"token {TOKEN}":
                return self.manda(401, {"message": "Bad credentials"})
            testa = [("X-OAuth-Scopes", self.permessi)] if self.permessi is not None else []
            if self.scade:
                testa.append(("GitHub-Authentication-Token-Expiration", self.scade))
            return self.manda(200, {"login": self.utente}, testa)
        if self.path.startswith("/token?service=ghcr.io&scope=repository:drmauro82/icaro-hub-api:pull"):
            atteso = "Basic " + base64.b64encode(f"{self.utente}:{TOKEN}".encode()).decode()
            if auth != atteso:
                return self.manda(401, {"errors": [{"code": "UNAUTHORIZED"}]})
            return self.manda(200, {"token": "dal-registro"})
        if self.path == "/v2/drmauro82/icaro-hub-api/tags/list?n=1000":
            if auth != "Bearer dal-registro" or not self.leggibili:
                return self.manda(403, {"errors": [{"code": "DENIED"}]})
            return self.manda(200, {"name": "drmauro82/icaro-hub-api", "tags": self.versioni})
        self.manda(404, {})


class Pulsanti(unittest.TestCase):
    """I pulsanti "Accesso alle immagini di ICARO" e "Versioni di ICARO pubblicate", con un GitHub finto."""

    def setUp(self):
        base = self.base = finto.cartella_temporanea(self)
        self.G = type("G", (GitHubFinto,), {"versioni": list(GitHubFinto.versioni)})
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.G)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.file = os.path.join(base, "impianto.json")
        self.segreti = os.path.join(base, "segreti.env")
        self.dati = os.path.join(base, "dati")
        self.hub = os.path.join(self.dati, "hub-icaro")
        scrivi(self.file, json.dumps({"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
                                      "lavoro": os.path.join(base, "lavoro"), "segreti": self.segreti, "dati": self.dati}))
        scrivi(self.segreti, "HUB_ICARO_DB_PASSWORD=segreto-del-database\n")
        os.chmod(self.segreti, 0o600)

    def lancia(self, file, ingresso="", **in_piu):
        url = f"http://127.0.0.1:{self.server.server_address[1]}"
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_IMPIANTO": self.file, "TAKIT_RADICE": RADICE, "TAKIT_DATI": self.dati,
                    "TAKIT_SEGRETI": self.segreti, "TAKIT_HUB_ICARO_API_GITHUB": url, "TAKIT_HUB_ICARO_REGISTRO_URL": url}
        ambiente.update(in_piu)
        r = subprocess.run(["bash", os.path.join(MODULO, "azioni", file)], input=ingresso, capture_output=True, text=True,
                           env=ambiente)
        return r.returncode, r.stdout + r.stderr

    def accesso(self, utente=UTENTE, token=TOKEN):
        return self.lancia("accesso.sh", f"{utente}\n{token}\n")

    def salvati(self):
        return {k: v for k, v in lib.leggi_segreti(lib.leggi_impianto(self.file)).items() if k.startswith("HUB_ICARO_REGISTRO_")}

    def test_un_token_giusto_si_prova_e_si_salva(self):
        self.G.scade = (datetime.now(timezone.utc) + timedelta(days=365)).strftime("%Y-%m-%d %H:%M:%S UTC")
        codice, testo = self.accesso(utente="Mario-Prova")
        self.assertEqual(codice, 0, testo)
        for atteso in (f"token di {UTENTE}, che può solo leggere le immagini (read:packages)", "scade il ",
                       "leggibili. Versioni pubblicate: 0.3.0, 0.3.1, 0.4.0", "accesso alle immagini di ICARO salvato"):
            self.assertIn(atteso, testo)
        self.assertNotIn(TOKEN, testo)
        self.assertEqual(self.salvati(), {"HUB_ICARO_REGISTRO_UTENTE": UTENTE, "HUB_ICARO_REGISTRO_TOKEN": TOKEN})
        self.assertIn("HUB_ICARO_DB_PASSWORD=segreto-del-database", leggi(self.segreti))      # gli altri segreti restano

    def test_un_token_che_puo_fare_di_piu_non_si_salva(self):
        self.G.permessi = "read:packages, repo, write:packages"
        codice, testo = self.accesso()
        self.assertEqual(codice, 1)
        self.assertIn("questo token ha più permessi del necessario (repo, write:packages)", testo)
        self.assertEqual(self.salvati(), {})

    def test_token_sbagliati(self):
        for utente, token, atteso in ((UTENTE, "github_pat_" + "x" * 60, "\"fine-grained\""),
                                      (UTENTE, "password", "non è un token classic"),
                                      ("@mario", TOKEN, "il nome utente GitHub non è valido"),
                                      (UTENTE, "ghp_" + "Z" * 36, "GitHub non accetta questo token")):
            codice, testo = self.accesso(utente, token)
            self.assertEqual(codice, 1, testo)
            self.assertIn(atteso, testo)
        self.G.utente = "qualcun-altro"
        codice, testo = self.accesso()
        self.assertEqual(codice, 1)
        self.assertIn(f"il token è dell'utente qualcun-altro, non di {UTENTE}", testo)
        self.G.utente, self.G.permessi = UTENTE, None              # un token che non dice i permessi (fine-grained)
        codice, testo = self.accesso()
        self.assertEqual(codice, 1)
        self.assertIn("al token manca il permesso read:packages", testo)
        self.assertEqual(self.salvati(), {})

    def test_immagini_non_ancora_leggibili_il_token_si_salva_lo_stesso(self):
        self.G.leggibili = False
        codice, testo = self.accesso()
        self.assertEqual(codice, 0, testo)
        self.assertIn("non ancora leggibili: il gestore di ICARO non ha ancora pubblicato una versione", testo)
        self.assertIn("non ha una scadenza", testo)
        self.assertEqual(len(self.salvati()), 2)

    def test_le_versioni_pubblicate_e_quella_in_uso(self):
        codice, testo = self.lancia("versioni.sh")
        self.assertEqual(codice, 1)
        self.assertIn("manca l'accesso alle immagini", testo)
        self.assertEqual(self.accesso()[0], 0)
        scrivi(os.path.join(self.hub, "versione-in-uso"), "0.3.0\n")
        scrivi(os.path.join(self.hub, "versioni-viste.txt"), "0.3.0 api=sha256:1\n")
        codice, testo = self.lancia("versioni.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn("  0.3.0  (in uso, provata dai manutentori dello stack)", testo)
        self.assertIn("  0.4.0\n", testo)
        self.assertNotIn("latest", testo)
        self.assertIn("è uscita la versione 0.4.0 di ICARO (in uso la 0.3.0)", testo)
        # (13/12/2026) una versione nuova la verifica lo stack da solo: si dice come, non come cambiarla a mano
        self.assertIn("La 0.4.0 viene verificata automaticamente", testo)
        self.assertIn("\"Prova su una copia\"", testo)
        self.assertNotIn("Cambia i dati", testo)
        self.assertNotIn("\"Aggiorna alla 0.", testo)
        # una piu' nuova verificata (dai manutentori o su una copia qui) si installa dall'avviso della pagina del modulo
        provate = os.path.join(self.base, "provate.txt")
        scrivi(provate, "0.3.0\n0.3.1\n")
        codice, testo = self.lancia("versioni.sh", TAKIT_HUB_ICARO_PROVATE=provate)
        self.assertEqual(codice, 0, testo)
        self.assertIn("\"Aggiorna alla 0.3.1\"", testo)
        self.assertIn("La 0.4.0 viene verificata automaticamente", testo)
        scrivi(os.path.join(self.hub, "versioni-compatibili.txt"), "0.4.0 api=sha256:2\n")
        codice, testo = self.lancia("versioni.sh", TAKIT_HUB_ICARO_PROVATE=provate)
        self.assertEqual(codice, 0, testo)
        self.assertIn("  0.4.0  (verificata su una copia su questo server)", testo)
        self.assertIn("\"Aggiorna alla 0.4.0\"", testo)
        self.assertNotIn("viene verificata automaticamente", testo)

    def test_di_notte_parla_solo_quando_c_e_qualcosa_di_nuovo_e_una_volta_sola(self):
        self.assertEqual(self.accesso()[0], 0)
        notte = {"TAKIT_DI_NOTTE": "1"}
        # non installato: niente
        self.assertEqual(self.lancia("versioni.sh", **notte), (0, ""))
        scrivi(os.path.join(self.hub, "versione-in-uso"), "0.4.0\n")
        self.assertEqual(self.lancia("versioni.sh", **notte), (0, ""))                  # e' gia' l'ultima
        # una versione nuova di notte qui non si dice: la annuncia il controllo degli aggiornamenti dello stack
        self.G.versioni.append("0.4.1")
        self.assertEqual(self.lancia("versioni.sh", **notte), (0, ""))
        # l'accesso che non va piu': una volta, e quando torna a posto si puo' ridire
        self.G.leggibili = False
        self.assertIn("non consente più a mario-prova di leggere le immagini di ICARO", self.lancia("versioni.sh", **notte)[1])
        self.assertEqual(self.lancia("versioni.sh", **notte), (0, ""))
        self.G.leggibili = True
        self.assertEqual(self.lancia("versioni.sh", **notte), (0, ""))
        self.assertFalse(os.path.exists(os.path.join(self.hub, "accesso-perso")))
        # il token che scade entro un mese: una volta
        self.G.scade = (datetime.now(timezone.utc) + timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S UTC")
        self.assertIn("Il token per le immagini di ICARO scade il", self.lancia("versioni.sh", **notte)[1])
        self.assertEqual(self.lancia("versioni.sh", **notte), (0, ""))
        # GitHub che non risponde, di notte, non e' una notizia
        self.server.shutdown()
        self.server.server_close()
        self.assertEqual(self.lancia("versioni.sh", **notte), (0, ""))


class AvvisiPerEmail(unittest.TestCase):
    """(revisione del 9/12/2026) Di notte l'accesso perso e il token in scadenza vanno anche per email. Gli stessi
    attrezzi di Pulsanti, senza rifarne le prove."""
    lancia, accesso = Pulsanti.lancia, Pulsanti.accesso

    def setUp(self):
        Pulsanti.setUp(self)
        from prova_salute_copie import PostaFinta
        self.posta = PostaFinta()
        self.addCleanup(self.posta.server_close)
        self.addCleanup(self.posta.shutdown)
        d = json.loads(leggi(self.file))
        d["posta"] = {"server": "127.0.0.1", "porta": self.posta.server_address[1], "sicurezza": "nessuna",
                      "mittente": "takit@esempio.org", "destinatari": ["anna@esempio.org"]}
        scrivi(self.file, json.dumps(d))

    def test_l_accesso_perso_e_il_token_in_scadenza_arrivano_per_email_una_volta(self):
        self.assertEqual(self.accesso()[0], 0)
        scrivi(os.path.join(self.hub, "versione-in-uso"), "0.4.0\n")
        notte = {"TAKIT_DI_NOTTE": "1"}
        self.G.leggibili = False
        codice, testo = self.lancia("versioni.sh", **notte)
        self.assertEqual(codice, 0, testo)
        self.assertIn("non consente più a mario-prova di leggere le immagini di ICARO", testo)
        self.assertIn("(inviato anche per email agli amministratori)", testo)
        self.assertEqual(len(self.posta.arrivate), 1)
        self.assertIn("Hub di ICARO", self.posta.arrivate[0])
        self.assertNotIn(TOKEN, self.posta.arrivate[0])
        self.assertEqual(self.lancia("versioni.sh", **notte), (0, ""))                  # gia' detto: niente email
        self.assertEqual(len(self.posta.arrivate), 1)
        self.G.leggibili = True
        self.G.scade = (datetime.now(timezone.utc) + timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S UTC")
        self.assertIn("Il token per le immagini di ICARO scade il", self.lancia("versioni.sh", **notte)[1])
        self.assertEqual(len(self.posta.arrivate), 2)

    def test_senza_posta_impostata_resta_nella_console(self):
        d = json.loads(leggi(self.file))
        del d["posta"]
        scrivi(self.file, json.dumps(d))
        self.assertEqual(self.accesso()[0], 0)
        scrivi(os.path.join(self.hub, "versione-in-uso"), "0.4.0\n")
        self.G.leggibili = False
        codice, testo = self.lancia("versioni.sh", TAKIT_DI_NOTTE="1")
        self.assertEqual(codice, 0, testo)
        self.assertIn("non consente più a mario-prova di leggere le immagini di ICARO", testo)
        self.assertNotIn("email", testo)
        self.assertEqual(self.posta.arrivate, [])


class HubFinto(http.server.BaseHTTPRequestHandler):
    salute = {"ok": True, "version": "9.9.1"}
    login = {"enabled": True, "issuer": "https://authentik.lab.esempio.org/application/o/icaro/"}
    # (13/12/2026) come va il collegamento con il TAK Server: qui, senza certificato
    tak = {"ok": True, "ingress": {"certConfigured": False, "connected": False, "lastError": "certificato client mancante"}}

    def log_message(self, *a):
        pass

    def do_GET(self):
        corpo = {"/api/health": self.salute, "/api/auth/oidc/status": self.login, "/api/tak/status": self.tak}.get(self.path)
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

    def lancia(self, file, **in_piu):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.dati, "TAKIT_SEGRETI": os.path.join(self.base, "segreti.env"),
                    "TAKIT_DOMINIO": "lab.esempio.org", "TAKIT_DOCKER": self.docker,
                    "TAKIT_PORTA_HUB_ICARO": str(self.server.server_address[1]), "TAKIT_ATTESA_HUB": "2", "TAKIT_PAUSA_HUB": "0"}
        ambiente.update(in_piu)
        r = subprocess.run(["bash", os.path.join(MODULO, file)], capture_output=True, text=True, env=ambiente)
        return r.returncode, r.stdout + r.stderr

    def test_tutto_a_posto(self):
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 0, testo)
        for atteso in ("✔ risponde (versione 9.9.1)", "✔ usa il login di questo server", "✔ database: acceso",
                       "✔ lavoratore (meteo, radar, vento): acceso",
                       "! nessuna carta Topo Alpi sul server (cartella icaro-tiles vuota): ICARO Web non trova base, curve di "
                       "livello e rilievo",
                       "✔ pagine: possono leggere carte e meteo",
                       "✔ L'Hub di ICARO funziona e usa il login di questo server."):
            self.assertIn(atteso, testo)
        codice, testo = self.lancia("servizi/dopo.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn("ICARO si apre da https://icaro.lab.esempio.org", testo)

    def test_le_pagine_devono_poter_leggere_carte_e_meteo(self):
        """(14/12/2026) Diagnosi di takit lab: carte/www, carte/icaro-tiles e cache/icaro-meteo erano 700, le pagine
        (nginx, un altro utente) rispondevano "Permission denied" e in ICARO Web mancavano i livelli meteo."""
        hub = os.path.join(self.dati, "hub-icaro")
        for c in ("carte/www", "cache/icaro-meteo"):
            os.makedirs(os.path.join(hub, c))
            os.chmod(os.path.join(hub, c), 0o700)
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 1, testo)
        self.assertIn('ERRORE: le pagine non possono leggere carte/www cache/icaro-meteo: in ICARO Web mancano livelli meteo e '
                      'carte. Premere "Aggiorna l\'installazione".', testo)
        self.assertNotIn("✔ pagine: possono leggere", testo)
        for c in ("carte/www", "cache/icaro-meteo"):
            os.chmod(os.path.join(hub, c), 0o755)
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ pagine: possono leggere carte e meteo", testo)

    def test_lo_spazio_del_disco_del_database_e_dei_backup_di_icaro(self):
        # (revisione del 9/12/2026) ICARO fa da se' i suoi backup sullo stesso disco del database
        for c in ("database", "backup-icaro"):
            os.makedirs(os.path.join(self.dati, "hub-icaro", c), exist_ok=True)
        codice, testo = self.lancia("azioni/controlla.sh", TAKIT_DISCO_AVVISO="101")      # una soglia che non si passa
        self.assertEqual(codice, 0, testo)
        self.assertRegex(testo, r"disco dei backup di ICARO, lo stesso del database: liberi \d+ GB su \d+, pieno al \d+%")
        self.assertNotIn("lo spazio stringe", testo)
        self.assertIn("✔ L'Hub di ICARO funziona e usa il login di questo server.\n", testo)
        codice, testo = self.lancia("azioni/controlla.sh", TAKIT_DISCO_AVVISO="0")        # una soglia sempre passata
        self.assertEqual(codice, 0, testo)                  # e' un avviso: l'Hub funziona
        self.assertIn("! lo spazio stringe", testo)
        self.assertIn("(\"Apri la gestione di ICARO\", pagina Backup)", testo)
        self.assertIn("ma il disco del database si sta riempiendo: vedere sopra.", testo)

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
        self.assertIn("segnala un'anomalia", testo)
        self.server.shutdown()
        self.server.server_close()
        codice, testo = self.lancia("servizi/dopo.sh")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: l'Hub di ICARO non risponde", testo)
        # i registri mostrati non portano segreti
        self.assertNotIn("segreto-del-database", testo)
        self.assertNotIn("segreto-del-login", testo)
        self.assertIn("•••", testo)

    def test_l_ascolto_del_tak_server(self):
        """(13/12/2026) Il certificato TAK dell'Hub: senza, ICARO Web mostra i dati TAK solo con "EUD di emergenza"."""
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn('  - non collegato al TAK Server: ICARO Web mostra i dati TAK solo con "EUD di emergenza" (pulsante '
                      '"Certificato TAK dell\'Hub")', testo)
        programma = os.path.join(self.dati, "nucleo-tak", "programmi", "hub-icaro")
        # registrato con la 2.5.7 o la 2.5.8, nei due sensi: collegato, con l'invito a tornare alla sola lettura
        scrivi(programma, "Squadra\nentrambi\nhub-icaro\n")
        self.Hub.tak = {"ingress": {"certConfigured": True, "connected": True}}
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn('  ✔ collegato al TAK Server nei canali "Squadra" (scrive e legge)', testo)
        self.assertIn('    ! scrive anche: per tornare alla sola lettura, premere di nuovo "Certificato TAK dell\'Hub"', testo)
        scrivi(programma, "Squadra, PROVA Squadra\nlegge\nhub-icaro\n")
        for tak, codice_atteso, atteso in (
                ({"certConfigured": True, "connected": True, "lastError": None}, 0,
                 '  ✔ collegato al TAK Server nei canali "Squadra", "PROVA Squadra" (legge soltanto): ICARO Web mostra '
                 'quello che vi arriva'),
                ({"certConfigured": True, "connected": False, "lastError": "certificate verify failed <b>"}, 1,
                 "ERRORE: l'Hub ha il certificato TAK ma non è collegato al TAK Server (certificate verify failed b)."),
                ({"certConfigured": False, "connected": False}, 1,
                 "ERRORE: il certificato TAK dell'Hub è registrato, ma l'Hub non lo trova: premere di nuovo")):
            with self.subTest(atteso):
                self.Hub.tak = {"ingress": tak}
                codice, testo = self.lancia("azioni/controlla.sh")
                self.assertEqual(codice, codice_atteso, testo)
                self.assertIn(atteso, testo)
        # accesso tolto dalla pagina del TAK Server: collegato, ma senza canali
        open(programma + ".tolto", "w").close()
        self.Hub.tak = {"ingress": {"certConfigured": True, "connected": True}}
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn("! collegato al TAK Server, ma senza canali", testo)
        # un Hub che non lo dice (versione di prima)
        self.Hub.tak = None
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn("! stato del collegamento con il TAK Server non disponibile", testo)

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
                                               "--exclude-table-data=overpass_cache icaro_gis")
        open(os.path.join(base, "rotto"), "w").close()
        r = subprocess.run(["bash", os.path.join(MODULO, "copie", "esporta-db.sh")], capture_output=True, text=True, env=ambiente)
        self.assertEqual(r.returncode, 1)
        self.assertFalse(os.path.exists(os.path.join(base, "icaro.sql")))


if __name__ == "__main__":
    unittest.main()
