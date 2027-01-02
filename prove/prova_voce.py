"""Il modulo Voce (Mumble): la scheda, il file dei servizi, le impostazioni, il certificato e i pulsanti.

I pulsanti girano davvero (bash, openssl vero) con Docker finto e un server Mumble finto, in TLS, che parla quel poco
di protocollo che serve. Il controllo degli accessi (servizi/accessi) si prova con un Mumble e un login finti. Le stesse
cose sono state provate a mano contro Mumble 1.5.939 e Authentik 2026.8.6 veri (28/12/2026), da cui vengono i
comportamenti che i finti imitano.
"""
import datetime
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import types
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
MODULO = os.path.join(RADICE, "moduli", "voce")
sys.path.insert(0, QUI)
sys.path.insert(0, os.path.join(MODULO, "servizi"))
sys.path.insert(0, os.path.join(MODULO, "servizi", "accessi"))

import accessi  # noqa: E402
import finto  # noqa: E402
import mumble  # noqa: E402
import regole  # noqa: E402

NOME = "takserver.esempio.org"
DOCKER = """#!/usr/bin/env bash
echo "$*" >> "$REGISTRO_DOCKER"
case "$1" in
  inspect) echo "${ACCESO:-true}" ;;
  image) [ -n "${RICETTA:-}" ] || exit 1; case "$*" in *nata*) echo "${NATA:-9999999999}" ;; *) echo "$RICETTA" ;; esac ;;
  build) exit "${COSTRUZIONE:-0}" ;;
  exec) [ "$2" = takit-voce-1 ] && exit 0; printf '%b' "${STATO-UTENTI 3\\nCANALE (ingresso, qui non si parla): nessuno\\nCANALE Alfa: Alfa_1 (anna)\\n}"; exit "${CODICE_STATO:-0}" ;;
  manifest) [ -z "${SENZA_IMMAGINE:-}" ] || exit 1 ;;
esac
exit 0
"""


def leggi(*pezzi):
    with open(os.path.join(*pezzi), encoding="utf-8") as f:
        return f.read()


class Finto:
    """Un server Mumble per un collegamento alla volta: si presenta, e fa entrare o rifiuta."""

    def __init__(self, prova, crt, chiave, aperto=False):
        self.entrati = []
        contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contesto.load_cert_chain(crt, chiave)
        self.presa = socket.create_server(("127.0.0.1", 0))
        self.porta = self.presa.getsockname()[1]
        prova.addCleanup(self.presa.close)

        def parla(s):
            f = s.makefile("rb")

            def manda(tipo, dati):
                s.sendall(struct.pack(">HI", tipo, len(dati)) + dati)
            manda(mumble.VERSIONE, mumble.campo(2, "1.5.939"))
            while True:
                tipo, quanti = struct.unpack(">HI", f.read(6))
                m = mumble.leggi_campi(f.read(quanti))
                if tipo == mumble.AUTENTICA:
                    self.entrati.append(m[1][0].decode())
                    manda(mumble.ENTRATO if aperto else mumble.RIFIUTO, mumble.campo(1, 4))

        def servi():
            while True:
                try:
                    c, _ = self.presa.accept()
                except OSError:
                    return
                try:
                    with contesto.wrap_socket(c, server_side=True) as s:
                        parla(s)
                except (OSError, struct.error):
                    pass
        threading.Thread(target=servi, daemon=True).start()


class Scheda(unittest.TestCase):
    def setUp(self):
        self.scheda = json.loads(leggi(MODULO, "modulo.json"))

    def test_una_porta_sola_dichiarata_e_nessun_nome_nuovo(self):
        self.assertEqual(self.scheda["indirizzi"], [{"tipo": "porta", "valore": 64738, "accesso": "login"}])
        servizi = leggi(MODULO, "servizi", "compose.yaml")
        self.assertEqual([r.strip() for r in servizi.split("ports:")[1].split("networks:")[0].strip().split("\n")],
                         ['- "64738:64738/tcp"', '- "64738:64738/udp"'])
        for riga in ('    user: "10000:10000"\n', "      - ALL\n", "      - no-new-privileges:true\n", "    mem_limit: 512m\n",
                     "/voce/impostazioni:/impostazioni:ro\n",
                     "    image: docker.io/mumblevoip/mumble-server:v${VOCE_VERSIONE:?}\n",
                     '    user: "10001:10001"\n', "    read_only: true\n", "/voce/dal-tak:/dal-tak:ro\n", "    internal: true\n"):
            self.assertIn(riga, servizi)
        self.assertEqual(servizi.count("ports:"), 1)

    def test_e_un_modulo_aggiuntivo_del_centrale(self):
        p = json.loads(leggi(RADICE, "profili", "centrale.json"))
        self.assertIn("voce", p["moduli"])
        self.assertIn("voce", p["aggiuntivi"])

    def test_i_file_dei_pulsanti_si_possono_lanciare(self):
        for a in self.scheda["azioni"]:
            self.assertTrue(os.access(os.path.join(MODULO, a["file"]), os.X_OK), a["file"])


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class Banco(unittest.TestCase):
    def setUp(self):
        self.base = finto.cartella_temporanea(self)
        self.p = lambda *x: os.path.join(self.base, *x)
        self.voce = self.p("dati", "voce")
        self.registro = self.p("docker.log")
        os.makedirs(self.p("dati"))
        self.scrivi("docker", DOCKER)
        os.chmod(self.p("docker"), 0o755)
        self.scrivi("segreti", "ALTRO=x\nVOCE_COMANDI_PASSWORD=password-comandi\nVOCE_AMMINISTRATORE_PASSWORD=-password-amministratore\n"
                    "TAK_SERVIZI_PASSWORD=password-del-p12\n")
        self.certificato()
        self.servizi = self.p("dati", "nucleo-tak", "per-i-servizi")
        os.makedirs(self.servizi)
        shutil.copy(self.pem, os.path.join(self.servizi, "ca.pem"))
        subprocess.run(["openssl", "pkcs12", "-export", "-in", self.pem, "-inkey", self.chiave, "-passout", "pass:password-del-p12",
                        "-out", os.path.join(self.servizi, "takit-servizi.p12")], check=True, capture_output=True)
        self.ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.p("dati"), "TAKIT_SEGRETI": self.p("segreti"),
                         "TAKIT_DOMINIO": "esempio.org", "TAKIT_CERTIFICATI_PUBBLICI": self.p("pubblici"),
                         "TAKIT_DOCKER": self.p("docker"), "REGISTRO_DOCKER": self.registro, "TAKIT_RADICE": RADICE,
                         "TAKIT_ATTESA_ACCESSI": "1", "TAKIT_PROVA_AUTORITA": self.pem, "TAKIT_ATTESA_VOCE": "2",
                         "TAKIT_ATTESA_CERTIFICATO": "1", "TAKIT_CONSEGNA": self.p("consegna.txt")}

    def scrivi(self, nome, testo):
        with open(self.p(nome), "w") as f:
            f.write(testo)

    def certificato(self, nome=NOME):
        cartella = self.p("pubblici", "le", NOME)
        os.makedirs(cartella, exist_ok=True)
        self.pem, self.chiave = os.path.join(cartella, NOME + ".crt"), os.path.join(cartella, NOME + ".key")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout",
                        self.chiave, "-out", self.pem, "-days", "30", "-subj", "/CN=" + nome, "-addext", "subjectAltName=DNS:" + nome],
                       check=True, capture_output=True)

    def lancia(self, *file, ingresso="", **in_piu):
        r = subprocess.run(["bash", os.path.join(MODULO, *file)], input=ingresso, capture_output=True, text=True,
                           env=dict(self.ambiente, **in_piu), timeout=60)
        for segreto in ("password-comandi", "-password-amministratore", "password-del-p12"):
            self.assertNotIn(segreto, r.stdout + r.stderr)
        return r.returncode, r.stdout + r.stderr

    def docker(self):
        return leggi(self.registro).splitlines() if os.path.exists(self.registro) else []

    def server(self, **come):
        f = Finto(self, self.pem, self.chiave, **come)
        self.ambiente["TAKIT_PROVA_PORTA_VOCE"] = str(f.porta)
        return f


class Preparazione(Banco):
    def test_scrive_impostazioni_e_certificato_leggibili_solo_dal_server(self):
        codice, testo = self.lancia("servizi", "prepara.sh")
        self.assertEqual(codice, 0, testo)
        for nome in ("mumble.ini", "certificato.pem", "chiave.pem"):
            self.assertEqual(os.stat(os.path.join(self.voce, "impostazioni", nome)).st_mode & 0o777, 0o600)
        self.assertEqual(leggi(self.voce, "impostazioni", "certificato.pem"), leggi(self.pem))
        righe = leggi(self.voce, "impostazioni", "mumble.ini").splitlines()
        self.assertEqual(sorted(os.listdir(os.path.join(self.voce, "dal-tak"))), ["ca.pem", "servizi.pem"])
        self.assertIn("PRIVATE KEY", leggi(self.voce, "dal-tak", "servizi.pem"))
        self.assertEqual(os.stat(os.path.join(self.voce, "dal-tak", "servizi.pem")).st_mode & 0o777, 0o600)
        # senza il controllo degli accessi Mumble non fa entrare nessuno, e i comandi vogliono il loro segreto
        for riga in ("forceExternalAuth=true", 'icesecretread="password-comandi"', 'icesecretwrite="password-comandi"',
                     'ice="tcp -h mumble-comandi -p 6502"', "allowping=false", "logdays=-1", "autobanAttempts=150"):
            self.assertIn(riga, righe)
        self.assertNotIn("autobanSuccessfulConnections=false", righe)       # spegnerebbe tutta la protezione
        self.assertFalse([r for r in righe if r.startswith("serverpassword")])

    def test_senza_il_certificato_dei_moduli_non_si_installa(self):
        os.remove(os.path.join(self.servizi, "takit-servizi.p12"))
        codice, testo = self.lancia("servizi", "prepara.sh")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: manca il certificato con cui i moduli parlano con il TAK Server", testo)

    def test_l_immagine_si_costruisce_solo_quando_serve(self):
        with open(os.path.join(MODULO, "servizi", "accessi", "Dockerfile"), "rb") as f:
            ricetta = hashlib.sha256(f.read()).hexdigest()[:16]

        def costruita(**come):
            if os.path.exists(self.registro):
                os.remove(self.registro)
            return self.lancia("servizi", "prepara.sh", **come)[0], bool([r for r in self.docker() if r.startswith("build")])
        self.assertEqual(costruita(), (0, True))
        self.assertEqual(costruita(RICETTA=ricetta), (0, False))
        self.assertEqual(costruita(RICETTA="unaltra"), (0, True))
        self.assertEqual(costruita(RICETTA=ricetta, NATA="1000", COSTRUZIONE="1"), (0, True))      # vecchia: resta quella
        self.assertEqual(costruita(COSTRUZIONE="1"), (1, True))

    def test_senza_certificato_pubblico_non_si_installa(self):
        os.remove(self.pem)
        codice, testo = self.lancia("servizi", "prepara.sh")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: manca il certificato pubblico per " + NOME, testo)

    def test_un_certificato_con_la_chiave_di_un_altro_non_si_prende(self):
        self.assertEqual(self.lancia("servizi", "prepara.sh")[0], 0)
        prima, vecchia = leggi(self.pem), leggi(self.chiave)
        self.certificato()
        with open(self.chiave, "w") as f:
            f.write(vecchia)
        self.assertEqual(self.lancia("servizi", "prepara.sh")[0], 0)         # resta quello che c'era
        self.assertEqual(leggi(self.voce, "impostazioni", "certificato.pem"), prima)

    def test_dopo_l_accensione_controlla_che_gli_estranei_restino_fuori(self):
        self.lancia("servizi", "prepara.sh")
        s = self.server()
        codice, testo = self.lancia("servizi", "dopo.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn("solo gli utenti attivi del login (3)", testo)
        self.assertIn("assegnati nel portale: 1\n", testo)
        self.assertEqual(s.entrati, ["takit-controllo"])
        self.server(aperto=True)
        codice, testo = self.lancia("servizi", "dopo.sh")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: il server della voce fa entrare anche chi non ha un account.", testo)

    def test_se_il_controllo_degli_accessi_non_parte_lo_dice(self):
        self.server()
        for stato, detto in (("ERRORE l'elenco del login non risponde\\n", "l'elenco del login non risponde"), ("", "è spento")):
            codice, testo = self.lancia("servizi", "dopo.sh", STATO=stato, CODICE_STATO="1")
            self.assertEqual(codice, 1)
            self.assertIn(detto + ". Nessuno può entrare nella voce.", testo)

    def test_se_non_risponde_lo_dice(self):
        with socket.create_server(("127.0.0.1", 0)) as p:
            porta = p.getsockname()[1]
        codice, testo = self.lancia("servizi", "dopo.sh", TAKIT_PROVA_PORTA_VOCE=str(porta), TAKIT_ATTESA_VOCE="1")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: il server della voce non risponde", testo)


class Pulsanti(Banco):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.lancia("servizi", "prepara.sh")[0], 0)

    def test_controlla_elenca_canali_e_persone(self):
        self.server()
        codice, testo = self.lancia("azioni", "controlla.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn("  Alfa: Alfa_1 (anna)\n", testo)
        self.assertIn("✔ chi non ha un account non entra", testo)
        self.assertIn("== In breve\n✔ ", testo)

    def test_controlla_dice_che_cosa_non_va(self):
        self.server(aperto=True)
        codice, testo = self.lancia("azioni", "controlla.sh")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: il server della voce fa entrare anche chi non ha un account.", testo)
        self.server()
        codice, testo = self.lancia("azioni", "controlla.sh", STATO="ERRORE Mumble non risponde ai comandi\\nUTENTI 3\\n", CODICE_STATO="1")
        self.assertEqual(codice, 1)
        self.assertIn("== In breve\nERRORE: Mumble non risponde ai comandi.", testo)
        codice, testo = self.lancia("azioni", "controlla.sh", STATO="ATTENZIONE il TAK Server tace\\nUTENTI 3\\n")
        self.assertIn("== In breve\n! La voce funziona in parte: il TAK Server tace.", testo)
        self.assertIn("è spento", self.lancia("azioni", "controlla.sh", ACCESO="false")[1])

    def test_la_sorveglianza_non_entra_e_guarda_certificato_e_accessi(self):
        s = self.server()
        self.assertEqual(self.lancia("servizi", "guardia.sh"), (0, "Mumble risponde (1.5.939)\n"))
        self.assertEqual(s.entrati, [])
        self.assertEqual(self.lancia("servizi", "guardia.sh", STATO="ATTENZIONE tace\\n"), (1, "tace\n"))
        self.assertEqual(self.lancia("servizi", "guardia.sh", STATO="", CODICE_STATO="1"), (1, "il controllo degli accessi è spento\n"))
        self.certificato("altro.esempio.org")
        self.server()
        codice, testo = self.lancia("servizi", "guardia.sh")
        self.assertEqual(codice, 1)
        self.assertIn("il certificato non è valido per " + NOME, testo)

    def test_il_certificato_nuovo_si_rilegge_senza_riavviare(self):
        self.assertEqual(self.lancia("azioni", "certificato.sh", TAKIT_DI_NOTTE="1"), (0, ""))
        self.certificato()
        codice, testo = self.lancia("azioni", "certificato.sh", TAKIT_DI_NOTTE="1")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Nuovo certificato in uso", testo)
        self.assertEqual(leggi(self.voce, "impostazioni", "certificato.pem"), leggi(self.pem))
        self.assertIn("exec takit-voce-1 sh -c kill -USR1 1", self.docker())
        # "docker kill", con qualunque segnale, segna il contenitore come fermato a mano: al riavvio del server resta spento
        self.assertFalse([r for r in self.docker() if r.startswith("kill")])
        self.assertFalse([r for r in self.docker() if r.startswith("restart")])
        self.assertEqual(self.lancia("azioni", "certificato.sh", TAKIT_DI_NOTTE="1", ACCESO="false"), (0, ""))

    def test_le_istruzioni_non_contengono_segreti(self):
        codice, testo = self.lancia("azioni", "istruzioni.sh")
        self.assertEqual(codice, 0, testo)
        foglio = leggi(self.p("consegna.txt"))
        self.assertIn(f"Indirizzo:     {NOME}\n", foglio)
        self.assertNotIn("password-", foglio)


GRUPPO = "cn=%s,ou=groups,dc=takldap"
ALLORA = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)


def voce(nome, *gruppi, attivo=True, **altro):
    """Un utente come lo da' ldap3 dall'elenco di Authentik."""
    return dict({"cn": nome, "ak-active": attivo, "memberOf": [GRUPPO % g for g in gruppi], "pwdChangedTime": ALLORA}, **altro)


def elenco_di_prova():
    return regole.Elenco([
        voce("adm_ldapservice"), voce("ak-outpost-1"), voce("adm_takit-gestione", tak_portal_hidden=["true"]),
        voce("anna", "tak_Alfa", "tak_Bravo", "authentik Admins", radio_callsign=["Alfa 1"]), voce("Bruno", "tak_Alfa", radio_callsign=["Alfa 2"]),
        voce("carla", "tak_Bravo_READ"), voce("dario"), voce("elena", "tak_Alfa", attivo=False),
        voce("furio", "tak_Valle/Nord - Ricerca", radio_callsign=["anna"]), voce("gino", "tak_Alfa_WRITE")])


class Regole(unittest.TestCase):
    def setUp(self):
        self.e = elenco_di_prova()

    def test_solo_le_persone_attive(self):
        self.assertEqual(sorted(self.e.persone), ["anna", "bruno", "carla", "dario", "furio", "gino"])
        self.assertEqual(regole.Elenco([{"cn": "x"}]).persone, {})      # senza sapere se e' attivo non entra

    def test_i_canali_sono_i_gruppi_tak(self):
        canali = {n: p.canali for n, p in self.e.persone.items()}
        self.assertEqual(canali, {"anna": {"Alfa": True, "Bravo": True}, "bruno": {"Alfa": True}, "carla": {"Bravo": False},
                                  "dario": {}, "furio": {"Valle-Nord - Ricerca": True}, "gino": {}})
        self.assertEqual(regole.canali_dei_gruppi(["tak_A_READ", "tak_A_WRITE"]), {"A": True})
        self.assertEqual(self.e.canali(), {"Alfa", "Bravo", "Valle-Nord - Ricerca"})
        self.assertEqual(regole.gruppo_dall_indirizzo("cn=tak_A\\, B,ou=groups,dc=takldap"), "tak_A, B")
        self.assertEqual(regole.gruppo_dall_indirizzo("cn=tak_A,ou=altro"), "")

    def test_si_trova_per_nome_utente_o_nominativo_senza_ambiguita(self):
        for nome in ("anna", "ANNA", "alfa 1", "Alfa_1"):
            self.assertEqual(self.e.cerca(nome).utente, "anna")
        self.assertEqual(self.e.utente("furio").nominativo, "furio")      # il suo nominativo e' il nome utente di un'altra
        due = regole.Elenco([voce("uno", radio_callsign=["X"]), voce("due", radio_callsign=["x"])])
        self.assertIsNone(due.cerca("x"))

    def test_nessuno_compare_con_il_nome_di_un_altro(self):
        anna = self.e.utente("anna")
        for chiesto, mostrato in (("iPhone", "Alfa_1"), ("Alfa_2", "Alfa_1"), ("Alfa_1---1e374fVS1", "Alfa_1---1e374fVS1"),
                                  ("Alfa_2---1e374fVS1", "Alfa_1---1e374fVS1"), ("Volpe 9---aVS2", "Volpe_9---aVS2")):
            self.assertEqual(regole.nome_mostrato(anna, chiesto, self.e), mostrato)

    def test_un_numero_per_persona_e_per_collegamento(self):
        anna, bruno = self.e.utente("anna"), self.e.utente("bruno")
        numeri = {regole.numero(p, d) for p in (anna, bruno) for d in ("", "aVS1", "aVS2")}
        self.assertEqual(len(numeri), 6)
        self.assertTrue(all(1000 <= n < 2 ** 31 for n in numeri))
        self.assertEqual(regole.numero(anna, ""), regole.numero(anna._replace(utente="ANNA"), ""))

    @unittest.skipUnless(shutil.which("openssl") and importlib.util.find_spec("cryptography"), "servono openssl e cryptography")
    def test_il_certificato_tak_vale_solo_se_lo_firma_l_autorita_e_oggi_vale(self):
        base = finto.cartella_temporanea(self)

        def ssl_(*a):
            return subprocess.run(["openssl", *a], check=True, capture_output=True, cwd=base).stdout
        for ca in ("vera", "falsa"):
            ssl_("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", ca + ".key", "-out", ca + ".pem", "-days", "9", "-subj", "/CN=intermedia")
        der = {}
        for ca in ("vera", "falsa"):
            ssl_("req", "-newkey", "rsa:2048", "-nodes", "-keyout", "f.key", "-out", "f.csr", "-subj", "/O=x/CN=anna")
            der[ca] = ssl_("x509", "-req", "-in", "f.csr", "-CA", ca + ".pem", "-CAkey", ca + ".key", "-CAcreateserial", "-days", "3", "-outform", "der")
        autorita, oggi = leggi(base, "vera.pem").encode(), datetime.datetime.now(datetime.timezone.utc)
        self.assertEqual(regole.utente_del_certificato(der["vera"], autorita, oggi), "anna")
        self.assertEqual(regole.utente_del_certificato(der["falsa"], autorita, oggi), "")
        self.assertEqual(regole.utente_del_certificato(der["vera"], autorita, oggi + datetime.timedelta(days=5)), "")
        self.assertEqual(regole.utente_del_certificato(ssl_("x509", "-in", "vera.pem", "-outform", "der"), autorita, oggi), "")
        self.assertEqual(regole.utente_del_certificato(b"niente", autorita, oggi), "")


class Accessi(unittest.TestCase):
    """Le risposte a Mumble: il login e i certificati sono finti."""

    def setUp(self):
        self.stato = finto.cartella_temporanea(self)
        self.password, self.chieste = {"anna": "giusta", "Bruno": "giusta"}, []

        def password_giusta(utente, password):
            self.chieste.append(utente)
            return None if self.password is None else self.password.get(utente) == password
        for dove, nome, valore in ((accessi, "STATO", self.stato), (accessi, "DAL_TAK", self.stato), (accessi, "dice", lambda *_: None),
                                   (accessi, "password_giusta", password_giusta),
                                   (regole, "utente_del_certificato", lambda der, *_: der.decode())):
            self.addCleanup(setattr, dove, nome, getattr(dove, nome))
            setattr(dove, nome, valore)
        self.a = accessi.Accessi()
        self.a.elenco, self.a.revocati = elenco_di_prova(), set()

    def entra(self, nome, password="", cert=None):
        numero, mostrato, gruppi = self.a.autentica(nome, password, [cert.encode()] if cert else [])
        return mostrato if numero > 0 else numero

    def test_con_il_certificato(self):
        self.assertEqual(self.entra("Alfa_1---aVS1", cert="anna"), "Alfa_1---aVS1")
        for cert in ("elena", "zeno", ""):          # disattivata, senza account, firmato da altri
            self.assertEqual(self.entra("anna", cert=cert), -1)
        self.assertEqual(self.chieste, [])

    def test_un_certificato_revocato_non_entra_nemmeno_con_la_password(self):
        self.a.revocati = {hashlib.sha256(b"anna").hexdigest()}
        self.assertEqual(self.entra("anna", cert="anna"), -1)
        self.assertEqual(self.entra("anna", "giusta", cert="anna"), -1)
        self.assertEqual(self.entra("anna", "giusta"), "Alfa_1")

    def test_senza_l_elenco_dei_revocati_il_certificato_non_basta(self):
        self.a.revocati = None
        self.assertEqual(self.entra("anna", cert="anna"), -3)
        self.assertEqual(self.entra("anna", "giusta", cert="anna"), "Alfa_1")

    def test_con_la_password(self):
        self.assertEqual([self.entra(*x) for x in (("anna", "giusta"), ("Alfa 1", "giusta"), ("anna", "no"), ("anna", ""), ("SuperUser", "x"),
                                                   ("adm_ldapservice", "x"), ("elena", "giusta"), ("bruno", "giusta"))],
                         ["Alfa_1", "Alfa_1", -1, -1, -1, -1, -1, "Alfa_2"])
        self.password = None
        self.assertEqual(self.entra("anna", "giusta"), -3)          # il login non risponde: riprovare
        self.a.elenco = None
        self.assertEqual(self.entra("anna", "giusta"), -3)

    def test_i_gruppi_sono_quelli_dei_canali_assegnati(self):
        _, _, gruppi = self.a.autentica("carla", "", [b"carla"])
        self.assertEqual(gruppi, [regole.gruppi_del_canale("Bravo")[0]])        # sente, non parla

    def test_chi_prova_a_caso_si_ferma_e_non_chiude_fuori_nessuno(self):
        self.assertEqual(self.entra("anna", "giusta"), "Alfa_1")
        for i in range(9):
            self.assertEqual(self.entra("anna", f"no{i}"), -1)
        self.assertEqual(len(self.chieste), 1 + accessi.SBAGLIATE)
        self.assertEqual(self.entra("anna", "giusta"), "Alfa_1")

    def test_la_password_di_prima_non_vale_piu(self):
        self.assertEqual(self.entra("anna", "giusta"), "Alfa_1")        # e l'elenco la darebbe ancora per buona
        anna = self.a.elenco.persone["anna"]
        self.a.elenco.persone["anna"] = self.a.elenco.per_nome["alfa_1"] = anna._replace(cambiata=time.time() + 1)
        self.assertEqual(self.entra("anna", "giusta"), -1)
        self.password["anna"] = "nuova"
        self.assertEqual(self.entra("anna", "nuova"), "Alfa_1")

    def test_un_elenco_di_colpo_vuoto_si_rilegge_prima_di_crederci(self):
        letture = [regole.Elenco([voce("anna"), voce("bruno")])] * 4
        self.addCleanup(setattr, accessi, "leggi_l_elenco", accessi.leggi_l_elenco)
        accessi.leggi_l_elenco = lambda: letture.pop()
        quanti = []
        for _ in range(4):
            self.a.aggiorna_l_elenco()
            quanti.append(len(self.a.elenco.canali()))
        self.assertEqual(quanti, [3, 3, 3, 0])

    def test_le_revoche_restano_dopo_un_riavvio(self):
        self.addCleanup(setattr, accessi, "leggi_le_revoche", accessi.leggi_le_revoche)
        accessi.leggi_le_revoche = lambda: {"ab"}
        self.a.aggiorna_le_revoche()
        self.assertEqual(accessi.Accessi().revocati, {"ab"})

    def test_lo_stato_dice_i_difetti(self):
        def stato(**k):
            s = dict({"quando": time.time(), "mumble": "", "elenco": "", "letto": time.time(), "revoche": "", "revoche_lette": True, "utenti": 2,
                      "canali": ["Alfa"], "persone": {"Alfa": [["Alfa_1", "anna"]]}}, **k)
            accessi.scrivi("stato.json", s)
            r = subprocess.run([sys.executable, "-B", accessi.__file__, "stato"], capture_output=True, text=True, env=dict(os.environ, ACCESSI_STATO=self.stato))
            return r.returncode, r.stdout
        codice, testo = stato()
        self.assertEqual((codice, testo.splitlines()[-1]), (0, "CANALE Alfa: Alfa_1 (anna)"))
        self.assertEqual(stato(quando=1)[0], 1)
        self.assertEqual(stato(mumble="giù")[0], 1)
        self.assertEqual(stato(letto=0, elenco="muto")[0], 1)
        codice, testo = stato(letto=1, elenco="muto")
        self.assertEqual((codice, testo.splitlines()[0]), (0, "ATTENZIONE muto: si entra solo con il certificato TAK"))


class FintoIce:
    """Il server Mumble visto dall'interfaccia di comando: canali, permessi e persone, con il difetto della 1.5.939."""

    def __init__(self):
        self.canali = {0: types.SimpleNamespace(id=0, name="Voce", parent=-1)}
        self.acl, self.utenti, self.gruppi, self.cacciati, self.ascolti, self.avvisi, self.cert = {}, {}, {}, [], {}, [], {}
        self.prossimo = 1

    def getChannels(self):
        return dict(self.canali)

    def addChannel(self, nome, sopra):
        n, self.prossimo = self.prossimo, self.prossimo + 1
        self.canali[n] = types.SimpleNamespace(id=n, name=nome, parent=sopra)
        return n

    def removeChannel(self, n):
        del self.canali[n]
        for u in self.utenti.values():
            u.channel = 0 if u.channel == n else u.channel

    def getACL(self, n):
        return self.acl.get(n, []), [], True

    def setACL(self, n, acl, gruppi, eredita):
        self.acl[n] = acl

    def getUsers(self):
        return dict(self.utenti)

    def getCertificateList(self, s):
        return [self.cert[s]] if s in self.cert else []

    def getState(self, s):
        return types.SimpleNamespace(**vars(self.utenti[s]))

    def setState(self, u):
        if u.suppress != self.utenti[u.session].suppress:
            self.avvisi.append((u.session, u.suppress))
        self.utenti[u.session] = types.SimpleNamespace(**vars(u))

    def kickUser(self, s, motivo):
        self.cacciati.append(s)
        del self.utenti[s]

    def ricalcola(self, s):
        u = self.utenti[s]
        parla = u.channel and regole.gruppi_del_canale(self.canali[u.channel].name)[1] in self.gruppi[s]
        if bool(parla) == u.suppress:
            u.suppress = not parla
            self.avvisi.append((s, True))        # il difetto: dice sempre "non puoi parlare"

    def addUserToGroup(self, n, s, g):
        self.gruppi.setdefault(s, set()).add(g)
        self.ricalcola(s)

    def removeUserFromGroup(self, n, s, g):
        self.gruppi.setdefault(s, set()).discard(g)
        self.ricalcola(s)

    def getListeningChannels(self, s):
        return list(self.ascolti.get(s, []))

    def stopListening(self, s, n):
        self.ascolti[s].remove(n)


class Giri(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, accessi, "dice", accessi.dice)
        accessi.dice = lambda *_: None
        self.s = FintoIce()
        self.a = types.SimpleNamespace(revocati=set())
        self.v = accessi.Voce.__new__(accessi.Voce)
        self.v.accessi, self.v.sessioni, self.v.canali, self.v.persone, self.v.visti = self.a, {}, {}, {}, None
        self.v.M = types.SimpleNamespace(ACL=lambda **k: types.SimpleNamespace(**k), InvalidSessionException=KeyError, InvalidChannelException=IndexError)
        self.e = elenco_di_prova()

    def giro(self, **canali):
        """canali: chi cambia, con i suoi canali nuovi (None: disattivato)."""
        if canali:
            self.e = elenco_di_prova()
            for chi, quali in canali.items():
                if quali is None:
                    del self.e.persone[chi]
                else:
                    self.e.persone[chi] = self.e.persone[chi]._replace(canali=quali)
        self.v.metti_i_canali(self.s, self.e)
        self.v.guarda_le_persone(self.s, self.e)

    def arriva(self, s, chi, canale=None, nome=None):
        p = self.e.utente(chi)
        nome = nome or p.nominativo
        self.s.gruppi[s] = set(regole.gruppi_della_persona(p))
        self.s.utenti[s] = types.SimpleNamespace(session=s, name=nome, channel=self.v.canali[canale] if canale else 0,
                                                 userid=regole.numero(p, regole.dispositivo(nome)), suppress=not (canale and p.canali[canale]))

    def dove(self, s):
        return self.s.canali[self.s.utenti[s].channel].name

    def test_i_canali_si_creano_e_si_tolgono_con_i_loro_permessi(self):
        self.s.addChannel("fatto a mano", 0)
        self.giro()
        self.assertEqual({c.name for c in self.s.canali.values()}, {"Voce", "Alfa", "Bravo", "Valle-Nord - Ricerca"})
        tutti = self.s.acl[self.v.canali["Alfa"]][0]
        self.assertEqual((tutti.group, tutti.deny & accessi.DEL_CANALE), ("all", accessi.DEL_CANALE))
        radice = self.s.acl[0][0]
        self.assertTrue(radice.applySubs and radice.deny & accessi.PARLA and radice.deny & 0x80000)
        self.giro(furio={})
        self.assertNotIn("Valle-Nord - Ricerca", {c.name for c in self.s.canali.values()})

    def test_chi_ha_un_canale_solo_ci_entra_da_se(self):
        self.giro()
        self.arriva(1, "bruno")
        self.arriva(2, "anna")
        self.arriva(3, "bruno", nome="Alfa_2---aVS1")       # X Voice sceglie da se'
        self.arriva(4, "carla")
        self.giro()
        self.assertEqual([self.dove(n) for n in (1, 2, 3, 4)], ["Alfa", "Voce", "Voce", "Bravo"])
        self.assertEqual([self.s.utenti[n].suppress for n in (1, 4)], [False, True])

    def test_un_canale_tolto_vale_anche_per_chi_e_dentro_o_ascolta_da_fuori(self):
        self.giro()
        self.arriva(1, "anna", "Bravo")
        self.arriva(2, "anna", "Alfa", nome="Alfa_1---aVS1")
        self.s.ascolti[2] = [self.v.canali["Bravo"]]
        self.giro()
        self.assertEqual((self.dove(1), len(self.s.ascolti[2])), ("Bravo", 1))
        self.giro(anna={"Alfa": True})
        self.assertEqual((self.dove(1), self.dove(2), self.s.ascolti[2]), ("Voce", "Alfa", []))
        self.assertEqual(self.s.gruppi[1], set(regole.gruppi_del_canale("Alfa")))

    def test_chi_puo_di_nuovo_parlare_riceve_l_avviso_giusto(self):
        self.giro()
        self.arriva(1, "carla", "Bravo")
        self.giro()
        self.giro(carla={"Bravo": True})
        self.assertFalse(self.s.utenti[1].suppress)
        self.assertEqual(self.s.avvisi[-1], (1, False))

    def test_disattivati_e_revocati_escono(self):
        self.giro()
        self.arriva(1, "bruno", "Alfa")
        self.arriva(2, "anna", "Alfa")
        self.arriva(3, "carla", "Bravo")
        self.s.cert[2] = b"certificato"
        self.giro()
        self.assertEqual(self.s.cacciati, [])
        self.a.revocati = {regole.impronta(b"certificato")}
        self.giro(bruno=None)
        self.assertEqual(self.s.cacciati, [1, 2])
        self.assertEqual(self.v.persone, {"Bravo": [["carla", "carla"]]})

    def test_dopo_un_riavvio_riconosce_chi_c_era(self):
        self.giro()
        self.arriva(1, "anna", "Bravo")
        self.giro()
        self.v.sessioni, self.v.canali, self.v.visti = {}, {}, None
        self.giro(anna={"Alfa": True})
        self.assertEqual((self.s.cacciati, self.dove(1)), ([], "Voce"))


class Versione(Banco):
    def giudica(self, versione, **in_piu):
        cartella = finto.cartella_temporanea(self)
        codice, _ = self.lancia("prova", "prova-versione.sh", TAKIT_VERSIONE_DA_PROVARE=versione, TAKIT_VERSIONE_PROVATA="1.5.939",
                                TAKIT_VERSIONE_IN_USO="1.5.939", TAKIT_PROVA=cartella, **in_piu)
        return codice, leggi(cartella, "esito.txt")

    def test_stessa_serie_si_serie_nuova_da_verificare(self):
        self.assertEqual(self.giudica("1.5.950")[0], 0)
        self.assertEqual(self.giudica("1.6.1100")[0], 4)
        self.assertEqual(self.giudica("1.5.950", SENZA_IMMAGINE="1")[0], 3)


class Protocollo(unittest.TestCase):
    def test_i_messaggi_tagliati_non_si_leggono(self):
        self.assertEqual(mumble.leggi_campi(mumble.campo(1, 300) + mumble.campo(3, "è")), {1: [300], 3: ["è".encode()]})
        for dati in (b"\x08", b"\x08\xff", b"\x1a\x05ab", b"\x0b"):
            with self.assertRaises(mumble.Errore):
                mumble.leggi_campi(dati)


if __name__ == "__main__":
    unittest.main()
