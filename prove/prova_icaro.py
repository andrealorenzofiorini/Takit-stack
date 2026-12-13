"""Prove del collegamento dell'Hub di ICARO al login (moduli/hub-icaro/servizi/icaro.py, fino alla 2.5.0 nel modulo
"ICARO", tolto il 12/12/2026): il programma vero contro un Authentik finto, le regole scritte nel login eseguite
davvero con utenti finti, la voce dell'impianto, il ripristino che la porta su un server nuovo."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, os.path.join(RADICE, "moduli", "hub-icaro", "servizi"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402
import finto_authentik  # noqa: E402
import icaro  # noqa: E402
import impianto as lib  # noqa: E402

PROGRAMMA = os.path.join(RADICE, "moduli", "hub-icaro", "servizi", "icaro.py")
HUB = "https://hub.esempio.org"
# la figura di ICARO nella pagina iniziale del login: quella dello stack, come le altre applicazioni (dalla 2.5.3)
ICONA_DELLO_STACK = "https://authentik.lab.esempio.org/takit-marca/icone/icaro.svg"


def scrivi(percorso, testo):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo)


class Banco(unittest.TestCase):
    """Un server dello stack vero (le schede vere), con login e portale installati e un Authentik finto."""

    def setUp(self):
        self.ak = finto_authentik.Authentik()
        self.addCleanup(self.ak.chiudi)
        base = finto.cartella_temporanea(self)
        self.file = os.path.join(base, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
             "dati": os.path.join(base, "dati"), "copie": {"cartella": os.path.join(base, "copie")}}
        scrivi(self.file, json.dumps(d))
        scrivi(d["segreti"], f"IDENTITA_TOKEN_GESTIONE={finto_authentik.TOKEN}\nCOPIE_CHIAVE_CIFRATURA=una-chiave-lunga-abbastanza-1234\n")
        os.chmod(d["segreti"], 0o600)
        lib.scrivi_json(os.path.join(d["lavoro"], "installati.json"),
                        {m: {"quando": 1, "acceso": True} for m in ("ingresso", "identita", "nucleo-tak", "portale")})
        scrivi(os.path.join(d["dati"], "portale", "dati", "settings.json"), json.dumps({"PORTAL_AUTH_REQUIRED_GROUP": "authentik Admins"}))
        self.consegna = os.path.join(base, "consegna.txt")
        self.ambiente = dict(os.environ, TAKIT_PROVA_AUTHENTIK=f"127.0.0.1:{self.ak.porta}", TAKIT_PROVA_SENZA_INTERNET="1",
                             TAKIT_CONSEGNA=self.consegna, TAKIT_IMPIANTO=self.file, TAKIT_RADICE=RADICE)

    def lancia(self, comando, righe=""):
        if os.path.exists(self.consegna):
            os.unlink(self.consegna)
        return subprocess.run([sys.executable, PROGRAMMA, comando, "--impianto", self.file], input=righe,
                              env=self.ambiente, capture_output=True, text=True)

    def collega(self, hub=HUB, ruolo="user"):
        return self.lancia("collega", f"{hub}\n{ruolo}\n")

    def codici(self):
        with open(self.consegna, encoding="utf-8") as f:
            return dict(r.split("=", 1) for r in f.read().split("\n") if r and not r.startswith("#"))

    def imp(self):
        return lib.leggi_impianto(self.file)


class Collega(Banco):
    def test_collega_crea_tutto_nel_login_e_lascia_i_codici_da_scaricare(self):
        r = self.collega()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        S = self.ak.stato
        (prov,) = S["provider"].values()
        self.assertEqual(prov["name"], "ICARO")
        self.assertEqual(prov["redirect_uris"], [{"matching_mode": "strict", "url": HUB + "/api/auth/oidc/callback"}])
        self.assertEqual(prov["grant_types"], ["authorization_code", "refresh_token"])
        self.assertEqual(prov["authorization_flow"], "f-imp")
        app = S["app"]["icaro"]
        self.assertEqual((app["meta_launch_url"], app["meta_icon"]), (HUB + "/api/auth/oidc/start", ICONA_DELLO_STACK))
        (pol,) = S["politiche"].values()
        self.assertEqual([(b["target"], b["policy"]) for b in S["legami"]], [(app["pk"], pol["pk"])])
        self.assertEqual(sum(1 for m in S["ambiti"] if m.get("scope_name") == "icaro"), 1)
        self.assertEqual(self.imp().icaro, {"hub": HUB, "ruolo": "user"})
        c = self.codici()
        self.assertEqual(c["ICARO_OIDC_ISSUER"], "https://authentik.lab.esempio.org/application/o/icaro/")
        self.assertEqual((c["ICARO_OIDC_CLIENT_ID"], c["ICARO_OIDC_CLIENT_SECRET"]), (prov["client_id"], prov["client_secret"]))
        self.assertEqual(c["ICARO_OIDC_REDIRECT_URI"], HUB + "/api/auth/oidc/callback")
        self.assertEqual(c["ICARO_OIDC_SCOPES"], "openid profile email offline_access icaro")
        self.assertEqual(c["ICARO_OIDC_GROUP_ROLES"],
                         '"authentik Admins:admin,authentik-PROVA-AgencyAdmin:superuser,takit-global-admin:admin,'
                         'takit-agency-admin:superuser"')
        self.assertEqual(os.stat(self.consegna).st_mode & 0o777, 0o600)
        # il segreto non finisce mai nel risultato, che la console conserva
        self.assertNotIn(prov["client_secret"], r.stdout + r.stderr)
        self.assertIn("✔ ICARO è collegato al login", r.stdout)
        self.assertIn("I codici per l'Hub sono pronti.", r.stdout)

    def test_l_icona_e_disegnata_come_quelle_delle_altre_applicazioni(self):
        r = self.collega()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ak.stato["app"]["icaro"]["meta_icon"], ICONA_DELLO_STACK)
        self.assertIn("applicazione 'icaro' con l'icona dello stack", r.stdout)
        # e' un file del marchio, servito dall'ingresso come le figure delle pagine protette
        self.assertTrue(os.path.isfile(os.path.join(RADICE, "marca", "icone", "icaro.svg")))

    def test_un_hub_collegato_prima_prende_la_figura_dello_stack(self):
        # fino alla 2.5.2 l'applicazione aveva l'icona dell'Hub: rilanciando (cioe' reinstallando il modulo) cambia
        self.assertEqual(self.collega().returncode, 0)
        self.ak.stato["app"]["icaro"]["meta_icon"] = HUB + "/img/icaro-app-icon-192.png"
        r = self.collega()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ak.stato["app"]["icaro"]["meta_icon"], ICONA_DELLO_STACK)
        self.assertEqual(len(self.ak.stato["app"]), 1)

    def test_ricollegare_non_fa_doppioni_e_tiene_il_segreto(self):
        self.assertEqual(self.collega().returncode, 0)
        primo = self.codici()["ICARO_OIDC_CLIENT_SECRET"]
        r = self.collega(ruolo="sar")
        self.assertEqual(r.returncode, 0, r.stdout)
        S = self.ak.stato
        self.assertEqual((len(S["provider"]), len(S["app"]), len(S["politiche"]), len(S["legami"])), (1, 1, 1, 1))
        self.assertEqual(self.codici()["ICARO_OIDC_CLIENT_SECRET"], primo)
        self.assertEqual(self.codici()["ICARO_OIDC_DEFAULT_ROLE"], "sar")
        self.assertEqual(self.imp().icaro["ruolo"], "sar")

    def test_i_dati_sbagliati_si_fermano_prima_di_toccare_il_login(self):
        for hub, ruolo, frase in (("http://hub.esempio.org", "user", "va scritto intero"),
                                  ("https://hub.esempio.org/qualcosa", "user", "va scritto intero"),
                                  (HUB, "admin", "deve essere uno tra")):
            with self.subTest(hub=hub, ruolo=ruolo):
                r = self.collega(hub, ruolo)
                self.assertEqual(r.returncode, 1)
                self.assertIn(frase, r.stdout)
        self.assertEqual(self.ak.stato["registro"], [])
        self.assertIsNone(self.imp().icaro)

    def test_senza_login_o_portale_installati_non_si_collega(self):
        lib.scrivi_json(self.imp().p("installati.json"), {"ingresso": {"quando": 1, "acceso": True}})
        r = self.collega()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Prima vanno installati il login unico (Authentik) e TAK Portal", r.stdout)

    def test_la_chiave_sbagliata_lo_dice(self):
        self.ambiente["TAKIT_PROVA_AUTHENTIK"] = "127.0.0.1:9"        # nessuno risponde
        r = self.collega()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Il login (Authentik) non risponde", r.stdout)
        self.assertTrue(r.stdout.rstrip().endswith("è acceso?"), r.stdout)


class DopoCollegato(Banco):
    def setUp(self):
        super().setUp()
        r = self.collega()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_scollega_toglie_tutto_e_la_voce(self):
        r = self.lancia("scollega")
        self.assertEqual(r.returncode, 0, r.stdout)
        S = self.ak.stato
        self.assertEqual((S["provider"], S["app"], S["politiche"], S["legami"]), ({}, {}, {}, []))
        self.assertFalse(any(m.get("scope_name") == "icaro" for m in S["ambiti"]))
        self.assertIsNone(self.imp().icaro)
        # rilanciato su un login gia' pulito non si ferma (la disinstallazione si puo' riprovare)
        self.assertEqual(self.lancia("scollega").returncode, 0)

    def test_restano_solo_collega_e_scollega(self):
        for vecchio in ("codici", "segreto", "verifica", "confronta", "stato"):
            self.assertNotEqual(self.lancia(vecchio).returncode, 0, vecchio)


class LeRegoleNelLogin(unittest.TestCase):
    """La regola e la mappa sono codice Python che gira dentro Authentik: qui le si esegue davvero, con utenti finti."""

    class Gruppo:
        def __init__(self, nome):
            self.name = nome

    def utente(self, *gruppi, attributi=None):
        class Utente:
            username, name = "prova1lab", "Prova Laboratorio"

            def all_groups(s):
                return [self.Gruppo(g) for g in gruppi]
        u = Utente()
        u.attributes = attributi or {}

        class Richiesta:
            user = u
        return Richiesta()

    def esegui(self, espressione, richiesta):
        corpo = "def regola(request):\n" + "".join("    " + r + "\n" for r in espressione.split("\n"))
        spazio = {}
        exec(compile(corpo, "regola", "exec"), spazio)
        return spazio["regola"](richiesta)

    def test_chi_entra(self):
        regola = icaro.espressione_politica(["authentik admins"])
        for gruppi, entra in ((["tak_PROVA Squadra"], True), (["tak_ROLE_ADMIN"], False), (["authentik Admins"], True),
                              (["authentik-CRI-AgencyAdmin"], True), (["qualcos'altro"], False), ([], False)):
            with self.subTest(gruppi=gruppi):
                self.assertIs(self.esegui(regola, self.utente(*gruppi)), entra)

    def test_la_mappa_manda_gruppi_segni_e_attributi(self):
        mappa = icaro.espressione_mappa(["authentik admins"])
        d = self.esegui(mappa, self.utente("tak_PROVA Squadra", "authentik-PROVA-AgencyAdmin",
                                           attributi={"agency": "PROVA", "radio_callsign": "07", "goauthentik.io/user/sources": 1}))
        self.assertEqual(d["groups"], ["tak_PROVA Squadra", "authentik-PROVA-AgencyAdmin", "takit-agency-admin"])
        self.assertEqual(d["tak_portal"], {"agency": "PROVA", "radio_callsign": "07", "username": "prova1lab",
                                           "name": "Prova Laboratorio"})
        self.assertEqual(self.esegui(mappa, self.utente("authentik Admins"))["groups"], ["authentik Admins", "takit-global-admin"])


class NelloStack(unittest.TestCase):
    def test_il_modulo_icaro_non_c_e_piu_il_collegamento_lo_tiene_l_hub(self):
        # (12/12/2026, Andrea: "il modulo ICARO lo eliminiamo del tutto") un Hub di ICARO nello stack gira sullo
        # stesso server: il modulo che collegava al login un Hub che gira altrove non serve piu'
        s = controlla.carica(RADICE, [])
        self.assertEqual(s.errori, [])
        self.assertNotIn("icaro", s.moduli)
        self.assertNotIn("icaro", controlla.SI_PUO_FARE_SENZA)
        self.assertNotIn("icaro", s.aggiuntivi["centrale"])
        self.assertFalse(os.path.exists(os.path.join(RADICE, "moduli", "icaro")))
        m = s.moduli["hub-icaro"]
        self.assertEqual((m["servizi"]["prepara"], m["servizi"]["togli"]), ("servizi/prepara.sh", "servizi/togli.sh"))

    def test_la_voce_dell_impianto_resta_e_si_controlla(self):
        base = finto.cartella_temporanea(self)
        file = os.path.join(base, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE, "lavoro": base}
        scrivi(file, json.dumps(dict(d, icaro={"hub": HUB, "ruolo": "user"})))
        self.assertEqual(lib.leggi_impianto(file).icaro, {"hub": HUB, "ruolo": "user"})
        for cattiva in ({"hub": "http://x.org", "ruolo": "user"}, {"hub": HUB, "ruolo": "admin"}, {"hub": HUB}):
            scrivi(file, json.dumps(dict(d, icaro=cattiva)))
            with self.assertRaises(ValueError):
                lib.leggi_impianto(file)


class Ripristino(unittest.TestCase):
    def test_un_server_nuovo_prende_il_collegamento_dal_backup(self):
        import prova_ripristino as banco
        b = banco.Banco("run")
        b.setUp()
        try:
            file, imp = b.server()
            b.installa_e_riempi(file, imp)
            with open(file) as f:
                d = json.load(f)
            d["icaro"] = {"hub": HUB, "ruolo": "sar"}
            scrivi(file, json.dumps(d))
            nome = b.backup(lib.leggi_impianto(file))
            file2, imp2 = b.server("nuovo")
            os.makedirs(imp2.copie["cartella"])
            import shutil
            shutil.copy2(os.path.join(imp.copie["cartella"], nome), imp2.copie["cartella"])
            codice, testo = b.rimetti(file2)
            self.assertEqual(codice, 0, testo)
            self.assertEqual(lib.leggi_impianto(file2).icaro, {"hub": HUB, "ruolo": "sar"})
            self.assertIn("il collegamento di ICARO", testo)
        finally:
            b.doCleanups()


class IconaNelLogin(unittest.TestCase):
    """Quale figura riceve l'applicazione di ICARO."""

    def test_con_il_marchio_quella_dello_stack(self):
        imp = mock.Mock(radice=RADICE)
        self.assertEqual(icaro.icona_nel_login(imp, HUB, "https://authentik.lab.esempio.org"), ICONA_DELLO_STACK)

    def test_senza_il_marchio_quella_dell_hub(self):
        imp = mock.Mock(radice=finto.cartella_temporanea(self))     # nessuna cartella "marca"
        self.assertEqual(icaro.icona_nel_login(imp, HUB, "https://authentik.lab.esempio.org"),
                         HUB + "/img/icaro-app-icon-192.png")

    def test_senza_la_figura_di_icaro_quella_dell_hub(self):
        radice = finto.cartella_temporanea(self)
        shutil.copytree(os.path.join(RADICE, "marca"), os.path.join(radice, "marca"))
        os.remove(os.path.join(radice, "marca", "icone", "icaro.svg"))
        imp = mock.Mock(radice=radice)
        self.assertEqual(icaro.icona_nel_login(imp, HUB, "https://authentik.lab.esempio.org"),
                         HUB + "/img/icaro-app-icon-192.png")


if __name__ == "__main__":
    unittest.main()
