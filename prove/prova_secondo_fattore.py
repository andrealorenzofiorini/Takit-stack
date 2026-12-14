"""Il codice dal telefono per chi amministra (secondo fattore) e il limite alle password sbagliate (7/12/2026).

I due file che il motore scrive per Authentik, la voce dell'impianto, i pulsanti della pagina del login
(strumenti/codice.py) con un Docker finto al posto del login. La prova con un Authentik vero sta nel laboratorio
automatico (prove/secondo_fattore.py)."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import finto  # noqa: E402,F401
import codice  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402
from prova_motore import Banco  # noqa: E402
from prova_posta_dei_moduli import c_e_yaml, yaml_del_login  # noqa: E402

LOGIN = os.path.join(RADICE, "moduli", "identita")


class IlFileDelCodice(unittest.TestCase):
    def test_acceso_le_righe_che_contano(self):
        t = motore.blueprint_del_codice(True)
        for riga in ("      not_configured_action: configure",
                     "        - !Find [authentik_stages_authenticator_totp.authenticatortotpstage, [name, default-authenticator-totp-setup]]",
                     "      target: !Find [authentik_flows.flow, [slug, default-authentication-flow]]",
                     "      order: 31",
                     "      evaluate_on_plan: false",
                     "      re_evaluate_policies: true",
                     '        return ak_is_group_member(request.user, name="authentik Admins") and not ak_user_has_authenticator(request.user)',
                     "        path: default/flow-default-authenticator-totp-setup.yaml"):
            with self.subTest(riga=riga):
                self.assertEqual(t.splitlines().count(riga), 1)
        self.assertNotIn("state: absent", t)
        # il passo di fabbrica (ordine 30) non si tocca: resta di Authentik, per tutti
        self.assertNotIn("default-authentication-mfa-validation", t)

    def test_spento_toglie_il_passo_e_la_regola(self):
        t = motore.blueprint_del_codice(False)
        self.assertEqual(t.count("    state: absent"), 2)
        self.assertIn(f"      name: {motore.PASSO_CODICE}", t)
        self.assertIn(f"      name: {motore.REGOLA_CODICE}", t)
        self.assertNotIn("configure", t)
        self.assertNotIn("default-authentication-flow", t)

    @unittest.skipUnless(c_e_yaml(), "serve PyYAML: le righe le guardano le prove qui sopra")
    def test_acceso_com_e_fatto(self):
        d = yaml_del_login(motore.blueprint_del_codice(True))
        voci = d["entries"]
        self.assertEqual([v["model"] for v in voci],
                         ["authentik_blueprints.metaapplyblueprint", "authentik_blueprints.metaapplyblueprint",
                          "authentik_policies_expression.expressionpolicy",
                          "authentik_stages_authenticator_validate.authenticatorvalidatestage",
                          "authentik_flows.flowstagebinding", "authentik_policies.policybinding"])
        legame, regola = voci[4], voci[5]
        self.assertEqual(legame["identifiers"]["stage"], ("KeyOf", "passo"))
        self.assertEqual((regola["identifiers"]["target"], regola["identifiers"]["policy"]), (("KeyOf", "legame"), ("KeyOf", "regola")))
        self.assertEqual(voci[3]["attrs"]["not_configured_action"], "configure")


class IlFileDeiTentativi(unittest.TestCase):
    def test_le_righe_che_contano(self):
        t = motore.blueprint_dei_tentativi()
        for riga in ("      check_ip: false", "      check_username: true", "      threshold: -5",
                     "      order: 15", "      policy_engine_mode: all", "      negate: true",
                     '      group: !Find [authentik_core.group, [name, "authentik Admins"]]',
                     '      deny_message: "Troppe password sbagliate per questo nome utente. Riprova tra poco: il blocco dura al massimo 30 minuti."'):
            with self.subTest(riga=riga):
                self.assertEqual(t.splitlines().count(riga), 1)

    def test_il_conto_dura_quanto_dice_il_messaggio(self):
        with open(os.path.join(LOGIN, "servizi", "compose.yaml"), encoding="utf-8") as f:
            servizi = f.read()
        # sul server e sul lavoratore, come il resto delle impostazioni
        self.assertEqual(servizi.count(f'      AUTHENTIK_REPUTATION__EXPIRY: "{motore.MINUTI_DI_FERMO * 60}"'), 2)

    @unittest.skipUnless(c_e_yaml(), "serve PyYAML: le righe le guardano le prove qui sopra")
    def test_com_e_fatto(self):
        voci = yaml_del_login(motore.blueprint_dei_tentativi())["entries"]
        self.assertEqual([v["model"] for v in voci],
                         ["authentik_blueprints.metaapplyblueprint", "authentik_policies_reputation.reputationpolicy",
                          "authentik_stages_deny.denystage", "authentik_flows.flowstagebinding",
                          "authentik_policies.policybinding", "authentik_policies.policybinding"])
        # il conto e "non amministra" devono passare tutti e due, e si guardano quando il passo arriva
        self.assertEqual(voci[3]["attrs"], {"evaluate_on_plan": False, "re_evaluate_policies": True, "policy_engine_mode": "all"})
        self.assertTrue(voci[5]["attrs"]["negate"])


class NellImpianto(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.base)

    def leggi(self, **in_piu):
        p = os.path.join(self.base, "impianto.json")
        with open(p, "w") as f:
            json.dump(dict({"formato": lib.FORMATO_IMPIANTO, "profilo": "centrale", "dominio": "esempio.org"}, **in_piu), f)
        return lib.leggi_impianto(p)

    def test_acceso_se_la_voce_manca(self):
        self.assertTrue(self.leggi().secondo_fattore)
        self.assertFalse(self.leggi(secondo_fattore=False).secondo_fattore)
        with self.assertRaises(ValueError):
            self.leggi(secondo_fattore="no")

    def test_i_programmi_dei_moduli_lo_sanno(self):
        imp = self.leggi(secondo_fattore=False)
        self.assertEqual(lib.ambiente_azione(imp, "identita", "/x", "anna")["TAKIT_SECONDO_FATTORE"], "no")


class DockerFinto:
    """Al posto del login: risponde a "docker exec ... ak shell -c ..." con quello che c'e' nel file 'risposta'."""

    def __init__(self, base: str):
        self.base = base
        self.programma = os.path.join(base, "docker")
        with open(self.programma, "w") as f:
            f.write("#!/bin/bash\n"
                    f'echo "${{@:1:$#-1}} CHI=${{TAKIT_CHI:-}} GRUPPO=${{TAKIT_GRUPPO:-}}" >> {base}/chiamate.txt\n'
                    f'[ -f {base}/risposta ] || exit 1\n'
                    f"cat {base}/risposta\n")
        os.chmod(self.programma, 0o755)

    def risponde(self, testo):
        with open(os.path.join(self.base, "risposta"), "w") as f:
            f.write(testo)

    def chiamate(self):
        try:
            with open(os.path.join(self.base, "chiamate.txt")) as f:
                return f.read().splitlines()
        except OSError:
            return []


class IPulsanti(Banco):
    def banco(self, **in_piu):
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base)
        self.finto = DockerFinto(base)
        self.in_piu = dict({"docker": self.finto.programma}, **in_piu)
        return self.prepara()

    def premi(self, comando, ingresso=""):
        with contextlib.redirect_stdout(io.StringIO()) as uscita, mock.patch("sys.stdin", io.StringIO(ingresso)):
            r = codice.main([comando, "--impianto", self.file])
        return r, uscita.getvalue()

    def file_del_codice(self):
        with open(os.path.join(self.esce, "login", motore.FILE_CODICE), encoding="utf-8") as f:
            return f.read()

    def test_togli_il_codice_di_un_utente(self):
        self.banco()
        self.finto.risponde('una riga di Authentik\nTAKIT-CODICE {"trovato": true, "nome": "andrea", "tolti": 2}\n')
        r, uscita = self.premi("togli", "andrea\n")
        self.assertEqual(r, 0, uscita)
        self.assertIn("✔ Codici di andrea rimossi (2).", uscita)
        self.assertIn("Al prossimo accesso, se è un amministratore, il login gli fa configurare un nuovo codice", uscita)
        # il nome passa dall'ambiente, non dalla riga del comando; e nel contenitore del login
        self.assertEqual(self.finto.chiamate(), ["exec -e TAKIT_CHI takit-identita-server-1 ak shell -c CHI=andrea GRUPPO="])
        # nessun codice da togliere
        self.finto.risponde('TAKIT-CODICE {"trovato": true, "nome": "mario", "tolti": 0}\n')
        self.assertIn("✔ mario non aveva alcun codice", self.premi("togli", "mario\n")[1])
        # un nome che non c'e', un nome scritto male, un login che non risponde
        self.finto.risponde('TAKIT-CODICE {"trovato": false}\n')
        r, uscita = self.premi("togli", "nessuno\n")
        self.assertEqual(r, 1)
        self.assertIn("ERRORE: nel login non esiste l'utente nessuno.", uscita)
        prima = len(self.finto.chiamate())
        r, uscita = self.premi("togli", "rm -rf /\n")
        self.assertEqual(r, 2)
        self.assertEqual(len(self.finto.chiamate()), prima)        # non arriva nemmeno al login
        os.unlink(os.path.join(self.finto.base, "risposta"))
        r, uscita = self.premi("togli", "andrea\n")
        self.assertEqual(r, 1)
        self.assertIn("ERRORE: il login non risponde.", uscita)

    def test_spegni_e_riaccendi(self):
        self.banco()
        self.assertEqual(self.lancia("prepara")[0], 0)
        self.assertEqual(self.file_del_codice(), motore.blueprint_del_codice(True))
        r, uscita = self.premi("spegni")
        self.assertEqual(r, 0, uscita)
        self.assertIn("✔ Disattivato", uscita)
        with open(self.file) as f:
            self.assertIs(json.load(f)["secondo_fattore"], False)
        self.assertEqual(self.file_del_codice(), motore.blueprint_del_codice(False))
        # e il motore, alla prossima preparazione, non lo riaccende da solo
        self.assertEqual(self.lancia("prepara")[0], 0)
        self.assertEqual(self.file_del_codice(), motore.blueprint_del_codice(False))
        r, uscita = self.premi("riaccendi")
        self.assertEqual(r, 0, uscita)
        self.assertIn("✔ Riattivato", uscita)
        with open(self.file) as f:
            self.assertNotIn("secondo_fattore", json.load(f))
        self.assertEqual(self.file_del_codice(), motore.blueprint_del_codice(True))
        # il limite alle password sbagliate c'e' sempre
        with open(os.path.join(self.esce, "login", motore.FILE_TENTATIVI), encoding="utf-8") as f:
            self.assertEqual(f.read(), motore.blueprint_dei_tentativi())

    def test_il_risultato_dell_installazione_dice_chi_ha_il_codice(self):
        self.banco()
        self.finto.risponde('TAKIT-CODICE {"codice": true, "tentativi": true, "chi": [["akadmin", true], ["andrea", false]]}\n')
        r, uscita = self.premi("racconta")
        self.assertEqual(r, 0)
        self.assertEqual(uscita.splitlines(), [
            "== Codice per gli amministratori",
            "✔ gli amministratori inseriscono, oltre alla password, un codice dal telefono (secondo fattore)",
            "✔ akadmin: ha il codice",
            "! andrea: non ancora. Al prossimo accesso il login lo farà configurare: serve " + codice.APP,
            "✔ dopo 5 password errate per lo stesso nome il login si blocca, per 30 minuti al massimo (non per gli amministratori: li "
            "protegge il codice)"])
        self.assertEqual(self.finto.chiamate(), ["exec -e TAKIT_GRUPPO -e TAKIT_PASSO_CODICE -e TAKIT_PASSO_TENTATIVI "
                                                 "takit-identita-server-1 ak shell -c CHI= GRUPPO=authentik Admins"])
        # il login non ha ancora applicato i file: si aspetta (qui una volta sola), poi si dice
        self.finto.risponde('TAKIT-CODICE {"codice": false, "tentativi": false, "chi": []}\n')
        uscita = self.premi("racconta")[1]
        self.assertIn("! il login non ha ancora applicato il codice per gli amministratori", uscita)
        self.assertIn("! il limite alle password errate non è ancora applicato", uscita)
        # login che non risponde: lo dice, e l'installazione non fallisce
        os.unlink(os.path.join(self.finto.base, "risposta"))
        r, uscita = self.premi("racconta")
        self.assertEqual(r, 0)
        self.assertIn("! il login non ha risposto", uscita)

    def test_spento_lo_dice(self):
        self.banco(secondo_fattore=False)
        self.finto.risponde('TAKIT-CODICE {"codice": true, "tentativi": true, "chi": [["andrea", false]]}\n')
        uscita = self.premi("racconta")[1]
        self.assertIn("! il codice per gli amministratori è disattivato (pulsante \"Riattiva il codice per gli amministratori\"); "
                      "il login non l'ha ancora rimosso, lo farà automaticamente", uscita)
        self.assertIn("! andrea: accede con la sola password", uscita)

    def test_la_scheda_e_l_installazione_lo_usano(self):
        with open(os.path.join(LOGIN, "modulo.json"), encoding="utf-8") as f:
            scheda = json.load(f)
        azioni = {a["id"]: a for a in scheda["azioni"]}
        self.assertEqual(azioni["togli-codice"]["chiede"][0]["tipo"], "utente")
        self.assertIn("conferma", azioni["spegni-codice"])            # tra le azioni delicate
        for pulsante, comando in (("togli-codice", "togli"), ("spegni-codice", "spegni"), ("riaccendi-codice", "riaccendi")):
            with open(os.path.join(LOGIN, azioni[pulsante]["file"]), encoding="utf-8") as f:
                self.assertIn(f'strumenti/codice.py" {comando} --impianto "$TAKIT_IMPIANTO"', f.read())
        with open(os.path.join(LOGIN, "servizi", "dopo.sh"), encoding="utf-8") as f:
            self.assertIn('strumenti/codice.py" racconta --impianto "$TAKIT_IMPIANTO" || true', f.read())


if __name__ == "__main__":
    unittest.main()
