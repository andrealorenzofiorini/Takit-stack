"""Prove del motore: tutto in cartelle temporanee, con un Docker finto. Dove c'e' Docker Compose vero,
gli si fa anche leggere il progetto dello stack vero (senza accendere nulla)."""
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402

COMPOSE = "services:\n  {nome}:\n    image: docker.io/library/busybox:1\n    environment:\n      X: ${{{segreto}:?}}\n"


def compose_vero():
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "compose", "version"], capture_output=True).returncode == 0


class Motore(unittest.TestCase):
    def prepara(self, dominio="esempio.org", grezzi_in_piu=None):
        def m(mid, **cambi):
            return finto.modulo(mid, formato=3, **cambi)
        moduli = {
            "ingresso": m("ingresso", offre=["https"], servizi={"file": "servizi/compose.yaml"}, segreti=["INGRESSO_UNO"],
                          indirizzi=[{"tipo": "porta", "valore": 443, "accesso": "pubblico"}]),
            "identita": m("identita", richiede=["ingresso"], usa=["https"], segreti=["IDENTITA_UNO", "IDENTITA_DATO"],
                          segreti_forniti=["IDENTITA_DATO"], servizi={"file": "servizi/compose.yaml", "accesso_protetto": 9000},
                          indirizzi=[{"tipo": "sottodominio", "valore": "accedi", "accesso": "pubblico", "porta_locale": 9000}]),
            "pannello": m("pannello", richiede=["identita"], usa=["https"], origine={"progetto": "takit-stack", "indirizzo": "",
                          "licenza": "GPL-3.0", "uso": "interno"},
                          indirizzi=[{"tipo": "sottodominio", "valore": "admin", "accesso": "login-amministratori", "porta_locale": 19391}]),
            "dopo": m("dopo", richiede=["identita"], usa=["https"],
                      indirizzi=[{"tipo": "sottodominio", "valore": "dopo", "accesso": "login"}]),
        }
        grezzi = {"moduli/ingresso/servizi/compose.yaml": COMPOSE.format(nome="ingresso", segreto="INGRESSO_UNO"),
                  "moduli/identita/servizi/compose.yaml": COMPOSE.format(nome="identita", segreto="IDENTITA_UNO")}
        grezzi.update(grezzi_in_piu or {})
        # il profilo li elenca alla rovescia: l'ordine giusto deve trovarlo il motore
        stack = {"moduli": moduli, "profili": {"centrale": finto.profilo("centrale", ["dopo", "pannello", "identita", "ingresso"])}}
        self.radice = finto.scrivi_repository(self, stack, grezzi=grezzi)
        base = finto.cartella_temporanea(self)
        self.esce = os.path.join(base, "motore")
        self.file = os.path.join(base, "impianto.json")
        with open(self.file, "w") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": dominio, "radice": self.radice,
                       "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
                       "dati": os.path.join(base, "dati")}, f)
        self.imp = lib.leggi_impianto(self.file)
        return self.imp

    def lancia(self, *argomenti):
        testo = io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = motore.main(list(argomenti) + ["--impianto", self.file, "--esce", self.esce])
        return codice, testo.getvalue()

    def test_prepara_scrive_tutto_e_non_accende_nulla(self):
        self.prepara()
        codice, testo = self.lancia("prepara")
        self.assertEqual(codice, 0, testo)
        for nome in ("Caddyfile", "ambiente.env", "comando.json", "systemd/takit-console.service",
                     "systemd/takit-salute.timer", "systemd/takit-copie.timer"):
            self.assertTrue(os.path.isfile(os.path.join(self.esce, nome)), nome)
        self.assertIn("si accendono, in ordine: Ingresso, Identita", testo)
        self.assertIn("! Dopo: la scheda non ha ancora i suoi servizi", testo)
        self.assertNotIn("Pannello: la scheda non ha ancora", testo)

    def test_i_file_dei_servizi_vanno_nell_ordine_delle_dipendenze(self):
        self.prepara()
        self.lancia("prepara")
        with open(os.path.join(self.esce, "comando.json")) as f:
            comando = json.load(f)
        file = [comando[i + 1] for i, x in enumerate(comando) if x == "-f"]
        self.assertEqual([os.path.relpath(x, self.radice) for x in file],
                         ["moduli/ingresso/servizi/compose.yaml", "moduli/identita/servizi/compose.yaml"])
        self.assertEqual(comando[:4], ["docker", "compose", "--project-name", "takit"])

    def test_i_segreti_si_creano_una_volta_sola(self):
        imp = self.prepara()
        codice, testo = self.lancia("prepara")
        primi = lib.leggi_segreti(imp)
        self.assertEqual(sorted(primi), ["IDENTITA_UNO", "INGRESSO_UNO"])
        self.assertTrue(all(len(v) >= 40 for v in primi.values()))
        self.assertEqual(stat.S_IMODE(os.stat(imp.segreti).st_mode), 0o600)
        self.assertIn("segreto da scrivere a mano", testo)
        self.assertIn("IDENTITA_DATO", testo)
        for valore in primi.values():
            self.assertNotIn(valore, testo, "un segreto e' finito sullo schermo")
        with open(imp.segreti, "a") as f:
            f.write("IDENTITA_DATO=dato-dall-amministratore\n")
        codice, testo = self.lancia("prepara")
        dopo = lib.leggi_segreti(imp)
        self.assertEqual({k: dopo[k] for k in primi}, primi, "un segreto gia' presente e' stato cambiato")
        self.assertEqual(dopo["IDENTITA_DATO"], "dato-dall-amministratore")
        self.assertNotIn("da scrivere a mano", testo)

    def test_l_ingresso_protegge_le_pagine_con_il_login(self):
        self.prepara()
        self.lancia("prepara")
        with open(os.path.join(self.esce, "Caddyfile")) as f:
            testo = f.read()
        self.assertIn("accedi.esempio.org {\n\treverse_proxy 127.0.0.1:9000\n}", testo)
        blocco = testo.split("admin.esempio.org {")[1].split("\n}\n")[0]
        togli, chiedi, manda = (blocco.index(x) for x in ("request_header -X-Authentik-Username",
                                                           "forward_auth http://127.0.0.1:9000", "reverse_proxy 127.0.0.1:19391"))
        self.assertLess(togli, chiedi, "prima va tolto quello che manda il browser")
        self.assertLess(chiedi, manda, "prima si chiede al login, poi si passa")
        self.assertIn("\troute {", blocco)
        self.assertNotIn("dopo.esempio.org", testo)       # non dice a quale porta mandare: non si pubblica

    def test_senza_un_modulo_che_fa_il_login_le_pagine_protette_non_si_pubblicano(self):
        imp = self.prepara()
        s = lib.carica_stack(imp)
        del s.moduli["identita"]["servizi"]["accesso_protetto"]
        testo, note = motore.caddyfile(s, imp)
        self.assertNotIn("admin.esempio.org", testo)
        self.assertTrue([n for n in note if "nessun modulo acceso lo offre" in n])

    def test_a_secco_dice_e_non_fa(self):
        self.prepara()
        codice, testo = self.lancia("accendi", "--a-secco")
        self.assertEqual(codice, 0)
        self.assertIn("(a secco) docker compose --project-name takit", testo)
        self.assertIn("up -d --remove-orphans", testo)

    def test_accendi_e_spegni_chiamano_docker_con_il_progetto_intero(self):
        self.prepara()
        finti = finto.cartella_temporanea(self)
        registro = os.path.join(finti, "chiamate.txt")
        with open(os.path.join(finti, "docker"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {registro}\n')
        os.chmod(os.path.join(finti, "docker"), 0o755)
        vecchio = os.environ["PATH"]
        os.environ["PATH"] = finti + os.pathsep + vecchio
        self.addCleanup(os.environ.__setitem__, "PATH", vecchio)
        self.assertEqual(self.lancia("accendi")[0], 0)
        self.assertEqual(self.lancia("spegni")[0], 0)
        with open(registro) as f:
            chiamate = f.read().strip().split("\n")
        self.assertEqual(len(chiamate), 2)
        self.assertTrue(chiamate[0].endswith("up -d --remove-orphans") and chiamate[1].endswith(" down"))
        self.assertIn("moduli/identita/servizi/compose.yaml", chiamate[0])

    def test_quando_non_si_puo_preparare_lo_dice(self):
        self.prepara(dominio="")
        self.assertEqual(self.lancia("prepara")[0], 2)
        self.prepara()
        os.unlink(os.path.join(self.radice, "moduli", "identita", "servizi", "compose.yaml"))
        codice, testo = self.lancia("accendi", "--a-secco")
        self.assertEqual(codice, 2)
        self.assertNotIn("(a secco)", testo)

    def test_nei_servizi_di_sistema_non_ci_sono_segreti(self):
        imp = self.prepara()
        self.lancia("prepara")
        segreti = lib.leggi_segreti(imp)
        for nome, testo in motore.unita_di_sistema(imp).items():
            self.assertIn("takit", testo)
            for valore in segreti.values():
                self.assertNotIn(valore, testo, nome)
        self.assertIn(f"servi --impianto {self.file}", motore.unita_di_sistema(imp)["takit-console.service"])
        self.assertIn("User=takit-console", motore.unita_di_sistema(imp)["takit-console.service"])
        self.assertNotIn("User=", motore.unita_di_sistema(imp)["takit-console-lavori.service"])

    @unittest.skipUnless(compose_vero(), "Docker Compose non c'e': prova saltata")
    def test_docker_compose_legge_il_progetto_dello_stack_vero(self):
        self.prepara()
        with open(self.file) as f:
            d = json.load(f)
        d["radice"] = RADICE
        with open(self.file, "w") as f:
            json.dump(d, f)
        codice, testo = self.lancia("prepara")
        self.assertEqual(codice, 0, testo)
        with open(os.path.join(self.esce, "comando.json")) as f:
            comando = json.load(f)
        r = subprocess.run(comando + ["config", "--services"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(r.stdout.split()), ["identita-db", "identita-server", "identita-worker", "ingresso"])


if __name__ == "__main__":
    unittest.main()
