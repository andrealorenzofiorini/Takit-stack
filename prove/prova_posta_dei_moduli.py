"""La posta dello stack data ai programmi che mandano email da soli: il login e il portale (5/12/2026).

Andrea: in infra-TAK c'e' l'opzione che passa la posta ad Authentik ("so recovery emails ... use the same relay"), e
"se la impostiamo possiamo usare il servizio di reporting anche di tak portal". Le due cose sono separate: Authentik
ha le sue impostazioni (le email di "Password dimenticata?"), TAK Portal le sue (Locate, l'email ai nuovi utenti, gli
avvisi sulle richieste di accesso). Lo stack le scrive tutte e due dalla pagina "Posta di servizio"."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import finto  # noqa: E402,F401
import impianto as lib  # noqa: E402
import motore  # noqa: E402
import posta  # noqa: E402
import takit_console as c  # noqa: E402
from prova_motore import Banco  # noqa: E402

PORTALE = os.path.join(RADICE, "moduli", "portale")
CON_587 = {"server": "smtp-relay.brevo.com", "porta": 587, "sicurezza": "starttls", "mittente": "avvisi@esempio.org",
           "destinatari": ["anna@esempio.org"]}


def c_e_yaml() -> bool:
    try:
        import yaml  # noqa: F401
    except ImportError:
        return False
    return True


def yaml_del_login(testo: str) -> dict:
    """Un file per Authentik letto come lo legge lui, con i suoi segni tenuti come ("KeyOf", nome) e ("Find", [...])."""
    import yaml

    class Lettore(yaml.SafeLoader):
        pass
    Lettore.add_constructor("!KeyOf", lambda l, n: ("KeyOf", l.construct_scalar(n)))
    Lettore.add_constructor("!Find", lambda l, n: ("Find", l.construct_sequence(n, deep=True)))
    return yaml.load(testo, Loader=Lettore)


def impianto_con(posta_=None) -> lib.Impianto:
    base = tempfile.mkdtemp()
    file = os.path.join(base, "impianto.json")
    d = {"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "radice": RADICE,
         "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"), "dati": os.path.join(base, "dati")}
    if posta_ is not None:
        d["posta"] = posta_
    with open(file, "w") as f:
        json.dump(d, f)
    imp = lib.leggi_impianto(file)
    shutil.rmtree(base)
    return imp


class LeVociDellaPosta(unittest.TestCase):
    def test_solo_una_posta_cifrata_verso_un_fornitore_va_ai_moduli(self):
        self.assertEqual(lib.voci_della_posta(impianto_con(CON_587)), {
            "TAKIT_POSTA_SERVER": "smtp-relay.brevo.com", "TAKIT_POSTA_PORTA": "587", "TAKIT_POSTA_SICUREZZA": "starttls",
            "TAKIT_POSTA_MITTENTE": "avvisi@esempio.org", "TAKIT_POSTA_TLS": "true", "TAKIT_POSTA_SSL": "false"})
        voci = lib.voci_della_posta(impianto_con(dict(CON_587, porta=465, sicurezza="ssl")))
        self.assertEqual((voci["TAKIT_POSTA_TLS"], voci["TAKIT_POSTA_SSL"], voci["TAKIT_POSTA_PORTA"]), ("false", "true", "465"))
        # una posta "senza cifratura" va a un programma di questo server (127.0.0.1): da un contenitore non c'e'
        self.assertEqual(lib.voci_della_posta(impianto_con(dict(CON_587, server="127.0.0.1", porta=25, sicurezza="nessuna"))), {})
        self.assertIsNone(lib.posta_per_i_moduli(impianto_con(dict(CON_587, server="127.0.0.1", porta=25, sicurezza="nessuna"))))
        self.assertEqual(lib.voci_della_posta(impianto_con()), {})
        # i destinatari e i segreti non ci sono mai
        self.assertNotIn("anna@esempio.org", json.dumps(lib.voci_della_posta(impianto_con(CON_587))))

    def test_le_hanno_il_file_dell_ambiente_di_docker_e_i_pulsanti(self):
        imp = impianto_con(CON_587)
        self.assertIn("TAKIT_POSTA_SERVER=smtp-relay.brevo.com\n", motore.ambiente(imp, "/x"))
        self.assertIn("TAKIT_POSTA_TLS=true\n", motore.ambiente(imp, "/x"))
        self.assertEqual(lib.ambiente_azione(imp, "identita", "/y", "anna")["TAKIT_POSTA_MITTENTE"], "avvisi@esempio.org")
        self.assertNotIn("TAKIT_POSTA", motore.ambiente(impianto_con(), "/x"))
        self.assertNotIn("TAKIT_POSTA_SERVER", lib.ambiente_azione(impianto_con(), "identita", "/y", "anna"))
        with open(os.path.join(RADICE, "strumenti", "motore.py"), encoding="utf-8") as f:
            sorgente = f.read()
        # e i passi prima e dopo l'accensione (il gancio del motore)
        gancio = sorgente[sorgente.index("    def gancio(quale: str"):sorgente.index("        sys.stdout.flush()\n        try:\n            if not limite:")]
        self.assertIn("ambiente.update(voci_della_posta(imp))", gancio)


class IlFileDelRecupero(unittest.TestCase):
    """"Password dimenticata?": il flusso che il motore scrive per Authentik."""

    def test_le_righe_che_contano_ci_sono(self):
        # senza PyYAML (le prove di GitHub hanno solo la libreria standard) si guarda almeno il testo
        con, senza = motore.blueprint_del_recupero(True), motore.blueprint_del_recupero(False)
        for riga in ("      activate_user_on_success: false", "      designation: recovery", "      pretend_user_exists: true",
                     "      template: takit/recupero-password.html", "      recovery_flow: !KeyOf recupero",
                     "  - model: authentik_stages_user_logout.userlogoutstage", "      length_min: 12"):
            with self.subTest(riga=riga):
                self.assertEqual(con.splitlines().count(riga), 1)
        self.assertNotIn("state: absent", con)
        self.assertNotIn("recovery_flow", senza)
        self.assertEqual(senza.count("    state: absent"), 10)       # il flusso, i suoi cinque passi, i quattro pezzi

    def voci(self, attivo=True):
        return yaml_del_login(motore.blueprint_del_recupero(attivo))["entries"]

    def una(self, voci, modello, nome):
        (v,) = [x for x in voci if x["model"] == modello and x.get("identifiers", {}).get("name") == nome]
        return v

    @unittest.skipUnless(c_e_yaml(), "serve PyYAML: le righe le guarda comunque la prova qui sopra")
    def test_con_la_posta_il_flusso_e_quello_di_authentik_con_quattro_differenze(self):
        voci = self.voci()
        (flusso,) = [x for x in voci if x["model"] == "authentik_flows.flow"]
        self.assertEqual(flusso["identifiers"], {"slug": "takit-recupero"})
        self.assertEqual((flusso["attrs"]["designation"], flusso["attrs"]["authentication"]), ("recovery", "require_unauthenticated"))
        email = self.una(voci, "authentik_stages_email.emailstage", "takit-recupero-email")["attrs"]
        # 1. chi e' stato disattivato (TAK Portal: is_active=false) non si riattiva cliccando il collegamento
        self.assertIs(email["activate_user_on_success"], False)
        self.assertIs(email["use_global_settings"], True)
        self.assertEqual((email["template"], email["subject"]), (motore.MODELLO_RECUPERO, "Scegli una nuova password"))
        self.assertEqual((email["token_expiry"], email["recovery_max_attempts"], email["recovery_cache_timeout"]),
                         ("minutes=30", 5, "minutes=5"))
        # 2. finisce con l'uscita, non con l'ingresso
        legami = sorted((x for x in voci if x["model"] == "authentik_flows.flowstagebinding"),
                        key=lambda x: x["identifiers"]["order"])
        self.assertEqual([x["identifiers"]["stage"] for x in legami],
                         [("KeyOf", "identificazione"), ("KeyOf", "email"), ("KeyOf", "nuova-password"), ("KeyOf", "scrivi"),
                          ("KeyOf", "esci")])
        self.assertEqual(self.una(voci, "authentik_stages_user_logout.userlogoutstage", "takit-recupero-esci")["id"], "esci")
        self.assertFalse([x for x in voci if x["model"] == "authentik_stages_user_login.userloginstage"])
        # 3. le regole della password di partenza di TAK Portal
        regole = self.una(voci, "authentik_policies_password.passwordpolicy", "takit-recupero-regole")["attrs"]
        self.assertEqual((regole["length_min"], regole["amount_uppercase"], regole["amount_lowercase"], regole["amount_digits"],
                          regole["amount_symbols"], regole["password_field"]), (12, 1, 1, 1, 1, "password"))
        nuova = self.una(voci, "authentik_stages_prompt.promptstage", "takit-recupero-nuova-password")["attrs"]
        self.assertEqual(nuova["validation_policies"], [("KeyOf", "regole")])
        self.assertEqual(nuova["fields"], [("KeyOf", "campo-password"), ("KeyOf", "campo-ripeti")])
        scrivi = self.una(voci, "authentik_stages_user_write.userwritestage", "takit-recupero-scrivi")["attrs"]
        self.assertEqual(scrivi, {"user_creation_mode": "never_create"})
        # chi scrive un nome che non c'e' riceve la stessa risposta degli altri, e non gli parte niente
        chi = self.una(voci, "authentik_stages_identification.identificationstage", "takit-recupero-identificazione")["attrs"]
        self.assertEqual((chi["pretend_user_exists"], chi["show_matched_user"], chi["case_insensitive_matching"], chi["user_fields"]),
                         (True, False, True, ["email", "username"]))
        self.assertNotIn("recovery_flow", chi)                 # nella pagina del recupero non c'e' il collegamento al recupero
        # tornando dal collegamento dell'email l'identificazione si salta (legata al suo passo, non all'email)
        (salto,) = [x for x in voci if x["model"] == "authentik_policies.policybinding"]
        self.assertEqual(salto["identifiers"], {"policy": ("KeyOf", "gia-identificato"), "target": ("KeyOf", "legame-identificazione"),
                                                "order": 0})
        # il collegamento nella pagina del login, con i campi di fabbrica riscritti (come per la registrazione)
        login = self.una(voci, "authentik_stages_identification.identificationstage", "default-authentication-identification")
        self.assertEqual(login["attrs"], {"user_fields": ["email", "username"], "recovery_flow": ("KeyOf", "recupero")})
        self.assertEqual(voci[0]["model"], "authentik_blueprints.metaapplyblueprint")
        self.assertNotIn("state", json.dumps([x for x in voci if "state" in x]))

    @unittest.skipUnless(c_e_yaml(), "serve PyYAML: le righe le guarda comunque la prova qui sopra")
    def test_senza_posta_si_toglie_tutto_e_il_collegamento_sparisce_da_solo(self):
        voci = self.voci(False)
        self.assertTrue(all(x.get("state") == "absent" for x in voci))
        self.assertEqual(voci[0], {"model": "authentik_flows.flow", "state": "absent", "identifiers": {"slug": "takit-recupero"}})
        nomi = {x["identifiers"].get("name") for x in voci[1:]}
        presenti = {x["identifiers"]["name"] for x in self.voci()
                    if x.get("identifiers", {}).get("name", "").startswith("takit-recupero-")}
        self.assertEqual(nomi, presenti)                       # si toglie ogni pezzo che si mette
        self.assertNotIn("default-authentication-identification", motore.blueprint_del_recupero(False))


class NelLogin(Banco):
    def banco(self, posta_=None):
        self.docker_finto()
        if posta_:
            self.in_piu["posta"] = posta_
        imp = self.prepara()
        os.makedirs(os.path.dirname(imp.segreti), exist_ok=True)
        with open(imp.segreti, "w") as f:
            f.write("IDENTITA_DATO=dato-dall-amministratore\n")
        return imp

    def recupero(self):
        with open(os.path.join(self.esce, "login", motore.FILE_RECUPERO), encoding="utf-8") as f:
            return f.read()

    def test_il_motore_scrive_il_flusso_solo_con_la_posta(self):
        self.banco(CON_587)
        self.assertEqual(self.lancia("prepara")[0], 0)
        self.assertEqual(self.recupero(), motore.blueprint_del_recupero(True))
        self.assertEqual(os.stat(os.path.join(self.esce, "login", motore.FILE_RECUPERO)).st_mode & 0o777, 0o644)
        with open(os.path.join(self.esce, "ambiente.env")) as f:
            self.assertIn("TAKIT_POSTA_SERVER=smtp-relay.brevo.com\n", f.read())
        # tolta la posta: il file dice di togliere tutto
        with open(self.file) as f:
            d = json.load(f)
        del d["posta"]
        with open(self.file, "w") as f:
            json.dump(d, f)
        self.assertEqual(self.lancia("prepara")[0], 0)
        self.assertEqual(self.recupero(), motore.blueprint_del_recupero(False))
        with open(os.path.join(self.esce, "ambiente.env")) as f:
            self.assertNotIn("TAKIT_POSTA", f.read())

    def test_senza_posta_o_con_una_posta_locale_niente_collegamento(self):
        self.banco(dict(CON_587, server="127.0.0.1", porta=25, sicurezza="nessuna"))
        self.assertEqual(self.lancia("prepara")[0], 0)
        self.assertEqual(self.recupero(), motore.blueprint_del_recupero(False))


class ImpostazioniDelPortale(unittest.TestCase):
    """moduli/portale/servizi/impostazioni.py: le voci della posta in settings.json di TAK Portal."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("impostazioni_portale", os.path.join(PORTALE, "servizi", "impostazioni.py"))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.cartella = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.cartella)
        self.file, self.segno = os.path.join(self.cartella, "settings.json"), os.path.join(self.cartella, "segno.json")

    POSTA = {"POSTA_SERVER": "smtp-relay.brevo.com", "POSTA_PORTA": "587", "POSTA_SICUREZZA": "starttls",
             "POSTA_MITTENTE": "avvisi@esempio.org", "POSTA_UTENTE": "8a1b2c@smtp-brevo.com", "POSTA_PASSWORD": "xsmtpsib-0123-XyZ"}

    def lancia(self, **posta_):
        ambiente = dict({"PATH": os.environ["PATH"], "DOMINIO": "esempio.org", "CHIAVE_LOGIN": "chiave", "PASS_P12": "p12",
                         "SEGNO_POSTA": self.segno}, **posta_)
        r = subprocess.run([sys.executable, "-I", os.path.join(PORTALE, "servizi", "impostazioni.py"), self.file],
                           capture_output=True, text=True, env=ambiente)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(self.file) as f:
            return r.stdout.split(), json.load(f)

    def test_la_prima_volta_scrive_il_trasporto_e_accende_le_email(self):
        detto, s = self.lancia(**self.POSTA)
        self.assertEqual(detto, ["POSTA", "ACCESA", "cambiate"])
        self.assertEqual({k: s[k] for k in ("EMAIL_ENABLED", "EMAIL_PROVIDER", "SMTP_HOST", "SMTP_PORT", "SMTP_SECURE",
                                            "SMTP_USER", "SMTP_PASS", "SMTP_FROM")},
                         {"EMAIL_ENABLED": "true", "EMAIL_PROVIDER": "smtp", "SMTP_HOST": "smtp-relay.brevo.com", "SMTP_PORT": "587",
                          "SMTP_SECURE": "false", "SMTP_USER": "8a1b2c@smtp-brevo.com", "SMTP_PASS": "xsmtpsib-0123-XyZ",
                          "SMTP_FROM": "avvisi@esempio.org"})
        self.assertEqual(s["AUTHENTIK_URL"], "http://identita-server:9000")             # il resto come sempre
        with open(self.segno) as f:
            self.assertEqual(json.load(f), {"server": "smtp-relay.brevo.com", "utente": "8a1b2c@smtp-brevo.com"})
        self.assertEqual(os.stat(self.segno).st_mode & 0o777, 0o600)
        with open(self.segno) as f:
            self.assertNotIn("xsmtpsib", f.read())                                      # il segno non ha la chiave
        # la porta 465: cifrato da subito
        s = self.lancia(**dict(self.POSTA, POSTA_PORTA="465", POSTA_SICUREZZA="ssl"))[1]
        self.assertEqual((s["SMTP_PORT"], s["SMTP_SECURE"]), ("465", "true"))

    def test_dopo_l_interruttore_e_di_chi_amministra_il_portale(self):
        self.lancia(**self.POSTA)
        with open(self.file) as f:
            s = json.load(f)
        s.update(EMAIL_ENABLED="false", EMAIL_ALWAYS_CC="capo@esempio.org", EMAIL_GROUP_CHANGES_ENABLED="false")
        with open(self.file, "w") as f:
            json.dump(s, f)
        detto, s = self.lancia(**self.POSTA)
        self.assertEqual(detto, ["POSTA", "SPENTA"])                                     # niente cambiato
        self.assertEqual((s["EMAIL_ENABLED"], s["EMAIL_ALWAYS_CC"], s["EMAIL_GROUP_CHANGES_ENABLED"]),
                         ("false", "capo@esempio.org", "false"))
        # una posta nuova (un'altra chiave) si scrive e riaccende: e' una scelta nuova di chi amministra lo stack
        detto, s = self.lancia(**dict(self.POSTA, POSTA_PASSWORD="xsmtpsib-9999-AbC"))
        self.assertEqual(detto[:2], ["POSTA", "ACCESA"])
        self.assertEqual((s["EMAIL_ENABLED"], s["SMTP_PASS"], s["EMAIL_ALWAYS_CC"]), ("true", "xsmtpsib-9999-AbC", "capo@esempio.org"))
        self.assertEqual(self.lancia(**dict(self.POSTA, POSTA_PASSWORD="xsmtpsib-9999-AbC"))[0], ["POSTA", "STACK"])

    def test_tolta_dallo_stack_si_toglie_dal_portale_ma_solo_se_e_la_sua(self):
        self.lancia(**self.POSTA)
        detto, s = self.lancia()
        self.assertEqual(detto, ["POSTA", "TOLTA", "cambiate"])
        self.assertEqual((s["EMAIL_ENABLED"], s["SMTP_HOST"], s["SMTP_USER"], s["SMTP_PASS"]), ("false", "", "", ""))
        self.assertFalse(os.path.exists(self.segno))
        with open(self.file) as f:
            self.assertNotIn("xsmtpsib", f.read())                                      # la chiave non resta sul server
        self.assertEqual(self.lancia()[0], ["POSTA", "NESSUNA"])
        # una posta scritta a mano nella pagina del portale non si tocca (e senza segno, nemmeno quella che sembra dello stack)
        with open(self.file) as f:
            s = json.load(f)
        s.update(EMAIL_ENABLED="true", SMTP_HOST="smtp.altro.org", SMTP_USER="io", SMTP_PASS="mia")
        with open(self.file, "w") as f:
            json.dump(s, f)
        detto, dopo = self.lancia()
        self.assertEqual(detto, ["POSTA", "PROPRIA"])
        self.assertEqual(dopo, s)
        # cambiata a mano dopo che l'aveva scritta lo stack: tolta la posta dallo stack, quella del portale resta
        self.lancia(**self.POSTA)
        with open(self.file) as f:
            s = json.load(f)
        s.update(SMTP_HOST="smtp.altro.org", SMTP_USER="io", SMTP_PASS="mia")
        with open(self.file, "w") as f:
            json.dump(s, f)
        detto, dopo = self.lancia()
        self.assertEqual(detto, ["POSTA", "PROPRIA"])
        self.assertEqual((dopo["SMTP_HOST"], dopo["SMTP_PASS"]), ("smtp.altro.org", "mia"))

    def test_una_posta_a_meta_non_si_scrive(self):
        for manca in ("POSTA_SERVER", "POSTA_UTENTE", "POSTA_PASSWORD", "POSTA_MITTENTE"):
            with self.subTest(manca=manca):
                detto, s = self.lancia(**dict(self.POSTA, **{manca: ""}))
                self.assertEqual(detto[:2], ["POSTA", "NESSUNA"])
                self.assertNotIn("SMTP_HOST", s)
        self.assertEqual(self.lancia(**dict(self.POSTA, POSTA_SICUREZZA="nessuna"))[0][:2], ["POSTA", "NESSUNA"])

    def test_la_preparazione_passa_la_posta_e_la_racconta(self):
        with open(os.path.join(PORTALE, "servizi", "prepara.sh"), encoding="utf-8") as f:
            prepara = f.read()
        for pezzo in ('POSTA_SERVER="${TAKIT_POSTA_SERVER:-}"', 'POSTA_UTENTE="$(segreto POSTA_UTENTE)"', 'POSTA_PASSWORD="$PASS_POSTA"',
                      'SEGNO_POSTA="$SEGNO_POSTA"', "grep -qx cambiate", 'racconta_la_posta_del_portale "$('):
            self.assertIn(pezzo, prepara)
        racconto = {}
        for parola in ("ACCESA", "STACK", "SPENTA", "TOLTA", "PROPRIA", "NESSUNA"):
            r = subprocess.run(["bash", "-c", 'source <(sed -n "/^racconta_la_posta_del_portale() {/,/^}/p" "$1"); '
                                'racconta_la_posta_del_portale "$2"', "-", os.path.join(PORTALE, "servizi", "comune.sh"), parola],
                               capture_output=True, text=True, env={"PATH": os.environ["PATH"], "TAKIT_POSTA_SERVER": "smtp-relay.brevo.com"})
            racconto[parola] = r.stdout
        self.assertIn("✔ posta: il portale manda le sue email con quella dello stack (smtp-relay.brevo.com); accese adesso.", racconto["ACCESA"])
        self.assertIn("lo stack non le riaccende finche' la posta non cambia", racconto["ACCESA"])
        self.assertIn("! posta: quella dello stack e' scritta nel portale, ma le sue email sono spente", racconto["SPENTA"])
        self.assertIn("Locate per email", racconto["NESSUNA"])
        self.assertIn("lo stack non le tocca", racconto["PROPRIA"])

    def test_la_chiave_della_posta_non_esce_mai_sullo_schermo(self):
        programma = ('PASS_DB=a1a1a1a1; CHIAVE_LOGIN=b2b2b2b2; PASS_P12=c3c3c3c3; CARTELLA=/x; '
                     'source <(sed -n "/^nascondi() {/,/^}/p" "$1"); printf "%s\\n" "$2" | nascondi')
        for chiave in ("xsmtpsib-0123abcd-XyZ9", "a.b/c+d=e~f@g:h_i", "x.y.z"):
            with self.subTest(chiave=chiave):
                r = subprocess.run(["bash", "-c", programma, "-", os.path.join(PORTALE, "servizi", "comune.sh"),
                                    f"riga con {chiave} dentro e xsXmtp"], capture_output=True, text=True,
                                   env={"PATH": os.environ["PATH"], "PASS_POSTA": chiave})
                self.assertEqual(r.stdout, "riga con ••• dentro e xsXmtp\n")


class LaProvaDelPortale(unittest.TestCase):
    """La riga "POSTA" della prova dei collegamenti, fatta da dentro il contenitore con la libreria del portale."""

    def setUp(self):
        self.cartella = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.cartella)
        os.makedirs(os.path.join(self.cartella, "data"))
        # un nodemailer finto, al posto di quello che c'e' nel contenitore del portale: dice con che cosa e' stato
        # chiamato e risponde come gli si dice
        finta = os.path.join(self.cartella, "node_modules", "nodemailer")
        os.makedirs(finta)
        with open(os.path.join(finta, "index.js"), "w") as f:
            f.write("""
exports.createTransport = (o) => ({
  verify: async () => {
    require("fs").writeFileSync(process.env.REGISTRO, JSON.stringify(o));
    const r = process.env.RISPOSTA || "ok";
    if (r === "ok") return true;
    const e = new Error("535 5.7.8 Authentication failed for utente-segreto");
    if (r === "auth") { e.code = "EAUTH"; e.responseCode = 535; } else { e.code = r; }
    throw e;
  },
  close: () => {},
});
""")
        self.registro = os.path.join(self.cartella, "chiamata.json")

    def prova(self, risposta="ok", **impostazioni):
        with open(os.path.join(self.cartella, "data", "settings.json"), "w") as f:
            json.dump(dict({"AUTHENTIK_URL": "http://127.0.0.1:9", "TAK_URL": "https://127.0.0.1:9/Marti"}, **impostazioni), f)
        with open(os.path.join(PORTALE, "servizi", "prova-collegamenti.js")) as f:
            r = subprocess.run([shutil.which("node") or "/opt/node22/bin/node", "-"], stdin=f, capture_output=True, text=True,
                               cwd=self.cartella, timeout=60,
                               env={"PATH": os.environ["PATH"], "REGISTRO": self.registro, "RISPOSTA": risposta})
        self.assertEqual(r.returncode, 0, r.stderr)
        return [x for x in r.stdout.split("\n") if x.startswith("POSTA")]

    TRASPORTO = {"EMAIL_ENABLED": "true", "SMTP_HOST": "smtp-relay.brevo.com", "SMTP_PORT": "587", "SMTP_SECURE": "false",
                 "SMTP_USER": "8a1b2c@smtp-brevo.com", "SMTP_PASS": "xsmtpsib-0123", "SMTP_FROM": "avvisi@esempio.org"}

    def test_si_presenta_al_fornitore_come_farebbe_il_portale(self):
        self.assertEqual(self.prova(**self.TRASPORTO), ["POSTA PRONTA smtp-relay.brevo.com"])
        with open(self.registro) as f:
            chiamata = json.load(f)
        self.assertEqual({k: chiamata[k] for k in ("host", "port", "secure", "auth", "tls")},
                         {"host": "smtp-relay.brevo.com", "port": 587, "secure": False,
                          "auth": {"user": "8a1b2c@smtp-brevo.com", "pass": "xsmtpsib-0123"}, "tls": {"rejectUnauthorized": False}})
        self.prova(**dict(self.TRASPORTO, SMTP_PORT="465", SMTP_SECURE="true"))
        with open(self.registro) as f:
            self.assertEqual((json.load(f)["port"]), 465)

    def test_dice_che_cosa_non_va_senza_il_testo_del_fornitore(self):
        self.assertEqual(self.prova("auth", **self.TRASPORTO), ["POSTA RIFIUTATA"])
        self.assertEqual(self.prova("ETIMEDOUT", **self.TRASPORTO), ["POSTA NON-RISPONDE ETIMEDOUT"])
        self.assertEqual(self.prova(**dict(self.TRASPORTO, EMAIL_ENABLED="false")), ["POSTA SPENTA"])
        self.assertEqual(self.prova(), ["POSTA SPENTA"])
        self.assertEqual(self.prova(**dict(self.TRASPORTO, SMTP_HOST="")), ["POSTA INCOMPLETA"])
        shutil.rmtree(os.path.join(self.cartella, "node_modules"))
        self.assertEqual(self.prova(**self.TRASPORTO), ["POSTA NON-SO"])


class QuandoLaPostaCambia(unittest.TestCase):
    """Login e portale prendono la posta quando si installano: cambiata o tolta, la console ne rifa' l'installazione."""

    def setUp(self):
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base)
        self.file = os.path.join(base, "impianto.json")
        with open(self.file, "w") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.org", "radice": RADICE,
                       "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
                       "dati": os.path.join(base, "dati")}, f)
        self.imp = lib.leggi_impianto(self.file)
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d), exist_ok=True)

    def installati(self, **moduli):
        lib.scrivi_json(self.imp.p("installati.json"), {m: {"quando": 1, "acceso": acceso} for m, acceso in moduli.items()})

    def coda(self):
        lavori = [c.leggi_lavoro(self.imp.p(*c.LAVORI, n)) for n in sorted(os.listdir(self.imp.p(*c.LAVORI)))]
        return [(x.get("tipo"), x.get("modulo"), x.get("azione"), x.get("utente")) for x in lavori if x]

    def test_rifa_login_e_portale_se_ci_sono_e_basta(self):
        self.installati(ingresso=True, identita=True, portale=True, **{"rete-radio": True})
        self.assertEqual(posta.rifai_chi_la_prende(self.imp), [("identita", "Login unico (Authentik)"),
                                                               ("portale", "Portale di arruolamento (TAK Portal)")])
        self.assertEqual(self.coda(), [("stato", None, None, None),
                                       ("azione", "identita", "sistema-installa", "takit-dopo-aggiornamento"),
                                       ("azione", "portale", "sistema-installa", "takit-dopo-aggiornamento")])
        # la pagina li mostra come installazioni che si rifanno da sole, e gli avvisi per posta aspettano
        self.assertEqual(c.rifatti_da_soli(self.imp), ["identita", "portale"])
        self.assertGreater(c.salute.pausa_fino(self.imp), 0)
        # premuto di nuovo prima che abbiano finito, non si rimettono in coda
        self.assertEqual(posta.rifai_chi_la_prende(self.imp), [])
        self.assertEqual(len(self.coda()), 3)

    def test_senza_login_e_portale_non_mette_niente_in_coda(self):
        self.installati(ingresso=True, identita=False)
        self.assertEqual(posta.rifai_chi_la_prende(self.imp), [])
        self.assertEqual(self.coda(), [])
        self.assertEqual(c.salute.pausa_fino(self.imp), 0)

    def test_imposta_e_togli_lo_fanno_solo_quando_sono_riusciti(self):
        detti = []
        with mock.patch.object(posta, "rifai_chi_la_prende", side_effect=lambda imp: detti.append("rifai") or
                               [("identita", "Login unico (Authentik)"), ("portale", "Portale di arruolamento (TAK Portal)")]), \
                mock.patch.object(posta, "consegna", return_value=(True, "consegnata a smtp-relay.brevo.com per 1 destinatario")), \
                contextlib.redirect_stdout(io.StringIO()) as uscita:
            righe = ["smtp-relay.brevo.com", "587", "8a1b2c@smtp-brevo.com", "xsmtpsib-0123", "avvisi@esempio.org", "anna@esempio.org"]
            self.assertEqual(posta.imposta(self.file, self.imp, list(righe)), 0)
            self.assertEqual(detti, ["rifai"])
            detto = uscita.getvalue()
            self.assertIn("✔ Login unico (Authentik) e Portale di arruolamento (TAK Portal): la usano anche loro, per le proprie "
                          "email. La console ne ripete ora automaticamente l'installazione.\n"
                          "! Per un paio di minuti il login non risponde: chi accede in quel momento deve riprovare dopo.\n", detto)
            self.assertEqual(posta.togli_la_posta(self.file, lib.leggi_impianto(self.file)), 0)
            self.assertEqual(detti, ["rifai", "rifai"])
            self.assertIn("✔ Login unico (Authentik) e Portale di arruolamento (TAK Portal): smettono di usarla.", uscita.getvalue())
        # un modulo solo (il portale non c'e')
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            posta.detto_dei_rifatti([("identita", "Login unico (Authentik)")])
            posta.detto_dei_rifatti([("portale", "Portale di arruolamento (TAK Portal)")], tolta=True)
        self.assertEqual(uscita.getvalue(),
                         "✔ Login unico (Authentik): la usa anche questo modulo, per le proprie email. La console ne ripete ora automaticamente l'installazione.\n"
                         "! Per un paio di minuti il login non risponde: chi accede in quel momento deve riprovare dopo.\n"
                         "✔ Portale di arruolamento (TAK Portal): smette di usarla. La console ne ripete ora automaticamente l'installazione.\n")
        # una prova che non parte non cambia niente, e non rifa' niente
        with mock.patch.object(posta, "rifai_chi_la_prende") as rifai, \
                mock.patch.object(posta, "consegna", return_value=(False, "consegna non riuscita")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(posta.imposta(self.file, lib.leggi_impianto(self.file), list(righe)), 1)
            rifai.assert_not_called()

    def test_sono_proprio_i_moduli_che_la_leggono_installandosi(self):
        s = lib.carica_stack(self.imp)
        for mid in posta.CHI_LA_PRENDE_INSTALLANDOSI:
            with self.subTest(mid=mid):
                self.assertIn("posta", s.moduli[mid]["usa_se_presente"])
                cartella = s.cartella_di[mid]
                testi = ""
                for radice, _, nomi in os.walk(os.path.join(cartella, "servizi")):
                    for n in nomi:
                        if n.endswith((".sh", ".yaml", ".py")):
                            with open(os.path.join(radice, n), encoding="utf-8") as f:
                                testi += f.read()
                self.assertIn("TAKIT_POSTA_SERVER", testi)
                self.assertIn("POSTA_PASSWORD", testi)


if __name__ == "__main__":
    unittest.main()
