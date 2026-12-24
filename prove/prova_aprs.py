"""Modulo APRS (aprs2tak dentro lo stack, dal 13/12/2026): la scheda, l'installatore che scarica e controlla
aprs2tak.py dalla release di GitHub, i pulsanti che creano i certificati delle organizzazioni nel TAK Server (bash e
openssl veri, Docker finto, aprs2tak finto), backup e ripristino, la disinstallazione e il controllo di una versione
nuova.

Con TAKIT_PROVA_APRS2TAK (il percorso di un aprs2tak.py costruito) gira anche la prova con il programma vero, installato
in una cartella: il pulsante crea il certificato e aprs2tak lo prende con il suo comando."""
import hashlib
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import unittest
import zipfile

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import finto  # noqa: E402
import prova_flussi  # noqa: E402

MODULO = os.path.join(RADICE, "moduli", "aprs")
INSTALLA = os.path.join(MODULO, "servizi", "installa.py")


def scheda():
    with open(os.path.join(MODULO, "modulo.json"), encoding="utf-8") as f:
        return json.load(f)


def programma_finto(versione, scritta=None, senza=()):
    """Un aprs2tak.py finto: dice la versione dove la dice quello vero, scrive gli argomenti accanto a se' e contiene
    le parole che lo stack gli chiede (tranne quelle in "senza")."""
    v = scritta or versione
    parole = [p for p in ("--takit-stack", "--dominio", "--takit-radice", "--takit-impianto", "--per-i-certificati",
                          "--pacchetto", "--programma", "--canale", "--nominativi", '"controlla"', '"certificato"',
                          '"organizzazione"', '"disinstalla"') if p not in senza]
    return (f"#!/usr/bin/env python3\n# aprs2tak {v} - prova\nimport os, sys\nVERSIONE = \"{v}\"\n"
            f"COMANDI = {parole!r}\n"
            "with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'argomenti.txt'), 'w') as f:\n"
            "    f.write(' '.join(sys.argv[1:]))\n").encode()


class GitHubFinto:
    def __init__(self):
        self.file, self.chiesti = {}, []
        g = self

        class G(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):  # noqa: N802
                g.chiesti.append(self.path)
                corpo = g.file.get(self.path)
                self.send_response(200 if corpo is not None else 404)
                self.send_header("Content-Length", str(len(corpo or b"")))
                self.end_headers()
                self.wfile.write(corpo or b"")

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), G)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def pubblica(self, versione, programma, somma=None):
        base = f"/andrealorenzofiorini/aprs2tak/releases/download/v{versione}"
        self.file[f"{base}/aprs2tak.py"] = programma
        self.file[f"{base}/SHA256SUMS"] = f"{somma or hashlib.sha256(programma).hexdigest()}  aprs2tak.py\n".encode()

    def ferma(self):
        self.server.shutdown()
        self.server.server_close()


class Scheda(unittest.TestCase):
    def setUp(self):
        self.scheda = scheda()

    def test_pagina_dietro_al_login_e_porta_solo_sul_server(self):
        s = self.scheda
        self.assertEqual(s["indirizzi"], [{"tipo": "sottodominio", "valore": "aprs", "accesso": "login-amministratori",
                                           "porta_locale": 19560}])
        self.assertEqual(s["pagina"]["sottodominio"], "aprs")
        self.assertEqual((s["controllo"]["porta"], s["controllo"]["percorso"], s["controllo"]["in_piu"]),
                         (19560, "/api/salute", "azioni/controlla.sh"))
        self.assertEqual(s["servizi"]["sistema"], ["aprs2tak.service", "aprs2tak-lavori.path"])
        self.assertEqual(s["versione"]["novita"], {"github": "andrealorenzofiorini/aprs2tak"})
        self.assertEqual(s["usa"], ["https", "accesso-protetto", "tak-dati"])
        self.assertEqual(s["segreti"], [])

    def test_i_pulsanti_e_i_file(self):
        azioni = {a["id"]: a for a in self.scheda["azioni"]}
        self.assertEqual(sorted(azioni), ["aggiungi", "certificati", "controlla", "rimuovi"])
        self.assertTrue(azioni["controlla"].get("collaudo"))
        self.assertEqual([(c["id"], c["tipo"]) for c in azioni["aggiungi"]["chiede"]],
                         [("nome", "testo"), ("canale", "canali"), ("nominativi", "riga")])
        self.assertIn("conferma", azioni["rimuovi"])
        # la pagina APRS lo chiede alla console: niente campi, niente conferma
        self.assertNotIn("chiede", azioni["certificati"])
        self.assertNotIn("conferma", azioni["certificati"])
        for a in azioni.values():
            self.assertTrue(os.access(os.path.join(MODULO, a["file"]), os.X_OK), a["file"])
        for f in ("azioni/controlla.sh", "azioni/esporta.sh", "azioni/rimetti.sh", "servizi/installa.sh",
                  "servizi/togli.sh", "prova/prova-versione.sh"):
            self.assertTrue(os.access(os.path.join(MODULO, f), os.X_OK), f)

    def test_la_pagina_puo_chiedere_solo_i_certificati(self):
        import takit_console
        self.assertIn(("aprs", "certificati"), takit_console.SI_PUO_CHIEDERE)
        self.assertEqual([x for x in takit_console.SI_PUO_CHIEDERE if x[0] == "aprs"], [("aprs", "certificati")])

    def test_aggiuntivo_nel_profilo_e_figura_nel_login(self):
        with open(os.path.join(RADICE, "profili", "centrale.json")) as f:
            p = json.load(f)
        self.assertIn("aprs", p["moduli"])
        self.assertIn("aprs", p["aggiuntivi"])
        import motore
        self.assertEqual(motore.ICONE_DELLE_PAGINE["aprs"], "aprs")
        self.assertTrue(os.path.isfile(os.path.join(RADICE, "marca", "icone", "aprs.svg")))

    def test_le_versioni_provate_hanno_un_impronta(self):
        with open(os.path.join(MODULO, "servizi", "versioni-provate.txt")) as f:
            righe = [r.split() for r in f if r.strip() and not r.startswith("#")]
        for r in righe:
            self.assertEqual(len(r), 2)
            self.assertRegex(r[0], r"^\d+\.\d+\.\d+$")
            self.assertRegex(r[1], r"^[0-9a-f]{64}$")
        self.assertIn(self.scheda["versione"]["provata"], [r[0] for r in righe],
                      "la versione provata della scheda deve avere la sua impronta")


class Installatore(unittest.TestCase):
    def setUp(self):
        self.github = GitHubFinto()
        self.addCleanup(self.github.ferma)
        self.dati = os.path.join(finto.cartella_temporanea(self), "dati")
        self.cartella = os.path.join(self.dati, "aprs")

    def lancia(self, versione, **cambi):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.dati, "TAKIT_DOMINIO": "lab.esempio.org",
                    "TAKIT_RADICE": "/opt/takit-stack", "TAKIT_IMPIANTO": "/etc/takit/impianto.json",
                    "APRS_VERSIONE": versione, "TAKIT_PROVA_GITHUB": self.github.url}
        ambiente.update(cambi)
        r = subprocess.run([sys.executable, "-I", INSTALLA], env=ambiente, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout + r.stderr

    def argomenti(self):
        with open(os.path.join(self.cartella, "argomenti.txt")) as f:
            return f.read().split()

    def test_scarica_controlla_e_lancia_con_lo_stack(self):
        self.github.pubblica("9.9.0", programma_finto("9.9.0"))
        codice, testo = self.lancia("9.9.0")
        self.assertEqual(codice, 0, testo)
        self.assertEqual(self.argomenti(), ["installa", "--takit-stack", "--dominio", "lab.esempio.org", "--takit-radice",
                                            "/opt/takit-stack", "--takit-impianto", "/etc/takit/impianto.json"])
        self.assertIn("controllato con la sua release", testo)
        self.assertEqual(oct(os.stat(self.cartella).st_mode & 0o777), "0o700")
        self.assertEqual(oct(os.stat(os.path.join(self.cartella, "aprs2tak-9.9.0.py")).st_mode & 0o777), "0o600")
        with open(os.path.join(self.cartella, "versioni-viste.txt")) as f:
            self.assertEqual(f.read().split(), ["9.9.0", hashlib.sha256(programma_finto("9.9.0")).hexdigest()])
        chiesti = len(self.github.chiesti)
        codice, testo = self.lancia("9.9.0")
        self.assertEqual(codice, 0, testo)
        self.assertIn("già scaricato e controllato", testo)
        self.assertEqual(len(self.github.chiesti), chiesti, "la seconda volta non si riscarica")

    def test_impronta_diversa_dalla_release_non_si_lancia(self):
        self.github.pubblica("9.9.1", programma_finto("9.9.1"), somma="a" * 64)
        codice, testo = self.lancia("9.9.1")
        self.assertEqual(codice, 1)
        self.assertIn("non corrisponde alla release", testo)
        self.assertFalse(os.path.exists(os.path.join(self.cartella, "aprs2tak-9.9.1.py")))
        self.assertFalse(os.path.exists(os.path.join(self.cartella, "argomenti.txt")))

    def test_dentro_deve_esserci_la_versione(self):
        self.github.pubblica("9.9.2", programma_finto("9.9.2", scritta="9.9.3"))
        codice, testo = self.lancia("9.9.2")
        self.assertEqual(codice, 1)
        self.assertIn("non c'è scritta la versione 9.9.2", testo)

    def test_una_versione_gia_vista_non_puo_cambiare(self):
        self.github.pubblica("9.9.4", programma_finto("9.9.4"))
        self.assertEqual(self.lancia("9.9.4")[0], 0)
        os.unlink(os.path.join(self.cartella, "aprs2tak-9.9.4.py"))
        self.github.pubblica("9.9.4", programma_finto("9.9.4") + b"# cambiato\n")
        codice, testo = self.lancia("9.9.4")
        self.assertEqual(codice, 1)
        self.assertIn("diverso da quello scaricato la prima volta", testo)

    def test_release_che_non_esiste_e_dati_sbagliati(self):
        codice, testo = self.lancia("9.9.9")
        self.assertEqual(codice, 1)
        self.assertIn("GitHub risponde 404", testo)
        self.assertEqual(self.lancia("latest")[0], 2)
        self.assertEqual(self.lancia("9.9.0", TAKIT_DOMINIO="")[0], 2)
        self.assertEqual(self.lancia("9.9.0", TAKIT_IMPIANTO="impianto.json")[0], 2)

    def test_restano_le_ultime_tre_versioni(self):
        for v in ("9.8.1", "9.8.2", "9.8.3", "9.8.4"):
            self.github.pubblica(v, programma_finto(v))
            self.assertEqual(self.lancia(v)[0], 0)
        self.assertEqual(sorted(x for x in os.listdir(self.cartella) if x.endswith(".py")),
                         ["aprs2tak-9.8.2.py", "aprs2tak-9.8.3.py", "aprs2tak-9.8.4.py"])


class ControlloDiVersione(unittest.TestCase):
    def setUp(self):
        self.github = GitHubFinto()
        self.addCleanup(self.github.ferma)
        base = finto.cartella_temporanea(self)
        self.prova = os.path.join(base, "prova")
        os.makedirs(self.prova)
        self.ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": os.path.join(base, "dati"), "TAKIT_PROVA": self.prova,
                         "TAKIT_PROVA_GITHUB": self.github.url}

    def controlla(self, versione):
        r = subprocess.run(["bash", os.path.join(MODULO, "prova", "prova-versione.sh")], capture_output=True, text=True,
                           env=dict(self.ambiente, TAKIT_VERSIONE_DA_PROVARE=versione), timeout=60)
        with open(os.path.join(self.prova, "esito.txt")) as f:
            return r.returncode, f.read()

    def test_compatibile_e_annotata(self):
        self.github.pubblica("9.9.0", programma_finto("9.9.0"))
        codice, esito = self.controlla("9.9.0")
        self.assertEqual(codice, 0, esito)
        with open(os.path.join(self.ambiente["TAKIT_DATI"], "aprs", "versioni-viste.txt")) as f:
            self.assertEqual(f.read().split()[0], "9.9.0")

    def test_senza_quello_che_serve_allo_stack_non_e_compatibile(self):
        self.github.pubblica("9.9.1", programma_finto("9.9.1", senza=("--per-i-certificati",)))
        codice, esito = self.controlla("9.9.1")
        self.assertEqual(codice, 1)
        self.assertIn("mancano --per-i-certificati", esito)

    def test_release_che_non_si_legge(self):
        codice, esito = self.controlla("9.9.2")
        self.assertEqual(codice, 3)
        self.assertIn("impossibile leggere la release", esito)


APRS_FINTO = r'''#!/usr/bin/env python3
# aprs2tak finto: le organizzazioni in organizzazioni.json accanto; "certificato" tiene il pacchetto e ne annota
# impronta, programma e canale, come fa quello vero
import hashlib, json, os, re, ssl, sys, zipfile
QUI = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(QUI, "organizzazioni.json")
d = json.load(open(F)) if os.path.exists(F) else []
a = sys.argv[1:]
with open(os.path.join(QUI, "chiamate.txt"), "a") as f:
    f.write(json.dumps(a) + "\n")
def salva():
    json.dump(d, open(F, "w"))
def trova(chi):
    return next((o for o in d if chi in (o["id"], o["nome"])), None)
if a == ["elenco", "--per-i-certificati"]:
    for o in d:
        c = o.get("cert", {})
        print("\t".join((o["id"], o["canale"], c.get("impronta", ""), c.get("canale", ""), c.get("programma", ""), "attiva")))
elif a == ["elenco"]:
    for o in d:
        print(f"== {o['nome']} (codice {o['id']}, canale \"{o['canale']}\")")
elif a[:2] == ["organizzazione", "aggiungi"]:
    v = dict(zip(a[2::2], a[3::2]))
    if not re.match(r"^[A-Z0-9*,-]+$", v["--nominativi"]):
        print("== In breve\nERRORE: nominativo non valido. Nessuna modifica.")
        sys.exit(1)
    oid = re.sub(r"[^a-z0-9]+", "-", v["--nome"].lower()).strip("-")
    d.append({"id": oid, "nome": v["--nome"], "canale": v["--canale"]})
    salva()
    print(f"== In breve\n✔ Organizzazione \"{v['--nome']}\" aggiunta (codice {oid}): {len(v['--nominativi'].split(','))} nominativi.")
elif a[:2] == ["organizzazione", "rimuovi"]:
    o = trova(a[2])
    if not o:
        print(f"== In breve\nERRORE: organizzazione \"{a[2]}\" non trovata. Nessuna modifica.")
        sys.exit(1)
    d.remove(o)
    salva()
    print(f"== In breve\n✔ Organizzazione \"{o['nome']}\" rimossa.")
elif a[0] == "certificato":
    o = trova(a[1])
    v = dict(zip(a[2::2], a[3::2]))
    with zipfile.ZipFile(v["--pacchetto"]) as z:
        nomi = sorted(z.namelist())
        pem = z.read(v["--programma"] + ".pem").decode()
        z.extractall(os.path.join(QUI, "ricevuti", o["id"]))
    o["cert"] = {"impronta": hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest(), "programma": v["--programma"],
                 "canale": v["--canale"], "file": nomi}
    salva()
    print("✔ Certificato salvato.")
'''


class AmbienteDelTakServer(prova_flussi.CertificatoPerNodeRed):
    """Solo l'ambiente delle prove dei certificati dei programmi (autorita' di prova, Docker finto): le prove di
    Node-RED restano nel loro file."""


for _nome in [n for n in dir(prova_flussi.CertificatoPerNodeRed) if n.startswith("test_")]:
    setattr(AmbienteDelTakServer, _nome, None)


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class CertificatiDelleOrganizzazioni(AmbienteDelTakServer):
    """I pulsanti che creano i certificati: lo script vero dei programmi del TAK Server (moduli/nucleo-tak/servizi/
    programmi.sh), un'autorita' di prova, Docker finto, aprs2tak finto."""

    def setUp(self):
        super().setUp()
        self.aprs = os.path.join(self.base, "aprs", "aprs2tak.py")
        os.makedirs(os.path.dirname(self.aprs))
        with open(self.aprs, "w") as f:
            f.write(APRS_FINTO + "\n# --per-i-certificati\n")
        self.ambiente["TAKIT_PROVA_APRS"] = self.aprs

    def organizzazioni(self, elenco=None):
        f = os.path.join(os.path.dirname(self.aprs), "organizzazioni.json")
        if elenco is not None:
            with open(f, "w") as x:
                json.dump(elenco, x)
        with open(f) as x:
            return json.load(x)

    def premi(self, azione, ingresso=""):
        return subprocess.run(["bash", os.path.join(MODULO, "azioni", azione + ".sh")], input=ingresso,
                              env=self.ambiente, capture_output=True, text=True)

    def chiamate(self):
        try:
            with open(os.path.join(os.path.dirname(self.aprs), "chiamate.txt")) as f:
                return [json.loads(r) for r in f]
        except OSError:
            return []

    def test_crea_registra_in_sola_scrittura_e_consegna(self):
        self.organizzazioni([{"id": "ari-va", "nome": "ARI VA", "canale": "APRS ARI"},
                             {"id": "pc", "nome": "PC", "canale": "Protezione civile"}])
        r = self.premi("certificati")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        scritto = self.registrato()
        self.assertEqual(scritto.count('UserManager.jar certmod -ig "$CANALE" "certs/files/$NOME.pem"'), 2)
        self.assertIn("CANALE=APRS ARI", scritto)
        self.assertIn("CANALE=Protezione civile", scritto)
        self.assertNotIn("certmod -g ", scritto)
        self.assertNotIn("certmod -A", scritto)
        with open(os.path.join(self.programmi, "aprs-ari-va")) as f:
            self.assertEqual(f.read(), "APRS ARI\nscrive\naprs\n")
        o = {x["id"]: x for x in self.organizzazioni()}
        self.assertEqual((o["ari-va"]["cert"]["programma"], o["ari-va"]["cert"]["canale"]), ("aprs-ari-va", "APRS ARI"))
        self.assertEqual(o["pc"]["cert"]["file"], ["README.txt", "aprs-pc.key", "aprs-pc.pem", "ca.pem"])
        ricevuti = os.path.join(os.path.dirname(self.aprs), "ricevuti", "ari-va")
        with open(os.path.join(ricevuti, "README.txt")) as f:
            self.assertEqual(f.read(), "Server: takserver.lab.esempio.org\nPort: 8089\n")
        with open(os.path.join(ricevuti, "aprs-ari-va.key")) as f:
            chiave = f.read()
        self.assertIn("BEGIN PRIVATE KEY", chiave)                  # senza password: la legge aprs2tak
        self.assertNotIn("ENCRYPTED", chiave)
        self.assertNotIn(self.SEGRETO, r.stdout + r.stderr)
        self.assertIn("✔ Certificati delle organizzazioni pronti: 2, 2 nuovi o aggiornati.", r.stdout)
        self.assertEqual(r.stdout.split("== In breve\n")[1].splitlines()[0][0], "✔")

        # ripremuto: tutto e' gia' allineato, niente si registra o si consegna di nuovo
        os.unlink(os.path.join(self.base, "registrato"))
        consegne = len([c for c in self.chiamate() if c[0] == "certificato"])
        r = self.premi("certificati")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.registrato(), "")
        self.assertEqual(len([c for c in self.chiamate() if c[0] == "certificato"]), consegne)
        self.assertIn("✔ Certificati delle organizzazioni pronti: 2.", r.stdout)

    def test_canale_cambiato_e_organizzazione_rimossa(self):
        self.organizzazioni([{"id": "ari-va", "nome": "ARI VA", "canale": "APRS ARI"},
                             {"id": "pc", "nome": "PC", "canale": "Protezione civile"}])
        self.assertEqual(self.premi("certificati").returncode, 0)
        os.unlink(os.path.join(self.base, "registrato"))
        elenco = self.organizzazioni()
        elenco[0]["canale"] = "APRS Radioamatori"
        self.organizzazioni(elenco[:1])                               # e "pc" non c'e' piu'
        r = self.premi("certificati")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        scritto = self.registrato()
        self.assertIn("CANALE=APRS Radioamatori", scritto)
        self.assertIn('certmod -D "certs/files/$NOME.pem"', scritto)
        self.assertIn("NOME=aprs-pc", scritto)
        self.assertTrue(os.path.exists(os.path.join(self.programmi, "aprs-pc.tolto")))
        self.assertEqual(self.organizzazioni()[0]["cert"]["canale"], "APRS Radioamatori")
        self.assertIn("accesso revocato a 1 organizzazioni rimosse", r.stdout)
        # i programmi degli altri moduli non si toccano
        with open(os.path.join(self.programmi, "flusso-altro"), "w") as f:
            f.write("Elicotteri\nscrive\nflussi\n")
        os.unlink(os.path.join(self.base, "registrato"))
        self.assertEqual(self.premi("certificati").returncode, 0)
        self.assertNotIn("flusso-altro", self.registrato())

    def test_aggiungi_dalla_console(self):
        r = self.premi("aggiungi", "ARI Varese\nAPRS ARI\nIZ2ABC-9,IU2XYZ*\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(["organizzazione", "aggiungi", "--nome", "ARI Varese", "--canale", "APRS ARI",
                       "--nominativi", "IZ2ABC-9,IU2XYZ*"], self.chiamate())
        self.assertIn('certmod -ig "$CANALE"', self.registrato())
        self.assertEqual(self.organizzazioni()[0]["cert"]["programma"], "aprs-ari-varese")
        breve = r.stdout.split("== In breve\n")[1]
        self.assertTrue(breve.startswith('✔ Organizzazione "ARI Varese" aggiunta'), breve)
        self.assertIn('Il codice è "ari-varese"', breve)

    def test_aggiungi_un_canale_solo_e_nominativi_validi(self):
        r = self.premi("aggiungi", "ARI Varese\nAPRS ARI, Squadra\nIZ2ABC-9\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("va indicato un solo canale", r.stdout)
        self.assertIn("Nessuna modifica", r.stdout)
        r = self.premi("aggiungi", "ARI Varese\nAPRS ARI\niz2abc;rm\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: Impossibile aggiungere l'organizzazione: nominativo non valido", r.stdout)
        self.assertEqual(self.registrato(), "")

    def test_aggiungi_con_il_tak_server_spento(self):
        with open(os.path.join(self.base, "spento"), "w"):
            pass
        r = self.premi("aggiungi", "ARI Varese\nAPRS ARI\nIZ2ABC-9\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn('ERRORE: Organizzazione "ARI Varese" aggiunta, ma creazione del certificato non riuscita: il TAK '
                      'Server non è attivo.', r.stdout)
        self.assertIn("«Aggiorna i certificati delle organizzazioni»", r.stdout)
        r = self.premi("certificati")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: Impossibile aggiornare i certificati: il TAK Server non è attivo.", r.stdout)

    def test_rimuovi_dalla_console(self):
        self.organizzazioni([{"id": "ari-va", "nome": "ARI VA", "canale": "APRS ARI"}])
        self.assertEqual(self.premi("certificati").returncode, 0)
        r = self.premi("rimuovi", "nessuna\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("- ARI VA (codice ari-va", r.stdout)            # dice quali ci sono
        r = self.premi("rimuovi", "ari-va\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.organizzazioni(), [])
        self.assertTrue(os.path.exists(os.path.join(self.programmi, "aprs-ari-va.tolto")))
        self.assertIn("✔ Organizzazione rimossa", r.stdout)

    def test_senza_aprs2tak(self):
        os.unlink(self.aprs)
        for azione, ingresso in (("certificati", ""), ("aggiungi", "A B\nC\nIZ2ABC\n"), ("rimuovi", "x\n")):
            r = self.premi(azione, ingresso)
            self.assertEqual(r.returncode, 1, azione)
            self.assertIn("aprs2tak non è installato su questo server", r.stdout)


@unittest.skipUnless(os.environ.get("TAKIT_PROVA_APRS2TAK") and shutil.which("openssl"),
                     "serve TAKIT_PROVA_APRS2TAK: il percorso di un aprs2tak.py costruito")
class ConIlProgrammaVero(AmbienteDelTakServer):
    """Il pulsante con aprs2tak vero, installato in una cartella come nello stack: il certificato creato dal TAK Server
    (finto) arriva ad aprs2tak, che lo accetta e lo associa all'organizzazione."""

    def setUp(self):
        super().setUp()
        self.radice = os.path.join(self.base, "server")
        os.makedirs(os.path.join(self.radice, "opt", "takit-stack", "console"))
        with open(os.path.join(self.radice, "opt", "takit-stack", "console", "takit_console.py"), "w") as f:
            f.write("# console finta\n")
        os.makedirs(os.path.join(self.radice, "etc", "takit"))
        with open(os.path.join(self.radice, "etc", "takit", "impianto.json"), "w") as f:
            json.dump({"formato": 1, "dominio": "lab.esempio.org"}, f)
        ambiente = dict(os.environ, APRS2TAK_RADICE_DI_PROVA=self.radice, APRS2TAK_GITHUB_DI_PROVA="http://127.0.0.1:9")
        r = subprocess.run([sys.executable, "-I", os.environ["TAKIT_PROVA_APRS2TAK"], "installa", "--takit-stack",
                            "--dominio", "lab.esempio.org", "--takit-radice", "/opt/takit-stack", "--takit-impianto",
                            "/etc/takit/impianto.json"], env=ambiente, capture_output=True, text=True, timeout=120)
        # senza systemd il servizio non parte e l'installazione lo dice; i file sono al loro posto lo stesso
        self.assertTrue(os.path.isfile(os.path.join(self.radice, "opt", "aprs2tak", "aprs2tak.py")), r.stdout)
        self.ambiente.update(TAKIT_PROVA_APRS=os.path.join(self.radice, "opt", "aprs2tak", "aprs2tak.py"),
                             APRS2TAK_RADICE_DI_PROVA=self.radice)

    def test_aggiungi_e_il_certificato_arriva_ad_aprs2tak(self):
        r = subprocess.run(["bash", os.path.join(MODULO, "azioni", "aggiungi.sh")],
                           input="ARI Varese\nAPRS ARI\nIZ2ABC-9,IU2XYZ*\n", env=self.ambiente, capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.radice, "var", "lib", "aprs2tak", "impostazioni.json")) as f:
            o = json.load(f)["organizzazioni"][0]
        self.assertEqual((o["id"], o["canale"]), ("ari-varese", "APRS ARI"))
        self.assertEqual((o["certificato"]["programma"], o["certificato"]["canale"]), ("aprs-ari-varese", "APRS ARI"))
        self.assertTrue(os.path.isdir(os.path.join(self.radice, "var", "lib", "aprs2tak", "certificati", "ari-varese")))
        # ripremuto: gia' allineato
        r = subprocess.run(["bash", os.path.join(MODULO, "azioni", "certificati.sh")], env=self.ambiente,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ Certificati delle organizzazioni pronti: 1.", r.stdout)
        r = subprocess.run(["bash", os.path.join(MODULO, "azioni", "stato.sh")], env=self.ambiente, capture_output=True,
                           text=True)
        self.assertIn("== ARI Varese (codice ari-varese, canale \"APRS ARI\")", r.stdout)


class BackupERipristino(unittest.TestCase):
    def setUp(self):
        self.base = finto.cartella_temporanea(self)
        self.server = os.path.join(self.base, "server")
        self.dati = os.path.join(self.server, "var", "lib", "aprs2tak")
        os.makedirs(os.path.join(self.dati, "certificati", "ari"))
        for nome, testo in (("impostazioni.json", '{"organizzazioni": [{"id": "ari"}]}'),
                            ("certificati/ari/chiave.pem", "CHIAVE"), ("stato.json", "{}")):
            with open(os.path.join(self.dati, nome), "w") as f:
                f.write(testo)
        self.copia = os.path.join(self.base, "copia")
        os.makedirs(self.copia)

    def lancia(self, file, radice):
        return subprocess.run(["bash", os.path.join(MODULO, "azioni", file)], capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"], "TAKIT_COPIA_CARTELLA": self.copia,
                                   "TAKIT_PROVA_RADICE": radice})

    def test_salva_e_ripristina_su_un_server_nuovo(self):
        r = self.lancia("esporta.sh", self.server)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with tarfile.open(os.path.join(self.copia, "aprs.tar")) as t:
            nomi = sorted(t.getnames())
        self.assertIn("var/lib/aprs2tak/impostazioni.json", nomi)
        self.assertIn("var/lib/aprs2tak/certificati/ari/chiave.pem", nomi)
        self.assertNotIn("var/lib/aprs2tak/stato.json", nomi)         # lo stato si rifa' da solo
        nuovo = os.path.join(self.base, "nuovo")
        r = self.lancia("rimetti.sh", nuovo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ organizzazioni e certificati APRS ripristinati (1 certificati)", r.stdout)
        with open(os.path.join(nuovo, "var", "lib", "aprs2tak", "certificati", "ari", "chiave.pem")) as f:
            self.assertEqual(f.read(), "CHIAVE")
        self.assertEqual(os.stat(os.path.join(nuovo, "var", "lib", "aprs2tak", "impostazioni.json")).st_mode & 0o777, 0o600)

    def test_un_archivio_con_altri_file_non_si_apre(self):
        nuovo = os.path.join(self.base, "nuovo", "var", "lib", "aprs2tak")
        os.makedirs(nuovo)
        with open(os.path.join(nuovo, "impostazioni.json"), "w") as f:
            f.write("DI PRIMA")
        with tarfile.open(os.path.join(self.copia, "aprs.tar"), "w") as t:
            for nome in ("var/lib/aprs2tak/impostazioni.json", "etc/passwd"):
                dato = b"{}"
                info = tarfile.TarInfo(nome)
                info.size = len(dato)
                t.addfile(info, io.BytesIO(dato))
        r = self.lancia("rimetti.sh", os.path.join(self.base, "nuovo"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("contiene un file inatteso (etc/passwd)", r.stdout)
        with open(os.path.join(nuovo, "impostazioni.json")) as f:
            self.assertEqual(f.read(), "DI PRIMA")

    def test_un_collegamento_nell_archivio_non_si_apre(self):
        with tarfile.open(os.path.join(self.copia, "aprs.tar"), "w") as t:
            info = tarfile.TarInfo("var/lib/aprs2tak/certificati")
            info.type, info.linkname = tarfile.SYMTYPE, "/etc"
            t.addfile(info)
        r = self.lancia("rimetti.sh", os.path.join(self.base, "nuovo"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("contiene un file inatteso", r.stdout)

    def test_senza_aprs2tak_niente_backup(self):
        r = self.lancia("esporta.sh", os.path.join(self.base, "vuoto"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("aprs2tak non è installato", r.stdout)


class Disinstallazione(unittest.TestCase):
    def test_salva_poi_disinstalla(self):
        base = finto.cartella_temporanea(self)
        server = os.path.join(base, "server")
        os.makedirs(os.path.join(server, "opt", "aprs2tak"))
        os.makedirs(os.path.join(server, "var", "lib", "aprs2tak"))
        with open(os.path.join(server, "var", "lib", "aprs2tak", "impostazioni.json"), "w") as f:
            f.write("{}")
        with open(os.path.join(server, "opt", "aprs2tak", "aprs2tak.py"), "wb") as f:
            f.write(programma_finto("1.0.0"))
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": os.path.join(base, "dati"), "TAKIT_PROVA_RADICE": server}
        r = subprocess.run(["bash", os.path.join(MODULO, "servizi", "togli.sh")], capture_output=True, text=True, env=ambiente)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(server, "opt", "aprs2tak", "argomenti.txt")) as f:
            self.assertEqual(f.read(), "disinstalla --si")
        salvati = os.listdir(os.path.join(base, "dati", "aprs", "rimosso"))
        self.assertEqual(len(salvati), 1)
        with tarfile.open(os.path.join(base, "dati", "aprs", "rimosso", salvati[0])) as t:
            self.assertEqual(t.getnames(), ["var/lib/aprs2tak/impostazioni.json"])
        # non installato: niente da fare
        shutil.rmtree(os.path.join(server, "opt"))
        r = subprocess.run(["bash", os.path.join(MODULO, "servizi", "togli.sh")], capture_output=True, text=True, env=ambiente)
        self.assertEqual(r.returncode, 0)
        self.assertIn("nessuna modifica", r.stdout)


if __name__ == "__main__":
    unittest.main()
