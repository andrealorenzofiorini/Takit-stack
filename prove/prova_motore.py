"""Prove del motore: tutto in cartelle temporanee, con un Docker finto. Dove c'e' Docker Compose vero,
gli si fa anche leggere il progetto dello stack vero (senza accendere nulla)."""
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402

COMPOSE = "services:\n  {nome}:\n    image: docker.io/library/busybox:1\n    environment:\n      X: ${{{segreto}:?}}\n"


def compose_vero():
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "compose", "version"], capture_output=True).returncode == 0


class Banco(unittest.TestCase):
    def prepara(self, dominio="esempio.org", grezzi_in_piu=None):
        def m(mid, **cambi):
            return finto.modulo(mid, formato=3, stato="pronto", **cambi)
        moduli = {
            "ingresso": m("ingresso", offre=["https"], servizi={"file": "servizi/compose.yaml"}, segreti=["INGRESSO_UNO"],
                          indirizzi=[{"tipo": "porta", "valore": 443, "accesso": "pubblico"}]),
            "identita": m("identita", richiede=["ingresso"], usa=["https"], segreti=["IDENTITA_UNO", "IDENTITA_DATO"],
                          segreti_forniti=["IDENTITA_DATO"], servizi={"file": "servizi/compose.yaml", "accesso_protetto": 9000},
                          indirizzi=[{"tipo": "sottodominio", "valore": "accedi", "accesso": "pubblico", "porta_locale": 9000}]),
            "pannello": m("pannello", richiede=["identita"], usa=["https"], origine={"progetto": "takit-stack", "indirizzo": "",
                          "licenza": "GPL-3.0", "uso": "interno"},
                          indirizzi=[{"tipo": "sottodominio", "valore": "admin", "accesso": "login-amministratori", "porta_locale": 19391}]),
            "dopo": m("dopo", richiede=["identita"], usa=["https"],
                      indirizzi=[{"tipo": "sottodominio", "valore": "dopo", "accesso": "login"}]),
        }
        grezzi = {"moduli/ingresso/servizi/compose.yaml": COMPOSE.format(nome="ingresso", segreto="INGRESSO_UNO"),
                  "moduli/identita/servizi/compose.yaml": COMPOSE.format(nome="identita", segreto="IDENTITA_UNO")}
        grezzi.update(grezzi_in_piu or {})
        # il profilo li elenca alla rovescia: l'ordine giusto deve trovarlo il motore
        stack = {"moduli": moduli, "profili": {"centrale": finto.profilo("centrale", ["dopo", "pannello", "identita", "ingresso"])}}
        self.radice = finto.scrivi_repository(self, stack, grezzi=grezzi)
        base = finto.cartella_temporanea(self)
        self.esce = os.path.join(base, "motore")
        self.file = os.path.join(base, "impianto.json")
        with open(self.file, "w") as f:
            d = {"formato": 1, "profilo": "centrale", "dominio": dominio, "radice": self.radice,
                 "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
                 "dati": os.path.join(base, "dati"), "motore": self.esce}
            d.update(getattr(self, "in_piu", {}))
            json.dump(d, f)
        self.imp = lib.leggi_impianto(self.file)
        return self.imp

    def lancia(self, *argomenti):
        testo = io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = motore.main(list(argomenti) + ["--impianto", self.file, "--esce", self.esce])
        return codice, testo.getvalue()


class Motore(Banco):
    def test_prepara_scrive_tutto_e_non_accende_nulla(self):
        self.prepara()
        codice, testo = self.lancia("prepara")
        self.assertEqual(codice, 0, testo)
        for nome in ("Caddyfile", "ambiente.env", "comando.json", "systemd/takit-console.service",
                     "systemd/takit-salute.timer", "systemd/takit-copie.timer"):
            self.assertTrue(os.path.isfile(os.path.join(self.esce, nome)), nome)
        self.assertIn("si accendono, in ordine: Ingresso, Identita", testo)
        self.assertIn("! Dopo: la scheda non ha ancora i suoi servizi", testo)
        self.assertNotIn("Pannello: la scheda non ha ancora", testo)

    def test_i_file_dei_servizi_vanno_nell_ordine_delle_dipendenze(self):
        self.prepara()
        self.lancia("prepara")
        with open(os.path.join(self.esce, "comando.json")) as f:
            comando = json.load(f)
        file = [comando[i + 1] for i, x in enumerate(comando) if x == "-f"]
        self.assertEqual([os.path.relpath(x, self.radice) for x in file],
                         ["moduli/ingresso/servizi/compose.yaml", "moduli/identita/servizi/compose.yaml"])
        self.assertEqual(comando[:4], ["docker", "compose", "--project-name", "takit"])

    def test_i_segreti_si_creano_una_volta_sola(self):
        imp = self.prepara()
        codice, testo = self.lancia("prepara")
        primi = lib.leggi_segreti(imp)
        self.assertEqual(sorted(primi), ["IDENTITA_UNO", "INGRESSO_UNO"])
        self.assertTrue(all(len(v) >= 40 for v in primi.values()))
        self.assertEqual(stat.S_IMODE(os.stat(imp.segreti).st_mode), 0o600)
        self.assertIn("segreto da scrivere a mano", testo)
        self.assertIn("IDENTITA_DATO", testo)
        for valore in primi.values():
            self.assertNotIn(valore, testo, "un segreto e' finito sullo schermo")
        with open(imp.segreti, "a") as f:
            f.write("IDENTITA_DATO=dato-dall-amministratore\n")
        codice, testo = self.lancia("prepara")
        dopo = lib.leggi_segreti(imp)
        self.assertEqual({k: dopo[k] for k in primi}, primi, "un segreto gia' presente e' stato cambiato")
        self.assertEqual(dopo["IDENTITA_DATO"], "dato-dall-amministratore")
        self.assertNotIn("da scrivere a mano", testo)

    def test_l_ingresso_protegge_le_pagine_con_il_login(self):
        self.prepara()
        self.lancia("prepara")
        with open(os.path.join(self.esce, "Caddyfile")) as f:
            testo = f.read()
        self.assertIn("accedi.esempio.org {\n\treverse_proxy 127.0.0.1:9000\n}", testo)
        blocco = testo.split("admin.esempio.org {")[1].split("\n}\n")[0]
        togli, chiedi, manda = (blocco.index(x) for x in ("request_header -X-Authentik-Username",
                                                           "forward_auth http://127.0.0.1:9000", "reverse_proxy 127.0.0.1:19391"))
        self.assertLess(togli, chiedi, "prima va tolto quello che manda il browser")
        self.assertLess(chiedi, manda, "prima si chiede al login, poi si passa")
        self.assertIn("\troute {", blocco)
        self.assertNotIn("dopo.esempio.org", testo)       # non dice a quale porta mandare: non si pubblica

    def test_senza_un_modulo_che_fa_il_login_le_pagine_protette_non_si_pubblicano(self):
        imp = self.prepara()
        s = lib.carica_stack(imp)
        del s.moduli["identita"]["servizi"]["accesso_protetto"]
        testo, note = motore.caddyfile(s, imp)
        self.assertNotIn("admin.esempio.org", testo)
        self.assertTrue([n for n in note if "nessun modulo acceso lo offre" in n])

    def test_a_secco_dice_e_non_fa(self):
        self.prepara()
        codice, testo = self.lancia("accendi", "--a-secco")
        self.assertEqual(codice, 0)
        self.assertIn("(a secco) docker compose --project-name takit", testo)
        self.assertIn("up -d --remove-orphans", testo)

    def test_accendi_e_spegni_chiamano_docker_con_il_progetto_intero(self):
        self.prepara()
        finti = finto.cartella_temporanea(self)
        registro = os.path.join(finti, "chiamate.txt")
        with open(os.path.join(finti, "docker"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {registro}\n')
        os.chmod(os.path.join(finti, "docker"), 0o755)
        vecchio = os.environ["PATH"]
        os.environ["PATH"] = finti + os.pathsep + vecchio
        self.addCleanup(os.environ.__setitem__, "PATH", vecchio)
        self.assertEqual(self.lancia("accendi")[0], 0)
        self.assertEqual(self.lancia("spegni")[0], 0)
        with open(registro) as f:
            chiamate = f.read().strip().split("\n")
        self.assertEqual(len(chiamate), 2)
        self.assertTrue(chiamate[0].endswith("up -d --remove-orphans") and chiamate[1].endswith(" down"))
        self.assertIn("moduli/identita/servizi/compose.yaml", chiamate[0])

    def test_quando_non_si_puo_preparare_lo_dice(self):
        self.prepara(dominio="")
        self.assertEqual(self.lancia("prepara")[0], 2)
        self.prepara()
        os.unlink(os.path.join(self.radice, "moduli", "identita", "servizi", "compose.yaml"))
        codice, testo = self.lancia("accendi", "--a-secco")
        self.assertEqual(codice, 2)
        self.assertNotIn("(a secco)", testo)

    def test_nei_servizi_di_sistema_non_ci_sono_segreti(self):
        imp = self.prepara()
        self.lancia("prepara")
        segreti = lib.leggi_segreti(imp)
        for nome, testo in motore.unita_di_sistema(imp).items():
            self.assertIn("takit", testo)
            for valore in segreti.values():
                self.assertNotIn(valore, testo, nome)
        self.assertIn(f"servi --impianto {self.file}", motore.unita_di_sistema(imp)["takit-console.service"])
        self.assertIn("User=takit-console", motore.unita_di_sistema(imp)["takit-console.service"])
        self.assertNotIn("User=", motore.unita_di_sistema(imp)["takit-console-lavori.service"])

    @unittest.skipUnless(compose_vero(), "Docker Compose non c'e': prova saltata")
    def test_docker_compose_legge_il_progetto_dello_stack_vero(self):
        self.prepara()
        with open(self.file) as f:
            d = json.load(f)
        d["radice"] = RADICE
        with open(self.file, "w") as f:
            json.dump(d, f)
        codice, testo = self.lancia("prepara")
        self.assertEqual(codice, 0, testo)
        with open(os.path.join(self.esce, "comando.json")) as f:
            comando = json.load(f)
        r = subprocess.run(comando + ["config", "--services"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(r.stdout.split()), ["identita-db", "identita-server", "identita-worker", "ingresso", "nucleo-tak-db", "nucleo-tak-server"])


class UnModulo(Banco):
    """Installare, spegnere, riavviare un modulo alla volta, dalla console, con un Docker finto."""

    def setUp(self):
        finti = finto.cartella_temporanea(self)
        self.registro, self.guasto = os.path.join(finti, "chiamate.txt"), os.path.join(finti, "guasto")
        with open(os.path.join(finti, "docker"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {self.registro}\n[ -f {self.guasto} ] && exit 1\necho riga del registro\nexit 0\n')
        os.chmod(os.path.join(finti, "docker"), 0o755)
        self.in_piu = {"docker": os.path.join(finti, "docker")}
        self.prepara()
        os.makedirs(self.imp.lavoro)

    def fai(self, mid, che_cosa):
        return self.lancia("modulo", "--modulo", mid, "--fai", che_cosa)

    def chiamate(self):
        try:
            with open(self.registro) as f:
                return f.read().strip().split("\n")
        except OSError:
            return []

    def dai_il_segreto(self):
        with open(self.imp.segreti, "a") as f:
            f.write("IDENTITA_DATO=dato-dall-amministratore\n")

    def test_un_modulo_non_si_installa_prima_di_quelli_da_cui_dipende(self):
        codice, testo = self.fai("identita", "installa")
        self.assertEqual(codice, 2)
        self.assertIn("prima vanno installati: Ingresso", testo)
        self.assertEqual(self.chiamate(), [])
        self.assertEqual(lib.leggi_installati(self.imp), {})

    def test_si_installa_un_modulo_alla_volta(self):
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 0, testo)
        self.assertEqual(len(self.chiamate()), 1)
        self.assertIn("moduli/ingresso/servizi/compose.yaml up -d", self.chiamate()[0])
        self.assertNotIn("identita", self.chiamate()[0])
        self.assertEqual(list(lib.leggi_installati(self.imp)), ["ingresso"])
        with open(os.path.join(self.esce, "Caddyfile")) as f:
            pubblicati = f.read()
        self.assertIn('\nesempio.org {\n\trespond "takit: ingresso acceso" 200\n}', pubblicati)   # la 443 risponde da subito
        self.assertNotIn("accedi.esempio.org", pubblicati)     # il login non c'e' ancora
        self.assertNotIn("admin.esempio.org", pubblicati)      # e senza login la pagina protetta non si pubblica

    def test_i_segreti_che_deve_dare_l_amministratore_fermano_l_installazione(self):
        self.fai("ingresso", "installa")
        codice, testo = self.fai("identita", "installa")
        self.assertEqual(codice, 2)
        self.assertIn("IDENTITA_DATO", testo)
        self.dai_il_segreto()
        codice, testo = self.fai("identita", "installa")
        self.assertEqual(codice, 0, testo)
        with open(os.path.join(self.esce, "Caddyfile")) as f:
            pubblicati = f.read()
        self.assertIn("accedi.esempio.org", pubblicati)
        self.assertIn("forward_auth http://127.0.0.1:9000", pubblicati.split("admin.esempio.org {")[1])
        self.assertTrue(self.chiamate()[-1].endswith("moduli/ingresso/servizi/compose.yaml restart"), "l'ingresso deve rileggere gli indirizzi")

    def test_spegnere_riavviare_e_leggere_il_registro(self):
        self.assertEqual(self.fai("ingresso", "spegni")[0], 2)          # non e' installato
        self.fai("ingresso", "installa")
        codice, testo = self.fai("ingresso", "registro")
        self.assertEqual(codice, 0)
        self.assertTrue(self.chiamate()[-1].endswith("logs --tail 80 --no-color"))
        self.assertEqual(self.fai("ingresso", "spegni")[0], 0)
        self.assertTrue(self.chiamate()[-1].endswith(" stop"))
        self.assertFalse(lib.leggi_installati(self.imp)["ingresso"]["acceso"])
        self.assertEqual(self.fai("ingresso", "riavvia")[0], 0)
        self.assertTrue(self.chiamate()[-1].endswith(" restart"))
        self.assertTrue(lib.leggi_installati(self.imp)["ingresso"]["acceso"])

    def test_se_docker_non_riesce_il_modulo_non_risulta_installato(self):
        open(self.guasto, "w").close()
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: Docker non è riuscito", testo)
        self.assertEqual(lib.leggi_installati(self.imp), {})

    def test_quello_che_non_si_installa_da_qui_lo_dice(self):
        self.assertEqual(self.fai("dopo", "installa")[0], 2)            # non ha i suoi servizi
        self.assertEqual(self.fai("inventato", "installa")[0], 2)
        self.assertEqual(self.chiamate(), [])

    def test_dalla_console_si_installa_con_un_pulsante(self):
        sys.path.insert(0, os.path.join(RADICE, "console"))
        import takit_console as c
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d))
        c.cmd_lavora(self.imp)
        stato = c.leggi_json(self.imp.p(*c.STATO))
        per_id = {m["id"]: m for m in stato["moduli"]}
        self.assertEqual(per_id["ingresso"]["sistema"]["installato"], False)
        self.assertEqual(per_id["identita"]["sistema"]["mancano"], ["Ingresso"])
        self.assertEqual(per_id["identita"]["sistema"]["segreti"], ["IDENTITA_DATO"])
        self.assertIsNone(per_id["dopo"]["sistema"])
        servizio = c.Servizio(self.imp)
        self.assertEqual(servizio.azione({"modulo": "dopo", "azione": "sistema-installa"}, "anna")[0], 404)
        codice, risposta = servizio.azione({"modulo": "ingresso", "azione": "sistema-installa"}, "anna")
        self.assertEqual(codice, 200)
        c.cmd_lavora(self.imp)
        esito = servizio.esito(risposta["id"])[1]
        self.assertEqual((esito["codice"], esito["nome"]), (0, "Ingresso: Installa"), "USCITA: " + esito["uscita"])
        stato = c.leggi_json(self.imp.p(*c.STATO))
        per_id = {m["id"]: m for m in stato["moduli"]}
        self.assertTrue(per_id["ingresso"]["sistema"]["installato"] and per_id["ingresso"]["sistema"]["acceso"])
        self.assertEqual(per_id["identita"]["sistema"]["mancano"], [])
        primi = lib.leggi_segreti(self.imp)
        self.assertNotIn(primi["INGRESSO_UNO"], json.dumps(stato) + esito["uscita"])

    def test_un_modulo_non_installato_non_fa_partire_avvisi(self):
        import salute
        s = lib.carica_stack(self.imp)
        s.moduli["ingresso"]["controllo"] = {"tipo": "tcp", "bersaglio": "x", "porta": 9}     # porta chiusa
        self.assertEqual(salute.misura_tutti(s, self.imp)["ingresso"]["tipo"], "ignoto")
        self.fai("ingresso", "installa")
        self.assertEqual(salute.misura_tutti(s, self.imp)["ingresso"]["tipo"], "errore")
        self.fai("ingresso", "spegni")
        self.assertEqual(salute.misura_tutti(s, self.imp)["ingresso"]["tipo"], "ignoto")

    def con_i_ganci(self, prepara="exit 0", dopo="exit 0"):
        """Aggiunge all'ingresso un file da lanciare prima e uno dopo l'accensione."""
        cartella = os.path.join(self.radice, "moduli", "ingresso")
        with open(os.path.join(cartella, "modulo.json")) as f:
            scheda = json.load(f)
        scheda["servizi"].update(prepara="servizi/prepara.sh", dopo="servizi/dopo.sh")
        with open(os.path.join(cartella, "modulo.json"), "w") as f:
            json.dump(scheda, f)
        for nome, corpo in (("prepara", prepara), ("dopo", dopo)):
            with open(os.path.join(cartella, "servizi", nome + ".sh"), "w") as f:
                f.write(f'echo "{nome} $TAKIT_MODULO $TAKIT_DATI" >> {self.registro}\n{corpo}\n')

    def test_prima_e_dopo_l_accensione_il_modulo_fa_la_sua_parte(self):
        self.con_i_ganci()
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 0, testo)
        righe = self.chiamate()
        self.assertEqual(righe[0], f"prepara ingresso {self.imp.dati}")
        self.assertTrue(righe[1].endswith("up -d"))
        self.assertEqual(righe[2], f"dopo ingresso {self.imp.dati}")

    def test_se_la_preparazione_non_riesce_non_si_accende_nulla(self):
        self.con_i_ganci(prepara="exit 3")
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 1)
        self.assertIn("non è stato acceso nulla", testo)
        self.assertEqual(len(self.chiamate()), 1)
        self.assertEqual(lib.leggi_installati(self.imp), {})

    def test_se_l_ultima_parte_non_riesce_il_modulo_resta_acceso_e_lo_si_dice(self):
        self.con_i_ganci(dopo="exit 4")
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 1)
        self.assertIn("è acceso, ma l'ultima parte", testo)
        self.assertTrue(lib.leggi_installati(self.imp)["ingresso"]["acceso"])

    def test_i_nomi_dei_pulsanti_di_sistema_sono_riservati(self):
        import controlla
        m = finto.modulo("uno", formato=2, azioni=[{"id": "sistema-installa", "nome": "x", "descrizione": "",
                                                    "file": "azioni/x.sh", "argomenti": []}])
        self.assertTrue([e for e in controlla.controlla_modulo("uno", m, {}) if "riservati alla console" in e])


class PreparazioneDelTakServer(unittest.TestCase):
    """Il file che prepara il TAK Server, con un Docker finto e un pacchetto finto fatto come quello vero."""

    def setUp(self):
        import zipfile
        base = finto.cartella_temporanea(self)
        self.dati, self.segreti = os.path.join(base, "dati"), os.path.join(base, "segreti.env")
        self.registro = os.path.join(base, "docker.txt")
        os.makedirs(os.path.join(self.dati, "nucleo-tak", "pacchetto"))
        self.pacchetto = os.path.join(self.dati, "nucleo-tak", "pacchetto", "takserver-docker-hardened-9.9-RELEASE-1.zip")
        cima = "takserver-docker-hardened-9.9-RELEASE-1/"
        with zipfile.ZipFile(self.pacchetto, "w") as z:
            for nome, testo in (("docker/Dockerfile.ca", "FROM x"), ("docker/Dockerfile.hardened-takserver", "FROM x"),
                                ("docker/Dockerfile.hardened-takserver-db", "FROM x"), ("tak/configureInDocker.sh", "#!/bin/sh"),
                                ("tak/certs/cert-metadata.sh", "COUNTRY=US\nSTATE=${STATE}\n"),
                                ("tak/CoreConfig.example.xml", '<x><connection url="jdbc:postgresql://tak-database:5432/cot" '
                                 'username="martiuser" password="" />\n<tls keystorePass="atakatak" truststorePass="atakatak"/></x>')):
                z.writestr(cima + nome, testo)
        with open(self.segreti, "w") as f:
            f.write("TAK_DB_PASSWORD=segreto-del-database\nTAK_CERT_PASSWORD=segreto-dei-certificati\n")
        self.docker = os.path.join(base, "docker")
        with open(self.docker, "w") as f:      # fa finta: "cp" lascia i certificati, le immagini non ci sono mai
            f.write(f"""#!/bin/sh
echo "$@" >> {self.registro}
case "$1" in
  cp) mkdir -p "$3"; echo jks > "$3/takserver.jks"; echo p12 > "$3/admin.p12"; echo pem > "$3/admin.pem" ;;
  inspect) echo true ;;
  image) exit 1 ;;
esac
exit 0
""")
        os.chmod(self.docker, 0o755)
        self.aperto = os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto")

    def prepara(self):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.dati, "TAKIT_SEGRETI": self.segreti,
                    "TAKIT_PACCHETTO": self.pacchetto, "TAKIT_DOCKER": self.docker}
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "nucleo-tak", "servizi", "prepara.sh")],
                              env=ambiente, capture_output=True, text=True)

    def docker_chiamato(self):
        with open(self.registro) as f:
            return f.read()

    def test_apre_il_pacchetto_crea_i_certificati_scrive_la_configurazione_e_costruisce(self):
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for nome in ("docker/Dockerfile.ca", "tak/CoreConfig.xml", "tak/certs/files/takserver.jks", "tak/certs/files/admin.p12"):
            self.assertTrue(os.path.isfile(os.path.join(self.aperto, nome)), nome)
        with open(os.path.join(self.aperto, "tak", "CoreConfig.xml")) as f:
            configurazione = f.read()
        self.assertIn('password="segreto-del-database"', configurazione)
        self.assertEqual(configurazione.count("segreto-dei-certificati"), 2)
        self.assertNotIn("atakatak", configurazione)
        with open(os.path.join(self.aperto, "tak", "certs", "cert-metadata.sh")) as f:
            self.assertIn("COUNTRY=IT", f.read())
        self.assertTrue(os.access(os.path.join(self.aperto, "tak", "configureInDocker.sh"), os.X_OK))
        chiamate = self.docker_chiamato()
        for pezzo in ("-f docker/Dockerfile.ca", "run -d --name takit-tak-ca -e CAPASS takit/tak-ca:corrente",
                      "build --progress=plain -t takit/tak-db:",
                      "-f docker/Dockerfile.hardened-takserver-db .", "-f docker/Dockerfile.hardened-takserver .",
                      "tag takit/takserver:takserver-docker-hardened-9.9-RELEASE-1 takit/takserver:corrente"):
            self.assertIn(pezzo, chiamate)
        for segreto in ("segreto-del-database", "segreto-dei-certificati"):
            self.assertNotIn(segreto, r.stdout + r.stderr + chiamate, "un segreto e' finito sullo schermo o sulla riga di comando")

    def test_rilanciato_non_rifa_i_certificati(self):
        self.prepara()
        os.unlink(self.registro)
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("non vengono rifatti", r.stdout)
        self.assertNotIn("Dockerfile.ca", self.docker_chiamato())

    def test_se_una_costruzione_fallisce_si_vede_il_motivo_e_non_tutto_il_resto(self):
        with open(self.docker, "w") as f:
            f.write(f"""#!/bin/sh
case "$1" in
  build) for i in $(seq 1 3000); do echo "riga di costruzione $i"; done; echo "Error: pacchetto introvabile"; exit 1 ;;
  image) exit 1 ;;
esac
exit 0
""")
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Error: pacchetto introvabile", r.stdout)
        self.assertNotIn("riga di costruzione 100\n", r.stdout)
        self.assertLess(r.stdout.count("\n"), 70)
        with open(os.path.join(self.dati, "nucleo-tak", "costruzione", "certificati.log")) as f:
            self.assertIn("riga di costruzione 1\n", f.read())

    def test_senza_il_costruttore_nuovo_si_ferma_subito_e_dice_come_metterlo(self):
        with open(self.docker, "w") as f:      # un Docker senza "buildx", come quello del primo server di prova
            f.write(f"""#!/bin/sh
echo "$@" >> {self.registro}
[ "$1" = buildx ] && exit 1
exit 0
""")
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("apt-get install -y docker-buildx", r.stdout)
        self.assertNotIn("build ", self.docker_chiamato(), "senza il costruttore giusto non deve costruire niente")
        self.assertFalse(os.path.exists(self.aperto), "si deve fermare prima di toccare qualsiasi cosa")

    def test_le_costruzioni_chiedono_buildkit(self):
        with open(self.docker, "w") as f:      # segna se la costruzione e' stata chiesta con BuildKit
            f.write(f"""#!/bin/sh
[ "$1" = build ] && echo "buildkit=$DOCKER_BUILDKIT" >> {self.registro}
case "$1" in
  cp) mkdir -p "$3"; echo jks > "$3/takserver.jks"; echo p12 > "$3/admin.p12" ;;
  inspect) echo true ;;
  image) exit 1 ;;
esac
exit 0
""")
        self.assertEqual(self.prepara().returncode, 0)
        self.assertEqual(self.docker_chiamato().split(), ["buildkit=1"] * 3)

    def test_senza_segreti_o_con_un_altro_pacchetto_si_ferma(self):
        with open(self.segreti, "w") as f:
            f.write("TAK_DB_PASSWORD=solo-questo\n")
        self.assertEqual(self.prepara().returncode, 1)
        self.assertFalse(os.path.exists(self.aperto))
        with open(self.segreti, "w") as f:
            f.write("TAK_DB_PASSWORD=uno-qualsiasi\nTAK_CERT_PASSWORD=un-altro-ancora\n")
        self.assertEqual(self.prepara().returncode, 0)
        with open(os.path.join(self.aperto, ".pacchetto"), "w") as f:
            f.write("un-altro-pacchetto\n")
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("un altro pacchetto", r.stdout)


if __name__ == "__main__":
    unittest.main()
