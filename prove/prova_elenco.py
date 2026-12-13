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
import json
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

sys.path.insert(0, os.path.join(RADICE, "strumenti"))
import impianto  # noqa: E402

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
        trovate = [v for v in self.voci if v.split("\n")[0].strip() == modello]
        self.assertEqual(len(trovate), 1, modello)
        return trovate[0]

    def test_le_voci_sono_nell_ordine_in_cui_una_serve_all_altra(self):
        self.assertEqual(self.modelli, ["authentik_blueprints.metaapplyblueprint", "authentik_core.user",
                                        "authentik_stages_identification.identificationstage", "authentik_stages_password.passwordstage",
                                        "authentik_stages_user_login.userloginstage", "authentik_flows.flow",
                                        "authentik_flows.flowstagebinding", "authentik_flows.flowstagebinding", "authentik_flows.flowstagebinding",
                                        "authentik_providers_ldap.ldapprovider",
                                        "authentik_core.application", "authentik_outposts.outpost", "authentik_core.token"])

    def test_l_elenco_risponde_dalla_memoria_e_ha_un_flusso_suo(self):
        fornitore = self.voce("authentik_providers_ldap.ldapprovider")
        # dalla memoria: il TAK Server lo interroga a ogni domanda, e nel modo "direct" il login non regge (18/11/2026)
        self.assertIn("bind_mode: cached", fornitore)
        self.assertIn("search_mode: cached", fornitore)
        self.assertNotIn("_mode: direct", fornitore)
        self.assertIn("authorization_flow: !KeyOf flusso", fornitore)
        # il flusso e' solo per gli avamposti. L'esito di un controllo deve restare in memoria finche' l'elenco non riparte.
        # Con una durata breve, nell'avamposto di Authentik 2026.8.3 un controllo rifatto alla scadenza e fallito
        # per un guasto momentaneo resta in memoria come rifiuto senza scadenza (bind/memory/memory.go: la durata si calcola
        # dall'ingresso di prima, gia' scaduto, e una durata negativa per quella memoria vuol dire "mai")
        flusso = self.voce("authentik_flows.flow")
        self.assertIn("slug: takit-elenco-accesso", flusso)
        self.assertIn("designation: authentication", flusso)
        self.assertIn("authentication: require_outpost", flusso)
        # (9/12/2026) dieci anni, non piu' "senza durata": dalla 2026.11 l'avamposto, se l'ingresso non ha una scadenza,
        # la memoria la salta ("session cookie has no expiry (session_duration=0), skipping bind cache"). Con dieci anni
        # l'esito resta finche' l'elenco non riparte, nella 2026.8 e nella 2026.11
        ingresso = self.voce("authentik_stages_user_login.userloginstage")
        self.assertIn("session_duration: days=3650", ingresso)
        self.assertNotIn("seconds=0", ingresso)
        # la password vale anche se e' una chiave personale: sono quelle dei QR di arruolamento del portale
        password = self.voce("authentik_stages_password.passwordstage")
        self.assertIn("- authentik.core.auth.InbuiltBackend", password)
        self.assertIn("- authentik.core.auth.TokenBackend", password)
        self.assertIn("- username", self.voce("authentik_stages_identification.identificationstage"))
        # i tre passi, nell'ordine: nome, password, ingresso
        passi = [v for v in self.voci if v.split("\n")[0].strip() == "authentik_flows.flowstagebinding"]
        self.assertEqual([(re.search(r"stage: !KeyOf (\w+)", v).group(1), re.search(r"order: (\d+)", v).group(1)) for v in passi],
                         [("identificazione", "10"), ("password", "20"), ("ingresso", "100")])
        self.assertTrue(all("target: !KeyOf flusso" in v for v in passi))
        # su ogni passo le regole si calcolano come nel flusso delle pagine: con tutti e due i valori a "true" su un flusso
        # LDAP il database di Authentik va al massimo anche a riposo (trovato da infra-TAK sui suoi server)
        self.assertTrue(all("evaluate_on_plan: false" in v and "re_evaluate_policies: true" in v for v in passi))
        # utenti e gruppi cambiati dal portale arrivano al TAK Server entro un minuto
        self.assertIn("refresh_interval: minutes=1", self.voce("authentik_outposts.outpost"))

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
        self.assertIn("[slug, default-invalidation-flow]", fornitore)
        # l'utente di servizio: stesso nome dai due lati, e il permesso di leggere tutto l'elenco
        # (il nome e' quello della configurazione che documenta TAK Portal; il segno lo nasconde tra le persone)
        self.assertIn("username: adm_ldapservice", self.voce("authentik_core.user"))
        self.assertIn('attributes:\n        tak_portal_hidden: "true"', self.voce("authentik_core.user"))
        self.assertEqual(elenco["serviceAccountDN"], "cn=adm_ldapservice,ou=users,dc=takldap")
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
               errore=None, senza_membri=False):
        chiamate = []

        class Voce:
            """Una voce come la da' la libreria vera. Un gruppo si puo' dare anche come (nome, voci): le voci
            sono quelle che l'elenco di Authentik mostra davvero per quel gruppo."""

            def __init__(self, x, dove):
                nome, voci = x if isinstance(x, tuple) else (x, {"cn": [x]})
                self.entry_dn = f"cn={nome},ou={dove},dc=takldap"
                self.entry_attributes_as_dict = voci
                etichetta = next((v for k, v in voci.items() if k.lower() == "cn"), [nome])
                self.cn = etichetta[0]

        class Collegamento:
            def __init__(self, server, user=None, password=None, receive_timeout=None):
                chiamate.append(("collegamento", server, user, password))
                self.entries, self.result = [], {"description": "invalidCredentials"}

            def bind(self):
                if errore:
                    raise errore
                return accetta

            def search(self, base, filtro, attributes=None):
                if senza_membri and "member" in (attributes or []):
                    raise ValueError("invalid attribute type member")
                chiamate.append(("cerca", base, filtro))
                dove = "users" if base.startswith("ou=users") else "groups"
                self.entries = [Voce(x, dove) for x in (utenti if dove == "users" else gruppi)]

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
        # l'esito e' l'ultima riga; prima puo' esserci la riga TEMPO (9/12/2026), che resta in self.tutto
        self.tutto = detto.getvalue().strip().split("\n")
        return codice, self.tutto[-1], chiamate

    def test_fa_le_domande_del_tak_server_con_il_suo_utente(self):
        codice, detto, chiamate = self.lancia()
        self.assertEqual((codice, detto), (0, "PRONTO 3 Soccorso (0 utenti), Varese (0 utenti)"))
        self.assertEqual(chiamate[0], ("collegamento", "takit-elenco:3389", "cn=adm_ldapservice,ou=users,dc=takldap", "segreto-dell-elenco"))
        self.assertIn(("cerca", "ou=users,dc=takldap", "(objectClass=user)"), chiamate)
        self.assertIn(("cerca", "ou=groups,dc=takldap", "(objectClass=group)"), chiamate)
        self.assertEqual(chiamate[-1], ("chiude",))

    def test_un_gruppo_fatto_da_tak_portal_si_riconosce_dal_suo_indirizzo(self):
        """Trovato sul server di prova il 18/11. TAK Portal scrive su ogni gruppo l'etichetta "CN" con il nome
        senza tak_; l'elenco di Authentik, se un gruppo ha una voce che si chiama come una delle sue (senza
        badare alle maiuscole), mostra quella e non mette la sua. La prova leggeva "cn", trovava
        "PROVA Squadra" e diceva che non c'era nessun gruppo tak_. Il TAK Server guarda l'indirizzo."""
        del_portale = ("tak_PROVA Squadra", {"CN": ["PROVA Squadra"], "created_type": ["Agency"],
                                             "member": ["cn=prova1lab,ou=users,dc=takldap"]})
        in_due = ("tak_Varese, Nord", {"cn": ["tak_Varese, Nord"],
                                       "member": ["cn=mario,ou=users,dc=takldap", "cn=anna,ou=users,dc=takldap",
                                                  "cn=figlio,ou=groups,dc=takldap"]})
        codice, detto, _ = self.lancia(gruppi=("authentik Admins", del_portale, in_due, ("PROVA Squadra", {"cn": ["tak_finto"]})))
        self.assertEqual(codice, 0)
        # il canale e' il nome dopo tak_ fino alla prima virgola, come lo estrae il TAK Server; un gruppo che di
        # tak_ ha solo l'etichetta non e' un canale; tra i membri si contano gli utenti e non i gruppi figli
        self.assertEqual(detto, "PRONTO 3 PROVA Squadra (1 utente), Varese (2 utenti)")

    def test_se_l_elenco_non_da_i_membri_i_canali_si_leggono_lo_stesso(self):
        """Questa prova la usa anche la guardia: un di piu' che non riesce non deve farla sembrare un guasto."""
        codice, detto, _ = self.lancia(senza_membri=True)
        self.assertEqual((codice, detto), (0, "PRONTO 3 Soccorso, Varese"))

    def test_misura_un_controllo_rifatto_dopo_il_primo(self):
        """(9/12/2026) Dopo che l'elenco ha accettato l'utente di servizio, lo stesso controllo rifatto due volte: se
        l'elenco risponde dalla memoria dura pochi millesimi di secondo. La riga TEMPO sta prima dell'esito."""
        codice, detto, chiamate = self.lancia()
        self.assertEqual(self.tutto, ["TEMPO 0", "PRONTO 3 Soccorso (0 utenti), Varese (0 utenti)"])
        collegamenti = [x for x in chiamate if x[0] == "collegamento"]
        self.assertEqual(len(collegamenti), 3)                             # il primo, e due per misurare
        self.assertEqual(len(set(collegamenti)), 1)                        # stesso elenco, stesso utente, stessa password
        self.assertEqual(len([x for x in chiamate if x[0] == "chiude"]), 3)
        # chi vede solo se' stesso e' stato accettato: si misura lo stesso. Un rifiuto o un guasto: niente riga TEMPO
        self.lancia(utenti=("takit-elenco",))
        self.assertEqual(self.tutto, ["TEMPO 0", "SOLO-SE-STESSO"])
        self.lancia(accetta=False)
        self.assertEqual(self.tutto, ["RIFIUTATO invalidCredentials"])
        self.lancia(errore=OSError("rifiutata"))
        self.assertEqual(self.tutto, ["NON-RISPONDE OSError"])
        # il tempo e' quello del controllo piu' veloce dei due, in millesimi
        modulo = carica(os.path.join(LOGIN, "servizi", "elenco", "prova.py"), "prova_elenco_tempo")

        class Collegamento:
            def __init__(self, *a, **k):
                pass

            def bind(self):
                return True

            def unbind(self):
                pass
        # due controlli: mezzo secondo il primo (un intoppo), 125 millesimi il secondo
        orologio = iter((10.0, 10.5, 20.0, 20.125))
        vero, modulo.time.monotonic = modulo.time.monotonic, lambda: next(orologio)
        try:
            self.assertEqual(modulo.tempo_di_un_controllo(Collegamento, lambda *a, **k: None), 125)
        finally:
            modulo.time.monotonic = vero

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
# il primo amministratore (4/12/2026): una domanda a parte, che non entra nel conto delle altre
# la posta del login (5/12/2026): l'email di prova, mandata dal lavoratore del login
case "$*" in *TemplateEmailMessage*) echo "$1 $2 $3 $4 A_CHI=${{TAKIT_A_CHI:-niente}}" >> {base}/prova-email.txt; cat {base}/prova-email 2>/dev/null; exit "$(cat {base}/prova-email-codice 2>/dev/null || echo 0)" ;; esac
case "$*" in *"ak shell"*) echo "primo: P=${{P:-niente}} H=${{H:-niente}}" >> {base}/primo.txt; cat {base}/primo {base}/posta 2>/dev/null; exit 0 ;; esac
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

    # ---- (4/12/2026) il primo amministratore del login lo crea lo stack, con una password provvisoria; quella vera la
    # sceglie chi amministra nel terminale, e al login ne arriva solo l'impronta
    IMPRONTA = "pbkdf2_sha256$600000$abcdefghijklmnopqrstuv$" + "A" * 43 + "="

    def primo(self, parola, scelta=""):
        with open(os.path.join(self.base, "primo"), "w") as f:
            f.write("una riga che Authentik scrive da se'\n" + ("TAKIT-PRIMO " + parola + "\n" if parola else "")
                    + ("TAKIT-SCELTA " + scelta + "\n" if scelta else ""))

    def in_attesa(self, impronta=None):
        """Il file con l'impronta della password scelta, accanto ai segreti; restituisce dov'e'."""
        dove = os.path.join(self.base, "primo-amministratore.impronta")
        if impronta is None:
            if os.path.exists(dove):
                os.unlink(dove)
        else:
            with open(dove, "w") as f:
                f.write(impronta + "\n")
        with open(self.segreti) as f:
            if "IDENTITA_PRIMA_PASSWORD" not in f.read():
                with open(self.segreti, "a") as g:
                    g.write("IDENTITA_PRIMA_PASSWORD=parola-provvisoria-lunga\n")
        return dove

    def applica(self):
        return self.lancia("servizi", "applica-password.sh", TAKIT_PAGINA="https://authentik.esempio.it")

    def test_la_password_scelta_arriva_al_login_come_impronta_e_il_file_si_toglie(self):
        dove = self.in_attesa(self.IMPRONTA)
        self.primo("FABBRICA", "FATTO")
        r = self.applica()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ Il primo amministratore del login (akadmin) ha la password che hai scelto. Si entra da https://authentik.esempio.it/", r.stdout)
        self.assertFalse(os.path.exists(dove))                                       # applicata: l'impronta non resta
        self.assertNotIn("pbkdf2", r.stdout + r.stderr)
        with open(os.path.join(self.base, "primo.txt")) as f:
            detto = f.read()
        self.assertIn("primo: P=parola-provvisoria-lunga H=" + self.IMPRONTA, detto)  # dall'ambiente, mai sulla riga di comando
        with open(os.path.join(LOGIN, "servizi", "primo-amministratore.sh")) as f:
            programma = f.read()
        self.assertIn('"$D" exec -e H -e P "$LOGIN_PRIMO" ak shell -c', programma)
        # (9/12/2026) dalla 2026.11 la password sta in un oggetto a parte, e quella dell'utente non si scrive piu': prima
        # si prova la strada nuova, poi quelle di prima
        self.assertLess(programma.index("PasswordDevice.set_password_from_hash(u, h)"), programma.index("u.set_password_from_hash(h)"))
        self.assertIn("    except ImportError:\n        PasswordDevice = None", programma)
        # una password gia' sua non si tocca: lo decide il programma che gira dentro Authentik
        self.assertIn("elif u.has_usable_password() and not (p and u.check_password(p)):\n    print(\"TAKIT-SCELTA CAMBIATA\")", programma)

    def test_quando_non_si_puo_applicare_lo_dice_e_tiene_o_butta_la_scelta(self):
        for parola, codice, atteso, resta in (
                ("CAMBIATA", 1, "! akadmin ha già una password sua: non l'ho toccata.", False),
                ("NO", 1, "ERRORE: il login non ha preso la password scelta.", False),
                ("MANCA", 1, "! Nel login non c'è l'utente akadmin", False),
                ("PRESTO", 3, "! Il login non è ancora pronto: la password scelta resta in attesa", True),
                ("", 3, "! Il login non è ancora pronto: la password scelta resta in attesa", True)):
            with self.subTest(parola=parola):
                dove = self.in_attesa(self.IMPRONTA)
                self.primo("FABBRICA", parola)
                r = self.applica()
                self.assertEqual(r.returncode, codice, r.stdout)
                self.assertIn(atteso, r.stdout)
                self.assertEqual(os.path.exists(dove), resta)
        # niente in attesa; e un file che non e' un'impronta si butta senza darlo al login
        self.in_attesa(None)
        r = self.applica()
        self.assertEqual(r.returncode, 1)
        self.assertIn("! Non c'è nessuna password scelta in attesa", r.stdout)
        dove = self.in_attesa("password-in-chiaro-finita-qui-per-sbaglio")
        r = self.applica()
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: il login non ha preso la password scelta.", r.stdout)
        self.assertFalse(os.path.exists(dove))

    def test_dopo_l_installazione_dice_come_entra_il_primo_amministratore(self):
        self.risponde("PRONTO 3 Varese")
        for parola, scelta, atteso in (
                ("FABBRICA", "FATTO", "  ✔ c'è: si chiama akadmin e ha la password che hai scelto\n"),
                ("FABBRICA", "", "  ✔ c'è: si chiama akadmin, con una password provvisoria che nessuno conosce: l'indirizzo del login non\n"
                                 "    lascia scegliere la password al primo che passa\n"
                                 '  ! Scegli la sua password dal Riepilogo della console, nella carta "Prima installazione".'),
                ("CAMBIATA", "", "  ✔ c'è (akadmin), con una password sua"),
                ("SENZA", "FATTO", "  ✔ c'è: si chiama akadmin e ha la password che hai scelto\n"),
                ("SENZA", "", "  ! akadmin non ha ancora una password: la pagina della prima impostazione del login è aperta a chiunque"),
                ("MANCA", "", "  ✔ nel login non c'è un utente akadmin"),
                ("PRESTO", "", "  ! il login non ha ancora creato il primo amministratore"),
                ("", "", "  ! il login non ha ancora detto com'è messo il primo amministratore")):
            with self.subTest(parola=parola, scelta=scelta):
                dove = self.in_attesa(self.IMPRONTA if scelta else None)
                self.primo(parola, scelta)
                r = self.lancia("servizi", "dopo.sh", **self.login_finto(("cached", "cached")))
                self.assertIn("== Primo amministratore del login\n" + atteso, r.stdout)
                self.assertLess(r.stdout.index("== Primo amministratore del login"), r.stdout.index("== Elenco di utenti e gruppi"))
                self.assertFalse(os.path.exists(dove))
                self.assertNotIn("Scarica la password", r.stdout)

    # ---- (5/12/2026) la posta del login: "Password dimenticata?" e l'email di prova
    POSTA = {"TAKIT_POSTA_SERVER": "smtp-relay.brevo.com", "TAKIT_POSTA_PORTA": "587", "TAKIT_POSTA_SICUREZZA": "starttls",
             "TAKIT_POSTA_MITTENTE": "avvisi@esempio.it", "TAKIT_POSTA_TLS": "true", "TAKIT_POSTA_SSL": "false"}

    def posta(self, esito, recupero="takit-recupero"):
        with open(os.path.join(self.base, "posta"), "w") as f:
            f.write("una riga di Authentik\n" + (f"TAKIT-POSTA {esito}\n" if esito else "")
                    + (f"TAKIT-RECUPERO {recupero}\n" if recupero is not None else ""))

    def dopo(self, **in_piu):
        self.risponde("PRONTO 3 Varese")
        return self.lancia("servizi", "dopo.sh", **self.login_finto(("cached", "cached")), **in_piu)

    def test_dopo_l_installazione_dice_com_e_la_posta_del_login(self):
        self.primo("CAMBIATA")
        self.posta("PRONTA")
        r = self.dopo(**self.POSTA)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("== Posta del login\n"
                      "  ✔ il login manda le email con smtp-relay.brevo.com, da avvisi@esempio.it: il fornitore accetta nome utente e chiave\n"
                      "  ✔ nella pagina del login c'è \"Password dimenticata?\": chi l'ha scordata ne sceglie una nuova da un'email\n", r.stdout)
        # dopo il primo amministratore, prima dell'elenco
        self.assertLess(r.stdout.index("== Primo amministratore del login"), r.stdout.index("== Posta del login"))
        self.assertLess(r.stdout.index("== Posta del login"), r.stdout.index("== Elenco di utenti e gruppi"))
        # i problemi si dicono, ma l'installazione resta riuscita: senza posta il login funziona lo stesso
        for esito, atteso in (("RIFIUTATA", "il fornitore di posta non accetta nome utente e chiave della pagina \"Posta di servizio\""),
                              ("CERTIFICATO NOME", "il certificato del fornitore di posta non è intestato a smtp-relay.brevo.com, il nome scritto nella pagina \"Posta di servizio\""),
                              ("CERTIFICATO SCADUTO", "il certificato del fornitore di posta (smtp-relay.brevo.com) è scaduto"),
                              ("CERTIFICATO AUTORITA", "il login non riconosce chi ha firmato il certificato del fornitore di posta (smtp-relay.brevo.com)"),
                              ("CERTIFICATO ALTRO", "il login non accetta il certificato del fornitore di posta (smtp-relay.brevo.com)"),
                              ("NOME", "da dentro il login il nome del fornitore di posta (smtp-relay.brevo.com) non porta da nessuna parte"),
                              ("NON-RISPONDE", "il fornitore di posta non risponde sulla porta 587"),
                              ("ALTRO SMTPNotSupportedError", "il collegamento con il fornitore di posta non riesce (SMTPNotSupportedError)"),
                              ("", "il login non ha ancora risposto")):
            with self.subTest(esito=esito):
                self.posta(esito)
                r = self.dopo(**self.POSTA)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertIn("  ! " + atteso, r.stdout)
                self.assertIn(": le email di \"Password dimenticata?\" non partono.", r.stdout)
        # il collegamento non ancora messo da Authentik, o uno scelto a mano: si aspetta, poi si dice
        self.posta("PRONTA", recupero="-")
        r = self.dopo(**self.POSTA)
        self.assertIn("  ! nella pagina del login \"Password dimenticata?\" non c'è ancora", r.stdout)
        self.posta("PRONTA", recupero="un-flusso-mio")
        self.assertIn("porta a un flusso scelto a mano (un-flusso-mio)", self.dopo(**self.POSTA).stdout)

    def test_senza_posta_lo_dice_e_il_collegamento_non_c_e(self):
        self.primo("CAMBIATA")
        self.posta("PRONTA", recupero="-")
        r = self.dopo()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("== Posta del login\n  ! la posta dello stack non è impostata: il login non manda email, e nella sua pagina non c'è\n"
                      "    \"Password dimenticata?\". Si imposta dalla pagina \"Posta di servizio\": il login la prende da solo.\n", r.stdout)
        self.assertNotIn("Authentik lo toglie da solo", r.stdout)
        # tolta la posta, finche' Authentik non rilegge il file il collegamento c'e' ancora: si dice
        self.posta("PRONTA", recupero="takit-recupero")
        self.assertIn("il collegamento \"Password dimenticata?\" c'è ancora: Authentik lo toglie da solo", self.dopo().stdout)

    def test_la_prova_della_posta_non_mostra_segreti_ne_testi_del_fornitore(self):
        with open(os.path.join(LOGIN, "servizi", "posta.sh"), encoding="utf-8") as f:
            programma = f.read()
        # si apre il collegamento e ci si presenta, con le impostazioni del passo dell'email: nessuna email parte
        self.assertIn("b = EmailStage(use_global_settings=True).backend", programma)
        self.assertIn("b.open()\n    b.close()", programma)
        self.assertNotIn("send", programma.split("controlla_la_posta_del_login()")[1].split("posta_del_login_in_parole()")[0])
        # dell'errore si scrive il tipo, mai il testo (quello del fornitore puo' contenere il nome utente)
        self.assertNotIn("str(e)", programma)

    def prova_email(self, uscita, codice=0, impianto=None, **in_piu):
        with open(os.path.join(self.base, "prova-email"), "w") as f:
            f.write(uscita)
        with open(os.path.join(self.base, "prova-email-codice"), "w") as f:
            f.write(str(codice))
        file = os.path.join(self.base, "impianto.json")
        with open(file, "w") as f:
            json.dump(impianto if impianto is not None else {"posta": {"server": "smtp-relay.brevo.com", "porta": 587,
                                                                       "destinatari": ["anna@esempio.it", "bruno@esempio.it"]}}, f)
        return self.lancia("azioni", "prova-posta.sh", TAKIT_IMPIANTO=file, **in_piu)

    def test_il_pulsante_manda_l_email_di_prova_dal_login(self):
        r = self.prova_email("una riga di Authentik\nTAKIT-INVIO MANDATA\n", **self.POSTA)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ Il login ha consegnato a smtp-relay.brevo.com un'email di prova per anna@esempio.it", r.stdout)
        # dal lavoratore (il contenitore che manda le email di "Password dimenticata?"), l'indirizzo passato a parte
        with open(os.path.join(self.base, "prova-email.txt")) as f:
            self.assertEqual(f.read(), "exec -e TAKIT_A_CHI takit-identita-worker-1 A_CHI=anna@esempio.it\n")
        with open(os.path.join(LOGIN, "servizi", "posta.sh"), encoding="utf-8") as f:
            programma = f.read()
        self.assertIn('"$D" exec -e TAKIT_A_CHI "$LAVORATORE_POSTA" ak shell -c', programma)
        self.assertIn('template_name="email/setup.html"', programma)    # l'email di prova di Authentik ("test_email")
        self.assertNotRegex(programma, r"exec[^\n]*ak test_email")      # niente coda dei lavori
        # un errore del fornitore si dice in parole, senza il suo testo
        r = self.prova_email("Traceback (most recent call last):\nsmtplib.SMTPAuthenticationError: (535, b'5.7.8 utente 8a1b2c@smtp-brevo.com')\n"
                             "TAKIT-INVIO RIFIUTATA\n", **self.POSTA)
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: invio dell'email di prova non riuscito: il fornitore di posta non accetta nome utente e chiave", r.stdout)
        self.assertNotIn("8a1b2c", r.stdout)
        for esito, atteso in (("CERTIFICATO AUTORITA", "il login non riconosce chi ha firmato il certificato del fornitore di posta (smtp-relay.brevo.com)."),
                              ("NOME", "da dentro il login il nome del fornitore di posta (smtp-relay.brevo.com) non porta da nessuna parte."),
                              ("NON-RISPONDE", "il fornitore di posta non risponde sulla porta 587."),
                              ("MITTENTE", "il fornitore di posta rifiuta l'indirizzo che manda (avvisi@esempio.it).\n"
                                           "  Presso il fornitore, l'indirizzo mittente deve essere tra quelli verificati"),
                              ("DESTINATARIO", "il fornitore di posta rifiuta l'indirizzo a cui mandare."),
                              ("ALTRO SMTPServerDisconnected", "il collegamento con il fornitore di posta non riesce (SMTPServerDisconnected)."),
                              ("una parola che non conosco", "il login non ha ancora risposto.\n  Il login non risponde"),
                              ("", "il login non ha ancora risposto.")):
            with self.subTest(esito=esito):
                r = self.prova_email("TAKIT-INVIO " + esito + "\n" if esito else "", **self.POSTA)
                self.assertEqual(r.returncode, 1)
                self.assertIn("ERRORE: invio dell'email di prova non riuscito: " + atteso, r.stdout)
        # senza posta non si prova nemmeno
        os.unlink(os.path.join(self.base, "prova-email.txt"))
        r = self.prova_email("TAKIT-INVIO MANDATA\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("! La posta dello stack non è configurata", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.base, "prova-email.txt")))

    def test_la_scheda_e_il_file_dei_servizi_danno_la_posta_al_login(self):
        import json as _json
        with open(os.path.join(LOGIN, "modulo.json"), encoding="utf-8") as f:
            scheda = _json.load(f)
        self.assertEqual([a["id"] for a in scheda["azioni"]][2:], ["prova-posta", "togli-codice", "spegni-codice", "riaccendi-codice"])
        self.assertIn("posta", scheda["usa_se_presente"])
        self.assertNotIn("POSTA_PASSWORD", scheda["segreti"])            # sono della posta: il login non li crea
        with open(os.path.join(LOGIN, "servizi", "compose.yaml"), encoding="utf-8") as f:
            servizi = f.read()
        for riga in ("AUTHENTIK_EMAIL__HOST: ${TAKIT_POSTA_SERVER:-localhost}", "AUTHENTIK_EMAIL__PORT: ${TAKIT_POSTA_PORTA:-25}",
                     "AUTHENTIK_EMAIL__USERNAME: ${POSTA_UTENTE:-}", "AUTHENTIK_EMAIL__PASSWORD: ${POSTA_PASSWORD:-}",
                     "AUTHENTIK_EMAIL__USE_TLS: ${TAKIT_POSTA_TLS:-false}", "AUTHENTIK_EMAIL__USE_SSL: ${TAKIT_POSTA_SSL:-false}",
                     "AUTHENTIK_EMAIL__FROM: ${TAKIT_POSTA_MITTENTE:-authentik@localhost}",
                     "- ${TAKIT_RADICE:?}/moduli/identita/servizi/email:/templates/takit:ro"):
            with self.subTest(riga=riga):
                self.assertEqual(servizi.count(riga), 2)                       # sul server e sul lavoratore
        for da, a in (("  identita-server:", "  identita-worker:"), ("  identita-worker:", "  identita-ldap:")):
            self.assertIn("AUTHENTIK_EMAIL__PASSWORD", servizi[servizi.index(da):servizi.index(a)])
        self.assertNotIn("AUTHENTIK_EMAIL", servizi[servizi.index("  identita-ldap:"):])
        # il modello dell'email: in italiano, con il collegamento e la scadenza; e' quello scritto nel file del motore
        sys.path.insert(0, os.path.join(RADICE, "strumenti"))
        import motore
        cartella = os.path.join(LOGIN, "servizi", "email")
        self.assertTrue(motore.MODELLO_RECUPERO.startswith("takit/"))
        for nome in (motore.MODELLO_RECUPERO[len("takit/"):], motore.MODELLO_RECUPERO[len("takit/"):].replace("html", "txt")):
            with self.subTest(nome=nome):
                with open(os.path.join(cartella, nome), encoding="utf-8") as f:
                    modello = f.read()
                for pezzo in ("{{ url }}", "{{ user.username }}", "{{ expires|timeuntil }}", "Se non l'hai chiesto tu"):
                    self.assertIn(pezzo, modello)
                self.assertEqual(modello.count("{% block"), modello.count("{% endblock"))
                self.assertEqual(os.stat(os.path.join(cartella, nome)).st_mode & 0o044, 0o044)   # lo legge Authentik
        with open(os.path.join(cartella, "recupero-password.html"), encoding="utf-8") as f:
            self.assertIn('{% extends "email/base.html" %}', f.read())

    def test_la_scheda_e_il_file_dei_servizi_passano_la_password_solo_al_primo_avvio(self):
        import json
        with open(os.path.join(LOGIN, "modulo.json"), encoding="utf-8") as f:
            scheda = json.load(f)
        self.assertIn("IDENTITA_PRIMA_PASSWORD", scheda["segreti"])
        # la password provvisoria non la vede nessuno: nessun pulsante la consegna
        self.assertFalse([a for a in scheda["azioni"] if "consegna" in a or "password" in a["id"]])
        self.assertFalse(os.path.exists(os.path.join(LOGIN, "azioni", "primo-amministratore.sh")))
        with open(os.path.join(LOGIN, "servizi", "compose.yaml"), encoding="utf-8") as f:
            servizi = f.read()
        # su tutti e due i contenitori (il database lo prepara il primo che parte), presa dai segreti e mai scritta in chiaro
        self.assertEqual(servizi.count("AUTHENTIK_BOOTSTRAP_PASSWORD: ${IDENTITA_PRIMA_PASSWORD:-}"), 2)
        self.assertEqual(servizi.count("AUTHENTIK_BOOTSTRAP_PASSWORD"), 2)
        for da, a in (("  identita-server:", "  identita-worker:"), ("  identita-worker:", "  identita-ldap:")):
            self.assertIn("AUTHENTIK_BOOTSTRAP_PASSWORD", servizi[servizi.index(da):servizi.index(a)])

    def lancia(self, *file, **in_piu):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_SEGRETI": self.segreti, "TAKIT_DOCKER": self.docker,
                    "TAKIT_ATTESA_ELENCO": "2", "TAKIT_PAUSA_ELENCO": "0", "TAKIT_PAUSA_RIAVVIO": "0", "TAKIT_ATTESA_RIAVVIO": "4",
                    "TAKIT_LOGIN_QUI": "http://127.0.0.1:9",               # senza un login finto, il login non risponde
                    "TAKIT_ATTESA_PRIMO": "1", "TAKIT_PAUSA_PRIMO": "0", "TAKIT_DOMINIO": "esempio.it",
                    "TAKIT_ATTESA_POSTA": "2", "TAKIT_PAUSA_POSTA": "0"}
        ambiente.update(in_piu)
        return subprocess.run(["bash", os.path.join(LOGIN, *file)], capture_output=True, text=True, env=ambiente)

    def pulsante(self):
        return self.lancia("azioni", "controlla-elenco.sh")

    def chiamate(self):
        with open(self.registro) as f:
            return f.read()

    def login_finto(self, modi, base_url=""):
        """Un login che dice in che modo lavora l'elenco. "modi" e' (bind, search), oppure None se non lo conosce.
        "base_url" e' l'indirizzo pubblico nelle sue impostazioni; None per un Authentik che non ha l'impostazione."""
        import http.server
        import json
        import threading
        impostazioni = self.impostazioni = {"base_url": base_url, "scritte": []}

        class Login(http.server.BaseHTTPRequestHandler):
            def rispondi(self, codice, dati=None):
                self.send_response(codice)
                self.end_headers()
                if dati is not None:
                    self.wfile.write(json.dumps(dati).encode())

            def do_PATCH(self):  # noqa: N802
                if self.headers.get("Authorization") != "Bearer chiave-della-gestione" or self.path != "/api/v3/admin/settings/":
                    return self.rispondi(403)
                corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                impostazioni["scritte"].append(corpo)
                if impostazioni["base_url"] is not None:
                    impostazioni["base_url"] = str(corpo.get("base_url", impostazioni["base_url"])).rstrip("/")
                self.rispondi(200, {} if impostazioni["base_url"] is None else {"base_url": impostazioni["base_url"]})

            def do_GET(self):  # noqa: N802
                if self.path == "/api/v3/admin/settings/" and self.headers.get("Authorization") == "Bearer chiave-della-gestione":
                    return self.rispondi(200, {"avatars": "gravatar"} if impostazioni["base_url"] is None
                                         else {"avatars": "gravatar", "base_url": impostazioni["base_url"]})
                if self.headers.get("Authorization") != "Bearer chiave-della-gestione" or not self.path.startswith(
                        ("/api/v3/providers/ldap/", "/api/v3/managed/blueprints/")):
                    self.send_response(403)
                    self.end_headers()
                    return
                if self.path.startswith("/api/v3/managed/"):
                    elenco = [{"path": "default/flow-default-authentication-flow.yaml", "status": "successful", "last_applied": "x"},
                              {"path": "takit/takit-elenco.yaml", "status": "error", "last_applied": "2026-11-18T09:00:01.123Z"}]
                elif modi:
                    elenco = [{"name": "un-altro", "bind_mode": "cached", "search_mode": "cached"},
                              {"name": "takit-elenco", "bind_mode": modi[0], "search_mode": modi[1]}]
                else:
                    elenco = [{"name": "un-altro", "bind_mode": "cached", "search_mode": "cached"}]
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"results": elenco}).encode())

            def log_message(self, *a):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Login)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with open(self.segreti, "a") as f:
            f.write("IDENTITA_TOKEN_GESTIONE=chiave-della-gestione\n")
        return {"TAKIT_LOGIN_QUI": f"http://127.0.0.1:{server.server_address[1]}"}

    def test_dice_se_l_elenco_risponde_dalla_memoria_o_nel_modo_lento(self):
        self.risponde("TEMPO 3\nPRONTO 12 tak_Varese")
        r = self.lancia("azioni", "controlla-elenco.sh", **self.login_finto(("cached", "cached")))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ L'elenco di utenti e gruppi risponde: 12 utenti.", r.stdout)      # la riga TEMPO non confonde l'esito
        self.assertIn("✔ L'elenco risponde dalla sua memoria (un controllo rifatto: 3 millesimi di secondo)", r.stdout)
        self.assertNotIn("per Authentik il file", r.stdout)
        self.assertNotIn("restart", self.chiamate())                       # il pulsante non cambia nulla
        # nel modo lento (anche solo per meta') il pulsante lo dice come errore, e dice dove premere: e' quello che il 18/11/2026
        # ha mandato in sovraccarico il login
        for modi in (("direct", "direct"), ("cached", "direct"), ("direct", "cached")):
            r = self.lancia("azioni", "controlla-elenco.sh", **self.login_finto(modi))
            self.assertEqual(r.returncode, 1, modi)
            self.assertIn("ERRORE: l'elenco chiede al login a ogni domanda", r.stdout)
            self.assertIn("Nella pagina del login premi \"Aggiorna l'installazione\"", r.stdout)
            # e fa vedere che cosa dice Authentik dei file dello stack (solo di quelli): serve a capire perche' non e' applicato
            self.assertIn("per Authentik il file takit/takit-elenco.yaml e' nello stato: error (applicato l'ultima volta: 2026-11-18T09:00:01)", r.stdout)
            self.assertNotIn("flow-default", r.stdout)
        # anche quando l'elenco rifiuta (e' proprio il modo lento a farlo rifiutare, quando il login e' in affanno)
        self.risponde("RIFIUTATO invalidCredentials")
        r = self.lancia("azioni", "controlla-elenco.sh", **self.login_finto(("direct", "direct")))
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: l'elenco chiede al login a ogni domanda", r.stdout)
        # se il login non lo sa dire, o non risponde, e' un avviso
        self.risponde("PRONTO 12 tak_Varese")
        for ambiente in (self.login_finto(None), {"TAKIT_LOGIN_QUI": "http://127.0.0.1:9"}):
            r = self.lancia("azioni", "controlla-elenco.sh", **ambiente)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn("! Non sono riuscito a sapere dal login in che modo lavora l'elenco", r.stdout)
        self.assertNotIn("chiave-della-gestione", r.stdout + r.stderr)

    def test_la_memoria_dell_elenco_si_misura_e_non_si_crede_all_impostazione(self):
        """(9/12/2026) Sul server di prova, passato ad Authentik 2026.11: l'elenco impostato "cached", la memoria saltata
        a ogni domanda (840-1067 millesimi di secondo l'una), il login al 98% di un processore. Il controllo guardava
        l'impostazione e diceva "risponde dalla sua memoria"."""
        cached = self.login_finto(("cached", "cached"))
        self.risponde("TEMPO 887\nPRONTO 6 tak_Varese")
        r = self.lancia("azioni", "controlla-elenco.sh", **cached)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("✔ L'elenco di utenti e gruppi risponde: 6 utenti.", r.stdout)
        self.assertIn("ERRORE: l'elenco e' impostato per rispondere dalla sua memoria, ma non lo fa", r.stdout)
        self.assertIn("dura 887 millesimi di secondo", r.stdout)
        self.assertIn("Nella pagina del login premi \"Aggiorna l'installazione\"", r.stdout)
        self.assertNotIn("✔ L'elenco risponde dalla sua memoria", r.stdout)
        self.assertNotIn("restart", self.chiamate())                       # il pulsante non cambia nulla
        # la soglia: 150 millesimi vanno ancora bene, 151 no; si puo' spostare
        for tempo, codice in ((0, 0), (150, 0), (151, 1)):
            self.risponde(f"TEMPO {tempo}\nPRONTO 6 tak_Varese")
            self.assertEqual(self.lancia("azioni", "controlla-elenco.sh", **cached).returncode, codice, tempo)
        self.risponde("TEMPO 887\nPRONTO 6 tak_Varese")
        self.assertEqual(self.lancia("azioni", "controlla-elenco.sh", TAKIT_ELENCO_MEMORIA_MS="1000", **cached).returncode, 0)
        # una prova che non ha misurato (o una riga TEMPO che non e' un numero) non e' un errore, e non si dice "risponde"
        for riga in ("PRONTO 6 tak_Varese", "TEMPO tanto\nPRONTO 6 tak_Varese", "TEMPO -1\nPRONTO 6 tak_Varese"):
            self.risponde(riga)
            r = self.lancia("azioni", "controlla-elenco.sh", **cached)
            self.assertEqual(r.returncode, 0, riga)
            self.assertIn("✔ L'elenco e' impostato per rispondere dalla sua memoria", r.stdout)
            self.assertNotIn("✔ L'elenco risponde dalla sua memoria", r.stdout)
        # la guardia (ogni cinque minuti) guarda solo se l'elenco e' pronto: non preme il rimedio per questo, che e' far
        # ripartire l'elenco e qui non rimedierebbe
        self.risponde("TEMPO 887\nPRONTO 6 tak_Varese")
        r = self.lancia("servizi", "elenco/guardia.sh")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "elenco di utenti e gruppi pronto (6 utenti)"))

    def test_dopo_l_installazione_una_memoria_che_non_risponde_e_un_errore(self):
        self.risponde("TEMPO 950\nPRONTO 3 tak_Varese")
        r = self.lancia("servizi", "dopo.sh", TAKIT_ATTESA_MEMORIA="3", **self.login_finto(("cached", "cached")))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("  ✔ Authentik ha applicato il file dell'elenco\n  faccio ripartire l'elenco", r.stdout)
        self.assertIn("  ✔ L'elenco di utenti e gruppi risponde: 3 utenti.", r.stdout)
        self.assertIn("  ERRORE: l'elenco e' impostato per rispondere dalla sua memoria, ma non lo fa", r.stdout)
        self.assertIn("dura 950 millesimi di secondo", r.stdout)
        self.assertNotIn("✔ L'elenco risponde dalla sua memoria", r.stdout)
        # prima di dirlo ha riprovato: Authentik applica il file nuovo dell'elenco qualche secondo dopo che lo stack lo scrive
        self.assertEqual(self.chiamate().count("exec -i -e P"), 1 + 3)
        self.assertEqual(self.chiamate().count("restart"), 1)                       # l'elenco riparte una volta sola

    def test_dopo_l_installazione_aspetta_che_la_memoria_cominci_a_rispondere(self):
        """Aggiornando da una versione con l'ingresso senza durata: la prima prova dopo la ripartenza puo' arrivare prima
        che Authentik abbia applicato il file nuovo. Non e' un errore se poco dopo la memoria risponde."""
        with open(self.docker) as f:
            programma = f.read()
        conta = os.path.join(self.base, "volte")
        with open(self.docker, "w") as f:
            f.write(programma.replace(f"cat {self.risposta} 2>/dev/null ;;",
                                      f'echo x >> {conta}; if [ "$(wc -l < {conta})" -ge 3 ]; then echo "TEMPO 2"; else echo "TEMPO 900"; fi; '
                                      f"cat {self.risposta} 2>/dev/null ;;"))
        self.risponde("PRONTO 3 tak_Varese")
        r = self.lancia("servizi", "dopo.sh", **self.login_finto(("cached", "cached")))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("  ✔ L'elenco risponde dalla sua memoria (un controllo rifatto: 2 millesimi di secondo)", r.stdout)
        self.assertNotIn("ERRORE", r.stdout)
        self.assertEqual(self.chiamate().count("restart"), 1)

    def test_un_elenco_che_risponde_piano_si_dice(self):
        self.risponde("PRONTO 12 tak_Varese")
        with open(self.docker) as f:
            testo = f.read()
        with open(self.docker, "w") as f:
            f.write(testo.replace("  exec) ", "  exec) sleep 1.1; "))
        r = self.lancia("azioni", "controlla-elenco.sh", TAKIT_ELENCO_LENTO="1", TAKIT_LOGIN_QUI="http://127.0.0.1:9")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"! Ha risposto in [12] secondi: e' lento")
        r = self.lancia("azioni", "controlla-elenco.sh", TAKIT_LOGIN_QUI="http://127.0.0.1:9")
        self.assertNotIn("e' lento", r.stdout)

    def test_dopo_l_installazione_l_elenco_riparte_e_viene_ricontrollato(self):
        self.risponde("TEMPO 2\nPRONTO 3 tak_Varese")
        r = self.lancia("servizi", "dopo.sh", **self.login_finto(("cached", "cached")))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("faccio ripartire l'elenco", r.stdout)
        self.assertIn("L'elenco di utenti e gruppi risponde: 3 utenti", r.stdout)
        # (9/12/2026) che risponda dalla memoria si dice dopo la ripartenza, col tempo misurato, e non prima
        self.assertIn("  ✔ L'elenco risponde dalla sua memoria (un controllo rifatto: 2 millesimi di secondo)", r.stdout)
        self.assertLess(r.stdout.index("faccio ripartire l'elenco"), r.stdout.index("✔ L'elenco risponde dalla sua memoria"))
        # prima riparte (solo lui, non Authentik), poi gli si fa la prima domanda con l'utente di servizio
        righe = [x.strip() for x in self.chiamate().split("\n") if x.startswith(("restart", "exec"))]
        self.assertEqual(righe, ["restart takit-identita-ldap-1", "exec -i -e P takit-identita-server-1 sh -c"])

    def test_dopo_l_installazione_nelle_impostazioni_c_e_l_indirizzo_pubblico_del_login(self):
        """(23/11/2026) Dalla 2026.11 Authentik non parte senza l'indirizzo pubblico nelle sue impostazioni ("Base URL")."""
        self.risponde("PRONTO 3 tak_Varese")
        dominio = {"TAKIT_DOMINIO": "lab.esempio.it"}
        atteso = "https://authentik.lab.esempio.it"
        # vuoto: lo scrive, e il login resta installato bene
        r = self.lancia("servizi", "dopo.sh", **self.login_finto(("cached", "cached"), base_url=""), **dominio)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.impostazioni["scritte"], [{"base_url": atteso}])
        self.assertIn(f"✔ Ho scritto nelle impostazioni di Authentik l'indirizzo pubblico del login, {atteso} (prima: -).", r.stdout)
        self.assertIn("Dalla versione 2026.11 Authentik non parte senza.", r.stdout)
        # gia' giusto (anche con la barra in fondo, come lo scrive chi lo mette a mano): non lo tocca
        r = self.lancia("servizi", "dopo.sh", **self.login_finto(("cached", "cached"), base_url=atteso + "/"), **dominio)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.impostazioni["scritte"], [])
        self.assertIn(f"✔ Nelle impostazioni di Authentik c'e' l'indirizzo pubblico giusto del login: {atteso}.", r.stdout)
        # diverso: lo corregge e dice che cosa c'era
        r = self.lancia("servizi", "dopo.sh", **self.login_finto(("cached", "cached"), base_url="https://vecchio.esempio.it"), **dominio)
        self.assertEqual(self.impostazioni["scritte"], [{"base_url": atteso}])
        self.assertIn("(prima: https://vecchio.esempio.it)", r.stdout)
        # un Authentik che l'impostazione non ce l'ha: niente da fare, niente scritto
        r = self.lancia("servizi", "dopo.sh", **self.login_finto(("cached", "cached"), base_url=None), **dominio)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.impostazioni["scritte"], [])
        self.assertIn("non ha ancora l'impostazione dell'indirizzo pubblico", r.stdout)
        # un login che non risponde: lo dice, ma l'installazione non fallisce per questo (Authentik lo prende anche da solo)
        r = self.lancia("servizi", "dopo.sh", **dominio)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("! Non sono riuscito a controllare l'indirizzo pubblico del login", r.stdout)
        self.assertNotIn("chiave-della-gestione", r.stdout + r.stderr)

    def test_server_e_worker_sanno_l_indirizzo_pubblico_del_login(self):
        with open(os.path.join(LOGIN, "servizi", "compose.yaml"), encoding="utf-8") as f:
            testo = f.read()
        self.assertEqual(testo.count("AUTHENTIK_WEB__BASE_URL: https://authentik.${TAKIT_DOMINIO:?}"), 2)
        # e' lo stesso nome della scheda, e il login non si puo' rinominare: altrimenti i due nomi andrebbero insieme
        with open(os.path.join(LOGIN, "modulo.json"), encoding="utf-8") as f:
            scheda = json.load(f)
        self.assertIn(("sottodominio", "authentik", "pubblico"), [(i["tipo"], i["valore"], i["accesso"]) for i in scheda["indirizzi"]])
        self.assertNotIn("identita", [c.split("/")[0] for c in impianto.NOMI_CHE_SI_CAMBIANO])

    def test_dopo_la_ripartenza_un_rifiuto_non_si_aspetta_si_fa_ripartire_di_nuovo(self):
        # l'elenco tiene in memoria anche i rifiuti: aspettare non cambia nulla. Due ripartenze in piu', poi lo dice come errore
        self.risponde("RIFIUTATO invalidCredentials")
        r = self.lancia("servizi", "dopo.sh", **self.login_finto(("cached", "cached")))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.chiamate().count("restart takit-identita-ldap-1"), 3)
        self.assertEqual(self.chiamate().count("exec -i"), 4)              # TAKIT_ATTESA_RIAVVIO nelle prove
        self.assertIn("non accetta l'utente di servizio", r.stdout)
        self.assertIn("Dopo la ripartenza l'elenco non e' pronto", r.stdout)           # servizi/dopo.sh: testo di prima
        self.assertIn("Prepara un rapporto per l'assistenza", r.stdout)
        # se non risponde affatto (sta ancora partendo) aspetta, senza altre ripartenze
        os.unlink(self.registro)
        self.risponde("NON-RISPONDE LDAPSocketOpenError")
        r = self.lancia("servizi", "dopo.sh", **self.login_finto(("cached", "cached")))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.chiamate().count("restart takit-identita-ldap-1"), 1)

    def test_dopo_l_installazione_se_authentik_non_applica_il_file_nuovo_e_un_errore_e_non_tocca_nulla(self):
        self.risponde("PRONTO 3 tak_Varese")
        r = self.lancia("servizi", "dopo.sh", **self.login_finto(("direct", "direct")))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("ERRORE: Authentik non ha ancora applicato il file nuovo dell'elenco", r.stdout)
        self.assertIn("non accendere il portale", r.stdout)
        self.assertIn("per Authentik il file takit/takit-elenco.yaml e' nello stato: error", r.stdout)
        self.assertFalse(os.path.exists(self.registro))                    # ne' ripartenze ne' domande

    def test_il_controllo_in_piu_del_login_dice_in_una_riga_se_l_elenco_va(self):
        self.risponde("PRONTO 12 tak_Varese")
        r = self.lancia("servizi", os.path.join("elenco", "guardia.sh"))
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "elenco di utenti e gruppi pronto (12 utenti)"))
        for risposta, atteso in (("RIFIUTATO invalidCredentials", "l'elenco di utenti e gruppi non accetta l'utente di servizio: il TAK Server non legge utenti e gruppi"),
                                 ("NON-RISPONDE LDAPSocketOpenError", "l'elenco di utenti e gruppi non risponde: il TAK Server non legge utenti e gruppi")):
            self.risponde(risposta)
            r = self.lancia("servizi", os.path.join("elenco", "guardia.sh"))
            self.assertEqual((r.returncode, r.stdout.strip().split("\n")[-1]), (1, atteso))
        self.assertNotIn("restart", self.chiamate())                                # il controllo non cambia nulla

    def test_il_rimedio_fa_ripartire_l_elenco_e_lo_ricontrolla(self):
        self.risponde("PRONTO 12 tak_Varese")
        r = self.lancia("azioni", "riavvia-elenco.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.chiamate().count("restart takit-identita-ldap-1"), 1)
        self.assertIn("== In breve\n✔ L'elenco di utenti e gruppi risponde: 12 utenti.", r.stdout)
        # se dopo la ripartenza resta rifiutato lo dice come errore, e dice che cosa fare
        os.unlink(self.registro)
        self.risponde("RIFIUTATO invalidCredentials")
        r = self.lancia("azioni", "riavvia-elenco.sh")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.chiamate().count("restart takit-identita-ldap-1"), 3)
        self.assertIn("Dopo il riavvio l'elenco non e' pronto", r.stdout)
        self.assertIn("Prepara un rapporto per l'assistenza", r.stdout)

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
                ("RIFIUTATO invalidCredentials", "premi\n  \"Fai ripartire l'elenco di utenti e gruppi\". Se resta cosi' da dieci minuti lo stack lo preme da solo."),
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
        self.assertIn("! Non sono riuscito a sapere dal login in che modo lavora l'elenco", r.stdout)
        self.risponde("RIFIUTATO invalidCredentials")
        r = self.lancia("servizi", "dopo.sh")
        self.assertEqual(r.returncode, 0)
        self.assertIn("! L'elenco non risponde ancora", r.stdout)
        self.assertIn("Controlla l'elenco di utenti e gruppi", r.stdout)
        self.assertEqual(self.chiamate().count("exec -i"), 2)      # una domanda per volta
        self.assertNotIn("restart", self.chiamate())               # senza sapere come lavora, non lo fa ripartire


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
        # le due voci come nella configurazione che documenta TAK Portal (docs/authentik-tak-server.md)
        self.assertIn('<auth default="ldap" x509groups="true" x509addAnonymous="false" x509useGroupCache="true" '
                      'x509useGroupCacheDefaultActive="true" x509checkRevocation="true">', scritta)
        for pezzo in ('userstring="cn={username},ou=users,dc=takldap"', 'updateinterval="60"', 'groupprefix="cn=tak_"',
                      'groupNameExtractorRegex="cn=tak_(.*?)(?:,|$)"', 'serviceAccountDN="cn=adm_ldapservice,ou=users,dc=takldap"',
                      'groupBaseRDN="ou=groups,dc=takldap"', 'userBaseRDN="ou=users,dc=takldap"', 'dnAttributeName="DN"', 'nameAttr="CN"'):
            self.assertIn(pezzo, scritta)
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
        nuovo = testo.replace(voce, girata).replace(connettore, girato).replace('<auth default="ldap" x509groups="true"', "<auth x509groups='true'  default = \"ldap\"")
        self.assertNotEqual(nuovo, testo)
        self.scrivi(nuovo)
        self.assertEqual(self.elenco(), (0, ""))
        self.assertEqual(self.connettore(), (0, ""))
        self.assertEqual(self.leggi(), nuovo)

    def test_la_voce_auth_tiene_quello_che_aveva_di_suo_e_prende_quello_che_serve(self):
        self.scrivi(self.ESEMPIO.replace("<auth>", '<auth x509groups="false" default="file" x509tokenAuth="true">'))
        self.assertEqual(self.elenco(), (0, "cambiata"))
        from xml.dom import minidom
        voce = minidom.parse(self.file).getElementsByTagName("auth")[0]
        self.assertEqual({k: voce.getAttribute(k) for k in ("default", "x509groups", "x509addAnonymous", "x509useGroupCache",
                                                             "x509useGroupCacheDefaultActive", "x509checkRevocation", "x509tokenAuth")},
                         {"default": "ldap", "x509groups": "true", "x509addAnonymous": "false", "x509useGroupCache": "true",
                          "x509useGroupCacheDefaultActive": "true", "x509checkRevocation": "true", "x509tokenAuth": "true"})
        self.assertEqual(self.elenco(), (0, ""))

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
