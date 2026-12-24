"""La sorveglianza che ripara (controllo in piu' e rimedio, formato 6 delle schede), le scadenze dei certificati
del TAK Server e il collegamento al sorgente che la licenza chiede."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import misure  # noqa: E402
import motore  # noqa: E402
import salute  # noqa: E402
import takit_console as c  # noqa: E402
from impianto import leggi_impianto, leggi_json  # noqa: E402


def scrivi(percorso, testo, modo=None):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo)
    if modo:
        os.chmod(percorso, modo)


class Banco(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.lavoro = os.path.join(self.t, "lavoro")
        self.file = os.path.join(self.t, "impianto.json")
        scrivi(self.file, json.dumps({"formato": 1, "profilo": "centrale", "dominio": "esempio.it", "estensioni": [], "radice": RADICE,
                                      "lavoro": self.lavoro, "segreti": os.path.join(self.t, "segreti.env"),
                                      "dati": os.path.join(self.t, "dati"), "docker": "/bin/true", "github": "http://127.0.0.1:19"}))
        self.imp = leggi_impianto(self.file)


class Formato6(unittest.TestCase):
    def errori(self, controllo, azioni=None, formato=6):
        m = {"formato": formato, "controllo": dict({"tipo": "http", "bersaglio": "pagina", "porta": 9000}, **controllo), "dati": [],
             "indirizzi": [], "azioni": azioni if azioni is not None else [{"id": "ripara", "nome": "Ripara", "file": "azioni/ripara.sh"}]}
        return controlla.controlla_formato_3("modulo x", m, None)

    def test_un_controllo_in_piu_e_un_rimedio_si_scrivono_cosi(self):
        self.assertEqual(self.errori({"in_piu": "servizi/guardia.sh", "rimedio": "ripara"}), [])
        self.assertEqual(self.errori({"in_piu": "servizi/guardia.sh"}), [])

    def test_gli_sbagli_si_dicono(self):
        for controllo, azioni, formato, atteso in (
                ({"in_piu": "servizi/guardia.sh"}, None, 5, "'controllo.in_piu' c'e' dal formato 6"),
                ({"rimedio": "ripara"}, None, 5, "'controllo.rimedio' c'e' dal formato 6"),
                ({"in_piu": "../fuori.sh"}, None, 6, "deve essere un file dentro la cartella del modulo"),
                ({"tipo": "stato", "file": "stato.sh", "in_piu": "servizi/guardia.sh"}, None, 6, "si aggiunge a un controllo tcp o http"),
                ({"rimedio": "ripara"}, None, 6, "vale solo insieme a 'controllo.in_piu'"),
                ({"in_piu": "servizi/guardia.sh", "rimedio": "manca"}, None, 6, "deve essere l'id di un pulsante di questo modulo"),
                ({"in_piu": "servizi/guardia.sh", "rimedio": "ripara"},
                 [{"id": "ripara", "nome": "Ripara", "file": "azioni/ripara.sh", "conferma": "Sicuro?"}], 6, "lo preme lo stack, da solo")):
            testo = " | ".join(self.errori(controllo, azioni, formato))
            self.assertIn(atteso, testo, controllo)

    def test_il_login_ha_il_controllo_dell_elenco_e_il_suo_rimedio(self):
        with open(os.path.join(RADICE, "moduli", "identita", "modulo.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertGreaterEqual(m["formato"], 6)    # dal 20/11/2026 e' al 9: il suo database si sa rimettere
        self.assertEqual((m["controllo"]["in_piu"], m["controllo"]["rimedio"]), ("servizi/elenco/guardia.sh", "riavvia-elenco"))
        rimedio = next(a for a in m["azioni"] if a["id"] == "riavvia-elenco")
        self.assertFalse({"conferma", "chiede", "consegna"} & set(rimedio))


class ControlloInPiu(Banco):
    """La porta risponde, ma un pezzo del modulo no: lo dice il controllo in piu'."""

    def setUp(self):
        super().setUp()
        self.porta = socket.socket()
        self.porta.bind(("127.0.0.1", 0))
        self.porta.listen(5)
        self.addCleanup(self.porta.close)
        self.cartella = os.path.join(self.t, "modulo")
        self.guardia = os.path.join(self.cartella, "guardia.sh")

        class Stack:
            moduli = {"x": {"formato": 6, "controllo": {"tipo": "tcp", "porta": self.porta.getsockname()[1], "in_piu": "guardia.sh"}}}
            cartella_di = {"x": self.cartella}
        self.s = Stack()

    def test_se_la_porta_risponde_conta_il_controllo_in_piu(self):
        scrivi(self.guardia, "echo 'elenco pronto (12 utenti)'\nexit 0\n")
        self.assertEqual(salute.misura(self.s, self.imp, "x")["tipo"], "ok")
        scrivi(self.guardia, "echo qualcosa\necho \"l'elenco non accetta l'utente di servizio\"\nexit 1\n")
        self.assertEqual(salute.misura(self.s, self.imp, "x"),
                         {"tipo": "errore", "testo": "l'elenco non accetta l'utente di servizio", "modo": "stato", "in_piu": True})

    def test_se_la_porta_non_risponde_il_controllo_in_piu_non_parte_nemmeno(self):
        scrivi(self.guardia, f"touch '{self.t}/lanciato'\nexit 1\n")
        self.porta.close()
        esito = salute.misura(self.s, self.imp, "x")
        self.assertEqual(esito["tipo"], "errore")
        self.assertNotIn("in_piu", esito)                                         # e' il modulo a non rispondere: non c'e' rimedio da premere
        self.assertFalse(os.path.exists(os.path.join(self.t, "lanciato")))

    def test_una_scheda_dei_formati_di_prima_non_lo_guarda(self):
        scrivi(self.guardia, "exit 1\n")
        self.s.moduli["x"]["formato"] = 5
        self.assertEqual(salute.misura(self.s, self.imp, "x")["tipo"], "ok")


class Guardia(Banco):
    """Dopo un giro di sorveglianza: quando si preme il rimedio, e quando no."""

    def setUp(self):
        super().setUp()
        scrivi(os.path.join(self.lavoro, "installati.json"), json.dumps({"identita": {"acceso": True, "quando": 1}}))
        self.salute(falliti=2)

    def salute(self, **voce):
        v = dict({"tipo": "errore", "testo": "l'elenco non accetta l'utente di servizio", "falliti": 2, "in_piu": True, "provato": True}, **voce)
        scrivi(self.imp.p(*salute.FILE), json.dumps({"quando": 1, "moduli": {"identita": v}}))

    def coda(self):
        try:
            return [leggi_json(os.path.join(self.imp.p(*c.LAVORI), n)) for n in sorted(os.listdir(self.imp.p(*c.LAVORI)))]
        except OSError:
            return []

    def svuota(self):
        shutil.rmtree(self.imp.p(*c.LAVORI), True)

    def guardia(self, adesso, acceso_da=5000):
        import io
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()) as testo:
            codice = c.cmd_guardia(self.imp, adesso=adesso, acceso_da=acceso_da)
        self.assertEqual(codice, 0)
        return testo.getvalue()

    def test_dopo_due_giri_andati_male_preme_il_rimedio_e_lo_lascia_scritto(self):
        testo = self.guardia(100000)
        self.assertIn("in coda: Login unico (Authentik), Riavvia l'elenco di utenti e gruppi", testo)
        lavori = self.coda()
        self.assertEqual(len(lavori), 1)
        self.assertEqual({k: lavori[0][k] for k in ("tipo", "utente", "modulo", "azione")},
                         {"tipo": "azione", "utente": "takit-di-guardia", "modulo": "identita", "azione": "riavvia-elenco"})
        self.assertTrue(c.lavoro_valido(lavori[0]))
        self.assertEqual(leggi_json(self.imp.p(*c.RIMEDI)), {"identita": [100000]})

    def test_non_preme_quando_non_e_il_caso(self):
        for che_cosa, voce in (("un solo giro andato male", {"falliti": 1}), ("il modulo non risponde affatto", {"in_piu": False}),
                               ("va tutto bene", {"tipo": "ok", "falliti": 0})):
            self.salute(**voce)
            self.guardia(100000)
            self.assertEqual(self.coda(), [], che_cosa)
        self.salute()
        self.assertIn("il server è acceso da poco", self.guardia(100000, acceso_da=300))
        self.assertEqual(self.coda(), [])
        scrivi(os.path.join(self.lavoro, "installati.json"), json.dumps({"identita": {"acceso": False}}))        # spento apposta
        self.guardia(100000)
        self.assertEqual(self.coda(), [])

    def test_non_preme_a_catena(self):
        self.guardia(100000)
        # la console sta gia' lavorando (il rimedio di prima e' ancora in coda): aspetta
        self.assertIn("eseguito da poco", self.guardia(100000 + 300))
        self.svuota()
        self.assertIn("eseguito da poco", self.guardia(100000 + 600))                # non sono passati 15 minuti
        self.assertEqual(self.coda(), [])
        self.assertIn("in coda", self.guardia(100000 + 1000))
        self.assertIn("ha già un'operazione in corso", self.guardia(100000 + 2000))    # il secondo e' ancora in coda
        self.svuota()
        self.assertIn("in coda", self.guardia(100000 + 2000))
        self.svuota()
        # tre in un giorno: il quarto no, e lo dice come errore
        testo = self.guardia(100000 + 3000)
        self.assertIn("ERRORE: Login unico (Authentik): il ripristino \"Riavvia l'elenco di utenti e gruppi\" è già stato eseguito 3 volte", testo)
        self.assertEqual(self.coda(), [])
        # il giorno dopo si ricomincia
        self.assertIn("in coda", self.guardia(100000 + 90000))

    def test_quando_smette_di_provarci_lo_dice_per_posta_una_volta_al_giorno(self):
        import email
        import email.policy
        import prova_salute_copie as banco
        fornitore = banco.PostaFinta()
        self.addCleanup(fornitore.server_close)
        self.addCleanup(fornitore.shutdown)
        self.imp.posta = {"server": "127.0.0.1", "porta": fornitore.server_address[1], "sicurezza": "nessuna",
                          "mittente": "takit@esempio.it", "destinatari": ["anna@esempio.it"]}
        # tre rimedi gia' premuti oggi, l'ultimo da piu' di un quarto d'ora
        scrivi(self.imp.p(*c.RIMEDI), json.dumps({"identita": [100000, 101000, 102000]}))
        self.assertIn("serve un'azione manuale", self.guardia(104000))
        self.assertEqual(self.coda(), [])
        (una,) = fornitore.arrivate
        m = email.message_from_string(una, policy=email.policy.default)
        self.assertEqual(str(m["Subject"]), "takit esempio.it: Login unico (Authentik) non si ripristina automaticamente, serve un'azione manuale")
        testo = m.get_content()
        self.assertIn("l'elenco non accetta l'utente di servizio", testo)
        self.assertIn("ha eseguito automaticamente \"Riavvia l'elenco di utenti e gruppi\" 3 volte in un giorno senza risultato", testo)
        self.assertIn("https://admin.esempio.it/", testo)
        # ai giri dopo lo ripete nel registro, ma non manda un'altra email
        for dopo in (104300, 110000, 150000):
            self.assertIn("serve un'azione manuale", self.guardia(dopo))
        self.assertEqual(len(fornitore.arrivate), 1)
        # quello che si ricorda sta nello stesso file dei rimedi, sotto una voce che non e' un modulo, e non disturba
        scritto = leggi_json(self.imp.p(*c.RIMEDI))
        self.assertEqual(scritto[c.GIA_DETTO], {"identita": 104000})
        self.assertEqual(scritto["identita"], [100000, 101000, 102000])
        # passato un giorno dai primi rimedi lo stack ci riprova
        self.assertIn("in coda", self.guardia(100000 + 90000))

    def test_senza_posta_la_guardia_si_ferma_lo_stesso_e_non_si_rompe(self):
        scrivi(self.imp.p(*c.RIMEDI), json.dumps({"identita": [100000, 101000, 102000]}))
        self.assertIsNone(self.imp.posta)
        self.assertIn("serve un'azione manuale", self.guardia(104000))
        self.assertEqual(leggi_json(self.imp.p(*c.RIMEDI)), {"identita": [100000, 101000, 102000]})

    def test_la_guardia_gira_dopo_ogni_giro_di_sorveglianza(self):
        unita = motore.unita_di_sistema(self.imp)["takit-salute.service"]
        self.assertIn("salute.py giro --impianto", unita)
        self.assertRegex(unita, r"ExecStartPost=-\S+ \S*takit_console\.py guardia --impianto " + self.file)

    def test_una_persona_non_puo_portare_i_nomi_con_cui_lavora_lo_stack(self):
        with open(os.path.join(RADICE, "console", "takit_console.py"), encoding="utf-8") as f:
            self.assertIn("u not in (UTENTE_DIRETTO, UTENTE_DI_NOTTE, UTENTE_DI_GUARDIA)", f.read())


@unittest.skipUnless(shutil.which("openssl"), "openssl non c'e': prova saltata")
class Scadenze(unittest.TestCase):
    """Il pulsante e il controllo di ogni notte delle scadenze. I certificati sono veri, fatti qui."""

    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.files = os.path.join(self.t, "nucleo-tak", "pacchetto-aperto", "tak", "certs", "files")
        os.makedirs(self.files)
        self.adesso = int(time.time())

    def certificato(self, nome, giorni):
        r = subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", str(giorni),
                            "-subj", "/CN=prova", "-keyout", os.path.join(self.t, "chiave"), "-out", os.path.join(self.files, nome)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def premi(self, di_notte=False, tra_giorni=0):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.t, "TAKIT_DOMINIO": "esempio.it",
                    "TAKIT_ADESSO": str(self.adesso + tra_giorni * 86400 + 3600)}
        if di_notte:
            ambiente["TAKIT_DI_NOTTE"] = "1"
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "nucleo-tak", "azioni", "scadenze.sh")], capture_output=True, text=True, env=ambiente)

    def test_con_il_pulsante_si_vedono_tutte_e_si_sa_qual_e_la_piu_vicina(self):
        self.certificato("root-ca.pem", 3650)
        self.certificato("ca.pem", 730)
        self.certificato("takserver.esempio.it.pem", 400)
        r = self.premi()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"✔ L'autorita' radice: scade il \d\d/\d\d/\d{4}, tra 36(49|50) giorni")
        self.assertIn("✔ L'autorita' intermedia: scade il", r.stdout)
        self.assertIn("✔ Il certificato del server: scade il", r.stdout)
        self.assertNotIn("amministratore", r.stdout)                                # un file che non c'e' non e' un errore
        self.assertRegex(r.stdout, r"✔ Nessuna scadenza nei prossimi 90 giorni\. La piu' vicina e' tra (399|400) giorni\.")
        self.assertFalse(os.path.exists(os.path.join(self.t, "nucleo-tak", "scadenze")))  # il pulsante non consuma gli avvisi

    def test_di_notte_tace_finche_non_c_e_un_avviso_da_dare(self):
        self.certificato("ca.pem", 200)
        r = self.premi(di_notte=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_gli_avvisi_arrivano_a_90_75_60_45_giorni_e_poi_ogni_giorno(self):
        self.certificato("ca.pem", 200)
        avvisi = {}
        for giorno in range(105, 200):                                              # da 95 giorni prima della scadenza all'ultimo
            r = self.premi(di_notte=True, tra_giorni=giorno)
            if r.stdout:
                mancano = 200 - giorno - 1 if "tra" not in r.stdout else int(r.stdout.split("scade tra ")[1].split(" ")[0]) if "scade tra " in r.stdout else 0
                avvisi[giorno] = (mancano, r.returncode)
        mancavano = sorted({m for m, _ in avvisi.values()}, reverse=True)
        # un avviso a ogni tappa (il giorno esatto dipende dall'ora), poi uno per notte sotto i 30 giorni
        sopra = [m for m in mancavano if m > 30]
        self.assertEqual(len(sopra), 4, mancavano)
        for tappa, visto in zip((90, 75, 60, 45), sopra):
            self.assertIn(visto, (tappa, tappa - 1))
        self.assertEqual([m for m in mancavano if 0 < m <= 30], list(range(30, 0, -1)))
        # sopra i 30 giorni e' un avviso (resta nella console, non in rosso); da 30 in giu' e' un errore
        self.assertTrue(all(codice == 0 for m, codice in avvisi.values() if m > 30))
        self.assertTrue(all(codice == 1 for m, codice in avvisi.values() if m <= 30))

    def test_un_certificato_scaduto_e_un_errore_e_dice_che_cosa_comporta(self):
        self.certificato("takserver.esempio.it.pem", 10)
        r = self.premi(di_notte=True, tra_giorni=12)
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: Il certificato del server e' SCADUTO il", r.stdout)
        self.assertIn("telefoni e programmi non si collegano piu' al TAK Server", r.stdout)
        r = self.premi(tra_giorni=12)
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: c'e' almeno un certificato scaduto", r.stdout)

    def test_la_stessa_notte_non_avvisa_due_volte_e_dove_il_tak_server_non_c_e_tace(self):
        self.certificato("ca.pem", 20)
        self.assertEqual(self.premi(di_notte=True).returncode, 1)
        r = self.premi(di_notte=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        shutil.rmtree(os.path.join(self.t, "nucleo-tak"))
        r = self.premi(di_notte=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertIn("non e' ancora installato", self.premi().stdout)

    def test_il_file_dice_da_dove_viene_e_il_pulsante_lo_preme_anche_lo_stack(self):
        with open(os.path.join(RADICE, "moduli", "nucleo-tak", "azioni", "scadenze.sh"), encoding="utf-8") as f:
            testa = f.read(1500)
        for pezzo in ("Adattato da infra-TAK", "scripts/guarddog/tak-intca-watch.sh", "Copyright (C) 2026 Andreas Johansson (TAKWERX)",
                      "AGPL-3.0-or-later", "Modificato per takit-stack il 18/11/2026"):
            self.assertIn(pezzo, testa)
        with open(os.path.join(RADICE, "moduli", "nucleo-tak", "modulo.json"), encoding="utf-8") as f:
            azione = next(a for a in json.load(f)["azioni"] if a["id"] == "scadenze")
        self.assertIs(azione["ogni_notte"], True)


class Licenza(Banco):
    def test_il_repository_e_agpl_e_la_console_offre_il_sorgente(self):
        with open(os.path.join(RADICE, "LICENSE"), encoding="utf-8") as f:
            self.assertIn("GNU AFFERO GENERAL PUBLIC LICENSE", f.read(200))
        stato = c.genera_stato(self.imp)
        self.assertEqual(stato["stack"]["sorgente"], misure.sorgente_dello_stack(RADICE))
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        self.assertIn('el("a",null,"Sorgente")', pagina)
        self.assertIn("licenza AGPL-3.0", pagina)

    def test_la_pagina_non_fa_girare_il_cerchio_quando_la_console_non_risponde(self):
        """Trovato sul server di prova il 18/11: "Aggiorna lo stack" era finito in quattro secondi, ma la pagina
        del secondo accesso, rimasta senza login dopo la ripartenza della console, ha girato per un quarto d'ora."""
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        # un login che non vale piu' riporta alla porta, con il segno che fa comparire la spiegazione
        self.assertIn('if(e.codice===403&&!FINTO)', pagina)
        self.assertIn('location.replace("/?errore=3")', pagina)
        self.assertIn("3", c.NOTE_ACCESSO)
        self.assertNotIn("3", c.NOTE_DI_ERRORE)
        # l'errore di una risposta porta con se' il suo numero, e una domanda che non torna viene lasciata
        self.assertIn("e.codice=r.status", pagina)
        self.assertIn("ac.abort()", pagina)
        # se la console tace lo si dice, al posto del cerchio
        self.assertIn("La pagina non riceve più risposta dalla console", pagina)
        self.assertLess(pagina.index("if(muto&&Date.now()-muto>8000)"), pagina.index('r.append(el("span","giro"))'))
        # l'operazione attesa si ritrova dopo un ricaricamento e dopo essere rientrati
        self.assertIn('sessionStorage.setItem("atteso"', pagina)
        self.assertIn('sessionStorage.getItem("atteso")', pagina)

    def test_dell_indirizzo_del_repository_restano_solo_proprietario_e_nome(self):
        r = os.path.join(self.t, "copia")
        for scritto, atteso in (("git@github.com:esempio/Takit-stack.git", "https://github.com/esempio/Takit-stack"),
                                ("https://github.com/esempio/Takit-stack", "https://github.com/esempio/Takit-stack"),
                                ("https://utente:ghp_segretissimo@github.com/esempio/Takit-stack.git", "https://github.com/esempio/Takit-stack"),
                                ("ssh://git@github.com/esempio/takit.stack.git", "https://github.com/esempio/takit.stack"),
                                ("https://altrove.example/esempio/x.git", ""), ("/percorso/sul/disco", "")):
            scrivi(os.path.join(r, ".git", "config"), f'[core]\n\tbare = false\n[remote "altro"]\n\turl = git@github.com:altri/altro.git\n'
                                                      f'[remote "origin"]\n\turl = {scritto}\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n')
            self.assertEqual(misure.sorgente_dello_stack(r), atteso, scritto)
            self.assertNotIn("segretissimo", misure.sorgente_dello_stack(r))
        self.assertEqual(misure.sorgente_dello_stack(os.path.join(self.t, "manca")), "")


if __name__ == "__main__":
    unittest.main()
