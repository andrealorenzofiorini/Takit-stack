#!/usr/bin/env python3
"""Prove dell'elenco di utenti e gruppi (LDAP): il pezzo del login che lo offre e il pezzo del TAK Server
che lo legge. Authentik e il TAK Server veri qui non ci sono: si prova quello che lo stack scrive e come
reagisce alle risposte possibili.

Si lanciano con:  python3 -m unittest discover -s prove -p "prova_*.py"
Usano solo la libreria standard di Python.
"""
import contextlib
import importlib.util
import io
import os
import re
import stat
import subprocess
import sys
import types
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, QUI)

import finto  # noqa: E402

LOGIN = os.path.join(RADICE, "moduli", "identita")
TAK = os.path.join(RADICE, "moduli", "nucleo-tak")
FILE_ELENCO = os.path.join(LOGIN, "servizi", "elenco", "takit-elenco.yaml")


def carica(percorso, nome):
    spec = importlib.util.spec_from_file_location(nome, percorso)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class FileDiAuthentik(unittest.TestCase):
    """Il file che Authentik applica da solo. Si controlla com'e' scritto: i nomi dei modelli e dei campi sono
    stati confrontati a mano con il sorgente e con lo schema di Authentik 2026.8.3."""

    def setUp(self):
        with open(FILE_ELENCO, encoding="utf-8") as f:
            self.testo = f.read()
        # le voci, una per modello, nell'ordine in cui sono scritte
        self.voci = re.split(r"\n  - model: ", self.testo)[1:]
        self.modelli = [v.split("\n")[0].strip() for v in self.voci]

    def voce(self, modello):
        trovate = [v for v in self.voci if v.startswith(modello)]
        self.assertEqual(len(trovate), 1, modello)
        return trovate[0]

    def test_le_voci_sono_nell_ordine_in_cui_una_serve_all_altra(self):
        self.assertEqual(self.modelli, ["authentik_blueprints.metaapplyblueprint", "authentik_blueprints.metaapplyblueprint",
                                        "authentik_core.user", "authentik_providers_ldap.ldapprovider",
                                        "authentik_core.application", "authentik_outposts.outpost", "authentik_core.token"])

    def test_nel_file_non_c_e_nessun_segreto(self):
        # password e chiave Authentik le legge dal suo ambiente
        self.assertIn("password: !Env TAKIT_ELENCO_PASSWORD", self.voce("authentik_core.user"))
        self.assertIn("key: !Env TAKIT_ELENCO_CHIAVE", self.voce("authentik_core.token"))
        with open(os.path.join(LOGIN, "servizi", "compose.yaml"), encoding="utf-8") as f:
            servizi = f.read()
        # ... dove le mette il file dei servizi, prendendole dai segreti del server: per chi applica il file e per l'avamposto
        self.assertEqual(servizi.count("TAKIT_ELENCO_PASSWORD: ${LDAP_SERVIZIO_PASSWORD:?}"), 2)
        self.assertEqual(servizi.count("TAKIT_ELENCO_CHIAVE: ${IDENTITA_TOKEN_LDAP:?}"), 2)
        self.assertIn("AUTHENTIK_TOKEN: ${IDENTITA_TOKEN_LDAP:?}", servizi)

    def test_l_elenco_e_quello_che_il_tak_server_si_aspetta(self):
        elenco = carica(os.path.join(TAK, "servizi", "elenco.py"), "elenco_tak").voluti("x")
        fornitore = self.voce("authentik_providers_ldap.ldapprovider")
        self.assertIn("base_dn: dc=takldap", fornitore)
        self.assertIn("[slug, default-authentication-flow]", fornitore)
        self.assertIn("[slug, default-invalidation-flow]", fornitore)
        # l'utente di servizio: stesso nome dai due lati, e il permesso di leggere tutto l'elenco
        self.assertIn("username: takit-elenco", self.voce("authentik_core.user"))
        self.assertEqual(elenco["serviceAccountDN"], "cn=takit-elenco,ou=users,dc=takldap")
        self.assertIn("- permission: authentik_providers_ldap.search_full_directory\n        user: !KeyOf servizio", fornitore)
        self.assertTrue(all(elenco[k].endswith(",dc=takldap") for k in ("userstring", "groupBaseRDN", "userBaseRDN")))

    def test_l_avamposto_non_lo_accende_authentik(self):
        avamposto = self.voce("authentik_outposts.outpost")
        self.assertIn("type: ldap", avamposto)
        self.assertNotIn("service_connection", avamposto)        # niente Docker in mano ad Authentik
        # la chiave e' dell'utente che Authentik crea per l'avamposto: il nome dell'uno dipende dal nome dell'altro
        self.assertIn("name: takit-elenco", avamposto)
        self.assertIn('[name, "Outpost takit-elenco Service-Account"]', self.voce("authentik_core.token"))
        self.assertIn("expiring: false", self.voce("authentik_core.token"))

    def test_il_contenitore_dell_elenco_non_apre_porte_sul_server(self):
        with open(os.path.join(LOGIN, "servizi", "compose.yaml"), encoding="utf-8") as f:
            pezzo = f.read().split("  identita-ldap:")[1]
        self.assertNotIn("ports:", pezzo)
        self.assertIn("- takit-elenco", pezzo)                    # il nome con cui lo cerca il TAK Server
        self.assertIn("ghcr.io/goauthentik/ldap:${IDENTITA_VERSIONE:-", pezzo)   # stessa versione del login


class PreparazioneDelLogin(unittest.TestCase):
    def setUp(self):
        self.motore = finto.cartella_temporanea(self)
        self.a = os.path.join(self.motore, "login", "takit-elenco.yaml")

    def prepara(self):
        return subprocess.run(["bash", os.path.join(LOGIN, "servizi", "prepara.sh")], capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"], "TAKIT_MOTORE": self.motore})

    def test_il_file_va_dove_authentik_lo_legge_e_viene_scritto_sul_posto(self):
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(FILE_ELENCO, "rb") as f, open(self.a, "rb") as g:
            self.assertEqual(f.read(), g.read())
        self.assertEqual(stat.S_IMODE(os.stat(self.a).st_mode), 0o644)
        prima = os.stat(self.a)
        r = self.prepara()                                        # gia' a posto: non lo tocca
        self.assertIn("gia' a posto", r.stdout)
        self.assertEqual(os.stat(self.a).st_mtime_ns, prima.st_mtime_ns)
        with open(self.a, "a") as f:                              # cambiato a mano: torna com'era, nello stesso file
            f.write("# a mano\n")
        r = self.prepara()
        self.assertEqual(os.stat(self.a).st_ino, prima.st_ino)    # scritto sul posto: Authentik se ne accorge
        with open(FILE_ELENCO, "rb") as f, open(self.a, "rb") as g:
            self.assertEqual(f.read(), g.read())


class LaProva(unittest.TestCase):
    """prova.py gira dentro il contenitore di Authentik: qui la libreria LDAP e' finta."""

    def lancia(self, accetta=True, utenti=("akadmin", "takit-elenco", "mario"), gruppi=("authentik Admins", "tak_Varese", "TAK_Soccorso"),
               errore=None):
        chiamate = []

        class Voce:
            def __init__(self, cn):
                self.cn = cn

        class Collegamento:
            def __init__(self, server, user=None, password=None, receive_timeout=None):
                chiamate.append(("collegamento", server, user, password))
                self.entries, self.result = [], {"description": "invalidCredentials"}

            def bind(self):
                if errore:
                    raise errore
                return accetta

            def search(self, base, filtro, attributes=None):
                chiamate.append(("cerca", base, filtro))
                self.entries = [Voce(x) for x in (utenti if base.startswith("ou=users") else gruppi)]

            def unbind(self):
                chiamate.append(("chiude",))

        finta = types.ModuleType("ldap3")
        finta.Connection = Collegamento
        finta.Server = lambda nome, port=None, connect_timeout=None: f"{nome}:{port}"
        vecchia, sys.modules["ldap3"] = sys.modules.get("ldap3"), finta
        os.environ["P"] = "segreto-dell-elenco"
        try:
            modulo = carica(os.path.join(LOGIN, "servizi", "elenco", "prova.py"), "prova_elenco_login")
            with contextlib.redirect_stdout(io.StringIO()) as detto:
                codice = modulo.main()
        finally:
            del os.environ["P"]
            if vecchia is None:
                del sys.modules["ldap3"]
            else:
                sys.modules["ldap3"] = vecchia
        return codice, detto.getvalue().strip(), chiamate

    def test_fa_le_domande_del_tak_server_con_il_suo_utente(self):
        codice, detto, chiamate = self.lancia()
        self.assertEqual((codice, detto), (0, "PRONTO 3 TAK_Soccorso, tak_Varese"))
        self.assertEqual(chiamate[0], ("collegamento", "takit-elenco:3389", "cn=takit-elenco,ou=users,dc=takldap", "segreto-dell-elenco"))
        self.assertIn(("cerca", "ou=users,dc=takldap", "(objectClass=user)"), chiamate)
        self.assertIn(("cerca", "ou=groups,dc=takldap", "(objectClass=group)"), chiamate)
        self.assertEqual(chiamate[-1], ("chiude",))

    def test_dice_che_cosa_non_va(self):
        self.assertEqual(self.lancia(accetta=False)[:2], (5, "RIFIUTATO invalidCredentials"))
        self.assertEqual(self.lancia(errore=OSError("rifiutata"))[:2], (4, "NON-RISPONDE OSError"))
        # chi non puo' leggere l'elenco intero vede solo se' stesso
        self.assertEqual(self.lancia(utenti=("takit-elenco",))[:2], (6, "SOLO-SE-STESSO"))
        self.assertEqual(self.lancia(gruppi=("authentik Admins",))[:2], (0, "PRONTO 3"))


class ControlloDellElenco(unittest.TestCase):
    """Il pulsante e il passo dopo l'accensione, con un Docker finto che risponde quello che gli si dice."""

    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.segreti, self.registro, self.risposta = (os.path.join(base, x) for x in ("segreti.env", "docker.txt", "risposta"))
        with open(self.segreti, "w") as f:
            f.write("ALTRO=x\nLDAP_SERVIZIO_PASSWORD=segreto-dell-elenco\n")
        self.docker = os.path.join(base, "docker")
        with open(self.docker, "w") as f:
            f.write(f"""#!/bin/bash
echo "$*" | head -n 1 >> {self.registro}
case "$1" in
  exec) cat > {base}/programma; echo "ambiente: P=${{P:+c-e}}" >> {self.registro}; cat {self.risposta} 2>/dev/null ;;
  inspect) echo true ;;
  logs) echo "riga del registro dell'avamposto" ;;
esac
""")
        os.chmod(self.docker, 0o755)
        self.base = base

    def risponde(self, riga):
        with open(self.risposta, "w") as f:
            f.write(riga + "\n")

    def lancia(self, *file, **in_piu):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_SEGRETI": self.segreti, "TAKIT_DOCKER": self.docker,
                    "TAKIT_ATTESA_ELENCO": "2", "TAKIT_PAUSA_ELENCO": "0"}
        ambiente.update(in_piu)
        return subprocess.run(["bash", os.path.join(LOGIN, *file)], capture_output=True, text=True, env=ambiente)

    def pulsante(self):
        return self.lancia("azioni", "controlla-elenco.sh")

    def chiamate(self):
        with open(self.registro) as f:
            return f.read()

    def test_quando_l_elenco_risponde_dice_quanti_utenti_e_quali_canali(self):
        self.risponde("PRONTO 12 tak_Soccorso, tak_Varese")
        r = self.pulsante()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ L'elenco di utenti e gruppi risponde: 12 utenti.", r.stdout)
        self.assertIn("canali: tak_Soccorso, tak_Varese", r.stdout)
        # la domanda parte dal contenitore di Authentik; la password passa dall'ambiente, il programma dall'ingresso
        self.assertIn("exec -i -e P takit-identita-server-1 sh -c", self.chiamate())
        self.assertIn("ambiente: P=c-e", self.chiamate())
        self.assertNotIn("segreto-dell-elenco", self.chiamate() + r.stdout + r.stderr)
        with open(os.path.join(self.base, "programma"), "rb") as f, open(os.path.join(LOGIN, "servizi", "elenco", "prova.py"), "rb") as g:
            self.assertEqual(f.read(), g.read())

    def test_senza_canali_lo_dice_ma_non_e_un_errore(self):
        self.risponde("PRONTO 2 ")
        r = self.pulsante()
        self.assertEqual(r.returncode, 0)
        self.assertIn("2 utenti", r.stdout)
        self.assertIn("nessun gruppo che inizi con tak_", r.stdout)

    def test_ogni_guasto_ha_la_sua_spiegazione(self):
        casi = (("RIFIUTATO invalidCredentials", "non accetta l'utente di servizio (invalidCredentials)"),
                ("SOLO-SE-STESSO", "non puo' leggerlo tutto"),
                ("NON-RISPONDE LDAPSocketOpenError", "non risponde (LDAPSocketOpenError)"),
                ("", "il contenitore di Authentik non e' acceso"))
        for riga, spiegazione in casi:
            with self.subTest(riga=riga):
                self.risponde(riga) if riga else os.path.exists(self.risposta) and os.unlink(self.risposta)
                r = self.pulsante()
                self.assertEqual(r.returncode, 1)
                self.assertIn("ERRORE:", r.stdout)
                self.assertIn(spiegazione, r.stdout)
        self.assertIn("riga del registro dell'avamposto", r.stdout)       # quando non risponde, fa vedere il perche'

    def test_senza_il_segreto_non_parte_nemmeno(self):
        with open(self.segreti, "w") as f:
            f.write("ALTRO=x\n")
        r = self.pulsante()
        self.assertEqual(r.returncode, 1)
        self.assertIn("manca il segreto LDAP_SERVIZIO_PASSWORD", r.stdout)
        self.assertFalse(os.path.exists(self.registro))

    def test_dopo_l_installazione_aspetta_l_elenco_ma_non_fa_fallire_il_login(self):
        self.risponde("PRONTO 3 tak_Varese")
        r = self.lancia("servizi", "dopo.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("L'elenco di utenti e gruppi risponde: 3 utenti", r.stdout)
        # al primo avvio Authentik non ha ancora applicato il file: e' un avviso, con che cosa fare
        self.risponde("RIFIUTATO invalidCredentials")
        r = self.lancia("servizi", "dopo.sh")
        self.assertEqual(r.returncode, 0)
        self.assertIn("! L'elenco non risponde ancora", r.stdout)
        self.assertIn("Controlla l'elenco di utenti e gruppi", r.stdout)
        self.assertEqual(self.chiamate().count("exec -i"), 3)      # una volta la prima, due tentativi la seconda


class UtenteDelLogin(unittest.TestCase):
    """utente.py gira dentro Authentik: qui i suoi utenti e gruppi sono finti."""

    def lancia(self, nome="mario-rossi", canale="Varese", utenti=(), gruppi=(), rotto=False):
        import runpy
        mondo = {"utenti": {u.username: u for u in utenti}, "gruppi": {g.name: g for g in gruppi}, "salvati": []}

        class Legame:
            def __init__(self, di):
                self.di = di

            def add(self, gruppo):
                self.di.dentro.append(gruppo.name)

        class Utente:
            def __init__(self, username, name="", type="internal", is_superuser=False):
                self.username, self.name, self.type, self.is_superuser = username, name, type, is_superuser
                self.is_active, self.password, self.dentro = False, None, []
                self.groups = Legame(self)

            def set_password(self, parola):
                if rotto:
                    raise RuntimeError("il database non risponde, password " + parola)
                self.password = parola

            def save(self):
                mondo["utenti"][self.username] = self
                mondo["salvati"].append(self.username)

        class Gruppo:
            def __init__(self, name, is_superuser=False):
                self.name, self.is_superuser = name, is_superuser

        class Elenco:
            def __init__(self, dove, fabbrica):
                self.dove, self.fabbrica = dove, fabbrica

            def filter(self, **quale):
                trovato = mondo[self.dove].get(next(iter(quale.values())))
                return types.SimpleNamespace(first=lambda: trovato)

            def create(self, name):
                mondo["gruppi"][name] = self.fabbrica(name)
                return mondo["gruppi"][name]

        Utente.objects, Gruppo.objects = Elenco("utenti", Utente), Elenco("gruppi", Gruppo)
        mondo["Utente"], mondo["Gruppo"] = Utente, Gruppo
        if utenti or gruppi:        # quelli che c'erano gia' diventano della stessa specie
            mondo["utenti"] = {u.username: Utente(u.username, type=u.type, is_superuser=u.is_superuser) for u in utenti}
            mondo["gruppi"] = {g.name: Gruppo(g.name, g.is_superuser) for g in gruppi}
        finti = {"authentik": types.ModuleType("authentik"), "authentik.core": types.ModuleType("authentik.core"),
                 "authentik.core.models": types.ModuleType("authentik.core.models")}
        finti["authentik.core.models"].User, finti["authentik.core.models"].Group = Utente, Gruppo
        vecchi = {k: sys.modules.get(k) for k in finti}
        sys.modules.update(finti)
        os.environ.update(U=nome, P="Cima-Rosa-Vento-2026!", C=canale)
        try:
            with contextlib.redirect_stdout(io.StringIO()) as detto:
                runpy.run_path(os.path.join(LOGIN, "servizi", "elenco", "utente.py"))
        finally:
            for k in ("U", "P", "C"):
                del os.environ[k]
            for k, v in vecchi.items():
                if v is None:
                    del sys.modules[k]
                else:
                    sys.modules[k] = v
        return detto.getvalue().strip(), mondo

    def gia(self, username, type="internal", is_superuser=False):
        return types.SimpleNamespace(username=username, type=type, is_superuser=is_superuser)

    def test_un_utente_nuovo_nasce_con_la_sua_password_dentro_il_canale(self):
        detto, mondo = self.lancia()
        self.assertEqual(detto, "TAKIT-ESITO CREATO GRUPPO-NUOVO")
        utente = mondo["utenti"]["mario-rossi"]
        self.assertEqual((utente.name, utente.type, utente.is_active, utente.password), ("mario-rossi", "internal", True, "Cima-Rosa-Vento-2026!"))
        self.assertEqual(utente.dentro, ["tak_Varese"])                    # il gruppo che il TAK Server legge come canale
        self.assertIn("tak_Varese", mondo["gruppi"])

    def test_un_utente_che_c_e_gia_cambia_password_e_si_aggiunge_al_canale(self):
        detto, mondo = self.lancia(utenti=[self.gia("mario-rossi")], gruppi=[types.SimpleNamespace(name="tak_Varese", is_superuser=False)])
        self.assertEqual(detto, "TAKIT-ESITO CAMBIATO GRUPPO-ESISTENTE")
        self.assertEqual(mondo["utenti"]["mario-rossi"].password, "Cima-Rosa-Vento-2026!")

    def test_chi_non_e_una_persona_qualunque_non_si_tocca(self):
        for protetto in (self.gia("akadmin", is_superuser=True), self.gia("takit-elenco", type="service_account"),
                         self.gia("ak-outpost-1234", type="internal_service_account")):
            with self.subTest(utente=protetto.username):
                detto, mondo = self.lancia(nome=protetto.username, utenti=[protetto])
                self.assertEqual(detto, "TAKIT-ESITO PROTETTO")
                self.assertEqual(mondo["salvati"], [])
                self.assertIsNone(mondo["utenti"][protetto.username].password)
        # e nemmeno si mette qualcuno in un gruppo che da' i poteri di amministratore
        detto, mondo = self.lancia(canale="Capi", gruppi=[types.SimpleNamespace(name="tak_Capi", is_superuser=True)])
        self.assertEqual(detto, "TAKIT-ESITO GRUPPO-PROTETTO")
        self.assertEqual(mondo["salvati"], [])

    def test_se_qualcosa_va_storto_dice_che_cosa_senza_la_password(self):
        detto, _ = self.lancia(rotto=True)
        self.assertEqual(detto, "TAKIT-ESITO ERRORE RuntimeError")


class PulsanteDellUtente(unittest.TestCase):
    """azioni/utente.sh, con un Docker finto al posto di Authentik."""

    def setUp(self):
        self.base = finto.cartella_temporanea(self)
        self.segreti, self.registro = os.path.join(self.base, "segreti.env"), os.path.join(self.base, "docker.txt")
        with open(self.segreti, "w") as f:
            f.write("LDAP_SERVIZIO_PASSWORD=segreto-dell-elenco\n")
        self.docker = os.path.join(self.base, "docker")
        self.risponde("TAKIT-ESITO CREATO GRUPPO-NUOVO", "PRONTO 4 tak_Prova, tak_Varese")

    def risponde(self, autentica, elenco, acceso="true"):
        with open(self.docker, "w") as f:
            f.write(f"""#!/bin/bash
echo "$*" | head -n 1 | cut -c1-90 >> {self.registro}
case "$1" in
  inspect) echo {acceso} ;;
  exec) case "$*" in
          *"ak shell -c"*) echo "ambiente: U=$U C=$C P=${{P:+c-e}}" >> {self.registro}
                          echo "### authentik shell"; echo "{autentica}"; echo "riga di errore di authentik" >&2 ;;
          *) cat > /dev/null; echo "{elenco}" ;;
        esac ;;
esac
""")
        os.chmod(self.docker, 0o755)

    def premi(self, ingresso="mario-rossi\nCima-Rosa-Vento-2026!\nVarese\n"):
        return subprocess.run(["bash", os.path.join(LOGIN, "azioni", "utente.sh")], input=ingresso, capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"], "TAKIT_SEGRETI": self.segreti, "TAKIT_DOCKER": self.docker})

    def chiamate(self):
        try:
            with open(self.registro) as f:
                return f.read()
        except OSError:
            return ""

    def test_crea_l_utente_dentro_authentik_e_chiede_all_elenco_se_si_vede(self):
        r = self.premi()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for pezzo in ('✔ Utente "mario-rossi" creato nel login.', '✔ Canale "Varese" creato (nel login e\' il gruppo tak_Varese)',
                      "✔ L'elenco che legge il TAK Server lo mostra gia'."):
            self.assertIn(pezzo, r.stdout)
        chiamate = self.chiamate()
        # dentro il contenitore di Authentik, con il suo ambiente di gestione; i tre valori passano dall'ambiente
        self.assertIn("exec -e U -e P -e C takit-identita-server-1 ak shell -c", chiamate)
        self.assertIn("ambiente: U=mario-rossi C=Varese P=c-e", chiamate)
        self.assertNotIn("Cima-Rosa-Vento-2026!", chiamate + r.stdout + r.stderr)

    def test_dice_se_l_utente_c_era_gia_e_se_l_elenco_non_lo_mostra_ancora(self):
        self.risponde("TAKIT-ESITO CAMBIATO GRUPPO-ESISTENTE", "PRONTO 4 tak_Prova")
        r = self.premi()
        self.assertEqual(r.returncode, 0)
        self.assertIn("c'era gia'. La password e' quella nuova.", r.stdout)
        self.assertIn("! L'utente e' nel login, ma l'elenco che legge il TAK Server non mostra ancora il canale", r.stdout)
        self.risponde("TAKIT-ESITO CREATO GRUPPO-NUOVO", "NON-RISPONDE OSError")
        self.assertIn("l'elenco che legge il TAK Server non risponde", self.premi().stdout)

    def test_i_guasti_si_spiegano(self):
        self.risponde("TAKIT-ESITO PROTETTO", "")
        r = self.premi("akadmin\nCima-Rosa-Vento-2026!\nVarese\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("non e' un utente qualunque", r.stdout)
        self.risponde("TAKIT-ESITO GRUPPO-PROTETTO", "")
        self.assertIn("da' i poteri di amministratore", self.premi().stdout)
        self.risponde("TAKIT-ESITO ERRORE OperationalError", "")
        r = self.premi()
        self.assertEqual(r.returncode, 1)
        self.assertIn("il login non ha creato l'utente (OperationalError)", r.stdout)
        self.assertIn("riga di errore di authentik", r.stdout)
        self.risponde("", "")                                    # Authentik non dice niente di comprensibile
        r = self.premi()
        self.assertEqual(r.returncode, 1)
        self.assertIn("il login non ha creato l'utente.", r.stdout)

    def test_quello_che_arriva_storto_non_parte(self):
        for ingresso, perche in (("due parole\nCima-Rosa-Vento-2026!\nVarese\n", "nome utente"), ("mario-rossi\ncorta\nVarese\n", "almeno 12"),
                                 ("mario-rossi\nCima-Rosa-Vento-2026!\nNo\n", "canale"), ("", "nome utente")):
            with self.subTest(ingresso=ingresso):
                r = self.premi(ingresso)
                self.assertEqual(r.returncode, 1)
                self.assertIn(perche, r.stdout)
        self.assertEqual(self.chiamate(), "")
        self.risponde("", "", acceso="false")
        r = self.premi()
        self.assertEqual(r.returncode, 1)
        self.assertIn("il login non e' acceso", r.stdout)
        self.assertNotIn("ak shell", self.chiamate())

    def test_la_scheda_chiede_i_tre_campi_nell_ordine_in_cui_il_file_li_legge(self):
        import json
        with open(os.path.join(LOGIN, "modulo.json"), encoding="utf-8") as f:
            scheda = json.load(f)
        azione = [a for a in scheda["azioni"] if a["id"] == "utente"][0]
        self.assertEqual([(c["id"], c["tipo"]) for c in azione["chiede"]],
                         [("utente", "nome"), ("password", "password-nuova"), ("canale", "nome")])
        self.assertEqual(scheda["formato"], 4)


class ConfigurazioneDelTakServer(unittest.TestCase):
    """I due programmi che cambiano CoreConfig.xml guardano i valori, non com'e' scritta la riga: il TAK
    Server ogni tanto riscrive il file a modo suo, e un confronto alla lettera lo farebbe ripartire per niente."""

    ESEMPIO = """<Configuration>
    <network>
        <connector port="8443" _name="https"/>
        <connector port="8446" clientAuth="false" _name="cert_https"/>
    </network>
    <auth>
        <!-- <ldap url="ldap://hostname.bbn.com/" userstring="uid={username},ou=People" style="DS"/> -->
        <File location="UserAuthenticationFile.xml"/>
    </auth>
</Configuration>
"""

    def setUp(self):
        self.file = os.path.join(finto.cartella_temporanea(self), "CoreConfig.xml")
        self.scrivi(self.ESEMPIO)

    def scrivi(self, testo):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(testo)

    def leggi(self):
        with open(self.file, encoding="utf-8") as f:
            return f.read()

    def lancia(self, programma, **ambiente):
        r = subprocess.run([sys.executable, os.path.join(TAK, "servizi", programma), self.file], capture_output=True, text=True,
                           env=dict({"PATH": os.environ["PATH"]}, **ambiente))
        return r.returncode, r.stdout.strip()

    def elenco(self, password="segreto-dell-elenco"):
        return self.lancia("elenco.py", PASS_ELENCO=password)

    def connettore(self, password="segreto-dei-certificati"):
        return self.lancia("connettore.py", LE_NOME="letsencrypt-server-cert", PASS_CERT=password)

    def test_l_elenco_si_scrive_una_volta_e_poi_si_lascia_stare(self):
        self.assertEqual(self.elenco(), (0, "cambiata"))
        scritta = self.leggi()
        self.assertEqual(self.elenco(), (0, ""))
        self.assertEqual(self.leggi(), scritta)
        # cambia la password dell'utente di servizio: cambia solo quella
        self.assertEqual(self.elenco("un-altra"), (0, "cambiata"))
        self.assertEqual(self.leggi(), scritta.replace("segreto-dell-elenco", "un-altra"))

    def test_riscritto_dal_server_a_modo_suo_non_risulta_cambiato(self):
        self.elenco()
        self.connettore()
        testo = self.leggi()
        voce = re.search(r"<ldap [^>]*/>", testo).group(0)
        coppie = re.findall(r'(\S+?)="([^"]*)"', voce)
        girata = "<ldap\n            " + "\n            ".join(f"{k} = '{v}'" for k, v in reversed(coppie)) + " />"
        connettore = re.search(r'<connector port="8446"[^>]*/>', testo).group(0)
        girato = ('<connector keystorePass="segreto-dei-certificati" keystoreFile="certs/files/letsencrypt-server-cert.jks" '
                  'keystore="JKS" _name="cert_https" clientAuth="false" port="8446" />')
        nuovo = testo.replace(voce, girata).replace(connettore, girato).replace('<auth default="ldap">', '<auth x509groups="true" default="ldap">')
        self.assertNotEqual(nuovo, testo)
        self.scrivi(nuovo)
        self.assertEqual(self.elenco(), (0, ""))
        self.assertEqual(self.connettore(), (0, ""))
        self.assertEqual(self.leggi(), nuovo)

    def test_una_password_con_segni_strani_resta_un_file_valido(self):
        strana = 'con "virgolette" & <segni> \'vari\''
        self.assertEqual(self.elenco(strana), (0, "cambiata"))
        self.assertEqual(self.elenco(strana), (0, ""))
        from xml.dom import minidom
        voce = minidom.parse(self.file).getElementsByTagName("ldap")[0]
        self.assertEqual(voce.getAttribute("serviceAccountCredential"), strana)

    def test_una_voce_dell_elenco_scritta_a_mano_non_si_tocca(self):
        a_mano = self.ESEMPIO.replace("<File ", '<ldap url="ldap://altro"><filtergroup>x</filtergroup></ldap>\n        <File ')
        self.scrivi(a_mano)
        codice, detto = self.elenco()
        self.assertEqual(codice, 1)
        self.assertIn("non la tocco", detto)
        self.assertEqual(self.leggi(), a_mano)

    def test_senza_la_voce_auth_non_scrive_nulla(self):
        self.scrivi("<Configuration><network/></Configuration>")
        self.assertEqual(self.elenco()[0], 1)
        self.assertEqual(self.leggi(), "<Configuration><network/></Configuration>")
        self.assertEqual(self.elenco("")[0], 1)                   # e nemmeno senza la password


if __name__ == "__main__":
    unittest.main()
