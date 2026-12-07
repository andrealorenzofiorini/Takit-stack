"""Il modulo Revisione nello stack: la scheda, il file dei servizi e l'installazione.

Il programma vive nel suo repository (andrealorenzofiorini/After-action-review-), con le sue prove. Qui si prova quello
che fa lo stack: scaricare la release da un GitHub finto, controllarla (impronte, file previsti, versione, patto),
aprirla senza fidarsi di quello che c'e' dentro, e la preparazione con un Docker finto.
"""
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
MODULO = os.path.join(RADICE, "moduli", "revisione")
sys.path.insert(0, os.path.join(MODULO, "servizi"))

import scarica  # noqa: E402

PASSWORD = "Prova_di-Revisione_0123456789"
PROGETTO = "andrealorenzofiorini/After-action-review-"
SQL = "ALTER ROLE takit_revisione PASSWORD '@PASSWORD@';\nGRANT SELECT ON cot_router TO takit_revisione;\n"


def leggi(*pezzi):
    with open(os.path.join(MODULO, *pezzi), encoding="utf-8") as f:
        return f.read()


def pacchetto(versione="9.9.9", formato="1", cambi=None, in_piu=None):
    """Un pacchetto fatto come quello della release. `cambi`: {nome: contenuto o None per toglierlo};
    `in_piu`: voci TarInfo aggiunte cosi' come sono (per i pacchetti fatti male apposta)."""
    file = {"FORMATO": formato + "\n", "VERSIONE": versione + "\n", "LICENSE": "AGPL\n", "utente.sql": SQL,
            "app/revisione.py": f'VERSIONE = "{versione}"\n', "app/pg.py": "# pg\n", "app/pagina.html": "<html>",
            "app/pagina.css": "body{}", "app/pagina.js": "//", "app/icona.svg": "<svg/>"}
    file.update(cambi or {})
    fuori = io.BytesIO()
    with tarfile.open(fileobj=fuori, mode="w:gz") as t:
        cartella = tarfile.TarInfo("app")
        cartella.type, cartella.mode = tarfile.DIRTYPE, 0o755
        t.addfile(cartella)
        for nome, contenuto in file.items():
            if contenuto is None:
                continue
            dati = contenuto.encode()
            voce = tarfile.TarInfo(nome)
            voce.size, voce.mode = len(dati), 0o644
            t.addfile(voce, io.BytesIO(dati))
        for voce, dati in in_piu or []:
            t.addfile(voce, io.BytesIO(dati) if dati is not None else None)
    return fuori.getvalue()


class GitHubFinto:
    """Risponde come le release di GitHub: /<progetto>/releases/download/v<versione>/<file>."""

    def __init__(self):
        self.file = {}
        finto = self

        class Gestore(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                dati = finto.file.get(self.path)
                self.send_response(200 if dati is not None else 404)
                self.send_header("Content-Length", str(len(dati or b"")))
                self.end_headers()
                self.wfile.write(dati or b"")

            def log_message(self, *_):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gestore)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def pubblica(self, versione, dati, impronta=None):
        base = f"/{PROGETTO}/releases/download/v{versione}"
        self.file[f"{base}/takit-revisione.tar.gz"] = dati
        self.file[f"{base}/SHA256SUMS"] = f"{impronta or hashlib.sha256(dati).hexdigest()}  takit-revisione.tar.gz\n".encode()

    def chiudi(self):
        self.server.shutdown()
        self.server.server_close()


class Scheda(unittest.TestCase):
    def setUp(self):
        self.scheda = json.loads(leggi("modulo.json"))
        self.servizi = leggi("servizi", "compose.yaml")

    def test_pagina_solo_per_gli_amministratori_e_porta_solo_sul_server(self):
        self.assertEqual(self.scheda["indirizzi"], [{"tipo": "sottodominio", "valore": "revisione",
                                                     "accesso": "login-amministratori", "porta_locale": 19520}])
        self.assertEqual(self.scheda["controllo"], {"tipo": "http", "bersaglio": "pagina della revisione",
                                                    "porta": 19520, "percorso": "/api/salute"})
        self.assertIn('      - "127.0.0.1:19520:8000"\n', self.servizi)
        self.assertEqual(self.servizi.count("ports:"), 1)

    def test_il_contenitore_non_ha_privilegi_e_non_puo_scrivere_sul_programma(self):
        for riga in ('    user: "10001:10001"\n', "      - ALL\n", "      - no-new-privileges:true\n",
                     "    read_only: true\n", "    mem_limit: 512m\n",
                     "      - ${TAKIT_DATI:?}/revisione/programma:/app:ro\n",
                     "      - ${TAKIT_DATI:?}/revisione:/dati\n",
                     "      REVISIONE_DB_PASSWORD: ${REVISIONE_DB_PASSWORD:?}\n"):
            self.assertIn(riga, self.servizi)

    def test_e_un_modulo_aggiuntivo_del_server_centrale(self):
        with open(os.path.join(RADICE, "profili", "centrale.json"), encoding="utf-8") as f:
            profilo = json.load(f)
        self.assertIn("revisione", profilo["moduli"])
        self.assertIn("revisione", profilo["aggiuntivi"])
        self.assertEqual(self.scheda["richiede"], ["ingresso", "identita", "nucleo-tak"])
        self.assertEqual(self.scheda["segreti"], ["REVISIONE_DB_PASSWORD"])

    def test_gli_interventi_salvati_entrano_nei_backup(self):
        self.assertEqual([d["percorso"] for d in self.scheda["dati"]], ["interventi"])

    def test_il_programma_non_sta_nello_stack_e_viene_dal_suo_repository(self):
        self.assertFalse(os.path.exists(os.path.join(MODULO, "servizi", "app")))
        self.assertEqual(self.scheda["origine"]["uso"], "richiamato")
        self.assertEqual(self.scheda["versione"]["novita"], {"github": PROGETTO})
        self.assertEqual(self.scheda["versione"]["variabile"], "REVISIONE_VERSIONE")
        self.assertEqual(scarica.PROGETTO, PROGETTO)
        # la versione da cui parte un server nuovo ha la sua impronta scritta qui
        provata = self.scheda["versione"]["provata"]
        self.assertRegex(scarica.impronta_da_elenco(os.path.join(MODULO, "servizi", "versioni-provate.txt"), provata),
                         r"^[0-9a-f]{64}$")


class Pacchetto(unittest.TestCase):
    def test_un_pacchetto_buono(self):
        file = scarica.leggi_il_pacchetto(pacchetto(), "9.9.9")
        self.assertEqual(sorted(file), ["FORMATO", "LICENSE", "VERSIONE", "app/icona.svg", "app/pagina.css",
                                        "app/pagina.html", "app/pagina.js", "app/pg.py", "app/revisione.py", "utente.sql"])

    def test_i_pacchetti_fatti_male_non_passano(self):
        def voce(nome, tipo=tarfile.REGTYPE, verso="", lungo=0):
            v = tarfile.TarInfo(nome)
            v.type, v.linkname, v.size = tipo, verso, lungo
            return v
        casi = {
            "esce dalla cartella": dict(in_piu=[(voce("../../etc/cron.d/x", lungo=1), b"x")]),
            "percorso completo": dict(in_piu=[(voce("/etc/passwd", lungo=1), b"x")]),
            "collegamento": dict(in_piu=[(voce("app/furbo", tarfile.SYMTYPE, "/etc/shadow"), None)]),
            "collegamento rigido": dict(in_piu=[(voce("app/furbo", tarfile.LNKTYPE, "utente.sql"), None)]),
            "sottocartella": dict(in_piu=[(voce("app/giu/file.py", lungo=1), b"x")]),
            "file in piu' fuori da app": dict(in_piu=[(voce("installa.sh", lungo=1), b"x")]),
            "manca il programma": dict(cambi={"app/revisione.py": None}),
            "manca l'utente": dict(cambi={"utente.sql": None}),
            "utente senza password": dict(cambi={"utente.sql": "GRANT ALL;"}),
            "altra versione": dict(versione="9.9.8"),
            "patto sconosciuto": dict(formato="2"),
        }
        for nome, come in casi.items():
            with self.assertRaises(scarica.Errore, msg=nome):
                scarica.leggi_il_pacchetto(pacchetto(**come), "9.9.9")
        with self.assertRaises(scarica.Errore):
            scarica.leggi_il_pacchetto(b"non sono un archivio", "9.9.9")
        with self.assertRaisesRegex(scarica.Errore, "prima va aggiornato lo stack"):
            scarica.leggi_il_pacchetto(pacchetto(formato="2"), "9.9.9")

    def test_le_impronte(self):
        dati = pacchetto()
        vera = hashlib.sha256(dati).hexdigest()
        self.assertEqual(scarica.controlla(dati, "9.9.9", vera, "", ""), vera)
        self.assertEqual(scarica.controlla(dati, "9.9.9", vera, vera, ""), vera)
        for release, provata, vista in (("0" * 64, "", ""), (vera, "1" * 64, ""), (vera, "", "2" * 64)):
            with self.assertRaises(scarica.Errore):
                scarica.controlla(dati, "9.9.9", release, provata, vista)


class Preparazione(unittest.TestCase):
    """servizi/prepara.sh con un GitHub finto e un Docker finto che annota che cosa gli viene chiesto."""

    @classmethod
    def setUpClass(cls):
        cls.github = GitHubFinto()
        cls.github.pubblica("9.9.9", pacchetto())
        cls.github.pubblica("9.9.7", pacchetto("9.9.7"), impronta="0" * 64)        # release con l'impronta sbagliata
        cls.github.pubblica("9.9.6", pacchetto("9.9.6", formato="2"))              # vuole uno stack piu' nuovo

    @classmethod
    def tearDownClass(cls):
        cls.github.chiudi()

    def base(self):
        base = tempfile.mkdtemp(prefix="takit-revisione-prepara-")
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        return base

    def lancia(self, scarto="+0000", pronto=0, password=PASSWORD, versione="9.9.9", base=None):
        base = base or self.base()
        docker = os.path.join(base, "docker")
        with open(docker, "w", encoding="utf-8") as f:
            f.write(f"""#!/bin/bash
echo "$*" >> {base}/chiesto
case "$*" in
  *pg_isready*) exit {pronto} ;;
  *psql*) cat > {base}/sql; exit 0 ;;
  *"date +%z"*) echo "{scarto}"; exit 0 ;;
esac
exit 1
""")
        os.chmod(docker, 0o755)
        segreti = os.path.join(base, "segreti.env")
        with open(segreti, "w", encoding="utf-8") as f:
            f.write(f"ALTRO=x\nREVISIONE_DB_PASSWORD={password}\n")
        r = subprocess.run(["bash", os.path.join(MODULO, "servizi", "prepara.sh")], capture_output=True, text=True,
                           env=dict(os.environ, TAKIT_DATI=os.path.join(base, "dati"), TAKIT_SEGRETI=segreti,
                                    TAKIT_DOCKER=docker, REVISIONE_VERSIONE=versione, TAKIT_PROVA_GITHUB=self.github.url))
        return base, r

    def test_scarica_prepara_cartelle_utente_e_orologio(self):
        base, r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        cartella = os.path.join(base, "dati", "revisione")
        self.assertEqual(sorted(os.listdir(os.path.join(cartella, "programma"))),
                         ["icona.svg", "pagina.css", "pagina.html", "pagina.js", "pg.py", "revisione.py"])
        self.assertEqual(os.stat(os.path.join(cartella, "interventi")).st_mode & 0o777, 0o700)
        with open(os.path.join(cartella, "impostazioni.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"fuso_del_tak": 0})
        with open(os.path.join(base, "sql"), encoding="utf-8") as f:
            sql = f.read()
        self.assertIn(f"PASSWORD '{PASSWORD}';", sql)                     # l'utente.sql del pacchetto, con la password
        self.assertNotIn("@PASSWORD@", sql)
        with open(os.path.join(base, "chiesto"), encoding="utf-8") as f:
            chiesto = f.read()
        self.assertIn("exec -i takit-nucleo-tak-db-1 psql -U postgres -d cot -v ON_ERROR_STOP=1", chiesto)
        self.assertNotIn(PASSWORD, chiesto + r.stdout + r.stderr)        # la password passa solo dall'ingresso
        self.assertIn("ora universale", r.stdout)
        # una versione mai vista: la sua impronta e' annotata, e la seconda volta non si riscarica
        with open(os.path.join(cartella, "versioni-viste.txt"), encoding="utf-8") as f:
            self.assertRegex(f.read(), r"^9\.9\.9 [0-9a-f]{64}\n$")
        _, r = self.lancia(base=base)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("gia' scaricata e controllata", r.stdout)

    def test_una_release_cambiata_dopo_la_prima_volta_non_si_installa(self):
        base, r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout)
        shutil.rmtree(os.path.join(base, "dati", "revisione", "scaricate"))
        self.github.pubblica("9.9.9", pacchetto(cambi={"app/pg.py": "# cambiato da qualcuno\n"}))
        try:
            os.remove(os.path.join(base, "sql"))
            _, r = self.lancia(base=base)
        finally:
            self.github.pubblica("9.9.9", pacchetto())
        self.assertEqual(r.returncode, 1)
        self.assertIn("diversa da quella scaricata la prima volta", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(base, "sql")))      # niente e' stato eseguito nel database

    def test_release_sbagliate_o_mancanti_fermano_prima_di_toccare_il_database(self):
        for versione, motivo in (("9.9.7", "non e' quello della release"), ("9.9.6", "prima va aggiornato lo stack"),
                                 ("9.9.5", "la versione esiste?"), ("boh", "versione da installare non valida")):
            base, r = self.lancia(versione=versione)
            self.assertNotEqual(r.returncode, 0, versione)
            self.assertIn(motivo, r.stdout, versione)
            self.assertFalse(os.path.exists(os.path.join(base, "sql")), versione)
            self.assertFalse(os.path.exists(os.path.join(base, "dati", "revisione", "programma")), versione)

    def test_un_tak_server_con_un_altro_orologio(self):
        for scarto, atteso in (("-0500", -18000), ("+0530", 19800), ("boh", 0)):
            base, r = self.lancia(scarto)
            self.assertEqual(r.returncode, 0, r.stdout)
            with open(os.path.join(base, "dati", "revisione", "impostazioni.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"fuso_del_tak": atteso}, scarto)

    def test_si_ferma_senza_database_o_con_un_segreto_strano(self):
        base, r = self.lancia(pronto=1)
        self.assertEqual(r.returncode, 1)
        self.assertIn("il TAK Server deve essere installato e acceso", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(base, "sql")))
        base, r = self.lancia(password="con'apice")
        self.assertEqual(r.returncode, 1)
        self.assertIn("REVISIONE_DB_PASSWORD", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(base, "sql")))

    def test_la_prova_di_compatibilita(self):
        for versione, codice, motivo in (("9.9.9", 0, "questo stack la sa installare"), ("9.9.6", 1, "prima va aggiornato lo stack"),
                                         ("9.9.7", 1, "non e' quello della release"), ("9.9.5", 3, "non si legge")):
            base = self.base()
            os.makedirs(os.path.join(base, "prova"))
            r = subprocess.run(["bash", os.path.join(MODULO, "prova", "prova-versione.sh")], capture_output=True, text=True,
                               env=dict(os.environ, TAKIT_VERSIONE_DA_PROVARE=versione, TAKIT_PROVA=os.path.join(base, "prova"),
                                        TAKIT_DATI=os.path.join(base, "dati"), TAKIT_PROVA_GITHUB=self.github.url))
            self.assertEqual(r.returncode, codice, versione + r.stdout + r.stderr)
            with open(os.path.join(base, "prova", "esito.txt"), encoding="utf-8") as f:
                self.assertIn(motivo, f.read(), versione)
            self.assertFalse(os.path.exists(os.path.join(base, "dati", "revisione", "programma")))   # non installa niente


class PaginaFinta:
    """Risponde come la pagina della revisione: /api/salute e /api/stato, con quello che la prova decide."""

    def __init__(self, stato):
        self.stato = stato
        finta = self

        class Gestore(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/api/salute":
                    corpo = b'{"versione":"1.0.0"}'
                elif self.path == "/api/stato":
                    corpo = finta.stato if isinstance(finta.stato, bytes) else json.dumps(finta.stato).encode()
                else:
                    corpo = b'{"errore":"non trovato"}'
                self.send_response(200 if self.path.startswith("/api/") else 404)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *_):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gestore)
        self.porta = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def chiudi(self):
        self.server.shutdown()
        self.server.server_close()


def porta_libera():
    import socket
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        return so.getsockname()[1]


TUTTO_BENE = {"versione": "1.0.0", "database": True, "canali": [{"nome": "Squadra", "bit": 2}, {"nome": "Elicotteri", "bit": 5}],
              "primo": 1795507200, "ultimo": 1795516200, "salvati": 2, "fuso_del_tak": 0, "massimo_ore": 72}


class ControlloFinale(unittest.TestCase):
    """servizi/dopo.sh (l'ultima parte dell'installazione) e azioni/controlla.sh ("Controlla la revisione"), contro una
    pagina finta. Fino al 5/12/2026 nessuna prova li eseguiva: in laboratorio il controllo finale si e' fermato su un
    apostrofo (Python scritto tra apici nello script) e ha detto, sbagliando, che il database non si leggeva."""

    def lancia(self, script, stato=None, acceso="true"):
        base = tempfile.mkdtemp(prefix="takit-revisione-dopo-")
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        pagina = None
        if stato is not None:
            pagina = PaginaFinta(stato)
            self.addCleanup(pagina.chiudi)
        docker = os.path.join(base, "docker")
        with open(docker, "w", encoding="utf-8") as f:
            f.write(f"""#!/bin/bash
case "$1" in
  inspect) echo "{acceso}" ;;
  logs) echo "riga del registro della revisione" ;;
  *) exit 1 ;;
esac
""")
        os.chmod(docker, 0o755)
        os.makedirs(os.path.join(base, "dati", "revisione", "interventi"))
        r = subprocess.run(["bash", os.path.join(MODULO, *script.split("/"))], capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, TAKIT_DATI=os.path.join(base, "dati"), TAKIT_DOMINIO="lab.example.org",
                                    TAKIT_DOCKER=docker, TAKIT_ATTESA_REVISIONE="3", TAKIT_PAUSA_REVISIONE="0.1",
                                    TAKIT_PROVA_PORTA_REVISIONE=str(pagina.porta if pagina else porta_libera())))
        return r.returncode, r.stdout + r.stderr

    def test_tutto_bene(self):
        codice, testo = self.lancia("servizi/dopo.sh", TUTTO_BENE)
        self.assertEqual(codice, 0, testo)
        for riga in ("✔ La pagina della revisione risponde (versione 1.0.0).",
                     "✔ Legge il database del TAK Server, in sola lettura. Canali: 2.",
                     "Il TAK Server ha posizioni dal 24/11/2026 09:00 al 24/11/2026 11:30 (ora italiana).",
                     "Interventi salvati: 2.", "https://revisione.lab.example.org"):
            self.assertIn(riga, testo)
        self.assertNotIn("Traceback", testo)
        self.assertNotIn("Nota:", testo)

    def test_il_database_non_si_legge(self):
        motivo = "l'utente takit_revisione non può entrare: password authentication failed"
        codice, testo = self.lancia("servizi/dopo.sh", dict(TUTTO_BENE, database=False, motivo=motivo))
        self.assertEqual(codice, 1, testo)
        self.assertIn(motivo, testo)
        self.assertIn("Aggiorna l'installazione", testo)
        self.assertIn("ERRORE: la pagina è accesa ma non legge il database del TAK Server: il motivo è qui sopra.", testo)
        self.assertNotIn("Traceback", testo)

    def test_ancora_nessuna_posizione_e_orologio_spostato(self):
        codice, testo = self.lancia("servizi/dopo.sh", dict(TUTTO_BENE, primo=None, ultimo=None, salvati=0,
                                                              fuso_del_tak=-18000))
        self.assertEqual(codice, 0, testo)
        self.assertIn("Il TAK Server non ha ancora nessuna posizione", testo)
        self.assertIn("spostato di -300 minuti", testo)

    def test_una_risposta_che_non_si_capisce_non_viene_scambiata_per_il_database(self):
        for strana in (b"[]", b"non sono JSON"):
            codice, testo = self.lancia("servizi/dopo.sh", strana)
            self.assertEqual(codice, 1, testo)
            self.assertIn("ERRORE: la pagina è accesa ma non dà il suo stato", testo)
            self.assertNotIn("non legge il database", testo)

    def test_la_pagina_non_risponde(self):
        codice, testo = self.lancia("servizi/dopo.sh", None, acceso="false")
        self.assertEqual(codice, 1, testo)
        self.assertIn("ERRORE: la pagina della revisione non risponde", testo)
        self.assertIn("riga del registro della revisione", testo)

    def test_controlla(self):
        codice, testo = self.lancia("azioni/controlla.sh", TUTTO_BENE)
        self.assertEqual(codice, 0, testo)
        self.assertIn("Spazio occupato dagli interventi salvati: meno di 1 MB.", testo)
        codice, testo = self.lancia("azioni/controlla.sh", TUTTO_BENE, acceso="false")
        self.assertEqual(codice, 1)
        self.assertIn("è spenta", testo)
        codice, testo = self.lancia("azioni/controlla.sh", None)
        self.assertEqual(codice, 1)
        self.assertIn("accesa ma non risponde", testo)
        codice, testo = self.lancia("azioni/controlla.sh", dict(TUTTO_BENE, database=False, motivo="rifiutato"))
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: la revisione non legge il database del TAK Server.", testo)


class RegoleDegliScript(unittest.TestCase):
    """In uno script della shell, un pezzo di Python scritto tra apici (python3 -c '...') si chiude al primo apostrofo
    di un testo, e l'errore si vede solo quando quel pezzo gira: il 5/12/2026, in laboratorio, ha fermato l'ultima parte
    dell'installazione della Revisione. Qui ogni pezzo cosi' viene ritagliato come lo ritaglia la shell (dall'apice
    al primo apice dopo) e deve essere Python valido, seguito da uno spazio o da un a capo."""

    INIZIO = re.compile(r"python3?(?: -I)? -c '")

    def pezzi_rotti(self, testo, nome):
        rotti = []
        for m in self.INIZIO.finditer(testo):
            fine = testo.find("'", m.end())
            riga = testo.count("\n", 0, m.start()) + 1
            if fine < 0:
                rotti.append(f"{nome}:{riga}: l'apice non si chiude")
                continue
            try:
                compile(testo[m.end():fine], f"{nome}:{riga}", "exec")
            except SyntaxError as e:
                rotti.append(f"{nome}:{riga}: non e' Python valido ({e.msg})")
                continue
            if testo[fine + 1:fine + 2] not in ("", " ", "\t", "\n", ";", "|", ")", "&", ">", "<"):
                rotti.append(f"{nome}:{riga}: dopo l'apice che chiude il Python c'e' {testo[fine + 1:fine + 11]!r}")
        return rotti

    def test_la_regola_prende_l_errore_del_5_dicembre(self):
        rotto = """stato=x\nprintf '%s' "$stato" | python3 -c '\nimport sys\nprint("Rimedio: \\"Aggiorna l'installazione\\".")\n'\n"""
        self.assertEqual(len(self.pezzi_rotti(rotto, "prova")), 1)
        buono = """python3 -I -c '\nimport sys\nprint("tutto a posto")\n' "$1"\n"""
        self.assertEqual(self.pezzi_rotti(buono, "prova"), [])

    def test_ogni_pezzo_di_python_tra_apici_negli_script_e_intero(self):
        rotti = []
        for cartella, _, nomi in os.walk(RADICE):
            if os.sep + ".git" in cartella or "__pycache__" in cartella:
                continue
            for nome in nomi:
                if nome.endswith(".sh"):
                    percorso = os.path.join(cartella, nome)
                    with open(percorso, encoding="utf-8", errors="replace") as f:
                        rotti += self.pezzi_rotti(f.read(), os.path.relpath(percorso, RADICE))
        self.assertEqual(rotti, [])

if __name__ == "__main__":
    unittest.main()
