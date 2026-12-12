"""Il collegamento per chi non ha un account, nella pagina del login (alfa.43).

Dal formato 16 una pagina dietro al login dice qual e' il suo percorso dove si chiede un account ("registrazione");
il motore scrive per Authentik un file a parte, che mette quel collegamento sotto il campo del nome."""
import json
import os
import sys
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402
from prova_motore import COMPOSE, Banco  # noqa: E402

APERTI = ["/chiedi*", "/public/*"]


def richieste(formato=16, **cambi):
    """Un modulo come il portale: una pagina dietro al login, con il percorso dove si chiede un account."""
    indirizzo = dict({"tipo": "sottodominio", "valore": "takportal", "accesso": "login", "porta_locale": 19330,
                      "aperti": APERTI, "registrazione": "/chiedi"}, **cambi)
    return finto.modulo("portale", formato=formato, stato="pronto", nome="Richieste", richiede=["identita"], usa=["https"],
                        servizi={"file": "servizi/compose.yaml"}, indirizzi=[indirizzo])


class Schede(unittest.TestCase):
    def errori(self, *moduli):
        nomi = [m["id"] for m in moduli]
        stack = {"moduli": {m["id"]: m for m in moduli}, "profili": {"centrale": finto.profilo("centrale", nomi)}}
        grezzi = {f"moduli/{n}/servizi/compose.yaml": "services: {}\n" for n in nomi}
        return controlla.carica(finto.scrivi_repository(self, stack, grezzi=grezzi)).errori

    def solo(self, **cambi):
        m = richieste(**cambi)
        m["richiede"], m["usa"] = [], []
        return m

    def test_il_formato_16_ha_la_pagina_dove_si_chiede_un_account(self):
        self.assertEqual((controlla.FORMATO, controlla.FORMATI[-1]), (18, 18))
        self.assertEqual(self.errori(self.solo()), [])
        for cambi in ({"formato": 15}, {"registrazione": "/altrove"}, {"registrazione": "chiedi"}, {"registrazione": "/chiedi*"},
                      {"registrazione": True}, {"accesso": "login-amministratori"}, {"aperti": None}):
            m = self.solo(**cambi)
            if cambi.get("aperti", 1) is None:
                del m["indirizzi"][0]["aperti"]
            errori = self.errori(m)
            self.assertTrue(any("'registrazione' (dal formato 16)" in e for e in errori), (cambi, errori))
        # un percorso preciso tra gli aperti va bene come uno coperto da un asterisco
        self.assertEqual(self.errori(self.solo(aperti=["/chiedi"])), [])

    def test_in_un_profilo_la_puo_avere_una_pagina_sola(self):
        altro = self.solo()
        altro["id"] = "altro"
        altro["indirizzi"][0]["valore"] = "altro"
        errori = self.errori(self.solo(), altro)
        self.assertTrue(any("'registrazione' la possono avere una pagina sola" in e and "altro, portale" in e for e in errori), errori)

    def test_nelle_schede_vere_e_la_richiesta_di_accesso_del_portale(self):
        s = controlla.carica(RADICE)
        self.assertEqual(s.errori, [])
        chi = {mid: [i["registrazione"] for i in m["indirizzi"] if "registrazione" in i] for mid, m in s.moduli.items()}
        self.assertEqual({k: v for k, v in chi.items() if v}, {"portale": ["/request-access"]})


class NelLogin(Banco):
    def banco(self):
        self.docker_finto()
        imp = self.prepara(moduli_in_piu={"portale": richieste()},
                           grezzi_in_piu={"moduli/portale/servizi/compose.yaml": COMPOSE.format(nome="portale", segreto="IDENTITA_UNO")})
        os.makedirs(os.path.dirname(imp.segreti), exist_ok=True)
        with open(imp.segreti, "w") as f:
            f.write("IDENTITA_DATO=dato-dall-amministratore\n")
        return imp

    def registrazione(self):
        with open(os.path.join(self.esce, "login", motore.FILE_REGISTRAZIONE), encoding="utf-8") as f:
            return f.read()

    def test_con_il_modulo_installato_il_login_manda_alla_sua_pagina(self):
        imp = self.banco()
        s = lib.carica_stack(imp)
        self.assertEqual(s.errori, [])
        self.assertEqual(motore.pagina_di_registrazione(s, imp),
                         {"nome": "Richieste", "indirizzo": "https://takportal.esempio.org/chiedi"})
        self.assertEqual(self.lancia("prepara")[0], 0)
        testo = self.registrazione()
        self.assertIn("slug: takit-registrazione", testo)
        self.assertIn("designation: enrollment\n      authentication: none", testo)
        self.assertIn('mode: static\n      target_static: "https://takportal.esempio.org/chiedi"', testo)
        # Del passo di identificazione di Authentik cambia il collegamento. I campi vanno scritti lo stesso, uguali a
        # quelli di fabbrica: senza, Authentik rifiuta il file ("When no user fields are selected, at least one source
        # must be selected": il suo controllo guarda solo le voci ricevute). Successo sul laboratorio con la alfa.43.
        passo = testo[testo.index("model: authentik_stages_identification.identificationstage"):]
        self.assertEqual(passo.split("attrs:\n")[1],
                         "      user_fields:\n        - email\n        - username\n      enrollment_flow: !KeyOf registrazione\n")
        self.assertIn("name: default-authentication-identification", passo)
        self.assertNotIn("state: absent", testo)
        # sta in un file suo: le pagine protette non ne sanno niente
        with open(os.path.join(self.esce, "login", motore.FILE_LOGIN), encoding="utf-8") as f:
            self.assertNotIn("registrazione", f.read())
        self.assertEqual(os.stat(os.path.join(self.esce, "login", motore.FILE_REGISTRAZIONE)).st_mode & 0o777, 0o644)

    def test_senza_il_modulo_il_collegamento_si_toglie(self):
        imp = self.banco()
        s = lib.carica_stack(imp)
        solo = {"ingresso", "identita", "pannello"}                  # il modulo delle richieste qui non e' installato
        self.assertIsNone(motore.pagina_di_registrazione(s, imp, solo))
        motore.scrivi_il_login(s, imp, self.esce, solo)
        testo = self.registrazione()
        self.assertEqual(testo.count("state: absent"), 2)
        self.assertIn("model: authentik_flows.flow\n    state: absent\n    identifiers:\n      slug: takit-registrazione", testo)
        self.assertNotIn("model: authentik_stages_identification", testo)      # tolto il flusso, il campo si svuota da solo
        self.assertNotIn("target_static", testo)

    def test_segue_il_nome_scelto_per_la_pagina(self):
        imp = self.banco()
        with open(self.file) as f:
            d = json.load(f)
        d["nomi"] = {"portale/takportal": "accessi"}
        with open(self.file, "w") as f:
            json.dump(d, f)
        imp = lib.leggi_impianto(self.file)
        self.assertEqual(motore.pagina_di_registrazione(lib.carica_stack(imp), imp)["indirizzo"],
                         "https://accessi.esempio.org/chiedi")

    def test_un_aggiornamento_dello_stack_riscrive_i_file_del_login_e_non_l_ingresso(self):
        imp = self.banco()
        for mid in ("ingresso", "identita", "portale"):
            codice, uscita = self.fai(mid, "installa")
            self.assertEqual(codice, 0, (mid, uscita))
        ingresso = os.path.join(self.esce, "Caddyfile")
        os.remove(os.path.join(self.esce, "login", motore.FILE_REGISTRAZIONE))      # come su un server di prima
        with open(ingresso, "a") as f:
            f.write("# segno\n")
        prima = len(self.chiamate())
        codice, uscita = self.lancia("sistema")
        self.assertEqual(codice, 0, uscita)
        self.assertIn("file per il login riscritti", uscita)
        self.assertIn('target_static: "https://takportal.esempio.org/chiedi"', self.registrazione())
        with open(ingresso) as f:
            self.assertTrue(f.read().endswith("# segno\n"))                         # l'ingresso non si tocca
        self.assertEqual(len(self.chiamate()), prima)                               # e non riparte niente

    def test_se_i_file_del_login_non_si_possono_scrivere_l_aggiornamento_va_avanti(self):
        self.banco()
        for mid in ("ingresso", "identita", "portale"):
            self.assertEqual(self.fai(mid, "installa")[0], 0, mid)
        with mock.patch.object(motore, "scrivi_il_login", side_effect=PermissionError(13, "Permesso negato")):
            codice, uscita = self.lancia("sistema")
        self.assertEqual(codice, 0, uscita)
        self.assertIn("! file per il login non riscritti: Permesso negato", uscita)

    def test_su_un_server_senza_login_il_sistema_non_scrive_niente_per_il_login(self):
        self.banco()
        codice, uscita = self.lancia("sistema")
        self.assertEqual(codice, 0, uscita)
        self.assertNotIn("file per il login", uscita)
        self.assertFalse(os.path.exists(os.path.join(self.esce, "login", motore.FILE_REGISTRAZIONE)))


if __name__ == "__main__":
    unittest.main()
