"""I controlli del server (vigilanza.py), gli avvisi e la loro pausa, i rimedi nuovi della guardia, i controlli
in piu' del TAK Server. Le regole vengono dal "Guard Dog" di infra-TAK: qui si prova quello che ne fa lo stack."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402
import salute  # noqa: E402
import takit_console as c  # noqa: E402
import vigilanza as v  # noqa: E402
from impianto import leggi_impianto, leggi_json  # noqa: E402
from prova_guardia import Banco, scrivi  # noqa: E402

GB = 10 ** 9


class Finte(v.Sonde):
    """Un server finto: ogni prova cambia solo quello che le serve."""

    def __init__(self):
        self.pieno, self.posti, self.usati, self.liberi = 40, 10, 30 * GB, 45 * GB
        self.mem = {"MemTotal": 8000000, "MemAvailable": 5000000, "SwapTotal": 4000000, "SwapFree": 4000000}
        self.quanti_uccisi, self.id_avvio, self.acceso, self.in_rete = 0, "avvio-1", 500000, True
        self.ora_giusta, self.ms, self.lista, self.diario = True, 1.2, [], ""
        self.ssh = {"passwordauthentication": "no", "permitrootlogin": "prohibit-password", "port": "22"}
        self.da_soli, self.in_attesa, self.modi, self.porte = True, 0, {}, {22, 80, 443}
        self.fail2ban = None
        self.amministrano = [("akadmin", True), ("andrea", True)]
        self.invii, self.dal_login, self.dal_server = [], True, True

    def invii_del_login(self, docker, secondi):
        self.chiesti = secondi
        return self.invii

    def nome_dal_login(self, docker, nome):
        return self.dal_login

    def nome_dal_server(self, nome):
        return self.dal_server

    def amministratori_del_login(self, segreti):
        return self.amministrano

    def accesso_ssh(self):
        return self.ssh

    def blocco_ssh(self):
        return self.fail2ban

    def aggiornamenti_di_sicurezza(self):
        return self.da_soli, self.in_attesa

    def permessi(self, percorso):
        return self.modi.get(percorso, 0o600)

    def porte_in_ascolto(self):
        return self.porte

    def spazio(self, percorso):
        return {"dove": 1, "usati": self.usati, "liberi": self.liberi, "posti": self.posti, "pieno": self.pieno}

    def memoria(self):
        return dict(self.mem)

    def uccisi(self):
        return self.quanti_uccisi

    def avvio(self):
        return self.id_avvio

    def acceso_da(self):
        return self.acceso

    def collega(self, indirizzo, porta):
        return self.in_rete

    def orologio(self):
        return self.ora_giusta

    def lentezza(self, cartella):
        return self.ms

    def contenitori(self, docker):
        return self.lista

    def diario_di_prima(self):
        return self.diario


class Imp:
    dati, lavoro, docker, segreti, file = "/dati", "/lavoro", "docker", "/etc/segreti.env", "/etc/impianto.json"
    posta = {"server": "smtp.esempio.org", "porta": 587, "sicurezza": "starttls", "mittente": "a@esempio.org",
             "destinatari": ["b@esempio.org"]}


def contenitore(nome, stato="running", salute_="healthy", riavvii=0, riparte="unless-stopped", senza_memoria=False):
    return {"nome": nome, "stato": stato, "salute": salute_, "riavvii": riavvii, "riparte": riparte, "senza_memoria": senza_memoria}


class Controlli(unittest.TestCase):
    def setUp(self):
        self.s, self.mem, self.ora = Finte(), {}, 1_800_000_000

    def giro(self, dopo=300, accesi=("nucleo-tak", "identita")):
        self.ora += dopo
        fatti, self.mem = v.controlli(Imp, self.mem, self.ora, set(accesi), self.s, {8089})
        json.dumps(self.mem)                         # quello che si ricorda deve poter stare in un file
        return {x["id"]: x for x in fatti}

    def test_chi_amministra_senza_il_codice_si_dice_dopo_un_giorno(self):
        """(9/12/2026) Chi amministra e non ha ancora configurato il codice ha solo la password, ed e' escluso dal limite
        alle password sbagliate. Il login glielo fa configurare al primo accesso: un giorno di tempo, poi e' un avviso."""
        c = self.giro()["codice"]
        self.assertEqual((c["tipo"], c["gruppo"], c["testo"]), ("ok", "sicurezza", "Tutti gli amministratori hanno il codice (2 su 2)."))
        self.s.amministrano = [("akadmin", False), ("andrea", True)]
        c = self.giro()["codice"]
        self.assertEqual(c["tipo"], "ok")                                        # appena installato: non e' ancora un avviso
        self.assertIn("Codice non ancora configurato: akadmin.", c["testo"])
        self.assertEqual(self.giro(23 * 3600)["codice"]["tipo"], "ok")
        c = self.giro(3600)["codice"]
        self.assertEqual(c["tipo"], "avviso")
        self.assertIn("Amministratore senza codice dal telefono da 24 ore: akadmin.", c["testo"])
        self.assertIn("i tentativi non hanno limite", c["testo"])
        self.assertIn("da 3 giorni: akadmin", self.giro(2 * 86400)["codice"]["testo"])
        # configurato: torna a posto, e il conto dei giorni riparte da capo
        self.s.amministrano = [("akadmin", True), ("andrea", True)]
        self.assertEqual(self.giro()["codice"]["tipo"], "ok")
        self.assertNotIn("senza_codice_da", self.mem)
        # il login che non risponde non e' un avviso; senza il login dello stack non c'e' niente da guardare
        self.s.amministrano = None
        self.assertEqual(self.giro()["codice"]["tipo"], "ignoto")
        self.s.amministrano = [("akadmin", False)]
        c = self.giro(accesi=("nucleo-tak",))["codice"]
        self.assertEqual((c["tipo"], c["testo"]), ("ok", "Il login dello stack non è attivo: nessun controllo da eseguire."))

    def test_le_email_del_login_che_non_partono_si_dicono(self):
        """(23/12/2026) Il login non trovava il fornitore di posta e nessuno lo sapeva: la Posta di servizio era a posto."""
        c = self.giro()["email-login"]
        self.assertEqual((c["tipo"], c["testo"]), ("ok", "Il login trova il fornitore di posta; nessun invio non riuscito in attesa."))
        # un tentativo solo non e' un guasto: il login lo ripete dopo mezzo minuto
        self.s.invii = [("2026-12-23T10:54:46", "uno", "gaierror")]
        self.assertEqual(self.giro()["email-login"]["tipo"], "ok")
        # la stessa riga riletta al giro dopo (le finestre si sovrappongono) non conta due volte
        self.assertEqual(self.giro()["email-login"]["tipo"], "ok")
        self.s.invii = self.s.invii + [("2026-12-23T10:55:46", "uno", "gaierror")]
        c = self.giro()["email-login"]
        self.assertEqual(c["tipo"], "errore")
        self.assertIn("non è riuscito a inviare un'email", c["testo"])
        self.assertIn("errore: gaierror", c["testo"])
        # resta scritto finche' un'email non parte, poi torna a posto
        self.s.invii = []
        self.assertEqual(self.giro()["email-login"]["tipo"], "errore")
        self.s.invii = [("2026-12-23T11:58:00", "due", "")]
        self.assertEqual(self.giro()["email-login"]["tipo"], "ok")
        # abbandonato e nessun altro invio: dopo un giorno non si ripete piu'
        self.s.invii = [("2026-12-24T10:00:00", "tre", "timeout"), ("2026-12-24T10:01:00", "tre", "timeout")]
        self.assertEqual(self.giro()["email-login"]["tipo"], "errore")
        self.s.invii = []
        self.assertEqual(self.giro(86400)["email-login"]["tipo"], "ok")

    def test_il_fornitore_di_posta_che_il_login_non_trova(self):
        self.s.dal_login = False
        self.assertEqual(self.giro()["email-login"]["tipo"], "ok")            # una volta sola: si aspetta
        c = self.giro()["email-login"]
        self.assertEqual(c["tipo"], "errore")
        self.assertIn("non trova l'indirizzo del fornitore di posta (smtp.esempio.org). Il server invece lo trova", c["testo"])
        self.s.dal_server = False
        self.assertIn("Non lo trova nemmeno il server", self.giro()["email-login"]["testo"])
        self.s.dal_login = True
        self.assertEqual(self.giro()["email-login"]["tipo"], "ok")
        # il login spento o che riparte: non si sa, e non parte nessun avviso; poi si rilegge anche il tempo perso
        self.s.dal_login = self.s.invii = None
        self.assertEqual(self.giro()["email-login"]["tipo"], "ignoto")
        self.giro(3600)
        self.assertGreater(self.s.chiesti, 3600)
        self.assertEqual(self.giro(accesi=("nucleo-tak",))["email-login"]["testo"],
                         "Il login non invia email: nessun controllo da eseguire.")

    def test_gli_invii_letti_dal_registro_del_login(self):
        riga = lambda **k: json.dumps({"event": "Task finished", "task_id": "a", "timestamp": "2026-12-23T10:00:00",     # noqa: E731
                                       "task_name": "authentik.stages.email.tasks.send_mail", **k})
        testo = "\n".join([riga(exc="gaierror(-5, 'No address associated with hostname')"), riga(exc=None, task_id="b"),
                           riga(task_id="c"), riga(task_name="authentik.events.tasks.altro", exc="ValueError()"),
                           '{"event": "Failed to process message authentik.stages.email.tasks.send_mail Task finished"}',
                           "Task finished stages.email.tasks.send_mail {rotta"])
        self.assertEqual(v.invii_nel_registro(testo), [("2026-12-23T10:00:00", "a", "gaierror"), ("2026-12-23T10:00:00", "b", ""),
                                                       ("2026-12-23T10:00:00", "c", "")])

    def test_il_codice_lasciato_spento_dopo_un_guasto_si_dice(self):
        class Spento(Imp):
            secondo_fattore = False
        giro = lambda dopo=300: v.controlli(Spento, self.mem, self.ora + dopo, {"identita"}, self.s, set())   # noqa: E731
        fatti, self.mem = giro()
        c = {x["id"]: x for x in fatti}["codice"]
        self.assertEqual(c["tipo"], "ok")                                        # spento adesso, per un guasto: lo si sa
        self.assertIn("Il codice per gli amministratori è disattivato", c["testo"])
        self.s.amministrano = [("akadmin", False), ("andrea", True)]
        fatti, self.mem = giro(25 * 3600)
        c = {x["id"]: x for x in fatti}["codice"]
        self.assertEqual(c["tipo"], "avviso")
        self.assertIn("akadmin accede con la sola password. Risolto il guasto, va riattivato. Situazione invariata da 24 ore.", c["testo"])

    def test_chi_amministra_lo_dice_il_login_con_la_chiave_della_gestione(self):
        """La domanda vera, contro un login finto: le persone attive del gruppo di chi amministra, e i loro codici confermati."""
        import http.server
        import tempfile
        import threading
        viste = []

        class Login(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                viste.append((self.path, self.headers.get("Authorization")))
                if self.path.startswith("/api/v3/core/users/"):
                    corpo = {"results": [{"pk": 1, "username": "akadmin", "type": "internal"},
                                         {"pk": 2, "username": "andrea", "type": "internal"},
                                         {"pk": 3, "username": "adm_takit-gestione", "type": "service_account"}]}
                elif self.path.endswith("user=1"):
                    corpo = [{"pk": "5", "type": "authentik_stages_authenticator_totp.totpdevice", "confirmed": True}]
                else:
                    corpo = [{"pk": "6", "type": "authentik_stages_authenticator_totp.totpdevice", "confirmed": False}]
                dati = json.dumps(corpo).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(dati)))
                self.end_headers()
                self.wfile.write(dati)

            def log_message(self, *a):
                pass
        servente = http.server.HTTPServer(("127.0.0.1", 0), Login)
        threading.Thread(target=servente.serve_forever, daemon=True).start()
        self.addCleanup(servente.server_close)
        self.addCleanup(servente.shutdown)
        with tempfile.TemporaryDirectory() as dove:
            segreti = os.path.join(dove, "segreti.env")
            with open(segreti, "w") as f:
                f.write("ALTRO=x\nIDENTITA_TOKEN_GESTIONE=chiave-della-gestione\n")
            prima = os.environ.get("TAKIT_LOGIN_QUI")
            os.environ["TAKIT_LOGIN_QUI"] = f"http://127.0.0.1:{servente.server_address[1]}"
            try:
                # un codice cominciato e non confermato non conta; l'account di servizio non e' una persona
                self.assertEqual(v.Sonde().amministratori_del_login(segreti), [("akadmin", True), ("andrea", False)])
                self.assertEqual(viste[0], ("/api/v3/core/users/?groups_by_name=authentik+Admins&is_active=true&page_size=200",
                                            "Bearer chiave-della-gestione"))
                self.assertEqual(len(viste), 3)                                  # per l'account di servizio non si chiede
                # senza la chiave, o con il login spento, non si sa: non si inventa
                self.assertIsNone(v.Sonde().amministratori_del_login(os.path.join(dove, "manca")))
                os.environ["TAKIT_LOGIN_QUI"] = "http://127.0.0.1:9"
                self.assertIsNone(v.Sonde().amministratori_del_login(segreti))
            finally:
                if prima is None:
                    del os.environ["TAKIT_LOGIN_QUI"]
                else:
                    os.environ["TAKIT_LOGIN_QUI"] = prima

    def test_a_posto_dice_tutto_a_posto_e_fa_tutti_i_controlli(self):
        fatti = self.giro()
        self.assertEqual(list(fatti), ["disco", "memoria", "uccisi", "rete", "contenitori", "riavvio", "orologio", "lentezza",
                                       "accesso", "aggiornamenti", "segreti", "porte", "codice", "email-login"])
        self.assertEqual([x["id"] for x in fatti.values() if x.get("gruppo") == "sicurezza"],
                         ["accesso", "aggiornamenti", "segreti", "porte", "codice"])
        self.assertEqual({x["tipo"] for x in fatti.values()}, {"ok"})
        self.assertIn("liberi 45,0 GB", fatti["disco"]["testo"])           # le sigle restano maiuscole

    def test_il_disco_avvisa_a_80_e_a_90_e_dice_il_rimedio(self):
        self.s.pieno = 79
        self.assertEqual(self.giro()["disco"]["tipo"], "ok")
        self.s.pieno = 80
        d = self.giro()["disco"]
        self.assertEqual((d["tipo"], d["rimedio"]), ("avviso", "libera-spazio"))
        self.s.pieno = 90
        self.assertEqual(self.giro()["disco"]["tipo"], "errore")
        self.s.pieno, self.s.posti = 30, 95               # spazio libero ma posti per i file finiti: e' pieno lo stesso
        d = self.giro()["disco"]
        self.assertEqual(d["tipo"], "avviso")
        self.assertIn("95% dei posti per i file", d["testo"])

    def test_il_disco_dice_tra_quanto_si_riempie(self):
        self.s.usati, self.s.liberi = 30 * GB, 20 * GB
        self.giro()
        for _ in range(48):                               # due giorni, cinque GB al giorno
            self.s.usati += GB * 5 // 24
            self.s.liberi -= GB * 5 // 24
            d = self.giro(3600)["disco"]
        self.assertEqual(d["tipo"], "avviso")
        self.assertIn("al ritmo degli ultimi 2 giorni si riempie tra 2 giorni", d["testo"])
        self.assertLessEqual(len(self.mem["disco"]["1"]), v.STORIA_DISCO)

    def test_la_memoria_avvisa_solo_se_la_stretta_dura(self):
        self.s.mem.update(SwapFree=200000, MemAvailable=300000)          # scambio al 95%, poca memoria libera
        self.assertEqual(self.giro()["memoria"]["tipo"], "ok")           # una volta sola: puo' essere un attimo
        m = self.giro()["memoria"]
        self.assertEqual(m["tipo"], "avviso")
        self.assertIn("memoria di scambio usata al 95%", m["testo"])
        self.s.mem.update(MemAvailable=6000000)       # scambio ancora pieno ma memoria libera: non e' una stretta
        self.assertEqual(self.giro()["memoria"]["tipo"], "ok")
        self.s.mem.update(SwapTotal=0, SwapFree=0, MemAvailable=300000)  # senza scambio conta la memoria sola
        self.giro()
        self.assertEqual(self.giro()["memoria"]["tipo"], "avviso")

    def test_un_processo_fermato_per_mancanza_di_memoria_e_un_fatto_che_resta_un_giorno(self):
        self.giro()
        self.s.quanti_uccisi = 2
        self.s.lista = [contenitore("takit-nucleo-tak-server-1", senza_memoria=True)]
        u = self.giro()["uccisi"]
        self.assertEqual((u["tipo"], u["evento"]), ("errore", self.ora))
        self.assertIn("ha fermato 2 processi", u["testo"])
        self.assertIn("takit-nucleo-tak-server-1", u["testo"])
        dopo = self.giro()["uccisi"]
        self.assertEqual((dopo["tipo"], dopo["evento"]), ("avviso", u["evento"]))      # non e' un fatto nuovo
        self.assertEqual(self.giro(25 * 3600)["uccisi"]["tipo"], "ok")
        self.s.id_avvio, self.s.quanti_uccisi = "avvio-2", 0            # dopo un riavvio il conto riparte: niente fatti finti
        self.assertEqual(self.giro()["uccisi"]["tipo"], "ok")

    def test_la_rete_e_caduta_dopo_tre_controlli_di_fila(self):
        self.s.in_rete = False
        self.assertEqual([self.giro()["rete"]["tipo"] for _ in range(3)], ["ok", "ok", "errore"])
        self.s.in_rete = True
        self.assertEqual(self.giro()["rete"]["tipo"], "ok")

    def test_i_contenitori_fermi_dietro_a_un_modulo_acceso_si_vedono(self):
        self.s.lista = [contenitore("takit-nucleo-tak-server-1"), contenitore("takit-nucleo-tak-db-1"),
                        contenitore("takit-portale-lavoratore-1", stato="exited"),            # modulo spento apposta
                        contenitore("takit-identita-prepara-1", stato="exited", riparte="no")]  # fa una cosa e finisce
        k = self.giro()["contenitori"]
        self.assertEqual((k["tipo"], k["testo"]), ("ok", "Tutti i 2 contenitori sono accesi e funzionanti."))
        self.s.lista[1] = contenitore("takit-nucleo-tak-db-1", stato="exited", senza_memoria=True)
        k = self.giro()["contenitori"]
        self.assertEqual(k["tipo"], "errore")
        self.assertIn("takit-nucleo-tak-db-1 è fermo (exited), fermato per mancanza di memoria", k["testo"])
        self.s.lista[1] = contenitore("takit-nucleo-tak-db-1", salute_="unhealthy")
        self.assertIn("il suo controllo interno segnala un malfunzionamento", self.giro()["contenitori"]["testo"])
        self.s.lista[1] = contenitore("takit-nucleo-tak-db-1", riavvii=1)
        self.assertEqual(self.giro()["contenitori"]["tipo"], "ok")
        self.s.lista[1] = contenitore("takit-nucleo-tak-db-1", riavvii=5)
        self.assertIn("si è riavviato 4 volte dall'ultimo controllo", self.giro()["contenitori"]["testo"])
        self.s.lista = None                                    # Docker non risponde: non si sa, non e' un guasto dei moduli
        self.assertEqual(self.giro()["contenitori"]["tipo"], "ignoto")

    def test_un_riavvio_non_chiesto_e_un_fatto_uno_chiesto_no(self):
        self.giro()
        casi = (("Power key pressed short.\nSystem is powering down.", "avviso", "tasto di accensione"),
                ("riga qualunque\naltra riga", "avviso", "Spegnimento non regolare"), (None, "avviso", "Modalità di spegnimento sconosciuta"),
                ("systemd-logind: The system will reboot now!\nReached target Reboot.", "ok", "Spegnimento regolare"))
        for n, (diario, tipo, frase) in enumerate(casi):
            self.s.id_avvio, self.s.acceso, self.s.diario = f"dopo-{n}", 240, diario
            r = self.giro(900)["riavvio"]
            self.assertEqual(r["tipo"], tipo, frase)
            self.assertIn(frase, r["testo"])
            self.assertEqual(bool(r.get("evento")), tipo == "avviso")
            self.s.acceso += 25 * 3600
            self.assertEqual(self.giro(25 * 3600)["riavvio"]["tipo"], "ok")
        self.assertEqual(v.come_si_e_spento("qemu-ga: info: guest-shutdown called")[0], "da-fuori")

    def test_orologio_e_velocita_del_disco(self):
        self.s.ora_giusta = False
        self.assertEqual([self.giro()["orologio"]["tipo"] for _ in range(3)], ["ok", "ok", "avviso"])
        self.s.ora_giusta = None
        self.assertEqual(self.giro()["orologio"]["tipo"], "ignoto")
        self.s.ms = 45.0
        self.assertEqual([self.giro()["lentezza"]["tipo"] for _ in range(3)], ["ok", "ok", "errore"])       # un blocco
        self.s.ms, self.mem["lentezza"] = 14.0, []
        tipi = [self.giro()["lentezza"]["tipo"] for _ in range(36)]
        self.assertEqual((tipi[34], tipi[35]), ("ok", "avviso"))                 # lento si', ma solo se dura tre ore
        self.s.ms = 2.0
        self.assertEqual(self.giro()["lentezza"]["tipo"], "ok")

    def test_la_sicurezza_si_guarda_e_si_dice_senza_cambiare_nulla(self):
        self.s.ssh = {"passwordauthentication": "yes", "permitrootlogin": "yes", "port": "22"}
        a = self.giro()["accesso"]
        self.assertEqual(a["tipo"], "avviso")
        self.assertIn("con password, anche come amministratore (root), senza limite ai tentativi", a["testo"])
        self.assertEqual(a["pagina"], "accesso-server")
        # la password scelta, con il blocco dei tentativi: non e' piu' una cosa da fare, resta scritta
        self.s.fail2ban = {"bloccati_ora": 3, "bloccati": 40, "falliti": 900}
        a = self.giro()["accesso"]
        self.assertEqual(a["tipo"], "ok")
        self.assertIn("chi la sbaglia più volte di seguito viene bloccato (fail2ban: 3 indirizzi bloccati ora)", a["testo"])
        self.s.fail2ban = None
        self.s.ssh = None
        self.assertEqual(self.giro()["accesso"]["tipo"], "ignoto")              # non riuscire a guardare non e' un allarme
        self.s.da_soli = False
        self.assertIn("non installa automaticamente", self.giro()["aggiornamenti"]["testo"])
        self.s.da_soli, self.s.in_attesa = True, 4
        self.assertEqual(self.giro()["aggiornamenti"]["tipo"], "ok")            # arrivati oggi: li installa stanotte
        g = self.giro(4 * 86400)["aggiornamenti"]
        self.assertEqual(g["tipo"], "avviso")
        self.assertIn("4 aggiornamenti di sicurezza in attesa da 4 giorni", g["testo"])
        self.s.in_attesa = 0
        self.assertEqual(self.giro()["aggiornamenti"]["tipo"], "ok")
        self.s.modi = {"/etc/segreti.env": 0o644}
        f = self.giro()["segreti"]
        self.assertEqual(f["tipo"], "errore")
        self.assertIn("Il file dei segreti (/etc/segreti.env) è leggibile da qualunque utente", f["testo"])
        self.s.modi = {"/etc/segreti.env": 0o640}                               # il gruppo della console lo legge: va bene
        self.assertEqual(self.giro()["segreti"]["tipo"], "ok")
        self.s.porte = {22, 80, 443, 8089, 5432, 9000}
        q = self.giro()["porte"]
        self.assertEqual(q["tipo"], "avviso")
        self.assertIn("non previste dallo stack: 5432, 9000.", q["testo"])
        self.s.porte, self.s.ssh = {2222, 443}, {"passwordauthentication": "no", "port": "2222"}   # la porta del terminale spostata e' prevista
        self.assertEqual(self.giro()["porte"]["tipo"], "ok")
        with open(os.path.join(RADICE, "strumenti", "vigilanza.py"), encoding="utf-8") as f:
            programma = f.read()
        for vietato in ("sshd_config", "ufw ", "iptables", "systemctl", "chmod(", "apt-get install"):
            self.assertNotIn(vietato, programma)

    def test_le_porte_previste_vengono_dalle_schede_dei_moduli_accesi(self):
        s = controlla.carica(RADICE)

        class I:
            porta_diretta = 19392
        self.assertEqual(salute.porte_previste(s, I, {"nucleo-tak": {"acceso": True}}), {19392, 8089, 8443, 8446, 9001})
        self.assertEqual(salute.porte_previste(s, I, {"nucleo-tak": {"acceso": False}}), {19392})

    def test_un_controllo_che_si_rompe_non_ferma_gli_altri(self):
        self.s.memoria = lambda: 1 / 0
        fatti = self.giro()
        self.assertEqual(fatti["memoria"]["tipo"], "ignoto")
        self.assertEqual(fatti["lentezza"]["tipo"], "ok")

    def test_le_sonde_vere_leggono_questo_computer_senza_rompersi(self):
        vere, t = v.Sonde(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        self.assertGreater(vere.spazio("/")["liberi"], 0)
        self.assertIn("MemTotal", vere.memoria())
        self.assertIsInstance(vere.lentezza(t), float)
        self.assertEqual(os.listdir(t), [])                       # il file di prova non resta
        self.assertIsNone(vere.contenitori("/nessun/docker"))
        self.assertIsNone(vere.lentezza("/cartella/che/non/esiste"))

    def test_che_cosa_va_detto(self):
        prima = [{"id": "disco", "tipo": "avviso"}, {"id": "rete", "tipo": "errore"}, {"id": "uccisi", "tipo": "avviso", "evento": 5}]
        dopo = [{"id": "disco", "tipo": "errore"}, {"id": "rete", "tipo": "ok"}, {"id": "uccisi", "tipo": "ok"},
                {"id": "memoria", "tipo": "ignoto"}]
        peggio, tornati = v.che_cosa_e_cambiato(prima, dopo)
        self.assertEqual(([x["id"] for x in peggio], [x["id"] for x in tornati]), (["disco"], ["rete"]))   # un fatto non "torna a posto"
        nuovo = [{"id": "uccisi", "tipo": "avviso", "evento": 9}]
        self.assertEqual(len(v.che_cosa_e_cambiato([{"id": "uccisi", "tipo": "avviso", "evento": 5}], nuovo)[0]), 1)
        self.assertEqual(v.che_cosa_e_cambiato(nuovo, nuovo), ([], []))


class GiroConIlServer(Banco):
    """Il giro di sorveglianza con i controlli del server: che cosa scrive, quando manda posta, la pausa."""

    def setUp(self):
        super().setUp()
        self.s, self.mandate = Finte(), []
        fermo = mock.patch.object(salute.posta, "manda", lambda imp, oggetto, testo, segreti=None: (self.mandate.append((oggetto, testo)), (True, "mandata"))[1])
        fermo.start()
        self.addCleanup(fermo.stop)

    def giro(self):
        with redirect_stdout(io.StringIO()) as testo:
            salute.giro(self.imp, self.s)
        return testo.getvalue()

    def test_il_giro_scrive_i_controlli_e_avvisa_quando_cambiano(self):
        testo = self.giro()
        self.assertIn("== Il server", testo)
        self.assertIn("controlli del server.", testo)
        self.assertEqual(self.mandate, [])
        scritto = leggi_json(self.imp.p(*salute.FILE))
        self.assertEqual(len(scritto["server"]), 14)
        self.assertIn("giro", scritto["vigilanza"])
        self.s.pieno = 92
        self.assertIn("ERRORE: Spazio sul disco", self.giro())
        # (nel banco di prova la console non e' accesa e sshd non c'e': nella stessa email possono esserci anche i moduli
        # Sistema e Accesso al server)
        self.assertEqual(len(self.mandate), 1)
        self.assertRegex(self.mandate[0][0], r"^takit esempio\.it: da verificare (Sistema, )?(Accesso al server, )?Spazio sul disco$")
        self.assertIn("ERRORE: Spazio sul disco. Disco del server pieno al 92%", self.mandate[0][1])
        self.giro()
        self.giro()
        self.assertEqual(len([o for o, _ in self.mandate if "Spazio sul disco" in o]), 1)      # lo stesso guaio non si ripete a ogni giro
        self.s.pieno = 50
        self.giro()
        self.assertEqual(self.mandate[-1][0], "takit esempio.it: ripristinato Spazio sul disco")
        self.assertIn("Ripristinato: Spazio sul disco. Disco del server pieno al 50%", self.mandate[-1][1])

    def test_senza_sonde_il_giro_resta_quello_di_prima(self):
        with redirect_stdout(io.StringIO()) as testo:
            salute.giro(self.imp)
        self.assertNotIn("== Il server", testo.getvalue())
        self.assertEqual(leggi_json(self.imp.p(*salute.FILE))["server"], [])

    def test_durante_la_pausa_la_posta_aspetta_e_alla_fine_ne_arriva_una_sola(self):
        self.giro()
        with redirect_stdout(io.StringIO()) as testo:
            self.assertEqual(salute.pausa(self.imp, 9999), 0)
        self.assertIn("sospesi per 240 minuti", testo.getvalue())         # una pausa dimenticata non dura giorni
        self.assertGreater(salute.pausa_fino(self.imp), 0)
        self.s.pieno, self.s.in_rete = 92, False
        self.assertIn("avviso trattenuto", self.giro())
        self.giro()
        self.giro()
        self.assertEqual(self.mandate, [])
        self.assertTrue(leggi_json(self.imp.p(*salute.FILE))["sospesi"])
        self.s.in_rete = True                                             # la rete e' tornata durante la pausa
        self.giro()
        with redirect_stdout(io.StringIO()):
            salute.pausa(self.imp, 0)
        self.assertEqual(salute.pausa_fino(self.imp), 0)
        self.giro()
        self.assertEqual(len(self.mandate), 1)
        self.assertIn("Fine della sospensione degli avvisi", self.mandate[0][1])
        self.assertIn("Spazio sul disco", self.mandate[0][0])
        self.assertNotIn("internet", self.mandate[0][0])                  # quello che si e' sistemato da solo non fa rumore
        self.giro()
        self.assertEqual(len(self.mandate), 1)

    def test_una_pausa_senza_guai_finisce_in_silenzio(self):
        with redirect_stdout(io.StringIO()):
            salute.pausa(self.imp, 30)
            salute.pausa(self.imp, 0)
        self.giro()
        self.assertEqual(self.mandate, [])

    def test_la_console_mostra_i_controlli_e_la_pausa(self):
        self.s.pieno = 85
        self.giro()
        stato = c.genera_stato(self.imp)
        self.assertEqual([x["id"] for x in stato["controlli"]][:2], ["disco", "memoria"])
        self.assertEqual(stato["controlli"][0]["rimedio"], "libera-spazio")
        self.assertEqual(stato["pausa_avvisi"], 0)
        with redirect_stdout(io.StringIO()):
            salute.pausa(self.imp, 60)
        self.assertGreater(c.genera_stato(self.imp)["pausa_avvisi"], 0)


class GuardiaCheRiavvia(Banco):
    """Quello che la guardia fa in piu': riavvia un modulo che non risponde proprio, e libera il disco."""

    def setUp(self):
        super().setUp()
        scrivi(os.path.join(self.lavoro, "installati.json"), json.dumps({"portale": {"acceso": True, "quando": 1}}))

    def salute(self, falliti=3, server=(), **voce):
        m = dict({"tipo": "errore", "testo": "la pagina sulla porta 19330 non risponde", "falliti": falliti, "in_piu": False, "provato": True}, **voce)
        scrivi(self.imp.p(*salute.FILE), json.dumps({"quando": 1, "moduli": {"portale": m}, "server": list(server)}))

    def guardia(self, adesso=100000, carico=(0.2, 0.2, 0.2)):
        with redirect_stdout(io.StringIO()) as testo:
            self.assertEqual(c.cmd_guardia(self.imp, adesso=adesso, acceso_da=5000, carico=list(carico)), 0)
        try:
            coda = [leggi_json(os.path.join(self.imp.p(*c.LAVORI), n)) for n in sorted(os.listdir(self.imp.p(*c.LAVORI)))]
        except OSError:
            coda = []
        shutil.rmtree(self.imp.p(*c.LAVORI), True)
        return testo.getvalue(), [(x["modulo"], x["azione"], x["utente"]) for x in coda]

    def test_un_modulo_che_non_risponde_da_tre_giri_viene_riavviato(self):
        self.salute(falliti=2)
        self.assertEqual(self.guardia()[1], [])                              # due giri: avvisa, non tocca ancora
        self.salute(falliti=3)
        testo, coda = self.guardia()
        self.assertEqual(coda, [("portale", "sistema-riavvia", "takit-di-guardia")])
        self.assertIn("in coda: Portale di arruolamento (TAK Portal), Riavvia", testo)
        self.assertEqual(leggi_json(self.imp.p(*c.RIMEDI)), {"riavvia:portale": [100000]})
        self.assertIn("eseguito da poco", self.guardia(100300)[0])           # poi aspetta che faccia effetto
        self.assertEqual([self.guardia(100000 + n * 1000)[1] != [] for n in (1, 2, 3)], [True, True, False])   # tre in un giorno, poi basta

    def test_non_riavvia_un_server_sotto_sforzo(self):
        self.salute()
        testo, coda = self.guardia(carico=(9.0, 8.0 * (os.cpu_count() or 1), 3.0))
        self.assertEqual(coda, [])
        self.assertIn("il server è sovraccarico", testo)
        self.assertEqual(len(self.guardia()[1]), 1)                          # passato lo sforzo, si'

    def test_un_controllo_mai_riuscito_su_questo_server_non_fa_riavviare_niente(self):
        """Se un controllo qui non ha mai detto "a posto", puo' essere lui a sbagliare: non gli si affida un riavvio."""
        self.salute(provato=False)
        testo, coda = self.guardia()
        self.assertEqual(coda, [])
        self.assertIn("il suo controllo su questo server non è mai riuscito: nessun ripristino automatico", testo)

    def test_quando_il_guaio_e_del_server_non_riavvia_i_moduli(self):
        for controllo, frase in (({"id": "disco", "tipo": "errore"}, "il disco del server è quasi pieno"),
                                 ({"id": "memoria", "tipo": "avviso"}, "la memoria del server è quasi esaurita"),
                                 ({"id": "lentezza", "tipo": "errore"}, "il disco del server è quasi bloccato")):
            self.salute(server=[controllo])
            testo, coda = self.guardia()
            self.assertEqual(coda, [], frase)
            self.assertIn(frase, testo)
        giu = {"tipo": "errore", "testo": "non risponde", "falliti": 3, "in_piu": False, "provato": True}
        scrivi(os.path.join(self.lavoro, "installati.json"), json.dumps({m: {"acceso": True} for m in ("portale", "identita", "nucleo-tak")}))
        scrivi(self.imp.p(*salute.FILE), json.dumps({"quando": 1, "moduli": {"portale": giu, "identita": giu, "nucleo-tak": giu}, "server": []}))
        testo, coda = self.guardia()
        self.assertEqual(coda, [])
        self.assertIn("3 moduli sono fermi insieme: la causa è comune", testo)

    def test_con_i_rimedi_fermi_la_guardia_non_preme_nulla_e_la_console_lo_ricorda(self):
        self.salute()
        with redirect_stdout(io.StringIO()) as testo:
            self.assertEqual(salute.ferma_i_rimedi(self.imp, True), 0)
        self.assertIn("ma non riavvia più nulla", testo.getvalue())
        testo, coda = self.guardia()
        self.assertEqual(coda, [])
        self.assertIn("Ripristini automatici disattivati", testo)
        self.assertTrue(c.genera_stato(self.imp)["rimedi_fermi"])
        with redirect_stdout(io.StringIO()):
            salute.ferma_i_rimedi(self.imp, False)
        self.assertFalse(c.genera_stato(self.imp)["rimedi_fermi"])
        self.assertEqual(len(self.guardia()[1]), 1)

    def test_un_modulo_spento_apposta_o_che_non_ha_servizi_non_si_riavvia(self):
        self.salute()
        scrivi(os.path.join(self.lavoro, "installati.json"), json.dumps({"portale": {"acceso": False}}))
        self.assertEqual(self.guardia()[1], [])

    def test_sopra_l_80_per_cento_libera_il_disco_una_volta_al_giorno(self):
        pieno = {"id": "disco", "nome": "Spazio sul disco", "tipo": "avviso", "testo": "Disco del server pieno all'84%.", "rimedio": "libera-spazio"}
        self.salute(tipo="ok", falliti=0, server=[pieno])
        testo, coda = self.guardia()
        self.assertEqual(coda, [("sistema", "libera-spazio", "takit-di-guardia")])
        testo, coda = self.guardia(100000 + 3600)
        self.assertEqual(coda, [])
        self.assertIn("è già stato eseguito nelle ultime 24 ore", testo)
        self.assertNotIn("ERRORE", testo)                                    # il disco pieno lo dice la sorveglianza, non la guardia
        self.assertEqual(len(self.guardia(100000 + 90000)[1]), 1)
        self.salute(tipo="ok", falliti=0, server=[dict(pieno, tipo="ok", rimedio="")])
        self.assertEqual(self.guardia(100000 + 200000)[1], [])


DOCKER_FINTO = """#!/bin/bash
# un Docker finto per i controlli del TAK Server: risponde come dicono i file della sua cartella
Q="$(dirname "$0")"
case "$1" in
  inspect) [ -f "$Q/manca" ] && exit 1; cat "$Q/partito" 2>/dev/null || date -u -d '2 hours ago' +%Y-%m-%dT%H:%M:%SZ ;;
  exec) case "$*" in *pg_isready*) [ ! -f "$Q/db-giu" ] && [ ! -f "$Q/db-da-riavviare" ] ;; *VACUUM*) echo vacuum >> "$Q/fatto"; [ ! -f "$Q/pulizia-rotta" ] ;;
          *pg_database_size*) cat "$Q/byte" ;; *n_dead_tup*) cat "$Q/morte" ;;
          *PGSQL*postmaster.pid*) echo "toglie i segni" >> "$Q/fatto" ;;
          *pg_ls_waldir*) cat "$Q/diario" 2>/dev/null; true ;; *pg_stat_archiver*) cat "$Q/fermo" 2>/dev/null; true ;; esac ;;
  top) case "$*" in *-db-1*) cat "$Q/processi-db" 2>/dev/null; true ;; *) cat "$Q/processi" ;; esac ;;
  restart) case "$*" in *-db-1*) echo "restart database" >> "$Q/fatto"; rm -f "$Q/db-da-riavviare" ;;
             *) echo restart >> "$Q/fatto" ;; esac ;;
  builder|image) echo "$1 $2 $3 $4 $5" >> "$Q/fatto" ;;
esac
"""
TRE = "\n".join(f"java -jar -Xmx512m -Dspring.profiles.active={p} takserver.war" for p in ("config", "messaging", "api")) + "\n"


class TakServer(unittest.TestCase):
    """I file del TAK Server che la sorveglianza e la guardia lanciano, contro un Docker finto."""

    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.docker = os.path.join(self.t, "docker")
        scrivi(self.docker, DOCKER_FINTO, 0o755)
        scrivi(os.path.join(self.t, "processi"), TRE)
        self.registri = os.path.join(self.t, "dati", "nucleo-tak", "pacchetto-aperto", "tak", "logs")
        os.makedirs(self.registri)
        # la parte web del TAK Server: dalla alfa.30 la guardia guarda che cominci un collegamento cifrato
        self.web = str(finto.server_tls(self, vuole_un_certificato=True))

    def lancia(self, file, **ambiente):
        ambiente = dict(dict(TAKIT_PORTA_DEL_SERVER=self.web), **ambiente)
        r = subprocess.run(["/bin/bash", os.path.join(RADICE, "moduli", "nucleo-tak", file)], capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, TAKIT_DATI=os.path.join(self.t, "dati"), TAKIT_DOCKER=self.docker, **ambiente))
        return r.returncode, r.stdout.strip()

    def fatto(self):
        try:
            with open(os.path.join(self.t, "fatto"), encoding="utf-8") as f:
                return f.read().split("\n")[:-1]
        except OSError:
            return []

    def test_la_scheda_nomina_il_controllo_e_il_rimedio(self):
        with open(os.path.join(RADICE, "moduli", "nucleo-tak", "modulo.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertEqual((m["controllo"]["in_piu"], m["controllo"]["rimedio"]), ("servizi/guardia.sh", "riparti"))
        azioni = {a["id"]: a for a in controlla.azioni_di(m)}
        self.assertFalse(any(k in azioni["riparti"] for k in ("chiede", "consegna", "conferma")))
        self.assertTrue(azioni["database"]["ogni_notte"])

    def test_a_posto(self):
        self.assertEqual(self.lancia("servizi/guardia.sh"),
                         (0, "database pronto, programmi accesi (config, messaging, api), parte web che risponde, nessun errore di memoria"))

    def test_la_parte_web_che_non_risponde_si_vede_anche_con_i_programmi_accesi(self):
        """20/11/2026 in laboratorio: il programma "api" acceso, la sua applicazione morta partendo, la porta 8443 aperta
        dal proxy di Docker. La guardia lo dice, e se il registro dice perche', lo dice."""
        chiusa = str(finto.server_tls(self, chiude_subito=True))
        codice, testo = self.lancia("servizi/guardia.sh", TAKIT_PORTA_DEL_SERVER=chiusa)
        self.assertEqual(codice, 1)
        self.assertEqual(testo, "la parte web del TAK Server non risponde (porte 8443 e 8446: pagina di amministrazione, portale, arruolamento)")
        partito = subprocess.run(["date", "-u", "-d", "20 minutes ago", "+%Y-%m-%dT%H:%M:%S.000000000Z"], capture_output=True,
                                 text=True).stdout.strip()
        scrivi(os.path.join(self.t, "partito"), partito)
        dieci = subprocess.run(["date", "-u", "-d", "10 minutes ago", "+%Y-%m-%d-%H:%M:%S.123"], capture_output=True, text=True).stdout.strip()
        scrivi(os.path.join(self.registri, "takserver-api.log"),
               f"{dieci} [main] ERROR o.apache.catalina.util.LifecycleBase - Failed to start component [Connector[\"https-jsse-nio-8444\"]]\n"
               "Caused by: java.security.InvalidAlgorithmParameterException: the trustAnchors parameter must be non-empty\n"
               f"{dieci} [main] ERROR o.s.b.d.LoggingFailureAnalysisReporter - \n\n***************************\n"
               "APPLICATION FAILED TO START\n***************************\n\nDescription:\n\nThe Tomcat connector configured to "
               "listen on port 8444 failed to start.\n")
        codice, testo = self.lancia("servizi/guardia.sh", TAKIT_PORTA_DEL_SERVER=chiusa)
        self.assertEqual(codice, 1)
        self.assertIn("il deposito delle autorità della federazione (fed-truststore.jks) è vuoto", testo)

    def test_mentre_si_avvia_non_giudica(self):
        scrivi(os.path.join(self.t, "partito"), subprocess.run(["date", "-u", "-d", "3 minutes ago", "+%Y-%m-%dT%H:%M:%SZ"], capture_output=True, text=True).stdout)
        scrivi(os.path.join(self.t, "processi"), "bash\n")
        codice, testo = self.lancia("servizi/guardia.sh")
        self.assertEqual(codice, 0)
        self.assertIn("si sta ancora avviando", testo)

    def test_un_programma_fermo_il_database_giu_il_contenitore_che_manca(self):
        scrivi(os.path.join(self.t, "processi"), TRE.replace("=api", "=altro"))
        codice, testo = self.lancia("servizi/guardia.sh")
        self.assertEqual(codice, 1)
        self.assertIn("non sono accesi i programmi: api.", testo)
        scrivi(os.path.join(self.t, "db-giu"), "")
        self.assertIn("il database del TAK Server non accetta collegamenti", self.lancia("servizi/guardia.sh")[1])
        scrivi(os.path.join(self.t, "manca"), "")
        self.assertEqual(self.lancia("servizi/guardia.sh"), (1, "il contenitore del TAK Server non c'e'"))

    def test_non_riuscire_a_guardare_i_programmi_non_e_un_guasto(self):
        """Se l'elenco dei programmi non mostra nessuno dei tre mentre la porta risponde, e' l'elenco a essere diverso
        da come ce lo si aspetta: giudicare vorrebbe dire far ripartire un TAK Server che funziona."""
        scrivi(os.path.join(self.t, "processi"), "PID COMMAND\n1 /bin/sh /opt/tak/avvia.sh\n")
        codice, testo = self.lancia("servizi/guardia.sh")
        self.assertEqual(codice, 0)
        self.assertIn("parte web che risponde", testo)
        self.assertIn("non li giudico", testo)
        os.unlink(os.path.join(self.t, "processi"))                  # Docker non da' l'elenco
        self.assertEqual(self.lancia("servizi/guardia.sh")[0], 0)

    def test_la_memoria_finita_si_vede_una_volta_e_dopo_la_ripartenza_non_piu(self):
        registro = os.path.join(self.registri, "takserver-api.log")
        scrivi(registro, "riga buona\n")
        self.assertEqual(self.lancia("servizi/guardia.sh")[0], 0)
        with open(registro, "a", encoding="utf-8") as f:
            f.write("java.lang.OutOfMemoryError: Java heap space\n")
        for _ in range(2):                                   # resta finche' qualcuno non fa ripartire: servono due giri
            codice, testo = self.lancia("servizi/guardia.sh")
            self.assertEqual(codice, 1)
            self.assertIn('il programma "api" del TAK Server ha finito la sua memoria', testo)
        codice, testo = self.lancia("azioni/riparti.sh", TAKIT_ATTESA_RIPARTENZA="0")
        self.assertEqual(self.fatto(), ["restart"])
        self.assertEqual(self.lancia("servizi/guardia.sh")[0], 0)     # l'errore di prima e' gia' stato visto
        scrivi(registro, "registro nuovo\n")                           # il registro ricomincia: si rilegge dall'inizio
        self.assertEqual(self.lancia("servizi/guardia.sh")[0], 0)

    def test_il_rimedio_dice_se_la_porta_non_torna(self):
        codice, testo = self.lancia("azioni/riparti.sh", TAKIT_ATTESA_RIPARTENZA="0")
        self.assertEqual(codice, 1)
        self.assertIn("la porta 8089 non risponde ancora", testo)
        scrivi(os.path.join(self.t, "manca"), "")
        self.assertIn("non e' installato", self.lancia("azioni/riparti.sh")[1])

    def test_il_rimedio_fa_ripartire_anche_il_database_se_e_lui_a_non_rispondere(self):
        """26/11/2026 in laboratorio: il contenitore del database acceso, PostgreSQL dentro no."""
        self.assertEqual(self.lancia("azioni/riparti.sh", TAKIT_ATTESA_RIPARTENZA="0")[0], 1)
        self.assertEqual(self.fatto(), ["restart"], "con il database a posto riparte solo il TAK Server")
        os.unlink(os.path.join(self.t, "fatto"))
        scrivi(os.path.join(self.t, "db-da-riavviare"), "")
        codice, testo = self.lancia("azioni/riparti.sh", TAKIT_ATTESA_RIPARTENZA="0")
        self.assertEqual(self.fatto(), ["toglie i segni", "restart database", "restart"],
                         "prima i segni rimasti dall'arresto di forza, poi il contenitore del database, poi il TAK Server")
        self.assertIn("il database risponde di nuovo", testo)
        os.unlink(os.path.join(self.t, "fatto"))
        scrivi(os.path.join(self.t, "db-giu"), "")                      # non torna nemmeno dopo
        codice, testo = self.lancia("azioni/riparti.sh", TAKIT_ATTESA_DATABASE_TAK="1")
        self.assertEqual(codice, 1)
        self.assertEqual(self.fatto(), ["toglie i segni", "restart database"], "senza database il TAK Server non si tocca")
        self.assertIn("nemmeno dopo il riavvio", testo)
        self.assertIn("rapporto per l'assistenza", testo)

    def test_un_database_che_si_sta_avviando_non_si_tocca(self):
        """PostgreSQL acceso ma non ancora pronto (sta rileggendo il suo diario): niente segni tolti, niente riavvio."""
        scrivi(os.path.join(self.t, "processi-db"), "/bin/bash /opt/tak/db-utils/configureInDocker.sh\n"
               "/usr/pgsql-18/bin/postgres -D /var/lib/postgresql/data\npostgres: startup recovering 000000010000000000000003\n")
        scrivi(os.path.join(self.t, "db-giu"), "")
        codice, testo = self.lancia("azioni/riparti.sh", TAKIT_ATTESA_DATABASE_TAK="1")
        self.assertEqual(codice, 1)
        self.assertEqual(self.fatto(), [], "ne' il database ne' il TAK Server")
        self.assertIn("e' acceso ma non accetta ancora collegamenti", testo)
        os.unlink(os.path.join(self.t, "db-giu"))                       # intanto ha finito
        codice, testo = self.lancia("azioni/riparti.sh", TAKIT_ATTESA_RIPARTENZA="0")
        self.assertEqual(self.fatto(), ["restart"])

    def test_il_controllo_del_database_guarda_anche_il_diario(self):
        """Pacchetto 5.8: l'archivio del diario non ha dove scrivere, e finche' fallisce i file si accumulano."""
        scrivi(os.path.join(self.t, "byte"), str(3 * 2 ** 30))
        scrivi(os.path.join(self.t, "morte"), "5000")
        codice, testo = self.lancia("azioni/database.sh")                  # il database non dice niente del diario
        self.assertEqual(codice, 0)
        self.assertNotIn("iario", testo)
        scrivi(os.path.join(self.t, "diario"), str(48 * 1024 * 1024) + "\n")
        scrivi(os.path.join(self.t, "fermo"), "0\n")
        codice, testo = self.lancia("azioni/database.sh")
        self.assertEqual(codice, 0)
        self.assertIn("  Diario del database: 48 MB, viene smaltito.", testo)
        self.assertEqual(self.lancia("azioni/database.sh", TAKIT_DI_NOTTE="1"), (0, ""))
        scrivi(os.path.join(self.t, "fermo"), "1\n")
        codice, testo = self.lancia("azioni/database.sh")
        self.assertEqual(codice, 0, "e' una cosa da guardare, non un database rotto")
        self.assertIn("! Il diario del database non viene smaltito (ora occupa 48 MB)", testo)
        self.assertIn("\"Aggiorna l'installazione\"", testo)
        codice, testo = self.lancia("azioni/database.sh", TAKIT_DI_NOTTE="1")
        self.assertIn("non viene smaltito", testo, "di notte lo dice: e' il modo in cui arriva per posta")

    def test_il_database_di_notte_tace_se_non_c_e_niente_da_dire(self):
        scrivi(os.path.join(self.t, "byte"), str(3 * 2 ** 30))
        scrivi(os.path.join(self.t, "morte"), "5000")
        self.assertEqual(self.lancia("azioni/database.sh", TAKIT_DI_NOTTE="1"), (0, ""))
        codice, testo = self.lancia("azioni/database.sh")
        self.assertEqual(codice, 0)
        self.assertIn("✔ Il database del TAK Server occupa 3 GB.", testo)
        self.assertEqual(self.fatto(), [])

    def test_il_database_fa_la_pulizia_sopra_un_milione_e_avvisa_quando_e_grande(self):
        scrivi(os.path.join(self.t, "byte"), str(26 * 2 ** 30))
        scrivi(os.path.join(self.t, "morte"), "2500000")
        codice, testo = self.lancia("azioni/database.sh", TAKIT_DI_NOTTE="1")
        self.assertEqual((codice, self.fatto()), (0, ["vacuum"]))
        self.assertIn("Da verificare: il database del TAK Server occupa 26 GB", testo)
        self.assertIn("✔ Pulizia ordinaria eseguita", testo)
        scrivi(os.path.join(self.t, "byte"), str(41 * 2 ** 30))
        scrivi(os.path.join(self.t, "pulizia-rotta"), "")
        codice, testo = self.lancia("azioni/database.sh")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: il database del TAK Server occupa 41 GB", testo)
        self.assertIn("ERRORE: la pulizia ordinaria non e' riuscita", testo)
        scrivi(os.path.join(self.t, "byte"), "psql: errore")           # quello che torna dal database non e' un numero
        self.assertIn("non risponde alle domande", self.lancia("azioni/database.sh")[1])

    def test_libera_spazio_toglie_solo_quello_che_si_puo_rifare(self):
        r = subprocess.run(["/bin/bash", os.path.join(RADICE, "moduli", "sistema", "azioni", "libera-spazio.sh")], capture_output=True, text=True,
                           timeout=60, env=dict(os.environ, TAKIT_DOCKER=self.docker, TAKIT_DISCO=self.t, PATH=self.t + ":/usr/bin:/bin"))
        self.assertIn("== In breve", r.stdout)
        fatto = " | ".join(self.fatto())
        self.assertIn("builder prune -af", fatto)
        self.assertIn("image prune -f", fatto)
        with open(os.path.join(RADICE, "moduli", "sistema", "azioni", "libera-spazio.sh"), encoding="utf-8") as f:
            programma = "\n".join(x for x in f.read().split("\n") if not x.startswith("#"))
        for vietato in ("volume", "system prune", "image prune -a", "rm -rf", "container prune"):
            self.assertNotIn(vietato, programma)


class Pagina(unittest.TestCase):
    """La pagina: i controlli del server dove si guardano, e quello che non serve a prima vista in elenchi chiusi."""

    def setUp(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            self.t = f.read()

    def test_un_elenco_chiuso_ha_il_conto_e_ricorda_se_e_stato_aperto(self):
        self.assertIn('d.append(el("summary",null,titolo+(quanti?" ("+quanti+")":"")));return d;', self.t)
        self.assertIn('d.open=!!aperti[chiave];d.addEventListener("toggle",()=>{aperti[chiave]=d.open;});', self.t)

    def test_che_cosa_sta_in_un_elenco_chiuso(self):
        self.assertIn('const k=elencoChiuso("Ultime operazioni",lista.length,"storia");', self.t)
        self.assertNotIn('el("h2",null,"Ultime operazioni")', self.t)
        # quello che lo stack fa gia' da solo: ogni notte, o quando lo decide la guardia
        self.assertIn("const daSolo=a=>!a.conferma&&!grande(a)&&(a.ogni_notte||a.da_solo);", self.t)
        self.assertIn('const x=elencoChiuso("Operazioni automatiche",daSole.length,"dasole");', self.t)
        # il pacchetto gia' caricato; resta aperto mentre se ne carica uno
        self.assertIn('if(m.pacchetto.caricato&&!(carico&&carico.modulo===m.id&&!carico.azione)){const d=elencoChiuso(m.pacchetto.nome+": caricato",0,"pacchetto");', self.t)

    def test_un_pulsante_che_chiede_conferma_non_finisce_mai_nell_elenco_chiuso(self):
        """Un'azione delicata ha gia' il suo posto, con la sua conferma: non deve sparire tra le cose di ogni notte."""
        self.assertIn("const daSolo=a=>!a.conferma&&!grande(a)&&(a.ogni_notte||a.da_solo);", self.t)
        self.assertIn("daSole=azioni.filter(a=>daSolo(a)&&!inFondo(a));", self.t)
        # l'unica riga normale che chiede conferma e' "Aggiorna tutto" della pagina Sistema (inCima)
        self.assertIn("const altre=azioni.filter(a=>(!a.conferma||inCima(a))&&!grande(a)&&!daSolo(a)&&!inFondo(a))", self.t)
        # (4/12/2026) nemmeno nell'elenco chiuso degli strumenti della pagina Sistema
        self.assertIn("const strumenti=azioni.filter(a=>!a.conferma&&!grande(a)&&inFondo(a));", self.t)

    def test_i_controlli_del_server_stanno_nel_riepilogo_con_il_loro_pulsante(self):
        self.assertIn('for(const x of daGuardare()){const a=x.rimedio&&delSistema(x.rimedio), apri={nome:"Apri",', self.t)
        self.assertIn('azione:a?{nome:a.nome,fai:()=>lancia({modulo:"sistema",azione:a.id},null,a.nome)}:', self.t)
        # un controllo con una pagina sua (l'accesso con la password) porta li', se quel modulo c'e'
        self.assertIn('apri={nome:"Apri",vai:x.pagina&&stato.moduli.some(m=>m.id===x.pagina)?x.pagina:"sorveglianza"};', self.t)
        # (13/12/2026) un fatto gia' successo (un riavvio) si segna come visto, e "Apri" resta accanto
        self.assertIn('x.evento?{nome:"Segna come letto",fai:()=>segnaVisto(x)}:apri,', self.t)
        # (dalla alfa.41 non la pausa che lo stack mette da solo mentre rifa' delle installazioni: prova_campanello)
        self.assertIn('if(stato.pausa_avvisi&&!stato.pausa_da_sola)cose.push({tipo:"avviso",titolo:"Avvisi email sospesi",', self.t)
        self.assertIn('fai:()=>lancia({modulo:"sorveglianza",azione:"riprendi"},null,"Riattiva gli avvisi")', self.t)

    def test_con_un_guaio_grave_del_server_il_verdetto_non_dice_tutto_a_posto(self):
        self.assertIn('const gravi=daGuardare().filter(x=>x.tipo==="errore");', self.t)
        self.assertIn('else if(gravi.length){d.append(el("strong",null,"Moduli attivi, server da verificare"));', self.t)
        self.assertLess(self.t.index("else if(gravi.length){"), self.t.index('d.append(el("strong",null,"Tutti i servizi funzionano"))'))
        # l'ora in cui la pausa finisce e' nel futuro: non si scrive con la funzione fatta per il passato
        self.assertIn('"Riprendono automaticamente "+alle(stato.pausa_avvisi)+"', self.t)

    def test_nella_sorveglianza_si_vede_quello_che_chiede_qualcosa_e_il_resto_e_chiuso(self):
        self.assertIn('p.append(cartaControlli("","Controlli del server"));p.append(cartaControlli("sicurezza","Sicurezza del server"));', self.t)
        carta = self.t.split("function cartaControlli(gruppo,titolo,solo){")[1].split("\n}\n")[0]
        self.assertIn('tutti=(stato.controlli||[]).filter(x=>(x.gruppo||"")===gruppo&&(!solo||x.id===solo));', carta)
        self.assertIn('elencoChiuso(guai.length?"Altri controlli":"Che cosa viene controllato",resto.length,"controlli"+gruppo);', carta)
        # dei pulsanti che vanno a coppie (pausa, rimedi) si vede quello che serve adesso
        self.assertIn('(a.id!==(stato.pausa_avvisi?"pausa":"riprendi")&&a.id!==(stato.rimedi_fermi?"ferma-rimedi":"riaccendi-rimedi"))', self.t)
        self.assertIn('if(stato.rimedi_fermi)cose.push({tipo:"avviso",titolo:"Ripristini automatici disattivati",', self.t)

    def test_la_descrizione_di_un_pulsante_sta_sotto_la_tendina_info(self):
        t = self.t
        self.assertIn('const chiave="info:"+scheda+":"+nome, b=el("button","info"), p=el("p","tenue spiegazione",testo);', t)
        # (24/11/2026) non piu' la scritta "info" ma l'icona standard delle informazioni: una i in un cerchio
        self.assertIn('o.setAttribute("cx","12");o.setAttribute("cy","12");o.setAttribute("r","9");i.setAttribute("d","M12 11v5.5M12 7.6h.01");s.append(o,i);b.append(s);', t)
        self.assertNotIn("button.info::after", t)
        self.assertIn('b.setAttribute("aria-controls",p.id);b.setAttribute("aria-expanded",p.hidden?"false":"true");b.setAttribute("aria-label","Informazioni su: "+nome);', t)
        self.assertIn("p.hidden=!aperti[chiave];", t)                    # chiusa finche' qualcuno non la apre
        # vale per i pulsanti dei moduli, per quelli di manutenzione e per il pulsante grande
        self.assertIn("b.disabled=fermi();inFila(contenitore,b,true);contenitore.append(zona);", t)
        self.assertIn("b.disabled=fermi();inFila(dove,b,true);};", t)
        self.assertIn('if(a.descrizione){const [b,p]=tendina(a.nome,a.descrizione);z.classList.add("con-info","grande");z.append(b,p);}k.append(z);', t)
        # non per i passi della prima installazione: li' la riga sotto e' lo stato, non una descrizione
        self.assertIn('segno(fatto?"ok":suo?suo[1]:"neutro"),()=>vai(m.id,true)));});', t)
        self.assertIn("button.info{width:44px;height:44px;min-height:44px}", t)          # sui telefoni, da toccare

    def test_il_riepilogo_e_una_colonna_sola_con_il_server_dopo_le_cose_da_fare(self):
        # dal 19/11 (alfa.17) al 20/11 un cruscotto a due colonne; Andrea, 20/11: "non mi piace la visualizzazione del
        # riepilogo a 2 colonne"
        t = self.t
        for vecchio in ('el("div","cruscotto")', ".cruscotto{", ".fianco", "@media (min-width:1180px)"):
            self.assertNotIn(vecchio, t)
        # (11/12/2026) la striscia del server non risale piu' sotto il verdetto: l'ordine e' quello in cui i pezzi
        # vengono scritti (frase, cordata, cose da fare, server, moduli, storia)
        for vecchio in ("const sopra=[...p.children]", "sopra.after(srv)"):
            self.assertNotIn(vecchio, t)
        ordine = ['z.id="cordata"', 'z.id="da-fare"', 'srv.id="server"', 'gruppo("Sistema",della("sistema"))', 'elencoChiuso("Ultime operazioni"']
        posti = [t.index(x) for x in ordine]
        self.assertEqual(posti, sorted(posti))
        # la veste viene prima delle regole del telefono, che cosi' restano le ultime a decidere
        self.assertLess(t.index("/* ---- Veste (19/11/2026)"), t.index("@media (max-width:899px){"))
        self.assertIn("details:not(.riga-storia)>summary::-webkit-details-marker{display:none}", t)
        self.assertIn(".carta>h2:first-child{margin:-16px -16px 14px;padding:12px 16px}", t.split("@media (max-width:899px){")[1])

    def test_un_giro_di_sorveglianza_non_chiude_quello_che_e_aperto(self):
        """I testi dei controlli cambiano a ogni giro: fuori dalla pagina Sorveglianza non fanno ridisegnare la pagina."""
        d = self.t.split("function disegna(forza){")[1].split("\n}\n")[0]
        self.assertIn('const controlli=scheda==="sorveglianza"?stato.controlli:(stato.controlli||[]).map(x=>x.id+":"+x.tipo);', d)
        self.assertIn('controlli:controlli,controllati:scheda==="sorveglianza"?stato.controllati:0});', d)

    def test_lo_stato_dice_quali_pulsanti_preme_anche_lo_stack(self):
        t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        scrivi(os.path.join(t, "impianto.json"), json.dumps({"formato": 1, "profilo": "centrale", "dominio": "esempio.it", "estensioni": [],
               "radice": RADICE, "lavoro": os.path.join(t, "lavoro"), "segreti": os.path.join(t, "segreti.env"),
               "dati": os.path.join(t, "dati"), "docker": "/bin/true", "github": "http://127.0.0.1:19"}))
        moduli = {m["id"]: m for m in c.genera_stato(leggi_impianto(os.path.join(t, "impianto.json")))["moduli"]}
        da_soli = {(mid, a["id"]) for mid, m in moduli.items() for a in m["azioni"] if a["da_solo"]}
        self.assertEqual(da_soli, {("identita", "riavvia-elenco"), ("nucleo-tak", "riparti"), ("sistema", "libera-spazio")})



class PorteVere(unittest.TestCase):
    """La lettura vera di ss: contano le porte raggiungibili da internet, non quelle interne."""

    USCITA = "\n".join([
        "LISTEN 0      4096   127.0.0.53%lo:53         0.0.0.0:*",
        "LISTEN 0      128          0.0.0.0:22         0.0.0.0:*",
        "LISTEN 0      4096         0.0.0.0:8089       0.0.0.0:*",
        "LISTEN 0      4096       127.0.0.1:9000       0.0.0.0:*",
        "LISTEN 0      4096       127.0.0.1:19330      0.0.0.0:*",
        "LISTEN 0      128             [::]:22            [::]:*",
        "LISTEN 0      511                *:443              *:*",
        "LISTEN 0      4096    2.29.153.231:5432       0.0.0.0:*",
        "LISTEN 0      4096      172.17.0.1:53         0.0.0.0:*",
        "LISTEN 0      4096        10.0.0.2:7000       0.0.0.0:*",
        "LISTEN 0      4096  [2a01:4f8:1c1c::1]:6379      [::]:*",
        "LISTEN 0      4096           [::1]:631           [::]:*",
        "LISTEN 0      4096  [fe80::1%eth0]:7001          [::]:*",
        "LISTEN 0      4096  [::ffff:127.0.0.1]:7002      [::]:*",
        "LISTEN 0      4096  [::ffff:2.29.153.231]:7003   [::]:*",
        "riga strana",
    ]) + "\n"

    def test_conta_tutti_gli_indirizzi_e_quelli_pubblici_non_quelli_interni(self):
        s = v.Sonde()
        with mock.patch.object(s, "_chiedi", return_value=self.USCITA):
            self.assertEqual(s.porte_in_ascolto(), {22, 443, 8089, 5432, 6379, 7003})

    def test_se_ss_non_risponde_non_si_sa(self):
        s = v.Sonde()
        with mock.patch.object(s, "_chiedi", return_value=None):
            self.assertIsNone(s.porte_in_ascolto())

    def test_un_indirizzo_che_non_si_capisce_si_conta(self):
        self.assertTrue(v.da_fuori("qualcosa"))
        self.assertFalse(v.da_fuori("127.0.0.1"))
        self.assertFalse(v.da_fuori("[::1]"))


if __name__ == "__main__":
    unittest.main()
