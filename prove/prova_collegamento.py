"""strumenti/collegamento.py: come la macchina e' collegata a internet, e se da internet la si raggiunge (2/12/2026).
Il giudizio si prova sui fatti, dati a mano: la rete vera la guarda la prova di installazione su GitHub."""
import io
import contextlib
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))

import collegamento  # noqa: E402

ADESSO = 1_800_000_000
NOMI = ("lab.esempio.org", "admin.lab.esempio.org", "takserver.lab.esempio.org")


def leggi(file):
    with open(file, encoding="utf-8") as f:
        return f.read()


def fatti(**cambia):
    """Un server in un centro dati con l'indirizzo pubblico sulla sua scheda, tutto a posto: come il laboratorio."""
    f = {"indirizzi": ["203.0.113.7"], "router": "172.31.1.1", "fuori": "203.0.113.7", "centro_dati": True,
         "nomi": {n: ["203.0.113.7"] for n in NOMI}, "porte": [8089, 8443, 8446], "certificati": "pubblici",
         "certificato": {"c_e": True, "riconosciuto": True, "scade": ADESSO + 60 * 86400}, "dominio": "lab.esempio.org",
         "adesso": ADESSO}
    f.update(cambia)
    return f


class IlGiudizio(unittest.TestCase):
    def giudica(self, **cambia):
        g = collegamento.giudica(fatti(**cambia))
        return g, "\n".join(g["breve"])

    def test_un_server_con_l_indirizzo_pubblico_suo(self):
        g, breve = self.giudica()
        self.assertEqual((g["rete"], g["raggiungibile"]), ("pubblica", True))
        self.assertTrue(breve.startswith("✔ Questa macchina è raggiungibile da internet: ha un indirizzo pubblico proprio (203.0.113.7)"))
        self.assertIn("Il relay non serve.", breve)
        self.assertEqual(g["consiglio"], "niente")
        self.assertIn("Senza un relay le porte (8089, 8443, 8446) non si possono provare da questa macchina", breve)
        self.assertIn("  certificato pubblico: c'è, vale fino al ", "\n".join(g["righe"]))

    def test_un_centro_dati_che_gira_l_indirizzo(self):
        g, breve = self.giudica(indirizzi=["10.0.0.5"], router="10.0.0.1")
        self.assertEqual((g["rete"], g["raggiungibile"]), ("fornitore", True))
        self.assertIn("è in un centro dati, che le inoltra un indirizzo pubblico (203.0.113.7)", breve)

    def test_dietro_il_router_di_casa(self):
        g, breve = self.giudica(indirizzi=["192.168.1.20"], router="192.168.1.1", centro_dati=False,
                                certificato={"c_e": False, "riconosciuto": False, "scade": 0})
        self.assertEqual((g["rete"], g["raggiungibile"]), ("router", False))
        self.assertTrue(breve.startswith("! Questa macchina è dietro un router (su internet esce come 203.0.113.7, "
                                         "ma i suoi indirizzi sono 192.168.1.20)"))
        self.assertIn("si possono aprire le porte sul router", breve)
        self.assertIn("se si sposta serve un relay", breve)
        self.assertEqual(g["consiglio"], "porte-o-relay")
        self.assertNotIn("✔", breve)

    def test_dietro_la_rete_di_un_operatore_le_porte_non_si_aprono(self):
        # Starlink e molte reti cellulari: l'indirizzo che la macchina (o il suo router) riceve e' nello spazio 100.64/10
        for dove in ({"indirizzi": ["100.72.14.3"], "router": "100.64.0.1"},
                     {"indirizzi": ["192.168.1.20"], "router": "100.64.0.1"}):
            g, breve = self.giudica(centro_dati=False, **dove)
            self.assertEqual((g["rete"], g["raggiungibile"]), ("operatore", False), dove)
            self.assertIn("non è possibile aprire le porte", breve)
            self.assertIn("Serve un relay", breve)
            self.assertEqual(g["consiglio"], "relay")
            self.assertNotIn("sul router", breve)

    def test_senza_internet_non_giudica(self):
        g, breve = self.giudica(fuori="", nomi={n: None for n in NOMI})
        self.assertEqual((g["rete"], g["raggiungibile"]), ("niente", False))
        self.assertIn("non raggiunge internet: impossibile stabilire", breve)
        self.assertNotIn("da qui dentro non si possono provare", breve)

    def test_un_indirizzo_pubblico_non_basta_se_i_nomi_non_portano_li(self):
        nomi = {NOMI[0]: ["203.0.113.7"], NOMI[1]: [], NOMI[2]: ["198.51.100.9"]}
        g, breve = self.giudica(nomi=nomi)
        self.assertFalse(g["raggiungibile"])
        self.assertIn("dei suoi 3 nomi 1 non esistono su internet e 1 portano a un altro indirizzo", breve)
        dettagli = "\n".join(g["righe"])
        self.assertIn("nomi che portano qui: 1 su 3; non esistono su internet: admin.lab.esempio.org", dettagli)
        self.assertIn("portano altrove: takserver.lab.esempio.org → 198.51.100.9", dettagli)

    def test_senza_certificato_pubblico_non_e_ancora_provato(self):
        for cert in ({"c_e": False, "riconosciuto": False, "scade": 0},
                     {"c_e": True, "riconosciuto": True, "scade": ADESSO - 5}):          # scaduto
            g, breve = self.giudica(certificato=cert)
            self.assertFalse(g["raggiungibile"])
            self.assertIn("il certificato pubblico non è ancora presente", breve)
            self.assertIn("le porte 80 e 443", breve)

    def test_i_certificati_interni_non_valgono_come_prova(self):
        # nella prova automatica la macchina si fida dei suoi certificati interni: non devono passare per pubblici
        g, breve = self.giudica(certificati="interni")
        self.assertFalse(g["raggiungibile"])
        self.assertIn("certificati: interni", "\n".join(g["righe"]))

    def test_i_tipi_di_indirizzo(self):
        self.assertEqual([collegamento.tipo_di(i) for i in ("203.0.113.7", "8.8.8.8", "192.168.1.1", "10.1.2.3",
                                                            "100.64.0.1", "100.127.255.254", "100.128.0.1", "ciao")],
                         ["privato", "pubblico", "privato", "privato", "operatore", "operatore", "pubblico", ""])


class LeClassiDallaStrada(unittest.TestCase):
    """Le tre classi di rete di infra-TAK, riconosciute dai primi salti verso internet."""

    def test_un_router_solo_poi_internet(self):
        c = collegamento.classe_della_rete("8.8.4.4", ["192.168.1.1", "8.8.8.8"])
        self.assertEqual((c["classe"], c["operatore"], c["doppio_router"], c["muta"]), ("A", False, False, False))

    def test_due_router_privati_di_fila(self):
        c = collegamento.classe_della_rete("8.8.4.4", ["192.168.1.1", "10.0.0.1", "8.8.8.8"])
        self.assertEqual((c["classe"], c["doppio_router"]), ("B", True))
        self.assertIn("192.168.1.1 → 10.0.0.1", c["perche"])

    def test_un_salto_nella_rete_di_un_operatore(self):
        c = collegamento.classe_della_rete("8.8.4.4", ["192.168.1.1", "100.64.0.1", "8.8.8.8"])
        self.assertEqual((c["classe"], c["operatore"], c["doppio_router"]), ("C", True, False))
        self.assertIn("100.64.0.1", c["perche"])

    def test_i_privati_dopo_il_primo_pubblico_non_contano(self):
        # dentro la rete di un fornitore, dopo un salto pubblico, ci sono spesso indirizzi privati: non e' doppio router
        c = collegamento.classe_della_rete("8.8.4.4", ["192.168.1.1", "8.8.8.8", "10.5.5.5", "10.6.6.6"])
        self.assertEqual(c["classe"], "A")

    def test_una_strada_tutta_muta_e_un_indirizzo_pubblico_da_prendere_con_riserva(self):
        c = collegamento.classe_della_rete("8.8.4.4", ["192.168.1.1", "", "", "8.8.8.8"])
        self.assertEqual((c["classe"], c["muta"]), ("A", True))
        g = collegamento.giudica(fatti(indirizzi=["192.168.1.20"], router="192.168.1.1", centro_dati=False, fuori="8.8.4.4",
                                       nomi={n: ["8.8.4.4"] for n in NOMI}, salti=["192.168.1.1", "", "", "8.8.8.8"]))
        self.assertIn("nessun passaggio verso internet risponde", "\n".join(g["breve"]))

    def test_due_router_nel_giudizio(self):
        g = collegamento.giudica(fatti(indirizzi=["192.168.1.20"], router="192.168.1.1", centro_dati=False, fuori="8.8.4.4",
                                       nomi={n: ["8.8.4.4"] for n in NOMI}, salti=["192.168.1.1", "10.0.0.1", "8.8.8.8"]))
        self.assertEqual((g["rete"], g["classe"], g["consiglio"]), ("doppio", "B", "bridge-o-relay"))
        self.assertIn("in bridge", "\n".join(g["breve"]))
        self.assertIn("primi salti verso internet: 192.168.1.1 (privato) → 10.0.0.1 (privato) → 8.8.8.8 (pubblico)",
                      "\n".join(g["righe"]))

    def test_senza_salti_non_si_inventa_niente(self):
        self.assertEqual(collegamento.classe_della_rete("8.8.4.4", None)["classe"], "A")
        self.assertEqual(collegamento.classe_della_rete("", [])["classe"], "")


class Stun(unittest.TestCase):
    """Il server STUN finto risponde come uno vero: con l'indirizzo mascherato (quello di oggi) o in chiaro (vecchio)."""

    def servi(self, mascherato=True, rovina=False):
        presa = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        presa.bind(("127.0.0.1", 0))
        presa.settimeout(5)
        self.addCleanup(presa.close)

        def rispondi():
            try:
                dati, chi = presa.recvfrom(2048)
            except OSError:
                return
            biscotto, numero = dati[4:8], (b"x" * 12 if rovina else dati[8:20])
            ip = socket.inet_aton("198.51.100.23")
            if mascherato:
                valore = b"\x00\x01" + struct.pack("!H", 4242 ^ 0x2112) + bytes(a ^ b for a, b in zip(ip, biscotto))
                attributo = struct.pack("!HH", 0x0020, 8) + valore
            else:
                attributo = struct.pack("!HH", 0x0001, 8) + b"\x00\x01" + struct.pack("!H", 4242) + ip
            # prima un attributo che non interessa, lungo 5: mette alla prova il salto ai multipli di quattro
            altro = struct.pack("!HH", 0x8022, 5) + b"takit" + b"\x00" * 3
            corpo = altro + attributo
            presa.sendto(struct.pack("!HH", 0x0101, len(corpo)) + biscotto + numero + corpo, chi)
        threading.Thread(target=rispondi, daemon=True).start()
        return presa.getsockname()[1]

    def test_l_indirizzo_mascherato(self):
        self.assertEqual(collegamento.stun("127.0.0.1", self.servi()), "198.51.100.23")

    def test_l_indirizzo_in_chiaro_dei_server_vecchi(self):
        self.assertEqual(collegamento.stun("127.0.0.1", self.servi(mascherato=False)), "198.51.100.23")

    def test_una_risposta_che_non_e_la_nostra_non_vale(self):
        self.assertEqual(collegamento.stun("127.0.0.1", self.servi(rovina=True)), "")

    def test_nessuno_risponde(self):
        presa = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        presa.bind(("127.0.0.1", 0))
        self.addCleanup(presa.close)
        self.assertEqual(collegamento.stun("127.0.0.1", presa.getsockname()[1], attesa=0.3), "")


class IlRelay(unittest.TestCase):
    def test_il_giudizio_con_un_relay_guarda_il_tunnel_e_i_nomi_verso_il_relay(self):
        base = dict(indirizzi=["192.168.1.20"], router="192.168.1.1", centro_dati=False, fuori="8.8.4.4", relay="9.9.9.9")
        g = collegamento.giudica(fatti(nomi={n: ["9.9.9.9"] for n in NOMI}, tunnel={"vivo": True, "eta": 12, "perche": ""}, **base))
        self.assertTrue(g["raggiungibile"])
        self.assertIn("attraverso il relay 9.9.9.9", g["breve"][0])
        self.assertEqual(len(g["breve"]), 1)                           # con il relay le porte si provano: nessuna riserva
        g = collegamento.giudica(fatti(nomi={n: ["8.8.4.4"] for n in NOMI}, tunnel={"vivo": True, "eta": 12, "perche": ""}, **base))
        self.assertEqual((g["raggiungibile"], g["consiglio"]), (False, "nomi"))
        self.assertIn("devono portare tutti al relay (9.9.9.9)", g["breve"][0])
        g = collegamento.giudica(fatti(nomi={n: ["9.9.9.9"] for n in NOMI},
                                       tunnel={"vivo": False, "eta": 900, "perche": "nessuno scambio con il relay da 900 secondi"}, **base))
        self.assertFalse(g["raggiungibile"])
        self.assertTrue(g["breve"][0].startswith("ERRORE: questa macchina è collegata al relay 9.9.9.9, ma il tunnel è fermo"))

    def test_il_file_del_tunnel(self):
        testo = collegamento.testo_del_tunnel("PRIVATA", "PUBBLICA-DEL-RELAY", "9.9.9.9", 51820)
        for riga in ("Address = 172.31.99.2/24", "MTU = 1280", "PrivateKey = PRIVATA", "PublicKey = PUBBLICA-DEL-RELAY",
                     "Endpoint = 9.9.9.9:51820", "AllowedIPs = 172.31.99.1/32", "PersistentKeepalive = 25"):
            self.assertIn(riga + "\n", testo)
        self.assertNotIn("0.0.0.0/0", testo)                           # il tunnel non porta via il resto del traffico

    def test_la_prova_delle_porte(self):
        porte = {80: "Ingresso", 443: "Ingresso", 8089: "TAK Server", 8446: "TAK Server"}
        ascolta = lambda p: p != 8446                                   # noqa: E731
        con_relay = collegamento.prova_le_porte(porte, "9.9.9.9", "lab.esempio.org",
                                                prova=lambda dove, p: (p != 8089, 7), ascolta=ascolta)
        self.assertEqual((con_relay["verdi"], con_relay["rossi"], con_relay["incerte"], con_relay["vuote"]),
                         ([80, 443], [8089], [], [8446]))
        testo = "\n".join(con_relay["righe"])
        self.assertIn("✔ 443   Ingresso: raggiunta passando dal relay (7 ms)", testo)
        self.assertIn("✖ 8089  TAK Server: in ascolto qui, ma non raggiungibile attraverso il relay", testo)
        self.assertIn("· 8446  TAK Server: su questa macchina nessuno ascolta", testo)
        # senza relay un collegamento fallito non prova niente: mai rosso
        senza = collegamento.prova_le_porte(porte, "", "lab.esempio.org", prova=lambda dove, p: (False, 0), ascolta=ascolta)
        self.assertEqual((senza["rossi"], senza["incerte"]), ([], [80, 443, 8089]))

    def test_la_voce_dell_impianto(self):
        import impianto as lib
        self.assertTrue(lib.collegamento_buono({"relay": "9.9.9.9", "utente": "ubuntu", "porta": 51820, "dal": 1}))
        for guasta in ({"relay": "relay.example.org", "utente": "ubuntu", "porta": 51820},
                       {"relay": "9.9.9.9", "utente": "ubuntu; rm -rf /", "porta": 51820},
                       {"relay": "9.9.9.9", "utente": "ubuntu", "porta": 22},
                       {"relay": "2001:db8::1", "utente": "ubuntu", "porta": 443}, "9.9.9.9", {}):
            self.assertFalse(lib.collegamento_buono(guasta), guasta)

    def test_collega_rifiuta_quello_che_non_e_un_indirizzo_un_utente_o_una_porta(self):
        with tempfile.TemporaryDirectory() as dove:
            imp = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
                   "lavoro": dove, "segreti": os.path.join(dove, "s"), "dati": dove, "motore": dove, "accesso": dove}
            with open(os.path.join(dove, "impianto.json"), "w") as f:
                json.dump(imp, f)
            for righe, atteso in (("relay.example.org\nubuntu\n51820\n", "quattro numeri"),
                                  ("9.9.9.9\nUbuntu Uno\n51820\n", "una sola parola"),
                                  ("9.9.9.9\nubuntu\n8089\n", "51820")):
                r = subprocess.run([sys.executable, os.path.join(RADICE, "strumenti", "collegamento.py"), "collega",
                                    "--impianto", os.path.join(dove, "impianto.json")], input=righe, capture_output=True,
                                   text=True, env=dict(os.environ, TAKIT_SSH="/bin/false", TAKIT_SSH_KEYGEN="/bin/false"))
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn(atteso, r.stdout)
            self.assertFalse(os.path.exists(os.path.join(dove, "collegamento")))        # niente chiave prima dei controlli

    def impianto_con_relay(self, dove, **voce):
        imp = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
               "lavoro": dove, "segreti": os.path.join(dove, "s"), "dati": dove, "motore": dove, "accesso": dove}
        if voce:
            imp["collegamento"] = dict({"relay": "9.9.9.9", "utente": "ubuntu", "porta": 51820}, **voce)
        file = os.path.join(dove, "impianto.json")
        with open(file, "w") as f:
            json.dump(imp, f)
        return file

    def test_il_relay_va_aggiornato_quando_cambiano_le_porte_o_lo_script(self):
        import impianto as lib
        with tempfile.TemporaryDirectory() as dove:
            imp = lib.leggi_impianto(self.impianto_con_relay(dove))
            self.assertEqual(collegamento.da_aggiornare(imp), "")                     # senza relay non c'e' niente da fare
            giusto = collegamento.com_e_il_relay(imp)
            imp = lib.leggi_impianto(self.impianto_con_relay(dove, **giusto))
            self.assertEqual(collegamento.da_aggiornare(imp), "")
            imp = lib.leggi_impianto(self.impianto_con_relay(dove, porte=[80], script=giusto["script"]))
            self.assertIn("porte nuove da girare: 443", collegamento.da_aggiornare(imp))
            imp = lib.leggi_impianto(self.impianto_con_relay(dove, porte=giusto["porte"] + [9999], script=giusto["script"]))
            self.assertEqual(collegamento.da_aggiornare(imp), "porte che non servono più: 9999")
            imp = lib.leggi_impianto(self.impianto_con_relay(dove, porte=giusto["porte"], script="vecchio"))
            self.assertIn("lo script del relay è cambiato", collegamento.da_aggiornare(imp))
            # un relay collegato da una versione che non annotava niente: va aggiornato una volta
            imp = lib.leggi_impianto(self.impianto_con_relay(dove, dal=1))
            self.assertIn("porte nuove da girare", collegamento.da_aggiornare(imp))

    def lancia(self, comando, file, ambiente=None):
        return subprocess.run([sys.executable, os.path.join(RADICE, "strumenti", "collegamento.py"), comando,
                               "--impianto", file], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              env=dict(os.environ, **(ambiente or {})))

    def test_aggiorna_non_fa_niente_se_il_relay_e_a_posto_e_non_tocca_le_chiavi(self):
        import impianto as lib
        with tempfile.TemporaryDirectory() as dove:
            file = self.impianto_con_relay(dove)
            r = self.lancia("aggiorna", file)
            self.assertEqual(r.returncode, 0)
            self.assertIn("Nessun relay collegato", r.stdout)
            giusto = collegamento.com_e_il_relay(lib.leggi_impianto(file))
            file = self.impianto_con_relay(dove, **giusto)
            # un "ssh" che fallisce sempre: se venisse chiamato, il comando uscirebbe con un errore
            r = self.lancia("aggiorna", file, {"TAKIT_SSH": "/bin/false"})
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn("è già aggiornato", r.stdout)
            # il relay non risponde: lo dice, e l'impianto resta com'era (al prossimo giro riprova)
            file = self.impianto_con_relay(dove, porte=[80], script=giusto["script"])
            prima = leggi(file)
            r = self.lancia("aggiorna", file, {"TAKIT_SSH": "/bin/false"})
            self.assertEqual(r.returncode, 1)
            self.assertIn("aggiornamento del relay 9.9.9.9 non riuscito", r.stdout)
            self.assertEqual(leggi(file), prima)

    def test_aggiorna_con_un_relay_che_risponde_annota_le_porte_nuove(self):
        with tempfile.TemporaryDirectory() as dove:
            file = self.impianto_con_relay(dove, porte=[80], script="vecchio")
            finto = os.path.join(dove, "ssh-finto")
            with open(finto, "w") as f:
                # scrive su un file quello che gli arriva (comando e script) e risponde come relay.sh
                f.write('#!/bin/bash\necho "$@" > "%s/comando"; cat > "%s/script"\n'
                        'echo "CHIAVE_DEL_RELAY=%s"\n' % (dove, dove, "A" * 43 + "="))
            os.chmod(finto, 0o755)
            vivo = os.path.join(dove, "wg-finto")           # un tunnel che ha appena parlato con il relay
            with open(vivo, "w") as f:
                f.write('#!/bin/bash\necho "chiave-del-relay $(date +%s)"\n')
            os.chmod(vivo, 0o755)
            # il relay prende le regole ma il tunnel tace: non si dice "aggiornato"
            r = self.lancia("aggiorna", file, {"TAKIT_SSH": finto, "TAKIT_WG": "/bin/false", "TAKIT_PING": "/bin/false",
                                               "TAKIT_ATTESA_TUNNEL": "1"})
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("ha ricevuto le nuove regole, ma il tunnel non risponde", r.stdout)
            with open(file, "w") as f:                       # da capo, con il relay da aggiornare
                json.dump(dict(json.loads(leggi(self.impianto_con_relay(dove, porte=[80], script="vecchio")))), f)
            r = self.lancia("aggiorna", file, {"TAKIT_SSH": finto, "TAKIT_WG": vivo, "TAKIT_PING": "/bin/true"})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("aggiornato: ora inoltra le porte 80, 443", r.stdout)
            comando = leggi(os.path.join(dove, "comando"))
            self.assertIn("ubuntu@9.9.9.9 sudo -n env RELAY_PORTA=51820 RELAY_TCP='80 443' bash -s -- prepara", comando)
            self.assertIn("Adattato da infra-TAK", leggi(os.path.join(dove, "script")))   # lo script arriva da qui
            with open(file) as f:
                voce = json.load(f)["collegamento"]
            self.assertEqual(voce["porte"], [80, 443])
            self.assertEqual((voce["relay"], voce["utente"], voce["porta"]), ("9.9.9.9", "ubuntu", 51820))
            self.assertEqual(len(voce["script"]), 16)

    def test_il_motore_avvisa_il_relay_dopo_installazione_e_disinstallazione(self):
        with open(os.path.join(RADICE, "strumenti", "motore.py"), encoding="utf-8") as f:
            testo = f.read()
        self.assertEqual(testo.count("        avvisa_il_relay(imp)\n        print(\"\\n== In breve\")"), 2)

    def test_lo_script_del_relay(self):
        file = os.path.join(RADICE, "moduli", "collegamento", "relay", "relay.sh")
        self.assertEqual(subprocess.run(["bash", "-n", file]).returncode, 0)
        with open(file, encoding="utf-8") as f:
            testo = f.read()
        for pezzo in ("MTU = 1280", "RETE_MACCHINA=172.31.99.2", 'la porta 22 e\' quella di accesso al relay',
                      '! -i "$SCHEDA" -p tcp --dport "$p" -j DNAT', "Adattato da infra-TAK", "AGPL-3.0-or-later",
                      'iptables -t "$tabella" -F "$CATENA"'):
            self.assertIn(pezzo, testo)

    def test_le_porte_vengono_dalle_schede_e_la_22_non_c_e_mai(self):
        with tempfile.TemporaryDirectory() as dove:
            imp = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
                   "lavoro": dove, "segreti": os.path.join(dove, "s"), "dati": dove, "motore": dove, "accesso": dove}
            with open(os.path.join(dove, "impianto.json"), "w") as f:
                json.dump(imp, f)
            import impianto as lib
            porte = collegamento.porte_dello_stack(lib.leggi_impianto(os.path.join(dove, "impianto.json")))
        self.assertIn(80, porte)
        self.assertIn(443, porte)
        self.assertNotIn(22, porte)


class INomiPrimaDiInstallare(unittest.TestCase):
    """(2.10.0) installa.sh si ferma qui finche' i nomi del dominio non portano a questo server."""

    def nomi(self, chiedi, fuori="203.0.113.10"):
        testo = io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = collegamento.cmd_nomi("tak.esempio.org", chiedi=chiedi, esce=lambda: (fuori, True))
        return codice, testo.getvalue()

    def test_tutti_giusti(self):
        self.assertEqual(self.nomi(lambda n: ["203.0.113.10"])[0], 0)

    def test_sbagliati_o_assenti_dice_che_cosa_scrivere(self):
        codice, testo = self.nomi(lambda n: ["198.51.100.7"] if n.startswith("admin") else [])
        self.assertEqual(codice, 1)
        self.assertIn("✖ admin.tak.esempio.org: porta a 198.51.100.7", testo)
        self.assertIn("✖ takserver.tak.esempio.org: non esiste", testo)
        self.assertIn("      *.tak.esempio.org\n", testo)

    def test_se_non_si_puo_sapere_non_dice_che_va_bene(self):
        self.assertEqual(self.nomi(lambda n: None)[0], 3)
        self.assertEqual(self.nomi(lambda n: [], fuori="")[0], 3)


class IlComando(unittest.TestCase):
    def test_stampa_dettagli_e_in_breve_e_non_fallisce_mai_per_quello_che_vede(self):
        with tempfile.TemporaryDirectory() as dove:
            imp = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
                   "lavoro": dove, "segreti": os.path.join(dove, "s"), "dati": dove, "motore": dove, "accesso": dove}
            with open(os.path.join(dove, "impianto.json"), "w") as f:
                json.dump(imp, f)
            with open(os.path.join(dove, "fatti.json"), "w") as f:
                json.dump(fatti(indirizzi=["192.168.1.20"], centro_dati=False), f)
            r = subprocess.run([sys.executable, os.path.join(RADICE, "strumenti", "collegamento.py"), "guarda",
                                "--impianto", os.path.join(dove, "impianto.json")], capture_output=True, text=True,
                               env=dict(os.environ, TAKIT_FATTI_DI_PROVA=os.path.join(dove, "fatti.json")))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(r.stdout.startswith("== Collegamento a internet\n"))
        self.assertIn("\n== In breve\n! Questa macchina è dietro un router", r.stdout)

    def test_il_pulsante_della_pagina_sistema(self):
        with open(os.path.join(RADICE, "moduli", "sistema", "modulo.json"), encoding="utf-8") as f:
            azioni = {a["id"]: a for a in json.load(f)["azioni"]}
        self.assertEqual(azioni["collegamento"]["file"], "azioni/collegamento.sh")
        with open(os.path.join(RADICE, "moduli", "sistema", "azioni", "collegamento.sh"), encoding="utf-8") as f:
            self.assertIn('strumenti/collegamento.py" guarda --impianto "$TAKIT_IMPIANTO"', f.read())


if __name__ == "__main__":
    unittest.main()
