"""Il modulo Voce (Mumble): la scheda, il file dei servizi, le impostazioni, il certificato e i pulsanti.

I pulsanti girano davvero (bash, openssl vero) con Docker finto e un server Mumble finto, in TLS, che parla quel poco
di protocollo che serve: versione, ingresso con la password, canali, permessi. Le stesse operazioni sono state provate
a mano contro il server vero 1.5.939 (28/12/2026), da cui vengono i comportamenti che il finto imita.
"""
import json
import os
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
MODULO = os.path.join(RADICE, "moduli", "voce")
sys.path.insert(0, QUI)
sys.path.insert(0, os.path.join(MODULO, "servizi"))

import finto  # noqa: E402
import mumble  # noqa: E402

NOME = "takserver.esempio.org"
DOCKER = """#!/usr/bin/env bash
echo "$*" >> "$REGISTRO_DOCKER"
[ "$1" = inspect ] && echo "${ACCESO:-true}"
[ "$1" = manifest ] && [ -n "${SENZA_IMMAGINE:-}" ] && exit 1
exit 0
"""


def leggi(*pezzi):
    with open(os.path.join(*pezzi), encoding="utf-8") as f:
        return f.read()


class Finto:
    """Un server Mumble per un collegamento alla volta: tiene canali e permessi tra un collegamento e l'altro."""

    def __init__(self, prova, crt, chiave, password="password-di-prova", amministratore="-password-amministratore"):
        self.password, self.amministratore = password, amministratore
        self.canali, self.permessi, self.entrati, self.prossimo = {0: "Root"}, [], [], 1
        contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contesto.load_cert_chain(crt, chiave)
        self.presa = socket.create_server(("127.0.0.1", 0))
        self.porta = self.presa.getsockname()[1]
        prova.addCleanup(self.presa.close)

        def servi():
            while True:
                try:
                    c, _ = self.presa.accept()
                except OSError:
                    return
                try:
                    with contesto.wrap_socket(c, server_side=True) as s:
                        self.parla(s)
                except (OSError, struct.error):
                    pass
        threading.Thread(target=servi, daemon=True).start()

    def parla(self, s):
        c = mumble.campo

        def manda(tipo, dati):
            s.sendall(struct.pack(">HI", tipo, len(dati)) + dati)

        def canale(n):
            manda(mumble.CANALE, c(1, n) + (c(2, 0) if n else b"") + c(3, self.canali[n]))
        f = s.makefile("rb")
        manda(mumble.VERSIONE, c(2, "1.5.939"))
        chi = ""
        while True:
            tipo, quanti = struct.unpack(">HI", f.read(6))
            m = mumble.leggi_campi(f.read(quanti))
            if tipo == mumble.AUTENTICA:
                chi, giusta = m[1][0].decode(), self.password
                if chi == "SuperUser":
                    giusta = self.amministratore
                if m[2][0].decode() != giusta:
                    manda(mumble.RIFIUTO, c(1, 4))
                    return
                self.entrati.append(chi)
                for n in self.canali:
                    canale(n)
                manda(mumble.UTENTE, c(1, 7) + c(3, "Rossi") + c(5, max(self.canali)))
                manda(mumble.UTENTE, c(1, 9) + c(3, chi))
                manda(mumble.ENTRATO, c(1, 9))
            elif tipo == mumble.CANALE:
                if "?" in m[3][0].decode() or chi != "SuperUser":
                    manda(mumble.NEGATO, c(5, 3 if chi == "SuperUser" else 1))
                    continue
                n, self.prossimo = self.prossimo, self.prossimo + 1
                self.canali[n] = m[3][0].decode()
                canale(n)
            elif tipo == mumble.CANALE_TOLTO:
                del self.canali[m[1][0]]
                manda(tipo, c(1, m[1][0]))
            elif tipo == mumble.PERMESSI:
                if m[5][0]:
                    manda(tipo, c(1, 0) + b"".join(c(4, r) for r in self.permessi))
                else:
                    self.permessi = m[4]


class Scheda(unittest.TestCase):
    def setUp(self):
        self.scheda = json.loads(leggi(MODULO, "modulo.json"))

    def test_una_porta_sola_dichiarata_e_nessun_nome_nuovo(self):
        self.assertEqual(self.scheda["indirizzi"], [{"tipo": "porta", "valore": 64738, "accesso": "login"}])
        servizi = leggi(MODULO, "servizi", "compose.yaml")
        self.assertEqual([r.strip() for r in servizi.split("ports:")[1].split("volumes:")[0].strip().split("\n")],
                         ['- "64738:64738/tcp"', '- "64738:64738/udp"'])
        for riga in ('    user: "10000:10000"\n', "      - ALL\n", "      - no-new-privileges:true\n", "    mem_limit: 512m\n",
                     "/voce/impostazioni:/impostazioni:ro\n",
                     "    image: docker.io/mumblevoip/mumble-server:v${VOCE_VERSIONE:?}\n"):
            self.assertIn(riga, servizi)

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
        self.scrivi("segreti", "ALTRO=x\nVOCE_PASSWORD=password-di-prova\nVOCE_AMMINISTRATORE_PASSWORD=-password-amministratore\n")
        self.scrivi("impianto.json", json.dumps({"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "radice": RADICE,
                                                 "lavoro": self.p("lavoro"), "segreti": self.p("segreti"), "dati": self.p("dati")}))
        self.certificato()
        self.ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.p("dati"), "TAKIT_SEGRETI": self.p("segreti"),
                         "TAKIT_DOMINIO": "esempio.org", "TAKIT_CERTIFICATI_PUBBLICI": self.p("pubblici"),
                         "TAKIT_DOCKER": self.p("docker"), "REGISTRO_DOCKER": self.registro, "TAKIT_RADICE": RADICE,
                         "TAKIT_IMPIANTO": self.p("impianto.json"), "TAKIT_PROVA_AUTORITA": self.pem, "TAKIT_ATTESA_VOCE": "2",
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
        if file[-1] != "dati.sh":
            for segreto in ("password-di-prova", "-password-amministratore"):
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
        for riga in ('serverpassword="password-di-prova"', "ice=", "allowping=false", "logdays=-1", "autobanAttempts=150"):
            self.assertIn(riga, righe)
        self.assertNotIn("autobanSuccessfulConnections=false", righe)       # spegnerebbe tutta la protezione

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

    def test_dopo_l_accensione_permessi_e_primo_canale_una_volta_sola(self):
        self.lancia("servizi", "prepara.sh")
        s = self.server()
        for _ in range(2):
            codice, testo = self.lancia("servizi", "dopo.sh")
            self.assertEqual(codice, 0, testo)
            self.assertEqual(s.canali, {0: "Root", 1: "Squadra 1"})
        regole = {r[5][0]: r for r in map(mumble.leggi_campi, s.permessi)}
        self.assertTrue(regole[b"all"][7][0] & mumble.REGISTRARSI)
        self.assertEqual(regole[b"admin"][6][0], mumble.SCRIVE)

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
        s = self.server()
        s.canali[1] = "Squadra 1"
        codice, testo = self.lancia("azioni", "controlla.sh")
        self.assertEqual(codice, 0, testo)
        self.assertIn("  Squadra 1: Rossi\n", testo)
        self.assertNotIn("takit-controllo", testo)
        self.assertIn("== In breve\n✔ ", testo)

    def test_controlla_con_la_password_sbagliata_o_spento(self):
        self.server(password="un-altra")
        codice, testo = self.lancia("azioni", "controlla.sh")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: il server della voce non fa entrare: password sbagliata.", testo)
        self.assertIn("è spento", self.lancia("azioni", "controlla.sh", ACCESO="false")[1])

    def test_la_sorveglianza_non_entra_e_guarda_il_nome_del_certificato(self):
        s = self.server()
        self.assertEqual(self.lancia("servizi", "guardia.sh"), (0, "Mumble risponde (1.5.939)\n"))
        self.assertEqual(s.entrati, [])
        self.certificato("altro.esempio.org")
        self.server()
        codice, testo = self.lancia("servizi", "guardia.sh")
        self.assertEqual(codice, 1)
        self.assertIn("il certificato non è valido per " + NOME, testo)

    def test_aggiunge_e_rimuove_canali(self):
        s = self.server()
        codice, testo = self.lancia("azioni", "aggiungi-canali.sh", ingresso="Squadra 1, Campo base\n")
        self.assertEqual((codice, sorted(s.canali.values())), (0, ["Campo base", "Root", "Squadra 1"]), testo)
        self.assertIn("già presente", self.lancia("azioni", "aggiungi-canali.sh", ingresso="squadra 1\n")[1])
        self.assertEqual(self.lancia("azioni", "aggiungi-canali.sh", ingresso=" , \n")[0], 1)
        codice, testo = self.lancia("azioni", "aggiungi-canali.sh", ingresso="che?\n")
        self.assertEqual(codice, 1)
        self.assertIn("nome non accettato da Mumble", testo)
        self.assertEqual(self.lancia("azioni", "rimuovi-canale.sh", ingresso="CAMPO BASE\n")[0], 0)
        self.assertNotIn("Campo base", s.canali.values())
        codice, testo = self.lancia("azioni", "rimuovi-canale.sh", ingresso="Root\n")      # la radice non si tocca
        self.assertEqual(codice, 1)
        self.assertIn("Canali presenti: Squadra 1", testo)

    def test_il_certificato_nuovo_si_rilegge_senza_riavviare(self):
        self.assertEqual(self.lancia("azioni", "certificato.sh", TAKIT_DI_NOTTE="1"), (0, ""))
        self.certificato()
        codice, testo = self.lancia("azioni", "certificato.sh", TAKIT_DI_NOTTE="1")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Nuovo certificato in uso", testo)
        self.assertEqual(leggi(self.voce, "impostazioni", "certificato.pem"), leggi(self.pem))
        self.assertIn("kill --signal USR1 takit-voce-1", self.docker())
        self.assertFalse([r for r in self.docker() if r.startswith("restart")])
        self.assertEqual(self.lancia("azioni", "certificato.sh", TAKIT_DI_NOTTE="1", ACCESO="false"), (0, ""))

    def test_cambia_la_password(self):
        self.server()
        segreti = leggi(self.p("segreti"))
        for cattiva in ("con spazi dentro", 'con"virgolette12', "corta"):
            codice, testo = self.lancia("azioni", "cambia-password.sh", ingresso=cattiva + "\n")
            self.assertEqual((codice, leggi(self.p("segreti"))), (1, segreti), testo)
        codice, testo = self.lancia("azioni", "cambia-password.sh", ingresso="Nuova.parola@2026\n")
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("Nuova.parola", testo)
        self.assertEqual(leggi(self.p("segreti")), segreti.replace("password-di-prova", "Nuova.parola@2026"))
        self.assertIn('serverpassword="Nuova.parola@2026"', leggi(self.voce, "impostazioni", "mumble.ini"))
        self.assertIn("restart takit-voce-1", self.docker())

    def test_la_password_sta_solo_nel_file_da_consegnare(self):
        codice, testo = self.lancia("azioni", "dati.sh")
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("password-di-prova", testo)
        self.assertIn("Password:   password-di-prova\n", leggi(self.p("consegna.txt")))
        self.assertIn(f"Indirizzo:  {NOME}\n", leggi(self.p("consegna.txt")))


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
