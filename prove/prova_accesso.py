"""Prove del secondo accesso alla console: la porta con la password, e come si chiude."""
import contextlib
import http.client
import http.server
import io
import json
import os
import shutil
import socket
import ssl
import sys
import threading
import time
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import finto  # noqa: E402
import takit_console as c  # noqa: E402


@unittest.skipUnless(shutil.which("openssl"), "openssl non c'e': prova saltata")
class SecondoAccesso(unittest.TestCase):
    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.imp = c.Impianto("centrale", radice=finto.scrivi_repository(self, finto.stack_buono()), dominio="esempio.org",
                              lavoro=os.path.join(base, "lavoro"), accesso=os.path.join(base, "accesso"))
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d))
        self.password = self.apri()
        c.cmd_lavora(self.imp)
        self.servizio = c.Servizio(self.imp)
        self.diretto = self.accendi(c.server_diretto(self.imp, self.servizio, "127.0.0.1", 0))
        self.interno = self.accendi(http.server.ThreadingHTTPServer(("127.0.0.1", 0), c.gestore_per(self.servizio)))

    def scegli(self, *risposte):
        """Lancia il comando come da terminale, rispondendo alle domande con queste righe."""
        da_dare, testo = list(risposte), io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = c.cmd_apri_accesso(self.imp, chiedi=lambda domanda: da_dare.pop(0) if da_dare else "")
        return codice, testo.getvalue()

    def apri(self, password="Rifugio-Campo-dei-Fiori-1226"):
        codice, self.testo_apertura = self.scegli(password, password)
        self.assertEqual(codice, 0, self.testo_apertura)
        return password

    def accendi(self, server):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def chiedi(self, porta, metodo, percorso, corpo=None, **intestazioni):
        if porta == self.diretto:
            contesto = ssl.create_default_context()
            contesto.check_hostname, contesto.verify_mode = False, ssl.CERT_NONE
            k = http.client.HTTPSConnection("127.0.0.1", porta, timeout=5, context=contesto)
        else:
            k = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
        self.addCleanup(k.close)
        k.request(metodo, percorso, body=corpo, headers=intestazioni)
        r = k.getresponse()
        return r.status, r.read().decode("utf-8"), dict(r.getheaders())

    def entra(self, password):
        codice, _, intestazioni = self.chiedi(self.diretto, "POST", "/accedi", "password=" + password,
                                              **{"Content-Type": "application/x-www-form-urlencoded"})
        return codice, intestazioni.get("Location"), intestazioni.get("Set-Cookie", "")

    def biscotto(self):
        codice, dove, biscotto = self.entra(self.password)
        self.assertEqual((codice, dove), (303, "/"))
        return biscotto.split(";")[0]

    def test_il_servizio_web_riesce_a_leggere_che_l_accesso_e_aperto(self):
        """Trovato sul server di prova: lanciato da un terminale con i permessi stretti, il file nasceva
        leggibile solo dall'amministratore e la porta della password non si apriva."""
        vecchia = os.umask(0o077)
        self.addCleanup(os.umask, vecchia)
        self.apri("Cresta-Nord-Poncione-41")
        for file, atteso in ((self.imp.p(*c.ACCESSO), 0o644), (os.path.join(self.imp.accesso, "cert.pem"), 0o644),
                             (os.path.join(self.imp.accesso, "chiave.pem"), 0o640)):
            self.assertEqual(os.stat(file).st_mode & 0o777, atteso, file)
        c.cmd_lavora(self.imp)
        self.assertEqual(os.stat(self.imp.p(*c.STATO)).st_mode & 0o777, 0o644)

    def test_la_password_scelta_non_si_vede_e_non_resta_scritta(self):
        self.assertNotIn(self.password, self.testo_apertura)
        with open(self.imp.p(*c.ACCESSO)) as f:
            scritto = f.read()
        self.assertNotIn(self.password, scritto)

    def test_una_password_debole_non_viene_accettata(self):
        deboli = ("corta1A!", "tuttominuscolo", "123456789012", "Password-2026!", "takit-Varese-2026", "aaaaaaAAAAAA111111",
                  " Spazio-Davanti-2026", "solominuscoleelunga")
        for debole in deboli:
            with self.subTest(password=debole):
                self.assertTrue(c.password_debole(debole))
        for buona in ("Rifugio-Campo-dei-Fiori-1226", "una frase lunga che ricordo bene", "Xk9$mP2vLq7w"):
            with self.subTest(password=buona):
                self.assertEqual(c.password_debole(buona), "")

    def test_se_la_scelta_non_riesce_l_accesso_resta_com_era(self):
        prima = c.leggi_json(self.imp.p(*c.ACCESSO))
        codice, testo = self.scegli("corta", "Cresta-Nord-Poncione-41", "diversa", "tuttominuscolo")
        self.assertEqual(codice, 1)
        self.assertIn("non coincidono", testo)
        self.assertNotIn("Cresta-Nord-Poncione-41", testo)
        self.assertEqual(c.leggi_json(self.imp.p(*c.ACCESSO)), prima)
        self.assertEqual(self.entra(self.password)[1], "/")           # vale ancora quella di prima

    def test_senza_terminale_non_si_sceglie_nulla(self):
        vero = sys.stdin
        sys.stdin = io.StringIO("Cresta-Nord-Poncione-41\n")
        self.addCleanup(setattr, sys, "stdin", vero)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(c.cmd_apri_accesso(self.imp), 2)
        self.assertEqual(os.stat(os.path.join(self.imp.accesso, "chiave.pem")).st_mode & 0o007, 0)
        self.assertTrue(c.genera_stato(self.imp)["accesso_diretto"]["aperto"])

    def test_i_caratteri_si_consegnano_prima_del_login_e_solo_quelli_dell_elenco(self):
        # (11/12/2026) come l'icona: non dicono niente del server, e servono anche alla pagina per entrare
        k = http.client.HTTPConnection("127.0.0.1", self.interno, timeout=5)
        self.addCleanup(k.close)
        k.request("GET", "/caratteri/" + c.CARATTERI[0])
        r = k.getresponse()
        dati = r.read()
        self.assertEqual((r.status, r.getheader("Content-Type"), dati[:4]), (200, "font/woff2", b"wOF2"))
        self.assertEqual(r.getheader("Cache-Control"), "public, max-age=2592000")
        self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")
        for brutto in ("/caratteri/", "/caratteri/../takit_console.py", "/caratteri/OFL-AtkinsonHyperlegibleNext.txt",
                       "/caratteri/%2e%2e/pagina.html", "/caratteri/LEGGIMI.md"):
            codice, _, intestazioni = self.chiedi(self.interno, "GET", brutto)
            self.assertEqual(codice, 404, brutto)
            self.assertEqual(intestazioni.get("Cache-Control"), "no-store")
        # il resto resta chiuso a chi non e' entrato
        self.assertEqual(self.chiedi(self.interno, "GET", "/api/stato")[0], 403)
        # (12/12/2026) anche dal secondo accesso: la sua pagina per entrare scrive con lo stesso carattere
        contesto = ssl.create_default_context()
        contesto.check_hostname, contesto.verify_mode = False, ssl.CERT_NONE
        k = http.client.HTTPSConnection("127.0.0.1", self.diretto, timeout=5, context=contesto)
        self.addCleanup(k.close)
        k.request("GET", "/caratteri/" + c.CARATTERI[0])
        r = k.getresponse()
        self.assertEqual((r.status, r.getheader("Content-Type"), r.read()[:4]), (200, "font/woff2", b"wOF2"))
        codice, pagina, intestazioni = self.chiedi(self.diretto, "GET", "/")
        self.assertIn('src:url("/caratteri/AtkinsonHyperlegibleNext-wght.woff2") format("woff2")', pagina)
        self.assertIn('font:16px/1.5 "Atkinson Hyperlegible Next",system-ui,', pagina)
        self.assertIn("default-src 'self'", intestazioni.get("Content-Security-Policy", ""))

    def test_senza_password_si_vede_solo_il_modulo_per_entrare(self):
        codice, pagina, _ = self.chiedi(self.diretto, "GET", "/")
        self.assertEqual(codice, 200)
        self.assertIn('name="password"', pagina)
        self.assertNotIn("STATO", pagina)
        self.assertEqual(self.chiedi(self.diretto, "GET", "/api/stato")[0], 403)

    def test_dopo_una_ripartenza_della_console_la_pagina_per_entrare_spiega_perche(self):
        """Trovato sul server di prova il 18/11: qui il login vive nella console, e "Aggiorna lo stack" la
        riavvia. La pagina aperta resta senza login: torna alla porta, e la porta dice che cosa e' successo."""
        codice, pagina, _ = self.chiedi(self.diretto, "GET", "/?errore=3")
        self.assertEqual(codice, 200)
        self.assertIn('<p class="nota">La console è stata riavviata', pagina)
        self.assertLess(pagina.index('class="nota"'), pagina.index("<form"), "la spiegazione sta prima del campo")
        self.assertNotIn('class="no"', pagina, "non e' un errore di chi sta entrando")
        self.assertIn('name="password"', pagina)
        # gli errori veri restano sotto il pulsante, e un numero inventato non scrive nulla
        self.assertIn('<p class="no">Password errata.</p>', self.chiedi(self.diretto, "GET", "/?errore=1")[1])
        for inventato in ("4", "3%3Cscript%3E", ""):
            altra = self.chiedi(self.diretto, "GET", "/?errore=" + inventato)[1]
            self.assertNotIn("<p class=", altra)
            self.assertNotIn("@@", altra)

    def test_un_login_perso_non_si_ritrova_da_solo(self):
        """Il login del secondo accesso sta nella memoria della console: una console nuova non lo conosce."""
        biscotto = self.biscotto()
        self.assertEqual(self.chiedi(self.diretto, "GET", "/api/stato", Cookie=biscotto)[0], 200)
        nuova = c.AccessoDiretto(self.imp)                         # quello che resta dopo una ripartenza
        self.assertFalse(nuova.vale(biscotto.split("=", 1)[1]))

    def test_sulla_porta_della_password_le_intestazioni_del_login_non_contano(self):
        finto_login = {"X-Authentik-Username": "anna", "X-Takit-Console": "1"}
        self.assertEqual(self.chiedi(self.diretto, "GET", "/api/stato", **finto_login)[0], 403)
        self.assertEqual(self.chiedi(self.diretto, "POST", "/api/azione", json.dumps({"modulo": "copie", "azione": "fai"}),
                                     **finto_login)[0], 403)

    def test_con_la_password_giusta_si_entra(self):
        codice, dove, biscotto = self.entra(self.password)
        self.assertEqual((codice, dove), (303, "/"))
        for pezzo in ("HttpOnly", "Secure", "SameSite=Strict"):
            self.assertIn(pezzo, biscotto)
        codice, testo, _ = self.chiedi(self.diretto, "GET", "/api/stato", Cookie=biscotto.split(";")[0])
        stato = json.loads(testo)
        self.assertEqual((codice, stato["utente"], stato["diretto"]), (200, "accesso-diretto", True))
        self.assertEqual(self.chiedi(self.diretto, "GET", "/", Cookie=biscotto.split(";")[0])[0], 200)

    def test_con_la_password_sbagliata_no_e_dopo_cinque_volte_ci_si_ferma(self):
        for _ in range(c.TENTATIVI):
            codice, dove, biscotto = self.entra("sbagliata")
            self.assertEqual((codice, dove, biscotto), (303, "/?errore=1", ""))
        self.assertEqual(self.entra(self.password)[1:], ("/?errore=2", ""), "dopo cinque errori anche quella giusta aspetta")
        self.assertEqual(self.chiedi(self.diretto, "GET", "/api/stato", Cookie=c.BISCOTTO + "=inventato")[0], 403)

    def test_gli_errori_di_un_estraneo_non_fermano_l_amministratore(self):
        a = c.AccessoDiretto(self.imp)
        for _ in range(c.TENTATIVI):
            self.assertEqual(a.entra("sbagliata", "203.0.113.7")[0], 403)
        self.assertEqual(a.entra(self.password, "203.0.113.7")[0], 429)
        self.assertEqual(a.entra(self.password, "198.51.100.9")[0], 200)

    def test_tante_password_insieme_non_passano_oltre_il_limite(self):
        a, esiti, via = c.AccessoDiretto(self.imp), [], threading.Barrier(40)

        def prova():
            via.wait()
            esiti.append(a.entra("sbagliata", "203.0.113.7")[0])
        fili = [threading.Thread(target=prova) for _ in range(40)]
        for f in fili:
            f.start()
        for f in fili:
            f.join()
        self.assertEqual((esiti.count(403), esiti.count(429)), (c.TENTATIVI, 40 - c.TENTATIVI))

    def test_la_password_giusta_non_conta_come_errore(self):
        a = c.AccessoDiretto(self.imp)
        for _ in range(c.TENTATIVI * 2):
            self.assertEqual(a.entra(self.password, "198.51.100.9")[0], 200)

    def test_una_richiesta_che_arriva_da_un_altro_sito_non_entra(self):
        codice, _, intestazioni = self.chiedi(self.diretto, "POST", "/accedi", "password=" + self.password,
                                              Origin="https://altro.esempio.org")
        self.assertEqual(codice, 403)
        self.assertNotIn("Set-Cookie", intestazioni)

    def test_il_nome_del_secondo_accesso_non_si_puo_fingere_dal_login(self):
        self.assertEqual(self.chiedi(self.interno, "GET", "/api/stato", **{"X-Authentik-Username": c.UTENTE_DIRETTO})[0], 403)

    def test_si_chiude_solo_entrando_dal_login(self):
        biscotto = self.biscotto()
        codice, testo, _ = self.chiedi(self.diretto, "POST", "/api/accesso", "{}", Cookie=biscotto, **{"X-Takit-Console": "1"})
        self.assertEqual(codice, 403)
        self.assertIn("login", testo)
        self.assertIsNotNone(c.accesso_aperto(self.imp))
        codice, testo, _ = self.chiedi(self.interno, "POST", "/api/accesso", "{}",
                                       **{"X-Authentik-Username": "anna", "X-Takit-Console": "1"})
        self.assertEqual(codice, 200)
        self.assertIsNotNone(c.accesso_aperto(self.imp), "resta aperto finche' chi lavora non esegue la richiesta")
        c.cmd_lavora(self.imp)
        self.assertIsNone(c.accesso_aperto(self.imp))
        esito = self.servizio.esito(json.loads(testo)["id"])[1]
        self.assertEqual((esito["codice"], esito["utente"]), (0, "anna"))
        self.assertIn("disattivato", esito["uscita"])
        # da adesso la porta della password non fa piu' entrare nessuno, nemmeno chi era gia' dentro
        self.assertEqual(self.chiedi(self.diretto, "GET", "/api/stato", Cookie=biscotto)[0], 403)
        codice, pagina, _ = self.chiedi(self.diretto, "GET", "/")
        self.assertEqual(codice, 403)
        self.assertIn("https://admin.esempio.org/", pagina)
        self.assertEqual(self.entra(self.password)[1], "/?errore=1")
        self.assertFalse(c.leggi_json(self.imp.p(*c.STATO))["accesso_diretto"]["aperto"])

    def test_non_si_chiude_da_solo(self):
        """Anche con tutto installato resta aperto finche' l'amministratore non lo chiude."""
        c.cmd_lavora(self.imp)
        c.cmd_lavora(self.imp)
        self.assertIsNotNone(c.accesso_aperto(self.imp))
        self.assertEqual(self.entra(self.password)[0:2], (303, "/"))

    def test_riaprirlo_cambia_la_password_e_butta_fuori_chi_era_dentro(self):
        biscotto, vecchia = self.biscotto(), self.password
        nuova = self.apri("Sentiero-Tre-Croci-Nord-77")
        self.assertEqual(self.chiedi(self.diretto, "GET", "/api/stato", Cookie=biscotto)[0], 403)
        self.assertEqual(self.entra(vecchia)[1], "/?errore=1")
        self.assertEqual(self.entra(nuova)[1], "/")

    def test_la_porta_ascolta_solo_finche_l_accesso_e_aperto(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.imp.porta_diretta = s.getsockname()[1]
        ferma = threading.Event()
        filo = threading.Thread(target=c.guardia_accesso, args=(self.imp, self.servizio, 0.05, ferma), daemon=True)
        with contextlib.redirect_stdout(io.StringIO()):
            filo.start()

            def aperta():
                with socket.socket() as s:
                    s.settimeout(1)
                    return s.connect_ex(("127.0.0.1", self.imp.porta_diretta)) == 0

            def aspetta(come):
                fine = time.time() + 5
                while aperta() != come and time.time() < fine:
                    time.sleep(0.05)
                return aperta()
            self.assertTrue(aspetta(True))
            c.togli(self.imp.p(*c.ACCESSO))
            self.assertFalse(aspetta(False))
            ferma.set()
            filo.join(timeout=5)


class ComandoDiInstallazione(unittest.TestCase):
    """Il comando unico di installazione non si puo' provare qui (serve un server): si controlla com'e' scritto."""

    def setUp(self):
        with open(os.path.join(RADICE, "installa.sh"), encoding="utf-8") as f:
            self.testo = f.read()

    def test_e_scritto_bene(self):
        import subprocess
        r = subprocess.run(["bash", "-n", os.path.join(RADICE, "installa.sh")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_la_password_la_chiede_la_console_e_lo_script_non_la_tocca(self):
        self.assertIn("takit_console.py\" apri-accesso", self.testo)
        for vietato in ("getpass", "read -s", "PASSWORD=", "password=", "--password"):
            self.assertNotIn(vietato, self.testo, f"lo script non deve maneggiare la password ({vietato})")

    def test_non_tocca_quello_che_c_e_gia(self):
        self.assertIn('if [ -f "$IMPIANTO" ]; then', self.testo)
        self.assertIn('[ -f "$ETC/segreti.env" ] ||', self.testo)
        self.assertNotIn("rm -rf", self.testo)

    def test_non_stringe_i_permessi_per_i_comandi_che_seguono(self):
        righe = [r.strip() for r in self.testo.split("\n") if r.strip().startswith("umask")]
        self.assertEqual([r.split()[1] for r in righe], ["022"])


if __name__ == "__main__":
    unittest.main()
