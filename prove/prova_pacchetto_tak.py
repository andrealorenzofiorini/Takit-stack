"""Il pacchetto del TAK Server: aggiornarlo a uno nuovo tenendo certificati, utenti, configurazione e database, e tornare
a quello di prima (moduli/nucleo-tak/azioni/pacchetto.py), con i suoi attrezzi (servizi/pacchetto_tak.py).

Docker e' finto: costruisce, ferma e riaccende per finta, e ricorda di che versione e' ogni immagine. Il motore e' finto:
rifa' i contenitori con le immagini "corrente", e il TAK Server che parte aggiorna lo schema del database alla sua
versione (un file nel volume). Il TAK Server finto risponde con la versione delle immagini accese."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import finto  # noqa: E402
import impianto as lib  # noqa: E402
from prova_motore import ESEMPIO, RISPOSTE, autorita_finta  # noqa: E402

AZIONI = os.path.join(RADICE, "moduli", "nucleo-tak", "azioni")
SERVIZI = os.path.join(RADICE, "moduli", "nucleo-tak", "servizi")


def carica(nome, percorso):
    spec = importlib.util.spec_from_file_location(nome, percorso)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


pt = carica("pacchetto_tak_prova", os.path.join(SERVIZI, "pacchetto_tak.py"))
pacchetto = carica("pacchetto_azione_prova", os.path.join(AZIONI, "pacchetto.py"))

VECCHIO, NUOVO = "takserver-docker-hardened-5.8-RELEASE-103", "takserver-docker-hardened-5.9-RELEASE-2"
SEGRETI = {"TAK_DB_PASSWORD": "segreto-del-database-123", "TAK_CERT_PASSWORD": "segreto-dei-certificati-456"}
DOCKERFILE_SERVER = "FROM registry.example/ubi9-minimal\nRUN microdnf update -y && microdnf clean all\n"
DOCKERFILE_DB = ("FROM registry.example/ubi9\n"
                 "RUN dnf install -y https://download.postgresql.org/pub/repos/yum/reporpms/EL-9-x86_64/"
                 "pgdg-redhat-repo-latest.noarch.rpm \\\n"
                 "    && dnf -qy module disable postgresql\n"
                 "RUN dnf install -y postgresql15-server\n")

DOCKER_FINTO = r'''#!{python}
import json, os, sys
STATO, REGISTRO = {stato!r}, {registro!r}
a = sys.argv[1:]
with open(REGISTRO, "a") as f:
    f.write(" ".join(a) + "\n")
with open(STATO) as f:
    s = json.load(f)


def valore(chiave):
    return a[a.index(chiave) + 1]


c = a[0] if a else ""
uscita = 0
if c == "inspect":
    k = s["contenitori"].get(a[-1])
    modello = valore("-f")
    if k is None:
        uscita = 1
    elif ".Mounts" in modello:
        print(s["volume_nome"])
    elif ".State.Running" in modello:
        print("true" if k["stato"] == "running" else "false")
    else:
        print(k["stato"])
elif c == "volume":
    print(s["volume"])
elif c == "info":
    print(s["radice_docker"])
elif c == "stop":
    if a[-1] in s.get("non_si_ferma", []):
        uscita = 1
    elif a[-1] in s["contenitori"]:
        s["contenitori"][a[-1]]["stato"] = "exited"
elif c == "start":
    if a[-1] in s["contenitori"]:
        s["contenitori"][a[-1]]["stato"] = "running"
elif c == "build":
    etichetta, file = valore("-t"), valore("-f")
    repo = etichetta.split(":")[0]
    with open(file) as f:
        testo = f.read()
    guasto = s.get("guasti", {{}}).get(repo)
    if guasto and guasto.get("finche_manca", "\0") not in testo:
        print("#7 ERROR: " + guasto["testo"])
        uscita = 1
    else:
        s["contatore"] = s.get("contatore", 0) + 1
        ident = "sha256:%04d" % s["contatore"]
        with open(os.path.join("tak", "version.txt")) as f:
            versione = f.read().strip()
        s["immagini"][etichetta] = ident
        s["versioni"][ident] = versione
        s["pg"][ident] = s.get("pg_dei_pacchetti", {{}}).get(versione, "15")
        print("#9 naming to " + etichetta + " done")
elif c == "image" and a[1] == "inspect":
    uscita = 0 if a[2] in s["immagini"] else 1
elif c == "image" and a[1] == "ls":
    print("\n".join(e.split(":", 1)[1] for e in s["immagini"] if e.split(":", 1)[0] == a[-1]))
elif c == "image" and a[1] == "rm":
    if s["immagini"].pop(a[2], None) is None:
        uscita = 1
elif c == "tag":
    if a[1] in s["immagini"]:
        s["immagini"][a[2]] = s["immagini"][a[1]]
    else:
        uscita = 1
elif c == "run":
    print(s["pg"].get(s["immagini"].get(a[a.index("--entrypoint") + 2], ""), ""))
with open(STATO + ".tmp", "w") as f:
    json.dump(s, f)
os.replace(STATO + ".tmp", STATO)
sys.exit(uscita)
'''


def fai_zip(percorso, nome, versione, in_piu=()):
    """Un pacchetto finto fatto come quello di tak.gov: tutto dentro una cartella con il suo nome."""
    with zipfile.ZipFile(percorso, "w") as z:
        for dentro, testo in (("docker/Dockerfile.ca", "FROM x\n"), ("docker/Dockerfile.hardened-takserver", DOCKERFILE_SERVER),
                              ("docker/Dockerfile.hardened-takserver-db", DOCKERFILE_DB),
                              ("tak/version.txt", versione + "\n"), ("tak/CoreConfig.example.xml", ESEMPIO),
                              ("tak/TAKIgniteConfig.example.xml", "<ignite/>\n"), ("tak/configureInDocker.sh", "#!/bin/sh\n"),
                              ("tak/certs/cert-metadata.sh", "COUNTRY=US\nSTATE=${STATE}\n"), ("tak/certs/makeCert.sh", "#!/bin/sh\n"),
                              ("tak/db-utils/SchemaManager.jar", "jar " + versione + "\n"),
                              # come nel pacchetto vero (copyFullRetentionServiceSpec nel sorgente pubblico): le regole
                              # in conf/retention, in retention solo gli script, e l'elenco degli archivi delle missioni
                              ("tak/conf/retention/retention-policy.yml", "dataRetentionMap: {}\n"),
                              ("tak/conf/retention/retention-service.yml", 'cronExpression: "-"\n'),
                              ("tak/retention/takserver-retention.sh", "#!/bin/sh\n"),
                              ("tak/mission-archive/mission-store.yml", "missionArchiveStoreEntries:\n"), *in_piu):
            z.writestr(f"{nome}/{dentro}", testo)


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class Banco(unittest.TestCase):
    """Un server con il TAK Server 5.8 installato e acceso, e il pacchetto 5.9 caricato nella console."""

    def setUp(self):
        self.base = base = finto.cartella_temporanea(self)
        self.dati, self.lavoro = os.path.join(base, "dati"), os.path.join(base, "lavoro")
        self.radice = os.path.join(self.dati, "nucleo-tak")
        self.aperto = os.path.join(self.radice, "pacchetto-aperto")
        self.volume = os.path.join(base, "volume")
        self.registro, self.file_stato = os.path.join(base, "docker.txt"), os.path.join(base, "docker.json")
        segreti = os.path.join(base, "segreti.env")
        with open(segreti, "w") as f:
            f.write("".join(f"{k}={v}\n" for k, v in SEGRETI.items()))
        self.docker = os.path.join(base, "docker")
        with open(self.docker, "w") as f:
            f.write(DOCKER_FINTO.format(python=sys.executable, stato=self.file_stato, registro=self.registro))
        os.chmod(self.docker, 0o755)
        self.imp = lib.Impianto("campo", dominio="prova.esempio.org", lavoro=self.lavoro, segreti=segreti, dati=self.dati,
                                docker=self.docker)
        lib.scrivi_json(os.path.join(self.lavoro, "installati.json"), {"nucleo-tak": {"quando": 1, "acceso": True}})
        # il pacchetto in uso, aperto come lo apre l'installazione, con quello che il TAK Server ha creato lavorando
        os.makedirs(os.path.join(self.radice, "pacchetto"))
        vecchio_zip = os.path.join(base, VECCHIO + ".zip")
        fai_zip(vecchio_zip, VECCHIO, "5.8-RELEASE-103")
        pt.apri(vecchio_zip, self.aperto)
        self.scrivi(os.path.join(self.aperto, ".pacchetto"), VECCHIO + "\n")
        tak = os.path.join(self.aperto, "tak")
        shutil.rmtree(os.path.join(tak, "certs", "files"), ignore_errors=True)
        autorita_finta(os.path.join(tak, "certs", "files"), "prova-radice", "prova-intermedia")
        for nome in ("takit-servizi.pem", "takit-servizi.key"):
            self.scrivi(os.path.join(tak, "certs", "files", nome), "certificato dei moduli\n")
        self.scrivi(os.path.join(tak, "CoreConfig.xml"),
                    ESEMPIO.replace("<network>", "<network>\n        <!-- voce scritta su questo server -->"))
        self.scrivi(os.path.join(tak, "UserAuthenticationFile.xml"), '<UserAuthenticationFile><User identifier="admin"/>'
                                                                     '</UserAuthenticationFile>\n')
        self.scrivi(os.path.join(tak, "TAKIgniteConfig.xml"), "<ignite vecchia/>\n")
        self.scrivi(os.path.join(tak, "conf", "retention", "retention-policy.yml"), "dataRetentionMap: {cot: 2592000}\n")
        self.scrivi(os.path.join(tak, "conf", "retention", "retention-service.yml"), 'cronExpression: "0 30 2 * * *"\n')
        self.scrivi(os.path.join(tak, "mission-archive", "mission-store.yml"), "missionArchiveStoreEntries:\n- una\n")
        self.scrivi(os.path.join(tak, "mission-archive", "missione-1.zip"), "missione archiviata\n")
        self.scrivi(os.path.join(tak, "logs", "takserver-messaging.log"), "registro della 5.8\n")
        for p in ("messaging", "api"):
            self.scrivi(os.path.join(self.radice, "guardia", f"{p}.letto"), "123\n")
        # il database: i dati nel volume, con la versione dello schema scritta dal TAK Server che l'ha usato
        self.scrivi(os.path.join(self.volume, "PG_VERSION"), "15\n")
        self.scrivi(os.path.join(self.volume, "schema"), "5.8-RELEASE-103")
        self.scrivi(os.path.join(self.volume, "base", "16384", "1259"), "righe del database\n")
        self.carica_pacchetto(NUOVO, "5.9-RELEASE-2")
        self.salva({"contenitori": {pacchetto.SERVER: {"stato": "running", "id_immagine": "sha256:s1"},
                                    pacchetto.DATABASE: {"stato": "running", "id_immagine": "sha256:d1"}},
                    "immagini": {f"takit/takserver:{VECCHIO}": "sha256:s1", "takit/takserver:corrente": "sha256:s1",
                                 f"takit/tak-db:{VECCHIO}": "sha256:d1", "takit/tak-db:corrente": "sha256:d1"},
                    "versioni": {"sha256:s1": "5.8-RELEASE-103", "sha256:d1": "5.8-RELEASE-103"},
                    "pg": {"sha256:d1": "15"}, "volume_nome": "takit_nucleo-tak-db", "volume": self.volume,
                    "radice_docker": base})
        # il TAK Server finto, il motore finto, la porta dei dispositivi
        self.non_risponde, self.si_ferma, self.codici, self.accensioni = set(), set(), {}, []
        self.durante_l_accensione = None
        ascolto = socket.socket()
        ascolto.bind(("127.0.0.1", 0))
        ascolto.listen(64)
        self.addCleanup(ascolto.close)

        def accetta():
            while True:
                try:
                    c, _ = ascolto.accept()
                    c.close()
                except OSError:
                    return
        threading.Thread(target=accetta, daemon=True).start()
        for nome, valore in (("accendi", self.accendi_finto), ("versione_che_risponde", self.risponde_finto),
                             ("PORTA_DISPOSITIVI", ascolto.getsockname()[1]), ("PAUSA", 0.01), ("ATTESA_NUOVA", 2),
                             ("ATTESA_RITORNO", 2), ("MINIMO_NUOVA", 0), ("SPAZIO_IMMAGINI", 1 << 20),
                             ("MARGINE", 1 << 20), ("TEMPI", {"aggiorna": 3600, "torna": 3600})):
            p = mock.patch.object(pacchetto, nome, valore)
            p.start()
            self.addCleanup(p.stop)
        ambiente = {"TAKIT_DATI": self.dati, "TAKIT_SEGRETI": segreti, "TAKIT_DOCKER": self.docker,
                    "TAKIT_DOMINIO": "prova.esempio.org", "TAKIT_IMPIANTO": ""}
        ambiente.update({"TAKIT_RISPOSTA_" + k: v for k, v in RISPOSTE.items()})
        p = mock.patch.dict(os.environ, ambiente)
        p.start()
        self.addCleanup(p.stop)

    # ---- attrezzi del banco

    @staticmethod
    def scrivi(percorso, testo):
        os.makedirs(os.path.dirname(percorso), exist_ok=True)
        with open(percorso, "w") as f:
            f.write(testo)

    @staticmethod
    def leggi(percorso):
        with open(percorso) as f:
            return f.read()

    def stato(self):
        with open(self.file_stato) as f:
            return json.load(f)

    def salva(self, s):
        with open(self.file_stato, "w") as f:
            json.dump(s, f)

    def chiamate(self):
        return self.leggi(self.registro) if os.path.exists(self.registro) else ""

    def carica_pacchetto(self, nome, versione, in_piu=()):
        cartella = os.path.join(self.radice, "pacchetto")
        for vecchio in os.listdir(cartella):
            os.unlink(os.path.join(cartella, vecchio))
        fai_zip(os.path.join(cartella, nome + ".zip"), nome, versione, in_piu)
        lib.scrivi_json(os.path.join(self.lavoro, "pacchetti.json"), {"nucleo-tak": {"nome": nome + ".zip"}})

    def accendi_finto(self, posto):
        """Il motore: contenitori rifatti con le immagini "corrente"; il TAK Server, partendo, aggiorna lo schema."""
        s = self.stato()
        for nome, immagine in ((pacchetto.DATABASE, "takit/tak-db:corrente"), (pacchetto.SERVER, "takit/takserver:corrente")):
            s["contenitori"][nome] = {"stato": "running", "id_immagine": s["immagini"].get(immagine, "")}
        v = s["versioni"].get(s["contenitori"][pacchetto.SERVER]["id_immagine"], "")
        schema = self.schema()
        if v and (pt.chiave(schema) is None or pt.chiave(v) > pt.chiave(schema)):
            self.scrivi(os.path.join(self.volume, "schema"), v)       # lo schema si aggiorna, non torna mai indietro
        if v in self.si_ferma:
            s["contenitori"][pacchetto.SERVER]["stato"] = "exited"
        self.salva(s)
        self.accensioni.append(v)
        print(f"    motore finto: acceso il TAK Server {v}")
        if self.durante_l_accensione:
            self.durante_l_accensione(v)
        return self.codici.get(v, 0)

    def risponde_finto(self, posto):
        s = self.stato()
        k = s["contenitori"].get(pacchetto.SERVER, {})
        v = s["versioni"].get(k.get("id_immagine"), "")
        if k.get("stato") != "running" or not v or v in self.non_risponde:
            return ""
        # quello che e' montato in /opt/tak: senza i certificati il TAK Server non risponderebbe
        if not os.path.isfile(os.path.join(self.aperto, "tak", "certs", "files", "ca.pem")):
            return ""
        return f"TAK Server {v}-HEAD"

    def lancia(self, comando="aggiorna"):
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            codice = pacchetto.aggiorna(self.imp) if comando == "aggiorna" else pacchetto.torna(self.imp)
        testo = uscita.getvalue()
        for v in SEGRETI.values():
            self.assertNotIn(v, testo + self.chiamate(), "un segreto e' finito sullo schermo o sulla riga di comando")
        return codice, testo

    def breve(self, testo):
        return testo[testo.rindex("== In breve"):]

    def versione_in_uso(self):
        return self.leggi(os.path.join(self.aperto, "tak", "version.txt")).strip()

    def schema(self):
        return self.leggi(os.path.join(self.volume, "schema"))

    def corrente(self, repo="takit/takserver"):
        s = self.stato()
        return s["versioni"].get(s["immagini"].get(f"{repo}:corrente", ""), "")


class Aggiornamento(Banco):

    def test_passa_alla_versione_nuova_tenendo_certificati_utenti_configurazione_e_database(self):
        certificati = sorted(os.listdir(os.path.join(self.aperto, "tak", "certs", "files")))
        chiave = self.leggi(os.path.join(self.aperto, "tak", "certs", "files", "prova-intermedia.key"))
        codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        breve = self.breve(testo)
        self.assertIn("✔ Il TAK Server è passato dalla 5.8-RELEASE-103 alla 5.9-RELEASE-2.", breve)
        self.assertIn("sui telefoni non serve alcuna operazione", breve)
        self.assertIn("\"Torna al pacchetto di prima\"", breve)
        self.assertIn("Il punto di ritorno adesso è la 5.8-RELEASE-103, che funzionava", breve)
        self.assertFalse(os.path.exists(os.path.join(self.radice, "tentativo")))
        # la versione nuova, con quello che e' di questo server
        tak = os.path.join(self.aperto, "tak")
        self.assertEqual(self.versione_in_uso(), "5.9-RELEASE-2")
        self.assertEqual(self.leggi(os.path.join(self.aperto, ".pacchetto")).strip(), NUOVO)
        self.assertEqual(sorted(os.listdir(os.path.join(tak, "certs", "files"))), certificati)
        self.assertEqual(self.leggi(os.path.join(tak, "certs", "files", "prova-intermedia.key")), chiave)
        self.assertIn('identifier="admin"', self.leggi(os.path.join(tak, "UserAuthenticationFile.xml")))
        configurazione = self.leggi(os.path.join(tak, "CoreConfig.xml"))
        self.assertIn("voce scritta su questo server", configurazione)
        self.assertIn(f'password="{SEGRETI["TAK_DB_PASSWORD"]}"', configurazione)      # scritta come all'installazione
        # le regole impostate su questo server restano, anche se il pacchetto nuovo porta le sue (tutto "per sempre")
        self.assertEqual(self.leggi(os.path.join(tak, "conf", "retention", "retention-policy.yml")),
                         "dataRetentionMap: {cot: 2592000}\n")
        self.assertEqual(self.leggi(os.path.join(tak, "conf", "retention", "retention-service.yml")),
                         'cronExpression: "0 30 2 * * *"\n')
        self.assertTrue(os.path.isfile(os.path.join(tak, "retention", "takserver-retention.sh")))   # gli script: i nuovi
        self.assertTrue(os.path.isfile(os.path.join(tak, "mission-archive", "missione-1.zip")))
        self.assertIn("- una", self.leggi(os.path.join(tak, "mission-archive", "mission-store.yml")))
        self.assertFalse(os.path.exists(os.path.join(tak, "TAKIgniteConfig.xml")))      # la versione nuova lo rifa'
        self.assertEqual(os.listdir(os.path.join(tak, "logs")), [])                     # i registri restano con la 5.8
        self.assertIn("COUNTRY=IT", self.leggi(os.path.join(tak, "certs", "cert-metadata.sh")))
        self.assertTrue(os.access(os.path.join(tak, "configureInDocker.sh"), os.X_OK))
        # il database e' quello di prima, aggiornato dal TAK Server nuovo; la copia per tornare indietro e' della 5.8
        self.assertEqual(self.schema(), "5.9-RELEASE-2")
        self.assertEqual(self.leggi(os.path.join(self.volume, "base", "16384", "1259")), "righe del database\n")
        prima = os.path.join(self.radice, "prima")
        self.assertEqual(self.leggi(os.path.join(prima, "database", "schema")), "5.8-RELEASE-103")
        self.assertEqual(self.leggi(os.path.join(prima, "pacchetto", "tak", "version.txt")).strip(), "5.8-RELEASE-103")
        self.assertEqual(self.leggi(os.path.join(prima, "pacchetto", "tak", "logs", "takserver-messaging.log")),
                         "registro della 5.8\n")
        scheda = lib.leggi_json(os.path.join(prima, "prima.json"))
        self.assertEqual((scheda["versione"], scheda["etichetta"], scheda["verso"]), ("5.8-RELEASE-103", VECCHIO, NUOVO))
        # le immagini: costruite da capo mentre il TAK Server lavorava, poi lo scambio, a TAK Server fermo
        chiamate = self.chiamate()
        for immagine, file in (("takit/tak-db", "docker/Dockerfile.hardened-takserver-db"),
                               ("takit/takserver", "docker/Dockerfile.hardened-takserver")):
            self.assertIn(f"build --progress=plain --pull --no-cache -t {immagine}:{NUOVO} -f {file} .", chiamate)
            self.assertIn(f"tag {immagine}:{NUOVO} {immagine}:corrente", chiamate)
        costruita = chiamate.index(f"-t takit/takserver:{NUOVO}")
        fermo_server = chiamate.index(f"stop -t 60 {pacchetto.SERVER}")
        self.assertLess(costruita, fermo_server)
        self.assertLess(fermo_server, chiamate.index(f"stop -t 60 {pacchetto.DATABASE}"))
        self.assertEqual((self.corrente(), self.corrente("takit/tak-db")), ("5.9-RELEASE-2", "5.9-RELEASE-2"))
        self.assertIn(f"takit/takserver:{VECCHIO}", self.stato()["immagini"])          # per tornare indietro
        self.assertEqual(self.accensioni, ["5.9-RELEASE-2"])
        # niente resta a meta'
        for resto in ("aggiornamento.json", "pacchetto-nuovo", "pacchetto-tolto", "da-riavviare",
                      os.path.join("guardia", "messaging.letto"), os.path.join("guardia", "api.letto")):
            self.assertFalse(os.path.exists(os.path.join(self.radice, resto)), resto)
        self.assertFalse(os.path.exists(os.path.join(self.lavoro, "pausa-avvisi.json")))

    def test_se_la_versione_nuova_non_risponde_rimette_tutto_com_era(self):
        self.non_risponde = {"5.9-RELEASE-2"}
        codice, testo = self.lancia()
        self.assertEqual(codice, 1, testo)
        breve = self.breve(testo)
        self.assertIn("ERRORE: la versione 5.9-RELEASE-2 non è ripartita come doveva", breve)
        self.assertIn("Il TAK Server è stato ripristinato com'era, con la 5.8-RELEASE-103 e il database precedente", breve)
        self.assertEqual(self.versione_in_uso(), "5.8-RELEASE-103")
        # il TAK Server nuovo aveva gia' aggiornato lo schema: il database torna quello di prima dello scambio
        self.assertEqual(self.schema(), "5.8-RELEASE-103")
        self.assertEqual(self.accensioni, ["5.9-RELEASE-2", "5.8-RELEASE-103"])
        self.assertEqual(self.corrente(), "5.8-RELEASE-103")
        self.assertNotIn(f"takit/takserver:{NUOVO}", self.stato()["immagini"])
        self.assertFalse(os.path.exists(os.path.join(self.radice, "prima")))
        self.assertFalse(os.path.exists(os.path.join(self.radice, "tentativo")))
        self.assertFalse(os.path.exists(os.path.join(self.radice, "aggiornamento.json")))
        self.assertIn("Un punto di ritorno non c'era e non c'è", breve)
        # la cartella del tentativo resta, con i suoi registri, per chi deve capire che cosa non andava
        tolto = os.path.join(self.radice, "pacchetto-tolto")
        self.assertEqual(self.leggi(os.path.join(tolto, "tak", "version.txt")).strip(), "5.9-RELEASE-2")
        self.assertIn(os.path.join(tolto, "tak", "logs"), breve)
        self.assertTrue(os.path.isfile(os.path.join(self.aperto, "tak", "logs", "takserver-messaging.log")))

    def test_un_tentativo_non_riuscito_lascia_il_punto_di_ritorno_alla_versione_che_funzionava(self):
        codice, testo = self.lancia()                                       # 5.8 -> 5.9-2, riesce
        self.assertEqual(codice, 0, testo)
        self.carica_pacchetto("takserver-docker-hardened-5.9-RELEASE-7", "5.9-RELEASE-7")
        self.non_risponde = {"5.9-RELEASE-7"}
        codice, testo = self.lancia()                                       # 5.9-2 -> 5.9-7, non risponde
        self.assertEqual(codice, 1, testo)
        breve = self.breve(testo)
        self.assertIn("Il TAK Server è stato ripristinato com'era, con la 5.9-RELEASE-2", breve)
        self.assertIn("Il punto di ritorno non è cambiato: è ancora la 5.8-RELEASE-103", breve)
        self.assertEqual(self.versione_in_uso(), "5.9-RELEASE-2")
        self.assertEqual(self.schema(), "5.9-RELEASE-2")                   # il database del tentativo, rimesso
        prima = os.path.join(self.radice, "prima")
        self.assertEqual(lib.leggi_json(os.path.join(prima, "prima.json"))["versione"], "5.8-RELEASE-103")
        self.assertEqual(self.leggi(os.path.join(prima, "database", "schema")), "5.8-RELEASE-103")
        self.assertEqual(self.leggi(os.path.join(prima, "pacchetto", "tak", "version.txt")).strip(), "5.8-RELEASE-103")
        self.assertIn(f"takit/takserver:{VECCHIO}", self.stato()["immagini"])     # le immagini per tornarci
        self.assertFalse(os.path.exists(os.path.join(self.radice, "tentativo")))
        # e ci si torna davvero, con il suo database
        self.accensioni = []
        codice, testo = self.lancia("torna")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Il TAK Server è tornato alla 5.8-RELEASE-103", self.breve(testo))
        self.assertEqual((self.versione_in_uso(), self.schema()), ("5.8-RELEASE-103", "5.8-RELEASE-103"))
        self.assertEqual(self.accensioni, ["5.8-RELEASE-103"])

    def test_la_copia_di_un_tentativo_senza_diario_non_si_tocca(self):
        os.makedirs(os.path.join(self.radice, "tentativo", "database"))
        codice, testo = self.lancia()
        self.assertEqual(codice, 2, testo)
        self.assertIn("senza il suo diario", testo)
        self.assertTrue(os.path.isdir(os.path.join(self.radice, "tentativo", "database")))
        self.assertNotIn("build", self.chiamate())

    def test_lo_spazio_non_conta_il_punto_di_ritorno(self):
        codice, testo = self.lancia()                                       # un punto di ritorno, la 5.8
        self.assertEqual(codice, 0, testo)
        self.scrivi(os.path.join(self.volume, "base", "16384", "grande"), "x" * (20 << 20))
        self.carica_pacchetto("takserver-docker-hardened-5.9-RELEASE-7", "5.9-RELEASE-7")
        z = os.path.join(self.radice, "pacchetto", "takserver-docker-hardened-5.9-RELEASE-7.zip")
        tak = os.path.join(self.aperto, "tak")
        quali = pacchetto.da_portare(tak, pacchetto.nomi_in_tak(z))
        per_preparare = (pt.grandezza_aperto(z) + sum(pacchetto.occupa(os.path.join(tak, q)) for q in quali)
                         + pacchetto.SPAZIO_IMMAGINI + pacchetto.MARGINE)
        # abbastanza per preparare, non per la copia del database (20 MB): il punto di ritorno non si toglie per farci posto
        liberi = per_preparare + (10 << 20)
        with mock.patch.object(pacchetto, "libero", lambda percorso: (liberi, os.stat(self.base).st_dev)):
            codice, testo = self.lancia()
        self.assertEqual(codice, 2, testo)
        self.assertIn("Il punto di ritorno di adesso (la 5.8-RELEASE-103,", testo)
        self.assertIn("resta finché l'aggiornamento non è riuscito", testo)
        self.assertNotIn("build", self.chiamate().split("-t takit/takserver:" + NUOVO)[-1])
        self.assertEqual(lib.leggi_json(os.path.join(self.radice, "prima", "prima.json"))["versione"], "5.8-RELEASE-103")

    def test_se_il_tak_server_nuovo_si_ferma_non_aspetta_tutto_il_tempo(self):
        self.si_ferma = {"5.9-RELEASE-2"}
        with mock.patch.object(pacchetto, "ATTESA_NUOVA", 60):
            inizio = time.monotonic()
            codice, testo = self.lancia()
        self.assertEqual(codice, 1, testo)
        self.assertLess(time.monotonic() - inizio, 30)
        self.assertIn("il contenitore del TAK Server si è fermato", testo)
        self.assertEqual(self.versione_in_uso(), "5.8-RELEASE-103")
        # e se il motore dice subito che non e' riuscito, non si aspetta per niente
        self.codici = {"5.9-RELEASE-2": 1}
        self.accensioni = []
        with mock.patch.object(pacchetto, "ATTESA_NUOVA", 60):
            codice, testo = self.lancia()
        self.assertEqual(codice, 1, testo)
        self.assertIn("l'accensione non è riuscita", testo)
        self.assertEqual(self.accensioni, ["5.9-RELEASE-2", "5.8-RELEASE-103"])

    def test_un_pacchetto_piu_vecchio_non_si_installa(self):
        self.carica_pacchetto("takserver-docker-hardened-5.7-RELEASE-40", "5.7-RELEASE-40")
        codice, testo = self.lancia()
        self.assertEqual(codice, 2, testo)
        self.assertIn("è più vecchio di quello in uso (5.8-RELEASE-103)", testo)
        self.assertIn("Nessuna modifica.", testo)
        self.assertNotIn("build", self.chiamate())
        self.assertNotIn("stop", self.chiamate())
        self.assertEqual(self.versione_in_uso(), "5.8-RELEASE-103")

    def test_con_lo_stesso_pacchetto_rifa_le_immagini_con_gli_aggiornamenti_di_sicurezza(self):
        self.carica_pacchetto(VECCHIO, "5.8-RELEASE-103")
        codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Immagini del TAK Server rifatte dal pacchetto 5.8-RELEASE-103", self.breve(testo))
        etichetta = self.leggi(os.path.join(self.aperto, ".etichetta")).strip()
        self.assertRegex(etichetta, rf"^{VECCHIO}-r\d{{14}}$")
        self.assertIn(f"build --progress=plain --pull --no-cache -t takit/takserver:{etichetta} ", self.chiamate())
        immagini = self.stato()["immagini"]
        self.assertEqual(immagini["takit/takserver:corrente"], immagini[f"takit/takserver:{etichetta}"])
        self.assertNotEqual(immagini["takit/takserver:corrente"], "sha256:s1")
        self.assertIn(f"takit/takserver:{VECCHIO}", immagini)                     # quelle di prima, per tornare
        self.assertEqual(self.versione_in_uso(), "5.8-RELEASE-103")
        # rifatte di nuovo: quelle di due volte fa non servono piu'
        time.sleep(1.1)
        codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        immagini = self.stato()["immagini"]
        self.assertNotIn(f"takit/takserver:{VECCHIO}", immagini)
        self.assertIn(f"takit/takserver:{etichetta}", immagini)
        self.assertEqual(lib.leggi_json(os.path.join(self.radice, "prima", "prima.json"))["etichetta"], etichetta)

    def test_con_un_altro_postgresql_non_tocca_niente(self):
        s = self.stato()
        s["pg_dei_pacchetti"] = {"5.9-RELEASE-2": "17"}
        self.salva(s)
        codice, testo = self.lancia()
        self.assertEqual(codice, 1, testo)
        self.assertIn("usa PostgreSQL 17 e i dati di questo server sono di PostgreSQL 15", testo)
        self.assertIn("Il TAK Server non è stato modificato", testo)
        self.assertNotIn("stop", self.chiamate())
        self.assertNotIn(f"takit/tak-db:{NUOVO}", self.stato()["immagini"])
        self.assertFalse(os.path.exists(os.path.join(self.radice, "pacchetto-nuovo")))
        self.assertFalse(os.path.exists(os.path.join(self.radice, "aggiornamento.json")))
        self.assertEqual(self.stato()["contenitori"][pacchetto.SERVER]["stato"], "running")
        # la configurazione del pacchetto nuovo e' stata scritta a TAK Server acceso, ma non era per lui
        self.assertFalse(os.path.exists(os.path.join(self.radice, "da-riavviare")))

    def test_un_guaio_noto_della_costruzione_si_corregge_e_si_riprova(self):
        s = self.stato()
        s["guasti"] = {"takit/takserver": {"testo": "error: cannot install the best update candidate for package curl",
                                           "finche_manca": "--nobest"},
                       "takit/tak-db": {"testo": "Curl error (22): Status code: 404 for https://download.postgresql.org/"
                                                 "pub/repos/yum/15/redhat/rhel-9.6-x86_64/repodata/repomd.xml (pgdg15)",
                                        "finche_manca": pt.SEGNO_PGDG}}
        self.salva(s)
        codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        self.assertIn("corretto Dockerfile.hardened-takserver: \"microdnf update --nobest\"", testo)
        self.assertIn("corretto Dockerfile.hardened-takserver-db: archivi di PostgreSQL", testo)
        self.assertIn("RUN microdnf update -y --nobest &&",
                      self.leggi(os.path.join(self.aperto, "docker", "Dockerfile.hardened-takserver")))
        self.assertEqual(self.chiamate().count(f"-t takit/takserver:{NUOVO}"), 2)
        self.assertTrue(os.path.isfile(os.path.join(self.radice, "costruzione", "takserver-aggiornamento.log.primo-tentativo")))

    def test_una_costruzione_che_non_riesce_lascia_il_tak_server_com_era(self):
        s = self.stato()
        s["guasti"] = {"takit/tak-db": {"testo": "un guaio che nessuno conosce"}}
        self.salva(s)
        self.scrivi(os.path.join(self.radice, "da-riavviare"), "")      # un riavvio chiesto prima, per quello in uso
        codice, testo = self.lancia()
        self.assertEqual(codice, 1, testo)
        self.assertIn("ERRORE: Impossibile costruire l'immagine del database.", testo)
        self.assertIn("un guaio che nessuno conosce", testo)                   # la fine del registro, dove sta il motivo
        self.assertIn("Il TAK Server non è stato modificato", testo)
        self.assertNotIn("stop", self.chiamate())
        self.assertEqual(self.versione_in_uso(), "5.8-RELEASE-103")
        self.assertFalse(os.path.exists(os.path.join(self.radice, "pacchetto-nuovo")))
        self.assertTrue(os.path.exists(os.path.join(self.radice, "da-riavviare")))      # resta: non era nostro

    def test_si_parte_solo_da_un_tak_server_che_risponde(self):
        self.non_risponde = {"5.8-RELEASE-103"}
        codice, testo = self.lancia()
        self.assertEqual(codice, 2, testo)
        self.assertIn("deve rispondere con la sua versione", testo)
        self.assertNotIn("build", self.chiamate())
        s = self.stato()
        s["contenitori"][pacchetto.DATABASE]["stato"] = "exited"
        self.salva(s)
        self.non_risponde = set()
        codice, testo = self.lancia()
        self.assertEqual(codice, 2, testo)
        self.assertIn("ERRORE: Il TAK Server non è acceso", testo)

    def test_senza_pacchetto_caricato_o_senza_spazio_non_si_comincia(self):
        os.unlink(os.path.join(self.radice, "pacchetto", NUOVO + ".zip"))
        codice, testo = self.lancia()
        self.assertEqual(codice, 2)
        self.assertIn("ERRORE: Nessun pacchetto caricato", testo)
        self.carica_pacchetto(NUOVO, "5.9-RELEASE-2")
        with mock.patch.object(pacchetto, "SPAZIO_IMMAGINI", 6 << 30), \
                mock.patch.object(pacchetto, "libero", lambda percorso: (2 << 30, os.stat(self.base).st_dev)):
            codice, testo = self.lancia()
        self.assertEqual(codice, 2, testo)
        self.assertIn("ERRORE: Sul disco ci sono 2,0 GB liberi", testo)
        self.assertNotIn("build", self.chiamate())

    def test_un_pacchetto_non_per_docker_si_rifiuta(self):
        cartella = os.path.join(self.radice, "pacchetto")
        os.unlink(os.path.join(cartella, NUOVO + ".zip"))
        with zipfile.ZipFile(os.path.join(cartella, NUOVO + ".zip"), "w") as z:
            z.writestr(f"{NUOVO}/tak/version.txt", "5.9-RELEASE-2\n")
        codice, testo = self.lancia()
        self.assertEqual(codice, 2, testo)
        self.assertIn("non è quello \"hardened\" per Docker", testo)

    def test_se_il_tempo_non_basta_per_tornare_indietro_non_si_comincia(self):
        dopo = pacchetto.serve_dopo_la_preparazione(0)
        with mock.patch.object(pacchetto, "TEMPI", {"aggiorna": dopo + 300, "torna": 3600}):
            codice, testo = self.lancia()
        self.assertEqual(codice, 1, testo)
        self.assertIn("ERRORE: Non resta abbastanza tempo per costruire le immagini nuove", testo)
        self.assertNotIn("stop", self.chiamate())
        self.assertEqual(self.versione_in_uso(), "5.8-RELEASE-103")

    def test_mentre_il_tak_server_e_fermo_avvisi_in_pausa_e_nessun_backup(self):
        import copie
        import salute
        self.imp.copie = {"cartella": os.path.join(self.base, "copie"), "tieni": 3}
        visto = {}

        def durante(versione):
            visto["pausa"] = salute.pausa_fino(self.imp) - time.time()
            try:
                with copie.blocco(self.imp):
                    visto["backup"] = "possibile"
            except copie.Occupato:
                visto["backup"] = "bloccato"
        self.durante_l_accensione = durante
        # chi amministra aveva gia' sospeso gli avvisi per 20 minuti: dopo, la sua pausa resta
        sua = {"fino": int(time.time()) + 1200, "da": int(time.time()) - 60}
        lib.scrivi_json(os.path.join(self.lavoro, "pausa-avvisi.json"), sua)
        with mock.patch.object(pacchetto, "fai_il_backup", lambda posto: "takit-20261121-101500"):
            codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        self.assertGreater(visto["pausa"], 90 * 60)
        self.assertEqual(visto["backup"], "bloccato")
        self.assertEqual(lib.leggi_json(os.path.join(self.lavoro, "pausa-avvisi.json")), sua)
        self.assertIn("Backup preliminare eseguito: takit-20261121-101500.", self.breve(testo))
        with copie.blocco(self.imp):
            pass                                  # e il blocco e' stato lasciato


class Backup(Banco):

    def setUp(self):
        super().setUp()
        self.imp.copie = {"cartella": os.path.join(self.base, "copie"), "tieni": 3}
        self.imp.file = os.path.join(self.base, "impianto.json")

    def lancia_backup(self, esito):
        def copia(posto, comando):
            self.assertEqual(comando[1:4], [os.path.join(RADICE, "strumenti", "copie.py"), "copia", "--impianto"])
            if esito is not None:
                lib.scrivi_json(os.path.join(self.lavoro, "copie.json"), esito)
            return 0
        uscita = io.StringIO()
        with mock.patch.object(pacchetto, "lancia_rientrato", copia), contextlib.redirect_stdout(uscita):
            return pacchetto.fai_il_backup(pacchetto.Posto(self.imp)), uscita.getvalue()

    def test_il_backup_di_prima(self):
        adesso = int(time.time())
        nome, _ = self.lancia_backup({"quando": adesso, "riuscita": True, "completa": True,
                                      "file": "takit-20261121-101500.tar.gz.gpg"})
        self.assertEqual(nome, "takit-20261121-101500")
        nome, testo = self.lancia_backup({"quando": adesso, "riuscita": True, "completa": False,
                                          "file": "takit-20261121-101501.tar.gz.gpg"})
        self.assertEqual(nome, "takit-20261121-101501")
        self.assertIn("Backup incompleto", testo)
        with self.assertRaises(pacchetto.Errore):
            self.lancia_backup({"quando": adesso, "riuscita": False, "file": ""})
        # un esito vecchio, di un altro backup, non vale: questo non ha scritto niente
        lib.scrivi_json(os.path.join(self.lavoro, "copie.json"),
                        {"quando": adesso - 3600, "riuscita": True, "completa": True, "file": "takit-vecchio.tar.gz.gpg"})
        with self.assertRaises(pacchetto.Errore):
            self.lancia_backup(None)

    def test_se_il_backup_non_riesce_non_si_comincia(self):
        uscita = io.StringIO()
        with mock.patch.object(pacchetto, "lancia_rientrato", lambda posto, comando: 2), contextlib.redirect_stdout(uscita):
            codice = pacchetto.aggiorna(self.imp)
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: Backup preliminare non riuscito", uscita.getvalue())
        self.assertNotIn("build", self.chiamate())


class TornaIndietro(Banco):

    def aggiornato(self):
        codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        # dopo l'aggiornamento: un utente nuovo, un certificato nuovo, la configurazione cambiata, dati nuovi
        tak = os.path.join(self.aperto, "tak")
        self.scrivi(os.path.join(tak, "UserAuthenticationFile.xml"), '<UserAuthenticationFile><User identifier="admin"/>'
                                                                     '<User identifier="nuovo"/></UserAuthenticationFile>\n')
        self.scrivi(os.path.join(tak, "certs", "files", "ponte-meshtastic.pem"), "certificato fatto dopo\n")
        configurazione = self.leggi(os.path.join(tak, "CoreConfig.xml"))
        self.scrivi(os.path.join(tak, "CoreConfig.xml"), configurazione.replace("<network>", "<network><!-- dopo -->"))
        self.scrivi(os.path.join(self.volume, "base", "16384", "1259"), "righe arrivate dopo\n")
        self.accensioni = []

    def test_torna_al_pacchetto_e_al_database_di_prima(self):
        self.aggiornato()
        codice, testo = self.lancia("torna")
        self.assertEqual(codice, 0, testo)
        breve = self.breve(testo)
        self.assertIn("✔ Il TAK Server è tornato alla 5.8-RELEASE-103", breve)
        self.assertIn("non c'è più", breve)
        self.assertEqual(self.versione_in_uso(), "5.8-RELEASE-103")
        self.assertEqual(self.schema(), "5.8-RELEASE-103")
        self.assertEqual(self.leggi(os.path.join(self.volume, "base", "16384", "1259")), "righe del database\n")
        tak = os.path.join(self.aperto, "tak")
        # certificati e utenti di adesso; la configurazione di prima, che la versione vecchia sa leggere
        self.assertIn('identifier="nuovo"', self.leggi(os.path.join(tak, "UserAuthenticationFile.xml")))
        self.assertTrue(os.path.isfile(os.path.join(tak, "certs", "files", "ponte-meshtastic.pem")))
        configurazione = self.leggi(os.path.join(tak, "CoreConfig.xml"))
        self.assertNotIn("<!-- dopo -->", configurazione)
        self.assertIn("voce scritta su questo server", configurazione)
        self.assertEqual(self.corrente(), "5.8-RELEASE-103")
        self.assertNotIn(f"takit/takserver:{NUOVO}", self.stato()["immagini"])
        self.assertEqual(self.accensioni, ["5.8-RELEASE-103"])
        self.assertFalse(os.path.exists(os.path.join(self.radice, "prima")))
        self.assertFalse(os.path.exists(os.path.join(self.radice, "aggiornamento.json")))
        self.assertIn(f"Il pacchetto caricato resta {NUOVO}", breve)
        # una seconda volta non c'e' piu' niente a cui tornare
        codice, testo = self.lancia("torna")
        self.assertEqual(codice, 2, testo)
        self.assertIn("nessun pacchetto precedente a cui tornare", testo)

    def test_senza_un_aggiornamento_non_c_e_niente_a_cui_tornare(self):
        codice, testo = self.lancia("torna")
        self.assertEqual(codice, 2, testo)
        self.assertIn("nessun pacchetto precedente a cui tornare", testo)
        self.assertNotIn("stop", self.chiamate())

    def test_le_immagini_di_prima_tolte_le_rifa_la_preparazione(self):
        self.aggiornato()
        s = self.stato()
        for repo in ("takit/takserver", "takit/tak-db"):
            del s["immagini"][f"{repo}:{VECCHIO}"]
        self.salva(s)
        rifatte = []

        def accendi_con_preparazione(posto):
            # la preparazione (servizi/prepara.sh) rifa' le immagini che mancano per il pacchetto in uso
            s = self.stato()
            for repo in ("takit/takserver", "takit/tak-db"):
                if f"{repo}:{VECCHIO}" not in s["immagini"]:
                    s["contatore"] = s.get("contatore", 0) + 1
                    ident = "sha256:r%d" % s["contatore"]
                    s["immagini"][f"{repo}:{VECCHIO}"] = s["immagini"][f"{repo}:corrente"] = ident
                    s["versioni"][ident] = "5.8-RELEASE-103"
                    rifatte.append(repo)
            self.salva(s)
            return self.accendi_finto(posto)
        with mock.patch.object(pacchetto, "accendi", accendi_con_preparazione):
            codice, testo = self.lancia("torna")
        self.assertEqual(codice, 0, testo)
        self.assertIn("le immagini precedenti non sono più presenti", testo)
        self.assertEqual(rifatte, ["takit/takserver", "takit/tak-db"])
        self.assertEqual(self.corrente(), "5.8-RELEASE-103")


class Interrotto(Banco):
    """Un aggiornamento interrotto a meta' (server spento, pulsante fermato): lo sistema il pulsante premuto dopo."""

    def interrompi_all_accensione(self):
        class Spento(BaseException):
            pass

        def spento(versione):
            raise Spento()
        self.durante_l_accensione = spento
        with self.assertRaises(Spento), contextlib.redirect_stdout(io.StringIO()):
            pacchetto.aggiorna(self.imp)
        self.durante_l_accensione = None
        self.assertEqual(lib.leggi_json(os.path.join(self.radice, "aggiornamento.json"))["fase"], "avvio")
        self.accensioni = []

    def test_interrotto_dopo_l_accensione_con_la_versione_nuova_che_risponde_si_chiude_come_riuscito(self):
        self.interrompi_all_accensione()
        codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        self.assertIn("si era interrotto dopo l'accensione, ma la versione nuova risponde: registrato come riuscito",
                      testo)
        self.assertEqual(self.versione_in_uso(), "5.9-RELEASE-2")
        self.assertEqual(self.accensioni, ["5.9-RELEASE-2"])            # i passi dopo l'accensione, finiti
        self.assertFalse(os.path.exists(os.path.join(self.radice, "aggiornamento.json")))
        self.assertTrue(os.path.isdir(os.path.join(self.radice, "prima", "pacchetto")))   # si puo' ancora tornare

    def test_interrotto_dopo_l_accensione_con_la_versione_nuova_che_non_risponde_si_torna_com_era(self):
        self.interrompi_all_accensione()
        self.non_risponde = {"5.9-RELEASE-2"}
        codice, testo = self.lancia("torna")
        self.assertEqual(codice, 0, testo)
        self.assertIn("si è interrotto a metà", testo)
        self.assertIn("✔ Il TAK Server è com'era prima che cominciasse, con la 5.8-RELEASE-103 e il database di quel "
                      "momento", testo)
        self.assertEqual((self.versione_in_uso(), self.schema()), ("5.8-RELEASE-103", "5.8-RELEASE-103"))
        self.assertFalse(os.path.exists(os.path.join(self.radice, "aggiornamento.json")))

    def test_interrotto_nello_scambio_delle_cartelle(self):
        # il diario dice "scambio": la cartella in uso e' gia' stata messa da parte, quella nuova non e' ancora al suo posto
        nuovo = os.path.join(self.radice, "pacchetto-nuovo")
        tentativo = os.path.join(self.radice, "tentativo")
        os.makedirs(tentativo)
        os.rename(self.aperto, os.path.join(tentativo, "pacchetto"))
        shutil.copytree(self.volume, os.path.join(tentativo, "database"))
        # un punto di ritorno di un aggiornamento riuscito prima (la 5.7): non si tocca
        prima = os.path.join(self.radice, "prima")
        os.makedirs(os.path.join(prima, "database"))
        fai_zip(os.path.join(self.base, "v.zip"), "takserver-docker-hardened-5.7-RELEASE-40", "5.7-RELEASE-40")
        pt.apri(os.path.join(self.base, "v.zip"), os.path.join(prima, "pacchetto"))
        self.scrivi(os.path.join(prima, "pacchetto", ".pacchetto"), "takserver-docker-hardened-5.7-RELEASE-40\n")
        lib.scrivi_json(os.path.join(prima, "prima.json"), {"nome": "takserver-docker-hardened-5.7-RELEASE-40",
                                                            "versione": "5.7-RELEASE-40", "quando": 1,
                                                            "etichetta": "takserver-docker-hardened-5.7-RELEASE-40"})
        fai_zip(os.path.join(self.base, "n.zip"), NUOVO, "5.9-RELEASE-2")
        pt.apri(os.path.join(self.base, "n.zip"), nuovo)
        s = self.stato()
        for k in s["contenitori"].values():
            k["stato"] = "exited"
        self.salva(s)
        self.scrivi(os.path.join(self.volume, "arrivato-dopo-la-copia"), "il database non era stato toccato\n")
        lib.scrivi_json(os.path.join(self.radice, "aggiornamento.json"), {
            "fase": "scambio", "modo": "aggiorna", "inizio": int(time.time()) - 600, "volume": "takit_nucleo-tak-db",
            "dati": self.volume, "avviato": False, "portati": [],
            "da": {"nome": VECCHIO, "versione": "5.8-RELEASE-103", "etichetta": VECCHIO},
            "a": {"nome": NUOVO, "versione": "5.9-RELEASE-2", "etichetta": NUOVO}})
        codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        self.assertEqual(self.versione_in_uso(), "5.8-RELEASE-103")
        # la versione nuova non era partita: il database non torna alla copia
        self.assertTrue(os.path.isfile(os.path.join(self.volume, "arrivato-dopo-la-copia")))
        self.assertFalse(os.path.exists(nuovo))
        self.assertFalse(os.path.exists(tentativo))
        self.assertEqual(pacchetto.punto_di_ritorno(pacchetto.Posto(self.imp))["versione"], "5.7-RELEASE-40")
        self.assertIn("Il punto di ritorno non è cambiato: è ancora la 5.7-RELEASE-40", testo)
        self.assertEqual(self.accensioni, ["5.8-RELEASE-103"])

    def test_interrotto_mentre_preparava_non_tocca_il_tak_server(self):
        # un aggiornamento riuscito prima: il suo pacchetto di prima deve restare
        codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        os.makedirs(os.path.join(self.radice, "pacchetto-nuovo", "tak"))
        lib.scrivi_json(os.path.join(self.radice, "aggiornamento.json"), {
            "fase": "preparazione", "modo": "rifai", "inizio": int(time.time()), "dati": self.volume, "avviato": False,
            "da": {"nome": NUOVO, "versione": "5.9-RELEASE-2", "etichetta": NUOVO},
            "a": {"nome": NUOVO, "versione": "5.9-RELEASE-2", "etichetta": NUOVO + "-r20261121120000"}})
        self.accensioni = []
        codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        self.assertIn("il TAK Server non era stato toccato", testo)
        self.assertFalse(os.path.exists(os.path.join(self.radice, "pacchetto-nuovo")))
        self.assertTrue(os.path.isdir(os.path.join(self.radice, "prima", "pacchetto")))
        self.assertEqual(self.accensioni, [])

    def test_un_diario_che_non_si_legge_non_si_tocca(self):
        self.scrivi(os.path.join(self.radice, "aggiornamento.json"), "{rotto")
        codice, testo = self.lancia()
        self.assertEqual(codice, 2, testo)
        self.assertIn("non si legge: va guardato a mano", testo)
        self.assertNotIn("stop", self.chiamate())


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class VersioneDalTakServer(unittest.TestCase):
    """La domanda vera al TAK Server: in TLS, con il certificato dei moduli, come fanno gli altri moduli dello stack."""

    @classmethod
    def setUpClass(cls):
        import http.server
        import ssl
        cls.pki = pki = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, pki, True)

        def openssl(*a, **e):
            r = subprocess.run(["openssl", *a], cwd=pki, capture_output=True, text=True,
                               env=dict({"PATH": os.environ["PATH"]}, **e))
            assert r.returncode == 0, r.stderr
        chiave = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes")
        with open(os.path.join(pki, "foglia.cnf"), "w") as f:
            f.write("basicConstraints=critical,CA:FALSE\nextendedKeyUsage=clientAuth,serverAuth\n")
        for ca in ("ca", "estranea"):            # l'autorita' del TAK Server, e una che lui non conosce
            openssl("req", "-new", "-x509", *chiave, "-keyout", ca + ".key", "-out", ca + ".pem", "-days", "30",
                    "-subj", f"/CN=prova-{ca}", "-addext", "basicConstraints=critical,CA:TRUE",
                    "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        for nome, ca in (("server", "ca"), ("servizi", "ca"), ("estraneo", "estranea")):
            openssl("req", "-new", *chiave, "-keyout", nome + ".key", "-out", nome + ".csr", "-subj", f"/CN={nome}")
            openssl("x509", "-req", "-in", nome + ".csr", "-CA", ca + ".pem", "-CAkey", ca + ".key", "-out", nome + ".pem",
                    "-days", "10", "-set_serial", "5", "-extfile", "foglia.cnf")
            openssl("pkey", "-in", nome + ".key", "-aes256", "-passout", "env:P", "-out", nome + "-cifrata.key",
                    P=SEGRETI["TAK_CERT_PASSWORD"])

        class Gestore(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                corpo = b"TAK Server 5.8-RELEASE-103" if self.path == "/Marti/api/version" else b"no"
                self.send_response(200 if self.path == "/Marti/api/version" else 404)
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *a):
                pass
        contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contesto.load_cert_chain(os.path.join(pki, "server.pem"), os.path.join(pki, "server.key"))
        contesto.load_verify_locations(os.path.join(pki, "ca.pem"))
        contesto.verify_mode = ssl.CERT_REQUIRED
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gestore)
        cls.server.socket = contesto.wrap_socket(cls.server.socket, server_side=True)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)

    def posto(self, chi="servizi"):
        base = finto.cartella_temporanea(self)
        files = os.path.join(base, "dati", "nucleo-tak", "pacchetto-aperto", "tak", "certs", "files")
        os.makedirs(files)
        shutil.copy(os.path.join(self.pki, "ca.pem"), os.path.join(files, "ca.pem"))
        shutil.copy(os.path.join(self.pki, chi + ".pem"), os.path.join(files, "takit-servizi.pem"))
        shutil.copy(os.path.join(self.pki, chi + "-cifrata.key"), os.path.join(files, "takit-servizi.key"))
        segreti = os.path.join(base, "segreti.env")
        with open(segreti, "w") as f:
            f.write(f"TAK_CERT_PASSWORD={SEGRETI['TAK_CERT_PASSWORD']}\n")
        return pacchetto.Posto(lib.Impianto("campo", segreti=segreti, dati=os.path.join(base, "dati"),
                                            lavoro=os.path.join(base, "lavoro")))

    def test_chiede_la_versione_con_il_certificato_dei_moduli(self):
        with mock.patch.object(pacchetto, "PORTA_API", self.server.server_address[1]):
            self.assertEqual(pacchetto.versione_che_risponde(self.posto()), "TAK Server 5.8-RELEASE-103")
            # un certificato che il TAK Server non riconosce: nessuna risposta
            self.assertEqual(pacchetto.versione_che_risponde(self.posto("estraneo")), "")
        with mock.patch.object(pacchetto, "PORTA_API", porta_libera()):
            self.assertEqual(pacchetto.versione_che_risponde(self.posto()), "")

    def test_risponde_con_la_versione_giusta_e_la_porta_dei_dispositivi_aperta(self):
        posto = self.posto()
        ascolto = socket.socket()
        ascolto.bind(("127.0.0.1", 0))
        ascolto.listen(8)
        self.addCleanup(ascolto.close)
        with mock.patch.object(pacchetto, "PORTA_API", self.server.server_address[1]), \
                mock.patch.object(pacchetto, "PORTA_DISPOSITIVI", ascolto.getsockname()[1]):
            self.assertEqual(pacchetto.risponde_con(posto, "5.8-RELEASE-103"), (True, ""))
            pronto, perche = pacchetto.risponde_con(posto, "5.9-RELEASE-2")
            self.assertFalse(pronto)
            self.assertIn("e non con la 5.9-RELEASE-2", perche)
        with mock.patch.object(pacchetto, "PORTA_API", self.server.server_address[1]), \
                mock.patch.object(pacchetto, "PORTA_DISPOSITIVI", porta_libera()):
            pronto, perche = pacchetto.risponde_con(posto, "5.8-RELEASE-103")
            self.assertFalse(pronto)
            self.assertIn("la porta dei dispositivi", perche)


def porta_libera():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    return porta


class AttrezziDelPacchetto(unittest.TestCase):
    """servizi/pacchetto_tak.py: aprire il pacchetto, leggerne la versione, i rimedi della costruzione."""

    def test_le_versioni_si_confrontano_come_le_numera_il_tak_server(self):
        c = pt.chiave
        self.assertGreater(c("5.8-RELEASE-103"), c("5.8-RELEASE-75"))
        self.assertGreater(c("5.9-RELEASE-1"), c("5.8-RELEASE-103"))
        self.assertGreater(c("5.10-RELEASE-1"), c("5.9-RELEASE-40"))
        self.assertGreater(c("5.8-RELEASE-1"), c("5.8-RC-9"))
        self.assertGreater(c("5.8.1-RELEASE-2"), c("5.8-RELEASE-90"))
        self.assertEqual(c("TAK Server 5.8-RELEASE-103-HEAD"), c("5.8-RELEASE-103"))
        self.assertIsNone(c("una versione qualsiasi"))
        self.assertTrue(pt.stessa_versione("TAK Server 5.8-RELEASE-103", "5.8-RELEASE-103"))
        self.assertFalse(pt.stessa_versione("TAK Server 5.8-RELEASE-103", "5.8-RELEASE-104"))
        self.assertFalse(pt.stessa_versione("", ""))

    def test_la_versione_del_pacchetto_e_dentro_il_pacchetto(self):
        base = finto.cartella_temporanea(self)
        z = os.path.join(base, "takserver-docker-hardened-5.8-RELEASE-1.zip")
        fai_zip(z, "takserver-docker-hardened-5.8-RELEASE-1", "5.9-RELEASE-7")
        self.assertEqual(pt.versione_del_pacchetto(z), "5.9-RELEASE-7")          # conta quello che c'e' scritto dentro
        senza = os.path.join(base, "takserver-docker-hardened-5.8-RELEASE-3.zip")
        with zipfile.ZipFile(senza, "w") as f:
            f.writestr("x/docker/Dockerfile.ca", "FROM x\n")
        self.assertEqual(pt.versione_del_pacchetto(senza), "5.8-RELEASE-3")        # altrimenti il nome del file
        aperto = os.path.join(base, "aperto")
        pt.apri(z, aperto)
        self.assertEqual(pt.versione_aperta(aperto), "5.9-RELEASE-7")
        self.assertTrue(os.path.isfile(os.path.join(aperto, "docker", "Dockerfile.hardened-takserver")))
        self.assertEqual(pacchetto.nomi_in_tak(z), {"version.txt", "CoreConfig.example.xml", "TAKIgniteConfig.example.xml",
                                                    "configureInDocker.sh", "certs", "db-utils", "retention", "conf",
                                                    "mission-archive"})
        with self.assertRaises(FileExistsError):
            pt.apri(z, aperto)                                                     # mai sopra una cartella che c'e'

    def test_la_seconda_volta_si_copia_solo_quello_che_e_cambiato(self):
        base = finto.cartella_temporanea(self)
        da, a = os.path.join(base, "da"), os.path.join(base, "a")
        for nome, testo in (("uno.txt", "uno"), ("sotto/due.txt", "due"), ("sotto/tre.txt", "tre")):
            os.makedirs(os.path.dirname(os.path.join(da, nome)), exist_ok=True)
            with open(os.path.join(da, nome), "w") as f:
                f.write(testo)
        os.symlink("uno.txt", os.path.join(da, "collegamento"))
        os.makedirs(os.path.join(a, "vecchia"))
        pacchetto.allinea(da, a)
        self.assertEqual(sorted(os.listdir(a)), ["collegamento", "sotto", "uno.txt"])
        self.assertEqual(os.readlink(os.path.join(a, "collegamento")), "uno.txt")
        fermo = os.stat(os.path.join(a, "sotto", "due.txt")).st_ino
        with open(os.path.join(da, "sotto", "tre.txt"), "w") as f:
            f.write("tre, cambiato")
        os.unlink(os.path.join(da, "uno.txt"))
        with open(os.path.join(da, "quattro.txt"), "w") as f:
            f.write("quattro")
        pacchetto.allinea(da, a)
        self.assertEqual(sorted(os.listdir(a)), ["collegamento", "quattro.txt", "sotto"])
        with open(os.path.join(a, "sotto", "tre.txt")) as f:
            self.assertEqual(f.read(), "tre, cambiato")
        self.assertEqual(os.stat(os.path.join(a, "sotto", "due.txt")).st_ino, fermo)     # non ricopiato

    def test_un_pacchetto_con_un_percorso_che_esce_si_ferma(self):
        base = finto.cartella_temporanea(self)
        z = os.path.join(base, "cattivo.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("p/tak/version.txt", "5.8-RELEASE-1\n")
            f.writestr("p/../../fuori.txt", "no\n")
        with self.assertRaises(ValueError):
            pt.apri(z, os.path.join(base, "a", "b"))
        self.assertFalse(os.path.exists(os.path.join(base, "fuori.txt")))

    def test_i_rimedi_correggono_solo_il_guaio_che_il_registro_mostra(self):
        base = finto.cartella_temporanea(self)
        server, db, registro = (os.path.join(base, n) for n in ("Dockerfile.hardened-takserver",
                                                                 "Dockerfile.hardened-takserver-db", "costruzione.log"))
        for file, testo in ((server, DOCKERFILE_SERVER), (db, DOCKERFILE_DB)):
            with open(file, "w") as f:
                f.write(testo)
        with open(registro, "w") as f:
            f.write("#5 [2/9] RUN microdnf update -y\n#5 error: Could not depsolve transaction; 1 problem detected\n")
        fatti = pt.rimedi(registro, [server, db])
        self.assertEqual(len(fatti), 1)
        self.assertTrue(fatti[0].startswith("Dockerfile.hardened-takserver: "))
        with open(server) as f:
            self.assertIn("RUN microdnf update -y --nobest && microdnf clean all", f.read())
        with open(db) as f:
            self.assertEqual(f.read(), DOCKERFILE_DB)
        self.assertEqual(pt.rimedi(registro, [server, db]), [])                   # gia' corretto: niente da fare
        for coda in ("Errors during downloading metadata for repository 'pgdg15':\n  - Status code: 404 for "
                     "https://download.postgresql.org/pub/repos/yum/15/redhat/rhel-9.6-x86_64/repodata/repomd.xml\n",
                     "Error: Failed to download metadata for repo 'pgdg-common': Cannot download repomd.xml\n",
                     "error: cannot update repo 'pgdg15': Cannot download repomd.xml: Status code: 404\n"):
            with open(registro, "w") as f:
                f.write(coda)
            self.assertTrue(pt.RIMEDI[1][0].search(coda), coda)
        self.assertEqual(len(pt.rimedi(registro, [db])), 1)
        with open(db) as f:
            testo = f.read()
        righe = testo.split("\n")
        # il passo in piu' arriva subito dopo il RUN (su due righe) che installa l'archivio di PGDG, e una volta sola
        self.assertEqual(righe[3], pt.SEGNO_PGDG)
        self.assertEqual(testo.count(pt.SEGNO_PGDG), 1)
        self.assertEqual(pt.rimedi(registro, [db]), [])
        with open(registro, "w") as f:
            f.write("un altro guaio\n")
        self.assertEqual(pt.rimedi(registro, [server, db]), [])
        r = subprocess.run([sys.executable, os.path.join(SERVIZI, "pacchetto_tak.py"), "rimedi", registro, server],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)

    def test_il_passo_per_gli_archivi_di_postgresql_cambia_solo_la_cartella_della_versione(self):
        # il passo che finisce nel file del database, provato con una shell vera su un archivio finto
        base = finto.cartella_temporanea(self)
        archivi, bin_ = os.path.join(base, "repos"), os.path.join(base, "bin")
        os.makedirs(archivi)
        os.makedirs(bin_)
        with open(os.path.join(bin_, "rpm"), "w") as f:
            f.write("#!/bin/sh\n[ \"$1 $2\" = \"-E %rhel\" ] && echo 9\n")
        os.chmod(os.path.join(bin_, "rpm"), 0o755)
        repo = os.path.join(archivi, "pgdg-redhat-all.repo")
        with open(repo, "w") as f:
            f.write("[pgdg15]\nbaseurl=https://download.postgresql.org/pub/repos/yum/15/redhat/rhel-$releasever-$basearch\n"
                    "gpgkey=file:///etc/pki/rpm-gpg/PGDG-RPM-GPG-KEY-RHEL\n")
        with open(os.path.join(archivi, "altro.repo"), "w") as f:
            f.write("baseurl=https://example.org/rhel-$releasever-$basearch\n")
        passo = pt.PASSO_PGDG.split("\n")[1]
        self.assertTrue(passo.startswith("RUN "))
        comando = passo[4:].replace("/etc/yum.repos.d/", archivi + "/")
        r = subprocess.run(["sh", "-c", comando], env={"PATH": bin_ + ":" + os.environ["PATH"]}, capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(repo) as f:
            self.assertIn("baseurl=https://download.postgresql.org/pub/repos/yum/15/redhat/rhel-9-$basearch\n", f.read())
        with open(os.path.join(archivi, "altro.repo")) as f:
            self.assertIn("rhel-$releasever-$basearch", f.read())                 # gli altri archivi non si toccano

    def test_l_installazione_ritenta_una_volta_dopo_un_guaio_noto(self):
        # servizi/comune.sh, costruzione(): la stessa regola, per la prima installazione
        base = finto.cartella_temporanea(self)
        docker, segreti = os.path.join(base, "docker"), os.path.join(base, "segreti.env")
        with open(segreti, "w") as f:
            f.write("".join(f"{k}={v}\n" for k, v in SEGRETI.items()))
        with open(docker, "w") as f:
            f.write("#!/bin/sh\necho \"$@\" >> " + os.path.join(base, "chiamate") + "\n"
                    "grep -q -- --nobest docker/Dockerfile.hardened-takserver && exit 0\n"
                    "echo 'error: cannot install the best update candidate for package curl'\nexit 1\n")
        os.chmod(docker, 0o755)
        os.makedirs(os.path.join(base, "p", "docker"))
        with open(os.path.join(base, "p", "docker", "Dockerfile.hardened-takserver"), "w") as f:
            f.write(DOCKERFILE_SERVER)
        r = subprocess.run(["bash", "-c", f"source {os.path.join(SERVIZI, 'comune.sh')} && cd {base}/p && "
                                          "costruzione takserver -t takit/takserver:x -f docker/Dockerfile.hardened-takserver ."],
                           env={"PATH": os.environ["PATH"], "TAKIT_DATI": os.path.join(base, "dati"),
                                "TAKIT_SEGRETI": segreti, "TAKIT_DOCKER": docker}, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("lo correggo e riprovo", r.stdout)
        with open(os.path.join(base, "chiamate")) as f:
            self.assertEqual(f.read().count("build --progress=plain -t takit/takserver:x"), 2)


class SchedaDelTakServer(unittest.TestCase):

    def test_i_due_pulsanti_hanno_il_tempo_che_serve(self):
        with open(os.path.join(RADICE, "moduli", "nucleo-tak", "modulo.json"), encoding="utf-8") as f:
            azioni = {a["id"]: a for a in json.load(f)["azioni"]}
        for aid, comando in (("aggiorna-pacchetto", "aggiorna"), ("torna-indietro", "torna")):
            a = azioni[aid]
            self.assertTrue(a.get("conferma"))
            self.assertLessEqual(pacchetto.TEMPI[comando] + 120, a["minuti_massimi"] * 60, aid)
            with open(os.path.join(RADICE, "moduli", "nucleo-tak", a["file"])) as f:
                self.assertIn(f"pacchetto.py\" {comando} --impianto", f.read())


class LeRegoleDiConservazione(unittest.TestCase):
    """Le regole impostate con "Imposta la conservazione dei dati" stanno in tak/conf/retention (sorgente pubblico:
    `@PropertySource("file:conf/retention/retention-policy.yml")`, e /opt/tak e' la cartella di lavoro). Il backup e il
    passaggio a un pacchetto nuovo devono guardare li': fino alla alfa.50 il primo non le salvava e il secondo cercava in
    tak/retention, dove il pacchetto tiene solo gli script."""

    def test_backup_e_pacchetto_nuovo_guardano_la_stessa_cartella(self):
        with open(os.path.join(RADICE, "moduli", "nucleo-tak", "modulo.json"), encoding="utf-8") as f:
            dati = [d for d in json.load(f)["dati"] if d["nome"] == "conservazione"]
        self.assertEqual([(d["tipo"], d["percorso"]) for d in dati], [("cartella", "pacchetto-aperto/tak/conf/retention")])
        self.assertEqual(sorted(q for q in pacchetto.DA_PORTARE if "retention" in q),
                         ["conf/retention/mission-archiving-config.yml", "conf/retention/retention-policy.yml",
                          "conf/retention/retention-service.yml"])
        self.assertIn("mission-archive", pacchetto.DA_PORTARE)

    def test_quello_che_passa_al_pacchetto_nuovo(self):
        tak = os.path.join(finto.cartella_temporanea(self), "tak")
        for nome in ("CoreConfig.xml", "conf/retention/retention-policy.yml", "conf/altro.txt", "retention/takserver-retention.sh",
                     "mission-archive/missione-1.zip", "logs/x.log", "creato-dal-server/x"):
            os.makedirs(os.path.dirname(os.path.join(tak, nome)), exist_ok=True)
            with open(os.path.join(tak, nome), "w", encoding="utf-8") as f:
                f.write("x")
        nel_nuovo = {"CoreConfig.example.xml", "conf", "retention", "mission-archive", "certs", "db-utils"}
        self.assertEqual(pacchetto.da_portare(tak, nel_nuovo),
                         ["CoreConfig.xml", "conf/retention/retention-policy.yml", "mission-archive", "creato-dal-server"])


if __name__ == "__main__":
    unittest.main()
