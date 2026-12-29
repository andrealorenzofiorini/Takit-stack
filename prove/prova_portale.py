"""Prove del modulo del portale (TAK Portal): la scheda, i percorsi aperti, la preparazione con un progetto
finto scaricato davvero con git, le impostazioni, i collegamenti provati con un TAK Server e un login finti."""
import http.server
import json
import os
import shutil
import ssl
import stat
import subprocess
import sys
import threading
import time
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402

PORTALE = os.path.join(RADICE, "moduli", "portale")
LOGIN = os.path.join(RADICE, "moduli", "identita")
COMPOSE_UFFICIALE = "services:\n  tak-portal:\n    build: .\n"     # il file dei servizi del progetto finto
APERTI = ["/request-access*", "/lookup*", "/locate/*", "/styles.css", "/favicon.ico", "/branding/*", "/public/*"]


def lancia(*comando, cwd=None, env=None):
    r = subprocess.run(list(comando), cwd=cwd, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def scheda():
    with open(os.path.join(PORTALE, "modulo.json"), encoding="utf-8") as f:
        return json.load(f)


class Scheda(unittest.TestCase):
    def test_la_scheda_dice_da_dove_viene_e_a_che_versione(self):
        m = scheda()
        self.assertEqual(m["origine"], {"progetto": "TAK Portal", "indirizzo": "https://github.com/ValleyTacticalSolutions/TAK-Portal",
                                        "licenza": "AGPL-3.0", "uso": "sorgente-ufficiale"})
        self.assertEqual(m["versione"]["variabile"], "PORTALE_VERSIONE")
        self.assertEqual(m["versione"]["novita"], {"github": "ValleyTacticalSolutions/TAK-Portal"})
        # la versione provata e' una di quelle di cui si conosce il codice
        with open(os.path.join(PORTALE, "servizi", "versioni-provate.txt")) as f:
            provate = dict(riga.split() for riga in f if riga.strip() and not riga.startswith("#"))
        self.assertIn(m["versione"]["provata"], provate)
        self.assertRegex(provate[m["versione"]["provata"]], r"^[0-9a-f]{40}$")

    def test_la_pagina_e_dietro_al_login_per_tutti_con_le_pagine_aperte_che_tak_portal_documenta(self):
        (indirizzo,) = scheda()["indirizzi"]
        self.assertEqual((indirizzo["valore"], indirizzo["accesso"], indirizzo["porta_locale"]), ("takportal", "login", 19330))
        self.assertEqual(indirizzo["aperti"], APERTI)

    def test_i_segreti_sono_quelli_delle_interfacce_che_usa(self):
        m = scheda()
        self.assertEqual(m["segreti"], ["PORTALE_DB_PASSWORD", "IDENTITA_TOKEN_GESTIONE", "TAK_SERVIZI_PASSWORD"])
        self.assertTrue({"identita-gestione", "tak-api", "accesso-protetto"} <= set(m["usa"]))
        with open(os.path.join(RADICE, "moduli", "interfacce.json"), encoding="utf-8") as f:
            interfacce = {v["id"]: v["descrizione"] for v in json.load(f)["interfacce"]}
        self.assertIn("IDENTITA_TOKEN_GESTIONE", interfacce["identita-gestione"])
        self.assertIn("adm_takit-gestione", interfacce["identita-gestione"])
        for pezzo in ("takserver.<dominio>", "per-i-servizi", "takit-servizi.p12", "TAK_SERVIZI_PASSWORD", "ca.pem"):
            self.assertIn(pezzo, interfacce["tak-api"])

    def test_il_file_dei_servizi_non_apre_nulla_fuori_dal_server_e_non_scarica_l_immagine(self):
        with open(os.path.join(PORTALE, "servizi", "compose.yaml"), encoding="utf-8") as f:
            righe = [r for r in f.read().split("\n") if not r.strip().startswith("#")]
        testo = "\n".join(righe)
        self.assertEqual([r.strip() for r in righe if "127.0.0.1" in r or ":3000" in r and "ports" in r], ['- "127.0.0.1:19330:3000"'])
        self.assertEqual(testo.count("ports:"), 1)                       # il database non apre porte
        self.assertEqual(testo.count("image: takit/tak-portal:${PORTALE_VERSIONE:?}"), 2)
        self.assertEqual(testo.count("pull_policy: never"), 2)           # un'immagine con il nome dello stack non si cerca fuori
        self.assertNotIn("takportal@", testo.replace("takportal:${PORTALE_DB_PASSWORD:?}@", ""))   # nessuna password di fabbrica
        self.assertIn("${TAKIT_DATI:?}/portale/dati:/usr/src/app/data", testo)
        self.assertIn("${TAKIT_DATI:?}/portale/database:/var/lib/postgresql", testo)


class PercorsiAperti(unittest.TestCase):
    """La voce "aperti" di un indirizzo (formato 5)."""

    def errori(self, formato=5, accesso="login", aperti=("/richiesta*",), tipo="sottodominio"):
        s = finto.stack_buono()
        s["moduli"]["pagina"] = finto.modulo("pagina", formato=formato, richiede=["identita"], usa=["https"], indirizzi=[
            {"tipo": tipo, "valore": "pagina" if tipo == "sottodominio" else 8080, "accesso": accesso, "aperti": list(aperti)}])
        s["profili"]["centrale"]["moduli"].append("pagina")
        radice = finto.scrivi_repository(self, s)
        return [e for e in controlla.carica(radice).errori if "'aperti'" in e]

    def test_una_pagina_dietro_al_login_puo_lasciare_aperti_dei_percorsi(self):
        self.assertEqual(self.errori(), [])
        self.assertEqual(self.errori(accesso="login-amministratori", aperti=APERTI), [])

    def test_solo_dal_formato_5_e_solo_dietro_al_login(self):
        self.assertTrue(any("formato 5" in e for e in self.errori(formato=4)))
        for accesso in ("pubblico", "certificato"):
            self.assertTrue(self.errori(accesso=accesso), accesso)
        self.assertTrue(self.errori(tipo="porta"))

    def test_i_percorsi_scritti_male_non_passano(self):
        for cattivi in ((), ("richiesta",), ("/",), ("/*",), ("/a b",), ("/a*b",), ("/a", "/a"), ("/a{x}",), ("/a\n\treverse_proxy x",),
                        tuple(f"/p{i}" for i in range(13)), (12,)):
            with self.subTest(cattivi=cattivi):
                self.assertTrue(self.errori(aperti=cattivi))

    def test_il_formato_5_resta_valido_anche_ora_che_le_schede_nuove_nascono_nel_6(self):
        self.assertEqual((controlla.FORMATO, controlla.FORMATI), (20, (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20)))
        self.assertIn("sorgente-ufficiale", controlla.USI)


class Impostazioni(unittest.TestCase):
    def setUp(self):
        self.file = os.path.join(finto.cartella_temporanea(self), "settings.json")

    def scrivi(self, **in_piu):
        ambiente = {"PATH": os.environ["PATH"], "DOMINIO": "prova.esempio.org", "CHIAVE_LOGIN": "chiave-del-login",
                    "PASS_P12": "segreto-dei-servizi"}
        ambiente.update(in_piu)
        r = subprocess.run([sys.executable, os.path.join(PORTALE, "servizi", "impostazioni.py"), self.file],
                           capture_output=True, text=True, env=ambiente)
        # (5/12/2026) la riga sulla posta la guardano le prove della posta (prova_posta_dei_moduli.py)
        return r.returncode, "\n".join(x for x in r.stdout.split("\n") if x and not x.startswith("POSTA "))

    def leggi(self):
        with open(self.file, encoding="utf-8") as f:
            return json.load(f)

    def test_scrive_i_collegamenti_e_poi_non_tocca_piu_nulla(self):
        self.assertEqual(self.scrivi(), (0, "cambiate"))
        self.assertEqual(self.leggi(), {
            "AUTHENTIK_URL": "http://identita-server:9000", "AUTHENTIK_TOKEN": "chiave-del-login",
            "AUTHENTIK_PUBLIC_URL": "https://authentik.prova.esempio.org",
            "TAK_PORTAL_PUBLIC_URL": "https://takportal.prova.esempio.org",
            # il nome pubblico del TAK Server: e' quello che TAK Portal scrive nei QR dei telefoni
            "TAK_URL": "https://takserver.prova.esempio.org:8443/Marti",
            "TAK_API_P12_PATH": "./data/certs/webadmin.p12", "TAK_API_P12_PASSPHRASE": "segreto-dei-servizi",
            "TAK_CA_PATH": "./data/certs/tak-ca.pem", "PORTAL_AUTH_ENABLED": "true",
            "PORTAL_AUTH_REQUIRED_GROUP": "authentik Admins"})
        self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)
        prima = os.stat(self.file).st_mtime_ns
        self.assertEqual(self.scrivi(), (0, ""))
        self.assertEqual(os.stat(self.file).st_mtime_ns, prima)

    def test_il_nome_scelto_per_la_pagina_del_portale_finisce_nelle_sue_email(self):
        # "Cambia il nome di una pagina" (ingresso): il motore da' al portale TAKIT_PAGINA, prepara.sh la passa qui
        self.assertEqual(self.scrivi(PAGINA="portale.prova.esempio.org"), (0, "cambiate"))
        self.assertEqual(self.leggi()["TAK_PORTAL_PUBLIC_URL"], "https://portale.prova.esempio.org")
        self.assertEqual(self.leggi()["AUTHENTIK_PUBLIC_URL"], "https://authentik.prova.esempio.org")   # il login no
        # un nome che non e' di questo dominio, o scritto male, non si usa
        for sbagliato in ("portale.altro.example", "Portale.prova.esempio.org", "a/b.prova.esempio.org", ".prova.esempio.org"):
            self.scrivi(PAGINA=sbagliato)
            self.assertEqual(self.leggi()["TAK_PORTAL_PUBLIC_URL"], "https://takportal.prova.esempio.org", sbagliato)

    def test_quello_che_ha_scelto_chi_amministra_il_portale_resta(self):
        with open(self.file, "w") as f:
            json.dump({"SERVER_NAME": "CNSAS Varese", "CALLSIGN_FORMAT_EXPRESSION": "{{lastNameUpper}}", "TAK_URL": "https://vecchio:8443/Marti",
                       "PORTAL_AUTH_REQUIRED_GROUP": "authentik Admins, capi-stazione", "REQUEST_ACCESS_ENABLED": "false"}, f)
        self.assertEqual(self.scrivi(), (0, "cambiate"))
        d = self.leggi()
        self.assertEqual((d["SERVER_NAME"], d["CALLSIGN_FORMAT_EXPRESSION"], d["REQUEST_ACCESS_ENABLED"]),
                         ("CNSAS Varese", "{{lastNameUpper}}", "false"))
        self.assertEqual(d["PORTAL_AUTH_REQUIRED_GROUP"], "authentik Admins, capi-stazione")     # scelto da lui: resta
        self.assertEqual(d["TAK_URL"], "https://takserver.prova.esempio.org:8443/Marti")          # un collegamento: lo decide lo stack

    def test_il_portale_non_resta_mai_aperto_a_tutti(self):
        # "false" vorrebbe dire che chiunque arrivi e' amministratore; un gruppo vuoto, che lo e' chiunque sia entrato
        for gruppo in ("", "   ", None):
            with open(self.file, "w") as f:
                json.dump({"PORTAL_AUTH_ENABLED": "false", "PORTAL_AUTH_REQUIRED_GROUP": gruppo}, f)
            self.assertEqual(self.scrivi(), (0, "cambiate"))
            self.assertEqual((self.leggi()["PORTAL_AUTH_ENABLED"], self.leggi()["PORTAL_AUTH_REQUIRED_GROUP"]), ("true", "authentik Admins"))

    def test_senza_quello_che_serve_o_con_un_file_rotto_non_scrive(self):
        self.assertEqual(self.scrivi(CHIAVE_LOGIN="")[0], 1)
        self.assertFalse(os.path.exists(self.file))
        with open(self.file, "w") as f:
            f.write("{ rotto")
        codice, detto = self.scrivi()
        self.assertEqual(codice, 1)
        self.assertIn("non lo tocco", detto)
        with open(self.file) as f:
            self.assertEqual(f.read(), "{ rotto")


class LoginFinto(http.server.BaseHTTPRequestHandler):
    """Il login: accetta una sola chiave, dice di chi e' e in che modo lavora il suo elenco di utenti e gruppi."""
    amministratore = True
    elenco = None            # (bind_mode, search_mode) dell'elenco, o None se su questo server non c'e'

    def do_GET(self):  # noqa: N802
        if self.headers.get("Authorization") != "Bearer chiave-del-login" or (
                self.path != "/api/v3/core/users/me/" and not (self.path.startswith("/api/v3/providers/ldap/") and type(self).elenco)):
            self.send_response(403)
            self.end_headers()
            return
        if self.path.startswith("/api/v3/providers/ldap/"):
            corpo = json.dumps({"results": [{"name": "takit-elenco", "bind_mode": type(self).elenco[0],
                                             "search_mode": type(self).elenco[1]}]}).encode()
        else:
            corpo = json.dumps({"user": {"username": "adm_takit-gestione", "is_superuser": type(self).amministratore}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


def accendi(prova, gestore, contesto=None):
    """Un server finto su una porta libera. Restituisce la porta."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestore)
    if contesto:
        server.socket = contesto.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    prova.addCleanup(server.server_close)
    prova.addCleanup(server.shutdown)
    return server.server_address[1]


@unittest.skipUnless(shutil.which("git") and shutil.which("openssl"), "servono git e openssl")
class Preparazione(unittest.TestCase):
    """servizi/prepara.sh con un progetto finto (scaricato davvero con git), un Docker finto e un login finto.
    Si lavora su una copia della cartella dei servizi, per poterle dire quali versioni e quali file conosce."""

    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.base = base
        self.servizi = os.path.join(base, "portale", "servizi")
        shutil.copytree(os.path.join(PORTALE, "servizi"), self.servizi)
        self.progetto = os.path.join(base, "progetto")
        os.makedirs(self.progetto)
        self.git("init", "-q", "-b", "main")
        self.codice = self.versione("9.9.1")
        import hashlib
        with open(os.path.join(self.servizi, "servizi-conosciuti.txt"), "w") as f:
            f.write(hashlib.sha256(COMPOSE_UFFICIALE.encode()).hexdigest() + "\n")
        with open(os.path.join(self.servizi, "versioni-provate.txt"), "w") as f:
            f.write(f"# prova\n9.9.1 {self.codice}\n")
        self.dati, self.segreti = os.path.join(base, "dati"), os.path.join(base, "segreti.env")
        with open(self.segreti, "w") as f:
            f.write("PORTALE_DB_PASSWORD=segreto-del-database\nIDENTITA_TOKEN_GESTIONE=chiave-del-login\nTAK_SERVIZI_PASSWORD=segreto-dei-servizi\n")
        # quello che il TAK Server lascia per gli altri moduli: un certificato vero, in piccolo
        self.per_i_servizi = os.path.join(self.dati, "nucleo-tak", "per-i-servizi")
        os.makedirs(self.per_i_servizi)
        ambiente = {"PATH": os.environ["PATH"], "P": "segreto-dei-servizi"}
        lancia("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", "k.pem",
               "-out", "ca.pem", "-days", "3", "-subj", "/CN=takit-servizi", cwd=self.per_i_servizi)
        lancia("openssl", "pkcs12", "-export", "-in", "ca.pem", "-inkey", "k.pem", "-passout", "env:P", "-out", "takit-servizi.p12",
               cwd=self.per_i_servizi, env=ambiente)
        os.unlink(os.path.join(self.per_i_servizi, "k.pem"))
        self.registro = os.path.join(base, "docker.txt")
        self.docker = os.path.join(base, "docker")
        with open(self.docker, "w") as f:
            f.write(f"""#!/bin/bash
echo "$*" >> {self.registro}
case "$1 $2" in
  "image inspect") grep -qx "$3" {base}/immagini 2>/dev/null; exit $? ;;
  "buildx version") [ ! -f {base}/senza-buildx ]; exit $? ;;
  "build "*) [ -f {base}/costruzione-rotta ] && {{ echo "npm ERR! rete"; exit 1; }}
             echo "buildkit=$DOCKER_BUILDKIT" >> {self.registro}
             for ((i=1; i<=$#; i++)); do [ "${{!i}}" = "-t" ] && {{ j=$((i+1)); echo "${{!j}}" >> {base}/immagini; }}; done ;;
  "inspect -f") case "$3" in
                  *Image*) cat {base}/in-uso 2>/dev/null || exit 1 ;;
                  *) [ -f {base}/acceso ] && echo true || echo false ;;
                esac ;;
  "exec takit-portale-db-1") [ -f {base}/database-rotto ] && exit 1; echo "-- copia del database" ;;
esac
exit 0
""")
        os.chmod(self.docker, 0o755)
        self.login = accendi(self, type("Login", (LoginFinto,), {}))
        self.versione_voluta = "9.9.1"

    def git(self, *argomenti):
        return lancia("git", "-c", "user.name=Prova", "-c", "user.email=prova@esempio.org", "-c", "commit.gpgsign=false",
                      "-c", "tag.gpgsign=false", *argomenti, cwd=self.progetto).strip()

    def versione(self, numero, compose=COMPOSE_UFFICIALE, scritta=None):
        """Un rilascio del progetto finto. Restituisce il suo codice."""
        for nome, testo in (("package.json", json.dumps({"name": "tak-portal", "version": scritta or numero})),
                            ("Dockerfile", "FROM node:22-alpine\n"), ("docker-compose.yml", compose)):
            with open(os.path.join(self.progetto, nome), "w") as f:
                f.write(testo)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "versione " + numero)
        self.git("tag", "-f", numero)
        return self.git("rev-parse", "HEAD")

    def prepara(self, **in_piu):
        ambiente = {"PATH": os.environ["PATH"], "HOME": self.base, "TAKIT_DATI": self.dati, "TAKIT_SEGRETI": self.segreti,
                    "TAKIT_DOMINIO": "prova.esempio.org", "TAKIT_DOCKER": self.docker, "TAKIT_MOTORE": os.path.join(self.base, "motore"),
                    "PORTALE_VERSIONE": self.versione_voluta, "TAKIT_PORTALE_PROGETTO": self.progetto,
                    "TAKIT_LOGIN_QUI": f"http://127.0.0.1:{self.login}", "TAKIT_ATTESA_CHIAVE": "2", "TAKIT_PAUSA_CHIAVE": "0"}
        ambiente.update(in_piu)
        if os.path.exists(self.registro):
            os.unlink(self.registro)
        return subprocess.run(["bash", os.path.join(self.servizi, "prepara.sh")], capture_output=True, text=True, env=ambiente)

    def chiamate(self):
        try:
            with open(self.registro) as f:
                return f.read()
        except OSError:
            return ""

    def portale(self, *pezzi):
        return os.path.join(self.dati, "portale", *pezzi)

    def test_scarica_il_codice_provato_lo_costruisce_e_scrive_i_collegamenti(self):
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("  ✔ versione 9.9.1 scaricata (codice ", r.stdout)
        with open(self.portale("sorgente", "9.9.1.commit")) as f:
            self.assertEqual(f.read().strip(), self.codice)
        self.assertFalse(os.path.exists(self.portale("sorgente", "9.9.1", ".git")))
        # il codice tiene i permessi normali dei file (finiscono cosi' dentro l'immagine); i dati no
        self.assertEqual(stat.S_IMODE(os.stat(self.portale("sorgente", "9.9.1", "package.json")).st_mode) & 0o044, 0o044)
        # l'immagine porta il nome dello stack e la versione, ed e' costruita con BuildKit dal codice scaricato
        self.assertIn(f"build --progress=plain -t takit/tak-portal:9.9.1 --label org.takit.codice={self.codice} {self.portale('sorgente', '9.9.1')}",
                      self.chiamate())
        self.assertIn("buildkit=1", self.chiamate())
        # il certificato del portale e le autorita' del TAK Server, dove TAK Portal li cerca
        for da, a in (("takit-servizi.p12", "webadmin.p12"), ("ca.pem", "tak-ca.pem")):
            with open(os.path.join(self.per_i_servizi, da), "rb") as f, open(self.portale("dati", "certs", a), "rb") as g:
                self.assertEqual(f.read(), g.read())
            self.assertEqual(stat.S_IMODE(os.stat(self.portale("dati", "certs", a)).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.portale("dati")).st_mode), 0o700)
        with open(self.portale("dati", "settings.json")) as f:
            impostazioni = json.load(f)
        self.assertEqual((impostazioni["AUTHENTIK_TOKEN"], impostazioni["TAK_API_P12_PASSPHRASE"], impostazioni["PORTAL_AUTH_ENABLED"]),
                         ("chiave-del-login", "segreto-dei-servizi", "true"))
        for segreto in ("chiave-del-login", "segreto-dei-servizi", "segreto-del-database"):
            self.assertNotIn(segreto, r.stdout + r.stderr + self.chiamate())
        # rilanciato: non riscarica, non ricostruisce, non riscrive
        prima = os.stat(self.portale("dati", "settings.json")).st_mtime_ns
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for frase in ("gia' scaricata", "gia' costruita", "impostazioni gia' a posto"):
            self.assertIn(frase, r.stdout)
        self.assertNotIn("build ", self.chiamate())
        self.assertEqual(os.stat(self.portale("dati", "settings.json")).st_mtime_ns, prima)
        self.assertFalse(os.path.exists(self.portale("da-riavviare")))       # il portale non era acceso

    def test_se_sotto_il_numero_della_versione_provata_c_e_un_altro_codice_si_ferma(self):
        self.versione("9.9.1")                                   # qualcuno ha spostato l'etichetta su un altro codice
        r = self.prepara()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("non e' quello atteso", r.stdout)
        self.assertIn(self.codice, r.stdout)
        self.assertNotIn("build ", self.chiamate())
        self.assertFalse(os.path.exists(self.portale("sorgente", "9.9.1")))

    def test_una_versione_autorizzata_dalla_console_si_installa_e_il_suo_codice_viene_annotato(self):
        nuovo = self.versione("9.9.2")
        self.versione_voluta = "9.9.2"
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # (23/11/2026) si installa perche' la prova di compatibilita' su questo server e' passata
        # (4/12/2026) senza piu' l'avviso "non e' tra quelle provate da chi cura lo stack": l'elenco a mano non c'e' piu'
        self.assertIn("  ✔ versione 9.9.2 scaricata (codice ", r.stdout)
        self.assertNotIn("chi cura lo stack", r.stdout)
        self.assertIn(nuovo[:12], r.stdout)
        with open(self.portale("sorgente", "9.9.2.commit")) as f:
            self.assertEqual(f.read().strip(), nuovo)
        # se poi sotto quel numero compare un altro codice, non lo prende
        shutil.rmtree(self.portale("sorgente", "9.9.2"))
        self.versione("9.9.2")
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("non e' quello atteso", r.stdout)

    def test_una_versione_che_si_accende_in_un_altro_modo_non_si_installa(self):
        self.versione("9.9.3", compose=COMPOSE_UFFICIALE + "  tak-portal-nuovo-servizio:\n    build: .\n")
        self.versione_voluta = "9.9.3"
        r = self.prepara()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("si accende in un modo diverso", r.stdout)
        self.assertIn("prima va aggiornato lo stack", r.stdout)
        self.assertNotIn("build ", self.chiamate())
        self.assertFalse(os.path.exists(self.portale("dati", "settings.json")))

    def test_quello_che_non_e_la_versione_chiesta_non_si_installa(self):
        self.versione("9.9.4", scritta="1.0.0")                  # dentro c'e' scritta un'altra versione
        for voluta, atteso in (("9.9.4", "non sembra la versione 9.9.4"), ("9.9.9", "non riesco a scaricare la versione 9.9.9"),
                               ("main", "non so quale versione"), ("9.9.1; rm -rf /", "non so quale versione")):
            with self.subTest(voluta=voluta):
                self.versione_voluta = voluta
                r = self.prepara()
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(atteso, r.stdout + r.stderr)
                self.assertNotIn("build ", self.chiamate())

    def test_i_guasti_della_costruzione_si_dicono(self):
        open(os.path.join(self.base, "senza-buildx"), "w").close()
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("apt-get install -y docker-buildx", r.stdout)
        os.unlink(os.path.join(self.base, "senza-buildx"))
        open(os.path.join(self.base, "costruzione-rotta"), "w").close()
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("la costruzione non e' riuscita", r.stdout)
        self.assertIn("npm ERR! rete", r.stdout)

    def test_senza_il_certificato_del_tak_server_dice_dove_premere(self):
        os.unlink(os.path.join(self.per_i_servizi, "takit-servizi.p12"))
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Nella pagina del TAK Server premi \"Aggiorna l'installazione\"", r.stdout)
        self.assertFalse(os.path.exists(self.portale("dati", "settings.json")))
        # un certificato che non si apre con la password dei moduli vale come se non ci fosse
        with open(os.path.join(self.per_i_servizi, "takit-servizi.p12"), "w") as f:
            f.write("non e' un certificato\n")
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("non si apre con la sua password", r.stdout)

    def test_se_il_login_non_accetta_la_chiave_dice_dove_premere(self):
        with open(self.segreti) as f:
            testo = f.read()
        with open(self.segreti, "w") as f:
            f.write(testo.replace("chiave-del-login", "un-altra-chiave"))
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("il login non accetta la chiave del portale (risposta 403)", r.stdout)
        self.assertIn("Nella pagina del login premi \"Aggiorna l'installazione\"", r.stdout)
        self.assertNotIn("un-altra-chiave", r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.portale("dati", "settings.json")))

    def test_una_chiave_che_non_e_di_un_amministratore_non_basta(self):
        self.login = accendi(self, type("Login", (LoginFinto,), {"amministratore": False}))
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("non e' una chiave di amministratore", r.stdout)

    def test_con_l_elenco_nel_modo_lento_il_portale_non_si_accende(self):
        # il 18/11/2026, cosi', il portale ha mandato in sovraccarico il login e fermato le risposte del TAK Server
        self.login = accendi(self, type("Login", (LoginFinto,), {"elenco": ("direct", "direct")}))
        r = self.prepara()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("lavora ancora nel modo lento", r.stdout)
        self.assertIn("non lo accendo", r.stdout)
        self.assertIn("Nella pagina del login premi \"Aggiorna l'installazione\"", r.stdout)
        self.assertFalse(os.path.exists(self.portale("dati", "settings.json")))
        # dalla memoria: si va avanti, e lo si dice
        self.login = accendi(self, type("Login", (LoginFinto,), {"elenco": ("cached", "cached")}))
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ l'elenco di utenti e gruppi è impostato per rispondere dalla sua memoria", r.stdout)

    def test_se_il_login_e_spento_lo_dice_subito(self):
        r = self.prepara(TAKIT_LOGIN_QUI="http://127.0.0.1:9", TAKIT_ATTESA_CHIAVE="50", TAKIT_PAUSA_CHIAVE="5")
        self.assertEqual(r.returncode, 1)
        self.assertIn("il login non risponde", r.stdout)

    def in_uso(self, versione):
        with open(os.path.join(self.base, "in-uso"), "w") as f:
            f.write(f"takit/tak-portal:{versione}\n")
        open(os.path.join(self.base, "acceso"), "w").close()

    def test_prima_di_cambiare_versione_mette_da_parte_database_e_impostazioni(self):
        self.assertEqual(self.prepara().returncode, 0)
        self.in_uso("9.9.1")
        r = self.prepara()                                        # stessa versione: nessuna copia
        self.assertNotIn("Copia prima di cambiare versione", r.stdout)
        self.assertFalse(os.path.exists(self.portale("da-riavviare")))      # e niente e' cambiato: nessun riavvio
        self.versione("9.9.2")
        self.versione_voluta = "9.9.2"
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Copia prima di cambiare versione (dalla 9.9.1 alla 9.9.2)", r.stdout)
        self.assertLess(r.stdout.index("== Immagine"), r.stdout.index("== Copia prima"))   # prima si sa che la nuova si costruisce
        copie = sorted(os.listdir(self.portale("prima-di-aggiornare")))
        self.assertEqual(len(copie), 2)
        self.assertRegex(copie[0], r"^takportal-9\.9\.1-\d{8}-\d{6}\.settings\.json$")
        self.assertRegex(copie[1], r"^takportal-9\.9\.1-\d{8}-\d{6}\.sql\.gz$")
        self.assertIn("-- copia del database", lancia("gzip", "-dc", self.portale("prima-di-aggiornare", copie[1])))
        self.assertIn("exec takit-portale-db-1 pg_dump -U takportal takportal", self.chiamate())

    def test_se_la_copia_non_riesce_non_cambia_versione(self):
        self.assertEqual(self.prepara().returncode, 0)
        self.in_uso("9.9.1")
        self.versione("9.9.2")
        self.versione_voluta = "9.9.2"
        open(os.path.join(self.base, "database-rotto"), "w").close()
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("non riesco a mettere da parte il database del portale: non cambio versione", r.stdout)
        self.assertEqual(os.listdir(self.portale("prima-di-aggiornare")), [])

    def test_se_cambia_un_collegamento_a_portale_acceso_lascia_il_segno_per_il_riavvio(self):
        self.assertEqual(self.prepara().returncode, 0)
        self.in_uso("9.9.1")
        with open(os.path.join(self.per_i_servizi, "ca.pem"), "a") as f:
            f.write("# autorita' rifatte\n")
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(self.portale("da-riavviare")))


class DopoEControllo(unittest.TestCase):
    """servizi/dopo.sh e il pulsante dei collegamenti, con un Docker finto e una pagina di salute finta."""

    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.base = base
        self.dati, self.segreti = os.path.join(base, "dati"), os.path.join(base, "segreti.env")
        os.makedirs(os.path.join(self.dati, "portale"))
        with open(self.segreti, "w") as f:
            f.write("PORTALE_DB_PASSWORD=segreto-del-database\nIDENTITA_TOKEN_GESTIONE=chiave-del-login\nTAK_SERVIZI_PASSWORD=segreto-dei-servizi\n")
        self.registro, self.risposta = os.path.join(base, "docker.txt"), os.path.join(base, "risposta")
        self.docker = os.path.join(base, "docker")
        with open(self.docker, "w") as f:
            f.write(f"""#!/bin/bash
echo "$*" >> {self.registro}
case "$1" in
  exec) cat > {base}/programma; cat {self.risposta} 2>/dev/null ;;
  inspect) case "$3" in *Image*) echo takit/tak-portal:9.9.1 ;; *) [ -f {base}/spento ] && echo false || echo true ;; esac ;;
  logs) echo "riga del registro con segreto-del-database" ;;
esac
exit 0
""")
        os.chmod(self.docker, 0o755)
        prova = self
        self.salute = (200, {"ok": True})

        class Salute(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                codice, corpo = prova.salute
                self.send_response(codice if self.path == "/api/system/health" else 404)
                self.end_headers()
                self.wfile.write(json.dumps(corpo).encode())

            def log_message(self, *a):
                pass

        self.porta = accendi(self, Salute)
        self.risponde("LOGIN PRONTO", "TAK PRONTO 5.8-RELEASE-103", "AMMINISTRATORE SI", "CANALI SI")

    def risponde(self, *righe):
        with open(self.risposta, "w") as f:
            f.write("\n".join(righe) + "\n")

    def lancia(self, *file, **in_piu):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.dati, "TAKIT_SEGRETI": self.segreti, "TAKIT_DOMINIO": "prova.esempio.org",
                    "TAKIT_DOCKER": self.docker, "TAKIT_PORTA_DEL_PORTALE": str(self.porta), "TAKIT_ATTESA_PORTALE": "2",
                    "TAKIT_PAUSA_PORTALE": "0", "TAKIT_ATTESA_RIAVVIO": "0"}
        ambiente.update(in_piu)
        if os.path.exists(self.registro):
            os.unlink(self.registro)
        return subprocess.run(["bash", os.path.join(PORTALE, *file)], capture_output=True, text=True, env=ambiente)

    def chiamate(self):
        try:
            with open(self.registro) as f:
                return f.read()
        except OSError:
            return ""

    def test_dopo_l_accensione_aspetta_il_portale_e_prova_i_collegamenti_da_dentro(self):
        r = self.lancia("servizi", "dopo.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for frase in ("il portale risponde, con il suo database e il suo lavoratore", "login: il portale gestisce utenti e gruppi",
                      "ci entra con il suo certificato (versione 5.8-RELEASE-103)", "e' di un amministratore",
                      "tiene in memoria i canali", "https://takportal.prova.esempio.org", "Aggiorna alla versione nuova"):
            self.assertIn(frase, r.stdout)
        # il programma della prova entra dall'ingresso del contenitore del portale, ed e' quello del modulo
        self.assertIn("exec -i takit-portale-web-1 node -", self.chiamate())
        with open(os.path.join(self.base, "programma")) as f, open(os.path.join(PORTALE, "servizi", "prova-collegamenti.js")) as g:
            self.assertEqual(f.read(), g.read())
        self.assertNotIn("restart", self.chiamate())

    def test_se_impostazioni_o_certificati_sono_cambiati_riavvia_una_volta(self):
        segno = os.path.join(self.dati, "portale", "da-riavviare")
        open(segno, "w").close()
        r = self.lancia("servizi", "dopo.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("restart takit-portale-web-1 takit-portale-lavoratore-1", self.chiamate())
        self.assertFalse(os.path.exists(segno))

    def test_un_portale_che_non_parte_si_dice_senza_mostrare_segreti(self):
        for salute, atteso in (((503, {"ok": False}), "il suo database o il suo lavoratore non sono pronti"),
                               ((404, {}), "il suo database o il suo lavoratore non sono pronti")):
            self.salute = salute
            r = self.lancia("servizi", "dopo.sh")
            self.assertEqual(r.returncode, 1)
            self.assertIn(atteso, r.stdout)
            self.assertIn("riga del registro con •••", r.stdout)
            self.assertNotIn("segreto-del-database", r.stdout)
        r = self.lancia("servizi", "dopo.sh", TAKIT_PORTA_DEL_PORTALE="9")
        self.assertEqual(r.returncode, 1)
        self.assertIn("il portale non risponde", r.stdout)

    def test_ogni_collegamento_che_non_va_ha_la_sua_spiegazione(self):
        casi = ((("LOGIN RIFIUTATO 403", "TAK PRONTO 5.8"), "il login non accetta la chiave del portale (risposta 403)", "pagina del login"),
                (("LOGIN NON-AMMINISTRATORE mario", "TAK PRONTO 5.8"), "non e' una chiave di amministratore", "pagina del login"),
                (("LOGIN NON-RISPONDE ECONNREFUSED", "TAK PRONTO 5.8"), "dal portale il login non risponde (ECONNREFUSED)", ""),
                (("LOGIN PRONTO", "TAK NON-RISPONDE la porta 8443 non si apre, indirizzo 172.18.0.9"),
                 "dal portale il TAK Server non si raggiunge (la porta 8443 non si apre, indirizzo 172.18.0.9)", "pagina premi"),
                (("LOGIN PRONTO", "TAK MUTO 90 172.18.0.9"),
                 "la risposta non e' arrivata in 90 secondi (il portale lo ha chiamato all'indirizzo 172.18.0.9)", "riprova tra due minuti"),
                (("LOGIN PRONTO", "TAK RIFIUTATO 401"), "non accetta il certificato del portale (risposta 401)", "pagina del TAK Server"),
                (("LOGIN PRONTO", "TAK PRONTO 5.8", "AMMINISTRATORE NO 403"), "ma non come amministratore (risposta 403)", "pagina del TAK Server"))
        for righe, atteso, dove in casi:
            with self.subTest(righe=righe):
                self.risponde(*righe)
                r = self.lancia("azioni", "controlla.sh")
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(atteso, r.stdout)
                self.assertIn(dove, r.stdout)
                self.assertIn("almeno un collegamento non funziona", r.stdout)
        # la memoria dei canali spenta e' un avviso, non un guasto; una riga sconosciuta non fa danni;
        # una prima risposta lenta si dice, ma va bene
        self.risponde("LOGIN PRONTO", "TAK PRONTO 5.8", "TEMPO 37", "AMMINISTRATORE SI", "CANALI NO", "ALTRO che non conosco")
        r = self.lancia("azioni", "controlla.sh")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("! Il TAK Server non tiene in memoria i canali", r.stdout)
        self.assertIn("(la prima risposta e' arrivata dopo 37 secondi: dopo un riavvio del TAK Server e' normale)", r.stdout)
        self.assertIn("parla sia con il login sia con il TAK Server", r.stdout)

    def test_il_pulsante_dice_la_versione_e_si_ferma_se_il_portale_non_c_e(self):
        r = self.lancia("azioni", "controlla.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("(TAK Portal 9.9.1)", r.stdout)
        r = self.lancia("azioni", "controlla.sh", TAKIT_PORTA_DEL_PORTALE="9")
        self.assertEqual(r.returncode, 1)
        self.assertIn("il portale non risponde", r.stdout)
        self.assertNotIn("exec", self.chiamate())
        # il contenitore spento, o una prova che non parte, non passano per buoni
        open(os.path.join(self.base, "spento"), "w").close()
        self.assertEqual(self.lancia("azioni", "controlla.sh").returncode, 1)
        os.unlink(os.path.join(self.base, "spento"))
        self.risponde()
        os.unlink(self.risposta)
        r = self.lancia("azioni", "controlla.sh")
        self.assertEqual(r.returncode, 1)
        self.assertIn("la prova dei collegamenti non e' partita", r.stdout)


@unittest.skipUnless(shutil.which("node") and shutil.which("openssl"), "servono node e openssl")
class ProvaDeiCollegamenti(unittest.TestCase):
    """Il programma che gira dentro il contenitore del portale, contro un login finto e un TAK Server finto che,
    come quello vero, vuole un certificato firmato dalla sua autorita'. I certificati si fanno qui, con openssl."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.cartella = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.cartella, True)

        def openssl(*argomenti, **ambiente):
            lancia("openssl", *argomenti, cwd=cls.cartella, env=dict({"PATH": os.environ["PATH"]}, **ambiente))

        chiave = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes")
        with open(os.path.join(cls.cartella, "ca.cnf"), "w") as f:
            f.write("basicConstraints=critical,CA:TRUE\n")
        for nome in ("autorita", "altra"):
            openssl("req", "-new", "-x509", *chiave, "-keyout", nome + ".key", "-out", nome + ".pem", "-days", "3", "-subj", f"/CN={nome}",
                    "-addext", "basicConstraints=critical,CA:TRUE")
        for nome, firma in (("server", "autorita"), ("portale", "autorita"), ("estraneo", "altra")):
            openssl("req", "-new", *chiave, "-keyout", nome + ".key", "-out", nome + ".csr", "-subj", f"/CN={nome}")
            openssl("x509", "-req", "-in", nome + ".csr", "-CA", firma + ".pem", "-CAkey", firma + ".key", "-out", nome + ".pem",
                    "-days", "2", "-set_serial", "7")
        # la copia per i moduli, cifrata come la fa il TAK Server dello stack (servizi/per-i-servizi.sh)
        for nome in ("portale", "estraneo"):
            openssl("pkcs12", "-export", "-in", nome + ".pem", "-inkey", nome + ".key", "-passout", "env:P", "-name", "takit-servizi",
                    "-keypbe", "PBE-SHA1-3DES", "-certpbe", "PBE-SHA1-3DES", "-macalg", "sha1", "-out", nome + ".p12", P="segreto-dei-servizi")

    def setUp(self):
        prova = self
        self.amministratore, self.memoria, self.calma = 200, True, 0

        class Tak(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                if self.path == "/Marti/api/version":
                    time.sleep(prova.calma)                      # un TAK Server appena ripartito ci mette del suo
                risposte = {"/Marti/api/version": (200, b"5.8-RELEASE-103"),
                            "/Marti/api/certadmin/cert": (prova.amministratore, b"[]"),
                            "/Marti/api/groups/groupCacheEnabled": (200, json.dumps({"data": prova.memoria}).encode())}
                codice, corpo = risposte.get(self.path, (404, b""))
                try:
                    self.send_response(codice)
                    self.end_headers()
                    self.wfile.write(corpo)
                except OSError:
                    pass                                         # chi chiedeva ha smesso di aspettare

            def log_message(self, *a):
                pass

        contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contesto.load_cert_chain(os.path.join(self.cartella, "server.pem"), os.path.join(self.cartella, "server.key"))
        contesto.load_verify_locations(os.path.join(self.cartella, "autorita.pem"))
        contesto.verify_mode = ssl.CERT_REQUIRED
        self.tak = accendi(self, Tak, contesto)
        self.login = accendi(self, type("Login", (LoginFinto,), {}))
        self.portale = finto.cartella_temporanea(self)
        os.makedirs(os.path.join(self.portale, "data", "certs"))
        self.impostazioni(certificato="portale", autorita="autorita")

    def impostazioni(self, certificato="portale", autorita="autorita", **cambi):
        for da, a in ((certificato + ".p12", "webadmin.p12"), (autorita + ".pem", "tak-ca.pem")):
            shutil.copy(os.path.join(self.cartella, da), os.path.join(self.portale, "data", "certs", a))
        d = {"AUTHENTIK_URL": f"http://127.0.0.1:{self.login}", "AUTHENTIK_TOKEN": "chiave-del-login",
             # il nome non e' quello scritto nel certificato del server: come TAK Portal, si guarda solo chi lo ha firmato
             "TAK_URL": f"https://localhost:{self.tak}/Marti", "TAK_API_P12_PATH": "./data/certs/webadmin.p12",
             "TAK_API_P12_PASSPHRASE": "segreto-dei-servizi", "TAK_CA_PATH": "./data/certs/tak-ca.pem"}
        d.update(cambi)
        with open(os.path.join(self.portale, "data", "settings.json"), "w") as f:
            json.dump(d, f)

    def prova(self, **in_piu):
        with open(os.path.join(PORTALE, "servizi", "prova-collegamenti.js")) as f:
            r = subprocess.run(["node", "-"], stdin=f, capture_output=True, text=True, cwd=self.portale, timeout=60,
                               env=dict({"PATH": os.environ["PATH"]}, **in_piu))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip().split("\n")

    def test_con_la_chiave_e_il_certificato_giusti_passa_tutto(self):
        # (5/12/2026) e la posta del portale: qui non e' accesa
        self.assertEqual(self.prova(), ["LOGIN PRONTO", "TAK PRONTO 5.8-RELEASE-103", "AMMINISTRATORE SI", "CANALI SI", "POSTA SPENTA"])

    def test_dice_che_cosa_non_va_dal_lato_del_login(self):
        self.impostazioni(AUTHENTIK_TOKEN="un-altra-chiave")
        self.assertEqual(self.prova()[0], "LOGIN RIFIUTATO 403")
        self.login = accendi(self, type("Login", (LoginFinto,), {"amministratore": False}))
        self.impostazioni()
        self.assertEqual(self.prova()[0], "LOGIN NON-AMMINISTRATORE adm_takit-gestione")
        self.impostazioni(AUTHENTIK_URL="http://127.0.0.1:9")
        self.assertRegex(self.prova()[0], r"^LOGIN NON-RISPONDE \S")

    def test_dice_che_cosa_non_va_dal_lato_del_tak_server(self):
        self.amministratore, self.memoria = 403, False
        self.assertEqual(self.prova()[1:], ["TAK PRONTO 5.8-RELEASE-103", "AMMINISTRATORE NO 403", "CANALI NO", "POSTA SPENTA"])
        # un certificato che il TAK Server non ha firmato non entra
        self.impostazioni(certificato="estraneo")
        self.assertRegex(self.prova()[1], r"^TAK NON-RISPONDE \S")
        # un server che non e' firmato dalle autorita' date al portale non viene creduto
        self.impostazioni(autorita="altra")
        self.assertRegex(self.prova()[1], r"^TAK NON-RISPONDE \S")
        # la password sbagliata e il file che manca si dicono, senza far cadere il programma
        self.impostazioni(TAK_API_P12_PASSPHRASE="sbagliata")
        self.assertEqual(self.prova()[1], "TAK NON-RISPONDE il certificato del portale non si apre con la sua password")
        self.impostazioni(TAK_API_P12_PATH="./data/certs/non-c-e.p12")
        self.assertRegex(self.prova()[1], r"^TAK NON-RISPONDE non leggo il certificato del portale")

    def test_un_tak_server_lento_viene_aspettato_e_uno_muto_si_dice_dove_si_e_fermato(self):
        # lento ma risponde: va bene, e si dice quanto ci ha messo
        self.calma = 1.3
        self.assertEqual(self.prova(TAKIT_RISPOSTA_LENTA="1")[1:3], ["TAK PRONTO 5.8-RELEASE-103", "TEMPO 1"])
        # il collegamento cifrato riesce (il certificato e' riconosciuto) ma la risposta non arriva in tempo
        self.calma = 3
        riga = self.prova(TAKIT_ATTESA_TAK="1000")[1]
        self.assertRegex(riga, r"^TAK MUTO 1 (127\.0\.0\.1|::1)$")
        # una porta chiusa, e una dove nessuno parla cifrato
        self.calma = 0
        self.impostazioni(TAK_URL="https://localhost:9/Marti")
        self.assertRegex(self.prova()[1], r"^TAK NON-RISPONDE la porta 8443 e' chiusa: ECONNREFUSED, indirizzo \S+$")
        import socket
        ascolto = socket.socket()
        self.addCleanup(ascolto.close)
        ascolto.bind(("127.0.0.1", 0))
        ascolto.listen(4)
        self.impostazioni(TAK_URL=f"https://127.0.0.1:{ascolto.getsockname()[1]}/Marti")
        self.assertEqual(self.prova(TAKIT_ATTESA_TAK="800")[1],
                         "TAK NON-RISPONDE la porta si apre ma il collegamento cifrato non parte, indirizzo 127.0.0.1")
        self.impostazioni(TAK_URL="https://un-nome-che-non-esiste.invalid:8443/Marti")
        self.assertEqual(self.prova()[1], "TAK NON-RISPONDE il nome un-nome-che-non-esiste.invalid qui dentro non porta da nessuna parte")

    def test_senza_impostazioni_lo_dice(self):
        os.unlink(os.path.join(self.portale, "data", "settings.json"))
        self.assertEqual(self.prova(), ["LOGIN NON-RISPONDE il portale non ha ancora le sue impostazioni",
                                       "TAK NON-RISPONDE il portale non ha ancora le sue impostazioni"])


class ChiaveDelLogin(unittest.TestCase):
    """Il file con cui Authentik crea l'utente di servizio e la chiave del portale (moduli/identita)."""

    def setUp(self):
        with open(os.path.join(LOGIN, "servizi", "gestione", "takit-gestione.yaml"), encoding="utf-8") as f:
            self.testo = f.read()
        self.righe = "\n".join(r for r in self.testo.split("\n") if not r.strip().startswith("#"))

    def test_crea_un_utente_di_servizio_amministratore_e_la_sua_chiave(self):
        utente, chiave = self.righe.split("  - model: ")[1:]
        self.assertTrue(utente.startswith("authentik_core.user"))
        for pezzo in ("username: adm_takit-gestione", "type: service_account", 'tak_portal_hidden: "true"',
                      '- !Find [authentik_core.group, [name, "authentik Admins"]]'):
            self.assertIn(pezzo, utente)
        self.assertNotIn("password", utente)                     # non entra da nessuna pagina
        self.assertTrue(chiave.startswith("authentik_core.token"))
        for pezzo in ("identifier: takit-gestione", "key: !Env TAKIT_GESTIONE_CHIAVE", "user: !KeyOf gestione", "intent: api",
                      "expiring: false"):
            self.assertIn(pezzo, chiave)

    def test_la_chiave_arriva_ad_authentik_dal_suo_ambiente_e_non_sta_nel_file(self):
        self.assertEqual(self.righe.count("!Env"), 1)
        with open(os.path.join(LOGIN, "servizi", "compose.yaml"), encoding="utf-8") as f:
            servizi = f.read()
        self.assertEqual(servizi.count("TAKIT_GESTIONE_CHIAVE: ${IDENTITA_TOKEN_GESTIONE:?}"), 2)     # server e lavoratore
        with open(os.path.join(LOGIN, "modulo.json"), encoding="utf-8") as f:
            self.assertIn("IDENTITA_TOKEN_GESTIONE", json.load(f)["segreti"])

    def test_la_preparazione_del_login_mette_il_file_dove_authentik_lo_legge(self):
        motore = finto.cartella_temporanea(self)
        r = subprocess.run(["bash", os.path.join(LOGIN, "servizi", "prepara.sh")], capture_output=True, text=True,
                           env={"PATH": os.environ["PATH"], "TAKIT_MOTORE": motore})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(motore, "login", "takit-gestione.yaml"), encoding="utf-8") as f:
            self.assertEqual(f.read(), self.testo)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(motore, "login", "takit-gestione.yaml")).st_mode), 0o644)


if __name__ == "__main__":
    unittest.main()
