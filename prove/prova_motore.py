"""Prove del motore: tutto in cartelle temporanee, con un Docker finto. Dove c'e' Docker Compose vero,
gli si fa anche leggere il progetto dello stack vero (senza accendere nulla)."""
import contextlib
import io
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import aggiornamenti  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402

COMPOSE = "services:\n  {nome}:\n    image: docker.io/library/busybox:1\n    environment:\n      X: ${{{segreto}:?}}\n"


def compose_vero():
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "compose", "version"], capture_output=True).returncode == 0


class Banco(unittest.TestCase):
    def prepara(self, dominio="esempio.org", grezzi_in_piu=None, moduli_in_piu=None, aggiuntivi=None):
        def m(mid, **cambi):
            return finto.modulo(mid, formato=3, stato="pronto", **cambi)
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
        moduli.update(moduli_in_piu or {})
        # il profilo li elenca alla rovescia: l'ordine giusto deve trovarlo il motore
        in_piu = {"aggiuntivi": aggiuntivi} if aggiuntivi is not None else {}
        stack = {"moduli": moduli, "profili": {"centrale": finto.profilo(
            "centrale", list(moduli_in_piu or {}) + ["dopo", "pannello", "identita", "ingresso"], **in_piu)}}
        self.radice = finto.scrivi_repository(self, stack, grezzi=grezzi)
        base = finto.cartella_temporanea(self)
        self.esce = os.path.join(base, "motore")
        self.file = os.path.join(base, "impianto.json")
        with open(self.file, "w") as f:
            d = {"formato": 1, "profilo": "centrale", "dominio": dominio, "radice": self.radice,
                 "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
                 "dati": os.path.join(base, "dati"), "motore": self.esce}
            d.update(getattr(self, "in_piu", {}))
            json.dump(d, f)
        self.imp = lib.leggi_impianto(self.file)
        return self.imp

    def lancia(self, *argomenti):
        testo = io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = motore.main(list(argomenti) + ["--impianto", self.file, "--esce", self.esce])
        return codice, testo.getvalue()

    def docker_finto(self):
        """Un Docker che scrive in un file che cosa gli viene chiesto; con il file "guasto" risponde con un errore."""
        finti = finto.cartella_temporanea(self)
        self.registro, self.guasto = os.path.join(finti, "chiamate.txt"), os.path.join(finti, "guasto")
        with open(os.path.join(finti, "docker"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {self.registro}\n[ -f {self.guasto} ] && exit 1\n'
                    f'case "$*" in *"ps -a -q"*) [ -f {self.guasto}-contenitori ] && echo abc123; exit 0 ;; esac\n'
                    'echo riga del registro\nexit 0\n')
        os.chmod(os.path.join(finti, "docker"), 0o755)
        self.in_piu = {"docker": os.path.join(finti, "docker")}

    def fai(self, mid, che_cosa):
        return self.lancia("modulo", "--modulo", mid, "--fai", che_cosa)

    def chiamate(self):
        """Quello che e' stato chiesto a Docker, senza la domanda sui nomi dei contenitori che chi lavora fa a ogni stato."""
        try:
            with open(self.registro) as f:
                righe = [r for r in f.read().strip().split("\n") if not r.startswith("ps --no-trunc")]
        except OSError:
            return []
        # Nessun "docker compose" senza un file: senza "-f" lavorerebbe su tutti i contenitori del progetto.
        for r in righe:
            if r.startswith("compose "):
                self.assertIn(" -f ", r, "un comando di Docker Compose senza il suo file tocca tutti i moduli")
        return righe


class Motore(Banco):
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

    def test_la_chiave_con_cui_firma_un_programma_e_lunga_abbastanza(self):
        """(10/12/2026) Authentik (Django) a ogni avvio scrive un avviso di sicurezza se la sua chiave segreta ha meno di
        50 caratteri: quella dello stack ne aveva 48. Le chiavi nuove ne hanno 64; gli altri segreti restano come prima."""
        self.assertEqual(len(motore.segreto_nuovo("IDENTITA_CHIAVE_SEGRETA")), 64)
        self.assertEqual(len(motore.segreto_nuovo("IDENTITA_DB_PASSWORD")), 48)
        self.assertNotEqual(motore.segreto_nuovo("X_CHIAVE_SEGRETA"), motore.segreto_nuovo("X_CHIAVE_SEGRETA"))
        # la scheda del login la chiama proprio cosi'
        with open(os.path.join(RADICE, "moduli", "identita", "modulo.json"), encoding="utf-8") as f:
            self.assertIn("IDENTITA_CHIAVE_SEGRETA", json.load(f)["segreti"])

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
        # si tolgono anche i nomi di riserva con cui una pagina puo' cercare chi e' entrato, e il gettone dell'accesso
        for nome in ("X-Authentik-Groups", "X-Authentik-Uid", "X-Authentik-Jwt", "X-Authentik-User-Pk", "X-Authentik-User-Id",
                     "X-Authentik-Userid", "X-Authentik-Display-Name"):
            self.assertIn(f"\t\trequest_header -{nome}\n", blocco)
        self.assertIn("copy_headers X-Authentik-Username X-Authentik-Groups X-Authentik-Email X-Authentik-Name X-Authentik-Uid "
                      "X-Authentik-Jwt\n", blocco)
        self.assertNotIn("dopo.esempio.org", testo)       # non dice a quale porta mandare: non si pubblica

    def test_una_pagina_dietro_al_login_puo_lasciare_aperti_alcuni_percorsi(self):
        self.prepara()
        cartella = os.path.join(self.radice, "moduli", "dopo")
        with open(os.path.join(cartella, "modulo.json")) as f:
            scheda = json.load(f)
        scheda.update(formato=5, indirizzi=[{"tipo": "sottodominio", "valore": "portale", "accesso": "login", "porta_locale": 3000,
                                             "aperti": ["/richiesta*", "/pubblico/*", "/stile.css"]}])
        with open(os.path.join(cartella, "modulo.json"), "w") as f:
            json.dump(scheda, f)
        codice, uscita = self.lancia("prepara")
        self.assertEqual(codice, 0, uscita)
        with open(os.path.join(self.esce, "Caddyfile")) as f:
            testo = f.read()
        blocco = testo.split("portale.esempio.org {")[1].split("\n}\n")[0]
        self.assertIn("\t@aperti path /richiesta* /pubblico/* /stile.css\n\troute {", blocco)
        togli, aperti, chiedi, manda = (blocco.index(x) for x in (
            "request_header -X-Authentik-Username", "\t\thandle @aperti {\n\t\t\treverse_proxy 127.0.0.1:3000\n\t\t}",
            "forward_auth http://127.0.0.1:9000", "\t\treverse_proxy 127.0.0.1:3000\n\t}"))
        # anche a chi passa senza login si toglie quello che dice chi e' entrato: non puo' fingersi qualcuno
        self.assertLess(togli, aperti)
        self.assertLess(aperti, chiedi, "i percorsi aperti passano prima che si chieda al login")
        self.assertLess(chiedi, manda)
        # le altre pagine dietro al login non cambiano
        self.assertNotIn("@aperti", testo.split("admin.esempio.org {")[1].split("\n}\n")[0])
        # per il login resta una pagina protetta come le altre, aperta a tutti quelli che sono entrati
        with open(os.path.join(self.esce, "login", "takit-pagine-protette.yaml")) as f:
            self.assertIn("https://portale.esempio.org", f.read())

    def con_il_certificato_pubblico(self):
        """Il modulo "dopo" risponde da solo sulle sue porte, ma chiede all'ingresso un certificato pubblico per il suo nome."""
        cartella = os.path.join(self.radice, "moduli", "dopo")
        with open(os.path.join(cartella, "modulo.json")) as f:
            scheda = json.load(f)
        scheda.update(formato=4, indirizzi=[{"tipo": "sottodominio", "valore": "server", "accesso": "certificato",
                                             "certificato_pubblico": True}])
        with open(os.path.join(cartella, "modulo.json"), "w") as f:
            json.dump(scheda, f)

    def test_l_ingresso_ottiene_il_certificato_pubblico_per_chi_risponde_da_solo(self):
        self.prepara()
        self.con_il_certificato_pubblico()
        codice, uscita = self.lancia("prepara")
        self.assertEqual(codice, 0, uscita)
        with open(os.path.join(self.esce, "Caddyfile")) as f:
            testo = f.read()
        # un blocco con il nome basta perche' l'ingresso chieda e rinnovi il certificato; non manda niente a nessuna porta
        self.assertIn('server.esempio.org {\n\trespond "takit: questo nome serve a dopo, che risponde sulle sue porte. '
                      'Qui non c\'e\' una pagina." 200\n}', testo)
        blocco = testo.split("server.esempio.org {")[1].split("\n}\n")[0]
        self.assertNotIn("reverse_proxy", blocco)
        self.assertNotIn("forward_auth", blocco)
        self.assertNotIn("server.esempio.org", uscita)           # non e' una pagina rimasta senza porta: niente avviso
        with open(os.path.join(self.esce, "login", "takit-pagine-protette.yaml")) as f:
            self.assertNotIn("server.esempio.org", f.read())      # e non e' una pagina protetta dal login

    def test_il_login_riceve_l_elenco_delle_pagine_che_protegge(self):
        imp = self.prepara()
        self.lancia("prepara")
        percorso = os.path.join(self.esce, "login", "takit-pagine-protette.yaml")
        with open(percorso) as f:
            testo = f.read()
        # la pagina dell'ingresso e quella del login dicono la stessa cosa: una pagina protetta, admin
        self.assertEqual(testo.count("model: authentik_providers_proxy.proxyprovider"), 1)
        for pezzo in ('name: "takit-pannello-admin"', "mode: forward_single", 'external_host: "https://admin.esempio.org"',
                      "authorization_flow: !Find [authentik_flows.flow, [slug, default-provider-authorization-implicit-consent]]",
                      "invalidation_flow: !Find [authentik_flows.flow, [slug, default-provider-invalidation-flow]]",
                      'slug: "takit-pannello-admin"', "provider: !KeyOf fornitore-takit-pannello-admin",
                      # solo gli amministratori: l'applicazione e' legata al loro gruppo
                      "target: !KeyOf applicazione-takit-pannello-admin",
                      'group: !Find [authentik_core.group, [name, "authentik Admins"]]',
                      # l'avamposto a cui l'ingresso fa la domanda riceve la pagina, e sa dov'e' il login
                      'name: "authentik Embedded Outpost"', "type: proxy",
                      "      providers:\n        - !KeyOf fornitore-takit-pannello-admin\n",
                      'authentik_host: "https://accedi.esempio.org/"'):
            self.assertIn(pezzo, testo)
        self.assertNotIn("dopo.esempio.org", testo)       # non pubblicata dall'ingresso, quindi nemmeno qui
        # prima di tutto chiede ad Authentik di aver creato i suoi flussi e il gruppo degli amministratori
        self.assertLess(testo.index("path: system/bootstrap.yaml"), testo.index("authentik_providers_proxy"))
        self.assertEqual(os.stat(percorso).st_mode & 0o777, 0o644)
        self.assertEqual(os.stat(os.path.dirname(percorso)).st_mode & 0o777, 0o755)
        self.assertEqual(motore.pagine_protette(lib.carica_stack(imp), imp),
                         [{"sigla": "takit-pannello-admin", "nome": "Pannello", "modulo": "pannello", "indirizzo": "https://admin.esempio.org",
                           "solo_amministratori": True}])

    def test_il_file_per_il_login_si_riscrive_sul_posto_e_solo_se_cambia(self):
        self.prepara()
        self.lancia("prepara")
        percorso = os.path.join(self.esce, "login", "takit-pagine-protette.yaml")
        prima = os.stat(percorso)
        os.utime(percorso, (1, 1))
        self.lancia("prepara")
        self.assertEqual(os.stat(percorso).st_mtime, 1, "se non cambia non va toccato: Authentik lo riapplicherebbe")
        with open(percorso, "a") as f:
            f.write("# cambiato a mano\n")
        self.lancia("prepara")
        dopo = os.stat(percorso)
        self.assertEqual(dopo.st_ino, prima.st_ino, "va riscritto sul posto: Authentik si accorge solo dei file modificati")
        with open(percorso) as f:
            self.assertNotIn("cambiato a mano", f.read())

    def test_una_pagina_per_tutti_quelli_che_sono_entrati_non_ha_il_legame_con_gli_amministratori(self):
        pagine = [{"sigla": "takit-a-uno", "nome": "Uno (di prova)", "indirizzo": "https://uno.esempio.org", "solo_amministratori": False},
                  {"sigla": "takit-b-due", "nome": "Due", "indirizzo": "https://due.esempio.org", "solo_amministratori": True}]
        testo = motore.blueprint_del_login(pagine, "https://accedi.esempio.org")
        self.assertEqual(testo.count("authentik_policies.policybinding"), 1)
        self.assertIn("target: !KeyOf applicazione-takit-b-due", testo)
        self.assertIn('name: "Uno (di prova)"', testo)
        self.assertIn("        - !KeyOf fornitore-takit-a-uno\n        - !KeyOf fornitore-takit-b-due\n", testo)
        self.assertIn("providers: []", motore.blueprint_del_login([], "https://accedi.esempio.org"))
        for riga in testo.split("\n"):
            self.assertFalse("\t" in riga)

    def test_senza_un_modulo_che_fa_il_login_non_si_scrive_niente_per_lui(self):
        imp = self.prepara()
        s = lib.carica_stack(imp)
        del s.moduli["identita"]["servizi"]["accesso_protetto"]
        self.assertEqual(motore.scrivi_il_login(s, imp, self.esce), 0)
        self.assertFalse(os.path.exists(os.path.join(self.esce, "login", "takit-pagine-protette.yaml")))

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
        self.assertEqual(sorted(r.stdout.split()), ["flussi", "hub-icaro-api", "hub-icaro-db", "hub-icaro-lavoratore", "hub-icaro-pagine",
                                                   "identita-db", "identita-ldap", "identita-server", "identita-worker", "ingresso",
                                                   "nucleo-tak-db", "nucleo-tak-server", "portale-db", "portale-lavoratore", "portale-web",
                                                   "revisione", "video", "voce", "voce-accessi"])
        # il TAK Server risponde anche dentro lo stack al suo nome pubblico: e' cosi' che lo chiama il portale
        r = subprocess.run(comando + ["config"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("- takserver.esempio.org", r.stdout)
        self.assertIn("image: takit/tak-portal:" + motore.aggiornamenti.installata(
            self.imp, "portale", lib.carica_stack(lib.leggi_impianto(self.file)).moduli["portale"]), r.stdout)
        # ogni contenitore ha un limite ai suoi registri, cosi' come lo capisce Docker Compose
        r = subprocess.run(comando + ["config", "--format", "json"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        for nome, servizio in json.loads(r.stdout)["services"].items():
            self.assertEqual(servizio.get("logging"), {"driver": "json-file", "options": {"max-file": "3", "max-size": "20m"}}, nome)

    def test_nessun_contenitore_puo_riempire_il_disco_con_i_suoi_registri(self):
        """Senza un limite Docker tiene i registri per sempre. L'elenco del login scrive una riga per ogni domanda del TAK Server."""
        import glob
        file = sorted(glob.glob(os.path.join(RADICE, "moduli", "*", "servizi", "compose.yaml")))
        self.assertGreaterEqual(len(file), 4)
        for percorso in file:
            with open(percorso, encoding="utf-8") as f:
                righe = f.read().split("\n")
            self.assertIn("x-registro: &registro", righe, percorso)
            inizio = righe.index("services:")
            fine = next((i for i in range(inizio + 1, len(righe)) if re.match(r"^[a-z]", righe[i])), len(righe))    # la voce dopo, se c'e'
            servizi = [i for i in range(inizio + 1, fine) if re.match(r"^  [a-z][a-z0-9-]*:\s*$", righe[i])]
            self.assertTrue(servizi, percorso)
            for i in servizi:
                self.assertEqual(righe[i + 1], "    logging: *registro", f"{percorso}: {righe[i].strip()}")


class UnModulo(Banco):
    """Installare, spegnere, riavviare un modulo alla volta, dalla console, con un Docker finto."""

    def setUp(self):
        self.docker_finto()
        self.prepara()
        os.makedirs(self.imp.lavoro)

    def dai_il_segreto(self):
        with open(self.imp.segreti, "a") as f:
            f.write("IDENTITA_DATO=dato-dall-amministratore\n")

    def test_un_modulo_non_si_installa_prima_di_quelli_da_cui_dipende(self):
        codice, testo = self.fai("identita", "installa")
        self.assertEqual(codice, 2)
        self.assertIn("prima vanno installati: Ingresso", testo)
        self.assertEqual(self.chiamate(), [])
        self.assertEqual(lib.leggi_installati(self.imp), {})

    def test_si_installa_un_modulo_alla_volta(self):
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 0, testo)
        self.assertEqual(len(self.chiamate()), 1)
        self.assertIn("moduli/ingresso/servizi/compose.yaml up -d", self.chiamate()[0])
        self.assertNotIn("identita", self.chiamate()[0])
        self.assertEqual(list(lib.leggi_installati(self.imp)), ["ingresso"])
        with open(os.path.join(self.esce, "Caddyfile")) as f:
            pubblicati = f.read()
        self.assertIn('\nesempio.org {\n\trespond "takit: ingresso acceso" 200\n}', pubblicati)   # la 443 risponde da subito
        self.assertNotIn("accedi.esempio.org", pubblicati)     # il login non c'e' ancora
        self.assertNotIn("admin.esempio.org", pubblicati)      # e senza login la pagina protetta non si pubblica

    def test_i_segreti_che_deve_dare_l_amministratore_fermano_l_installazione(self):
        self.fai("ingresso", "installa")
        codice, testo = self.fai("identita", "installa")
        self.assertEqual(codice, 2)
        self.assertIn("IDENTITA_DATO", testo)
        self.dai_il_segreto()
        codice, testo = self.fai("identita", "installa")
        self.assertEqual(codice, 0, testo)
        with open(os.path.join(self.esce, "Caddyfile")) as f:
            pubblicati = f.read()
        self.assertIn("accedi.esempio.org", pubblicati)
        self.assertIn("forward_auth http://127.0.0.1:9000", pubblicati.split("admin.esempio.org {")[1])
        self.assertTrue(self.chiamate()[-1].endswith("moduli/ingresso/servizi/compose.yaml restart"), "l'ingresso deve rileggere gli indirizzi")

    def test_spegnere_riavviare_e_leggere_il_registro(self):
        self.assertEqual(self.fai("ingresso", "spegni")[0], 2)          # non e' installato
        self.fai("ingresso", "installa")
        codice, testo = self.fai("ingresso", "registro")
        self.assertEqual(codice, 0)
        self.assertTrue(self.chiamate()[-1].endswith("logs --tail 80 --no-color"))
        self.assertEqual(self.fai("ingresso", "spegni")[0], 0)
        self.assertTrue(self.chiamate()[-1].endswith(" stop"))
        self.assertFalse(lib.leggi_installati(self.imp)["ingresso"]["acceso"])
        self.assertEqual(self.fai("ingresso", "riavvia")[0], 0)
        self.assertTrue(self.chiamate()[-1].endswith(" restart"))
        self.assertTrue(lib.leggi_installati(self.imp)["ingresso"]["acceso"])

    def con_una_porta(self, aperta):
        """L'ingresso con un controllo vero su una porta di questa macchina: aperta e tenuta, oppure chiusa."""
        k = socket.socket()
        k.bind(("127.0.0.1", 0))
        porta = k.getsockname()[1]
        if aperta:
            k.listen(8)
            self.addCleanup(k.close)
        else:
            k.close()
        scheda = os.path.join(self.radice, "moduli", "ingresso", "modulo.json")
        with open(scheda) as f:
            m = json.load(f)
        m["controllo"] = {"tipo": "tcp", "porta": porta, "bersaglio": "la porta di prova"}
        with open(scheda, "w") as f:
            json.dump(m, f)
        self.fai("ingresso", "installa")

    def test_riavviato_vuol_dire_riavviato_e_che_risponde(self):
        # Laboratorio, 27/11/2026: "✔ TAK Server è stato riavviato" con il suo database che non era ripartito.
        self.con_una_porta(aperta=True)
        codice, testo = self.fai("ingresso", "riavvia")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Ingresso è stato riavviato e risponde.", testo.replace(self.nome("ingresso"), "Ingresso"))

    def test_un_modulo_che_dopo_il_riavvio_non_risponde_non_passa_per_riuscito(self):
        self.con_una_porta(aperta=False)
        with mock.patch.dict(os.environ, {"TAKIT_ATTESA_RISPOSTA": "1"}):
            codice, testo = self.fai("ingresso", "riavvia")
        self.assertEqual(codice, 1, testo)
        self.assertIn("attesa della risposta", testo)
        breve = testo.split("== In breve")[1]
        self.assertIn("ERRORE: ", breve)
        self.assertIn("è stato riavviato, ma dopo", breve)
        self.assertIn("non accetta collegamenti.", breve)
        self.assertNotIn("✔", breve)
        self.assertTrue(lib.leggi_installati(self.imp)["ingresso"]["acceso"])      # Docker l'ha riacceso: resta "acceso"
        self.assertEqual(self.fai("ingresso", "spegni")[0], 0)                      # spegnere non aspetta nessuno

    def nome(self, mid):
        return lib.carica_stack(self.imp).moduli[mid]["nome"]

    def test_se_docker_non_riesce_il_modulo_non_risulta_installato(self):
        open(self.guasto, "w").close()
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: Docker non è riuscito", testo)
        self.assertEqual(lib.leggi_installati(self.imp), {})

    def test_quello_che_non_si_installa_da_qui_lo_dice(self):
        self.assertEqual(self.fai("dopo", "installa")[0], 2)            # non ha i suoi servizi
        self.assertEqual(self.fai("inventato", "installa")[0], 2)
        self.assertEqual(self.chiamate(), [])

    def test_dalla_console_si_installa_con_un_pulsante(self):
        sys.path.insert(0, os.path.join(RADICE, "console"))
        import takit_console as c
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d))
        c.cmd_lavora(self.imp)
        stato = c.leggi_json(self.imp.p(*c.STATO))
        per_id = {m["id"]: m for m in stato["moduli"]}
        self.assertEqual(per_id["ingresso"]["sistema"]["installato"], False)
        self.assertEqual(per_id["identita"]["sistema"]["mancano"], ["Ingresso"])
        self.assertEqual(per_id["identita"]["sistema"]["segreti"], ["IDENTITA_DATO"])
        self.assertIsNone(per_id["dopo"]["sistema"])
        servizio = c.Servizio(self.imp)
        self.assertEqual(servizio.azione({"modulo": "dopo", "azione": "sistema-installa"}, "anna")[0], 404)
        codice, risposta = servizio.azione({"modulo": "ingresso", "azione": "sistema-installa"}, "anna")
        self.assertEqual(codice, 200)
        c.cmd_lavora(self.imp)
        esito = servizio.esito(risposta["id"])[1]
        self.assertEqual((esito["codice"], esito["nome"]), (0, "Ingresso: Installa"), "USCITA: " + esito["uscita"])
        stato = c.leggi_json(self.imp.p(*c.STATO))
        per_id = {m["id"]: m for m in stato["moduli"]}
        self.assertTrue(per_id["ingresso"]["sistema"]["installato"] and per_id["ingresso"]["sistema"]["acceso"])
        self.assertEqual(per_id["identita"]["sistema"]["mancano"], [])
        primi = lib.leggi_segreti(self.imp)
        self.assertNotIn(primi["INGRESSO_UNO"], json.dumps(stato) + esito["uscita"])

    def test_un_modulo_non_installato_non_fa_partire_avvisi(self):
        import salute
        s = lib.carica_stack(self.imp)
        s.moduli["ingresso"]["controllo"] = {"tipo": "tcp", "bersaglio": "x", "porta": 9}     # porta chiusa
        self.assertEqual(salute.misura_tutti(s, self.imp)["ingresso"]["tipo"], "ignoto")
        self.fai("ingresso", "installa")
        self.assertEqual(salute.misura_tutti(s, self.imp)["ingresso"]["tipo"], "errore")
        self.fai("ingresso", "spegni")
        self.assertEqual(salute.misura_tutti(s, self.imp)["ingresso"]["tipo"], "ignoto")

    def con_i_ganci(self, prepara="exit 0", dopo="exit 0"):
        """Aggiunge all'ingresso un file da lanciare prima e uno dopo l'accensione."""
        cartella = os.path.join(self.radice, "moduli", "ingresso")
        with open(os.path.join(cartella, "modulo.json")) as f:
            scheda = json.load(f)
        scheda["servizi"].update(prepara="servizi/prepara.sh", dopo="servizi/dopo.sh")
        with open(os.path.join(cartella, "modulo.json"), "w") as f:
            json.dump(scheda, f)
        for nome, corpo in (("prepara", prepara), ("dopo", dopo)):
            with open(os.path.join(cartella, "servizi", nome + ".sh"), "w") as f:
                f.write(f'echo "{nome} $TAKIT_MODULO $TAKIT_DATI" >> {self.registro}\n{corpo}\n')

    def test_i_file_del_modulo_sanno_dove_stanno_i_certificati_pubblici(self):
        self.con_i_ganci(dopo=f'echo "pubblici: $TAKIT_CERTIFICATI_PUBBLICI" >> {self.registro}')
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 0, testo)
        dove = os.path.join(self.imp.dati, "ingresso", "caddy", "caddy", "certificates")
        self.assertIn(f"pubblici: {dove}", self.chiamate())
        ai_pulsanti = lib.ambiente_azione(self.imp, "ingresso", "/x", "anna")      # i pulsanti ricevono le stesse cose
        self.assertEqual(ai_pulsanti["TAKIT_CERTIFICATI_PUBBLICI"], dove)
        self.assertEqual(ai_pulsanti["TAKIT_DOCKER"], self.imp.docker)

    def test_i_file_del_modulo_sanno_quali_interfacce_sono_pronte_davvero(self):
        self.con_i_ganci(prepara=f'echo "pronte: [$TAKIT_INTERFACCE_PRONTE]" >> {self.registro}')
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 0, testo)
        # solo quelle dei moduli gia' installati: l'ingresso si sta installando adesso, il login non c'e' ancora
        self.assertIn("pronte: []", self.chiamate())
        codice, testo = self.fai("ingresso", "installa")
        self.assertIn("pronte: [https]", self.chiamate())
        self.assertEqual(lib.interfacce_pronte(lib.carica_stack(self.imp), self.imp), ["https"])

    def test_prima_e_dopo_l_accensione_il_modulo_fa_la_sua_parte(self):
        self.con_i_ganci()
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 0, testo)
        righe = self.chiamate()
        self.assertEqual(righe[0], f"prepara ingresso {self.imp.dati}")
        self.assertTrue(righe[1].endswith("up -d"))
        self.assertEqual(righe[2], f"dopo ingresso {self.imp.dati}")

    def test_se_la_preparazione_non_riesce_non_si_accende_nulla(self):
        self.con_i_ganci(prepara="exit 3")
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 1)
        self.assertIn("non è stato acceso nulla", testo)
        self.assertEqual(len(self.chiamate()), 1)
        self.assertEqual(lib.leggi_installati(self.imp), {})

    def test_se_l_ultima_parte_non_riesce_il_modulo_resta_acceso_e_lo_si_dice(self):
        self.con_i_ganci(dopo="exit 4")
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 1)
        self.assertIn("è acceso, ma l'ultima parte", testo)
        self.assertTrue(lib.leggi_installati(self.imp)["ingresso"]["acceso"])

    def con_le_domande(self):
        """L'ingresso, prima di installarsi, chiede due cose all'amministratore e le passa al suo file."""
        cartella = os.path.join(self.radice, "moduli", "ingresso")
        with open(os.path.join(cartella, "modulo.json")) as f:
            scheda = json.load(f)
        scheda["formato"] = 4
        scheda["servizi"].update(prepara="servizi/prepara.sh", chiede=[
            {"id": "ente", "nome": "Ente", "descrizione": "Chi usa il server.", "tipo": "testo", "esempio": "CNSAS"},
            {"id": "paese-di-casa", "nome": "Paese", "descrizione": "", "tipo": "paese"}])
        with open(os.path.join(cartella, "modulo.json"), "w") as f:
            json.dump(scheda, f)
        with open(os.path.join(cartella, "servizi", "prepara.sh"), "w") as f:
            f.write(f'echo "prepara: ente=$TAKIT_RISPOSTA_ENTE paese=$TAKIT_RISPOSTA_PAESE_DI_CASA" >> {self.registro}\n')

    def test_senza_le_risposte_alle_sue_domande_un_modulo_non_si_installa(self):
        self.con_le_domande()
        codice, testo = self.fai("ingresso", "installa")
        self.assertEqual(codice, 2)
        self.assertIn("prima di installare vanno dati dalla console: Ente, Paese", testo)
        self.assertEqual(self.chiamate(), [])

    def test_installa_chiede_prima_i_dati_e_li_passa_al_modulo(self):
        self.con_le_domande()
        sys.path.insert(0, os.path.join(RADICE, "console"))
        import takit_console as c
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d))
        c.cmd_lavora(self.imp)
        servizio = c.Servizio(self.imp)

        def sistema():
            return next(m for m in c.leggi_json(self.imp.p(*c.STATO))["moduli"] if m["id"] == "ingresso")["sistema"]

        self.assertEqual([(d["id"], d["tipo"], d["esempio"], d["risposta"]) for d in sistema()["domande"]],
                         [("ente", "testo", "CNSAS", ""), ("paese-di-casa", "paese", "", "")])
        self.assertTrue(sistema()["senza_risposta"])
        # senza i dati, o con dati scritti male, non parte nemmeno
        premi = lambda campi=None, azione="sistema-installa", modulo="ingresso": servizio.azione(  # noqa: E731
            dict({"modulo": modulo, "azione": azione}, **({} if campi is None else {"campi": campi})), "anna")
        self.assertEqual(premi()[0], 400)
        for campi, perche in (({"ente": "CNSAS"}, "mancanti"), ({"ente": "CNSAS", "paese-di-casa": "it"}, "Paese"),
                              ({"ente": "Forlì", "paese-di-casa": "IT"}, "Ente")):
            codice, risposta = premi(campi)
            self.assertEqual(codice, 400)
            self.assertIn(perche, risposta["errore"])
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])
        # con i dati giusti installa, e il file del modulo li riceve
        codice, risposta = premi({"ente": "Soccorso Alpino", "paese-di-casa": "IT"})
        self.assertEqual(codice, 200, risposta)
        c.cmd_lavora(self.imp)
        esito = servizio.esito(risposta["id"])[1]
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertEqual(self.chiamate()[0], "prepara: ente=Soccorso Alpino paese=IT")
        self.assertEqual(c.leggi_json(self.imp.p("risposte.json")), {"ingresso": {"ente": "Soccorso Alpino", "paese-di-casa": "IT"}})
        self.assertEqual([d["risposta"] for d in sistema()["domande"]], ["Soccorso Alpino", "IT"])
        self.assertFalse(sistema()["senza_risposta"])
        # la volta dopo non le chiede piu'
        codice, risposta = premi()
        self.assertEqual(codice, 200)
        c.cmd_lavora(self.imp)
        self.assertEqual(self.chiamate()[-2], "prepara: ente=Soccorso Alpino paese=IT")
        # si possono cambiare, e basta: da soli non rifanno niente
        quante = len(self.chiamate())
        codice, risposta = premi({"ente": "CNSAS Varese", "paese-di-casa": "IT"}, azione="sistema-risposte")
        self.assertEqual(codice, 200)
        c.cmd_lavora(self.imp)
        esito = servizio.esito(risposta["id"])[1]
        self.assertEqual(esito["codice"], 0)
        self.assertIn("Ente: CNSAS Varese", esito["uscita"])
        self.assertIn("non cambia automaticamente", esito["uscita"])
        self.assertEqual(len(self.chiamate()), quante)
        self.assertEqual(sistema()["domande"][0]["risposta"], "CNSAS Varese")
        # un modulo che non fa domande non ne accetta
        self.assertEqual(premi({"ente": "x"}, azione="sistema-risposte", modulo="identita")[0], 404)
        self.assertEqual(premi({"ente": "CNSAS"}, azione="sistema-riavvia")[0], 400)

    def test_due_nomi_uguali_non_si_accettano(self):
        sys.path.insert(0, os.path.join(RADICE, "console"))
        import takit_console as c
        chiede = [{"id": "radice", "nome": "Radice", "tipo": "nome"}, {"id": "intermedia", "nome": "Intermedia", "tipo": "nome"},
                  {"id": "ente", "nome": "Ente", "tipo": "testo"}]
        self.assertIn('Intermedia: deve essere diverso da "Radice"',
                      c.difetto_dei_campi(chiede, {"radice": "takit-radice", "intermedia": "Takit-Radice", "ente": "takit-radice"}))
        self.assertEqual(c.difetto_dei_campi(chiede, {"radice": "takit-radice", "intermedia": "takit-intermedia",
                                                      "ente": "takit-radice"}), "")

    def test_chi_lavora_ricontrolla_le_risposte(self):
        self.con_le_domande()
        sys.path.insert(0, os.path.join(RADICE, "console"))
        import takit_console as c
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d))
        for azione, campi in (("sistema-installa", {"ente": "CNSAS", "paese-di-casa": "it"}), ("sistema-risposte", {}),
                              ("sistema-risposte", {"ente": "CNSAS"}), ("sistema-riavvia", {"ente": "CNSAS", "paese-di-casa": "IT"})):
            with self.subTest(azione=azione, campi=campi):
                esito = c.esegui_lavoro(self.imp, {"tipo": "azione", "id": "0123456789abcdef", "utente": "anna",
                                                   "modulo": "ingresso", "azione": azione, "campi": campi})
                self.assertEqual(esito["codice"], 2)
        self.assertIsNone(c.leggi_json(self.imp.p("risposte.json")))
        self.assertEqual(self.chiamate(), [])

    def test_i_nomi_dei_pulsanti_di_sistema_sono_riservati(self):
        import controlla
        m = finto.modulo("uno", formato=2, azioni=[{"id": "sistema-installa", "nome": "x", "descrizione": "",
                                                    "file": "azioni/x.sh", "argomenti": []}])
        self.assertTrue([e for e in controlla.controlla_modulo("uno", m, {}) if "riservati alla console" in e])


RISPOSTE = {"ORGANIZZAZIONE": "Ente di Prova", "UNITA": "Unita 1", "CITTA": "Varese", "REGIONE": "Lombardia",
            "PAESE": "IT", "RADICE": "prova-radice", "INTERMEDIA": "prova-intermedia"}
ESEMPIO = """<Configuration>
    <network>
        <!-- <connector port="8446" _name="vecchio"/> -->
        <connector port="8443" _name="https"/>
        <connector port="8446" clientAuth="false" _name="cert_https"/>
    </network>
    <auth>
        <!-- Example OpenLDAP -->
        <!-- <ldap url="ldap://hostname.bbn.com/" userstring="uid={username},ou=People" updateinterval="60" style="DS"/> -->
        <File location="UserAuthenticationFile.xml"/>
    </auth>
    <repository>
        <connection url="jdbc:postgresql://tak-database:5432/cot" username="martiuser" password="" />
    </repository>
    <security>
        <!-- <tls truststoreFile="certs/vecchio/truststore-root.jks"/> -->
        <tls context="TLSv1.2"
             keystore="JKS" keystoreFile="/opt/tak/certs/files/takserver.jks" keystorePass="atakatak"
             truststore="JKS" truststoreFile="/opt/tak/certs/files/truststore-root.jks" truststorePass="atakatak">
        </tls>
    </security>
    <federation>
      <federation-server port="9000" v1enabled="false" v2port="9001" v2enabled="true">
        <tls context="TLSv1.2"
             keymanager="SunX509"
             keystore="JKS" keystoreFile="certs/files/takserver.jks" keystorePass="atakatak"
             truststore="JKS" truststoreFile="certs/files/fed-truststore.jks" truststorePass="atakatak"/>
      </federation-server>
    </federation>
    <!-- <tls keystoreFile="certs/TAKServer.jks" truststoreFile="certs/fed-truststore.jks"/> -->
    <!--
    <certificateSigning CA="{TAKServer | MicrosoftCA}">
        <TAKServerCAConfig keystoreFile="certs/files/intermediate-signing.jks" keystorePass="atakatak"/>
    </certificateSigning>
    -->
</Configuration>
"""


class ModuliAggiuntivi(Banco):
    """I moduli aggiuntivi si installano su richiesta e si possono togliere; quelli necessari no."""

    def setUp(self):
        self.docker_finto()

        def m(mid, **cambi):
            return finto.modulo(mid, formato=3, stato="pronto", **cambi)
        self.prepara(
            moduli_in_piu={
                "meteo": m("meteo", richiede=["identita"], usa=["https"], offre=["ldap"], segreti=["METEO_UNO"],
                           servizi={"file": "servizi/compose.yaml"},
                           indirizzi=[{"tipo": "sottodominio", "valore": "meteo", "accesso": "login", "porta_locale": 19400}]),
                "sopra": m("sopra", richiede=["meteo"], usa=["ldap"], segreti=["SOPRA_UNO"], servizi={"file": "servizi/compose.yaml"}),
            },
            grezzi_in_piu={"moduli/meteo/servizi/compose.yaml": COMPOSE.format(nome="meteo", segreto="METEO_UNO"),
                           "moduli/sopra/servizi/compose.yaml": COMPOSE.format(nome="sopra", segreto="SOPRA_UNO")},
            aggiuntivi=["meteo", "sopra"])
        os.makedirs(self.imp.lavoro)
        with open(self.imp.segreti, "a") as f:
            f.write("IDENTITA_DATO=dato-dall-amministratore\n")
        for mid in ("ingresso", "identita"):
            codice, testo = self.fai(mid, "installa")
            self.assertEqual(codice, 0, testo)

    def leggi(self, nome):
        with open(os.path.join(self.esce, nome), encoding="utf-8") as f:
            return f.read()

    def test_le_tre_famiglie(self):
        s = lib.carica_stack(self.imp)
        self.assertEqual(s.errori, [])
        self.assertEqual(lib.moduli_aggiuntivi(s, self.imp), ["meteo", "sopra"])
        self.assertEqual({mid: lib.classe_del_modulo(s, self.imp, mid) for mid in lib.moduli_in_uso(s, self.imp)},
                         {"meteo": "aggiuntivo", "sopra": "aggiuntivo", "ingresso": "necessario", "identita": "necessario",
                          "dopo": "necessario", "pannello": "sistema"})

    def test_un_modulo_con_docker_e_il_suo_file_togli(self):
        """(formato 18, Hub di ICARO) Prima di togliere i contenitori il motore lancia il file "togli" del modulo, che
        toglie quello che il modulo ha messo fuori (il collegamento al login). Se non riesce, non si toglie niente."""
        dati, segno = os.path.join(self.imp.dati, "meteo"), os.path.join(self.imp.lavoro, "togli-fatto.txt")
        s = lib.carica_stack(self.imp)
        cartella = s.cartella_di["meteo"]
        with open(os.path.join(cartella, "modulo.json")) as f:
            scheda = json.load(f)
        scheda.update(formato=18, servizi=dict(scheda["servizi"], togli="servizi/togli.sh"))
        with open(os.path.join(cartella, "modulo.json"), "w") as f:
            json.dump(scheda, f)
        with open(os.path.join(cartella, "servizi", "togli.sh"), "w") as f:
            f.write(f'echo "togli $TAKIT_MODULO" >> {segno}\n[ -f {segno}.rotto ] && {{ echo "ERRORE: il login non risponde"; exit 1; }}\nexit 0\n')
        self.assertEqual(lib.carica_stack(self.imp).errori, [])
        codice, testo = self.fai("meteo", "installa")
        self.assertEqual(codice, 0, testo)
        os.makedirs(dati, exist_ok=True)
        # se non riesce, il modulo resta installato e i suoi contenitori restano accesi
        open(segno + ".rotto", "w").close()
        prima = len(self.chiamate())
        codice, testo = self.fai("meteo", "disinstalla")
        self.assertEqual(codice, 1)
        self.assertIn("il file che toglie Meteo non è riuscito (codice 1)", testo)
        self.assertIn("ancora installato e acceso: si può riprovare", testo)
        self.assertNotIn("rm --stop --force", " ".join(self.chiamate()[prima:]))
        self.assertIn("meteo", lib.leggi_installati(self.imp))
        # quando riesce: prima il file, poi i contenitori
        os.unlink(segno + ".rotto")
        codice, testo = self.fai("meteo", "disinstalla")
        self.assertEqual(codice, 0, testo)
        with open(segno) as f:
            self.assertEqual(f.read(), "togli meteo\ntogli meteo\n")
        self.assertNotIn("meteo", lib.leggi_installati(self.imp))
        # prima del formato 18 la voce non c'e'
        scheda["formato"] = 17
        with open(os.path.join(cartella, "modulo.json"), "w") as f:
            json.dump(scheda, f)
        self.assertTrue(any("'servizi'" in e for e in lib.carica_stack(self.imp).errori))

    def test_un_modulo_necessario_non_si_disinstalla(self):
        prima = len(self.chiamate())
        codice, testo = self.fai("identita", "disinstalla")
        self.assertEqual(codice, 2)
        self.assertIn("è un modulo necessario: si può spegnere, non disinstallare", testo)
        self.assertEqual(len(self.chiamate()), prima)
        self.assertIn("identita", lib.leggi_installati(self.imp))

    def test_un_aggiuntivo_non_installato_non_si_disinstalla(self):
        codice, testo = self.fai("meteo", "disinstalla")
        self.assertEqual(codice, 2)
        self.assertIn("non è installato", testo)

    def test_installato_e_poi_tolto(self):
        codice, testo = self.fai("meteo", "installa")
        self.assertEqual(codice, 0, testo)
        self.assertIn("meteo.esempio.org", self.leggi("Caddyfile"))
        login = self.leggi("login/takit-pagine-protette.yaml")
        self.assertIn('name: "takit-meteo-meteo"', login)
        self.assertNotIn("state: absent", login.split("takit-sopra")[0])
        dati = os.path.join(self.imp.dati, "meteo")
        with open(os.path.join(dati, "quaderno.txt"), "w") as f:
            f.write("dati del modulo")
        prima = len(self.chiamate())
        codice, testo = self.fai("meteo", "disinstalla")
        self.assertEqual(codice, 0, testo)
        fatte = self.chiamate()[prima:]
        self.assertTrue(fatte[0].endswith("moduli/meteo/servizi/compose.yaml rm --stop --force"), fatte)
        self.assertNotIn(" down", " ".join(fatte))                      # mai: toglierebbe la rete di tutti
        self.assertTrue(fatte[-1].endswith("moduli/ingresso/servizi/compose.yaml restart"), "l'ingresso deve rileggere gli indirizzi")
        self.assertEqual(sorted(lib.leggi_installati(self.imp)), ["identita", "ingresso"])
        self.assertNotIn("meteo.esempio.org", self.leggi("Caddyfile"))
        # nel login la pagina si toglie (se c'e'), e l'avamposto non la elenca piu'
        login = self.leggi("login/takit-pagine-protette.yaml")
        self.assertIn('  - model: authentik_core.application\n    state: absent\n    identifiers:\n      slug: "takit-meteo-meteo"', login)
        self.assertIn('  - model: authentik_providers_proxy.proxyprovider\n    state: absent\n    identifiers:\n      name: "takit-meteo-meteo"', login)
        self.assertLess(login.index('slug: "takit-meteo-meteo"'), login.index('name: "takit-meteo-meteo"'), "prima l'applicazione, poi il fornitore")
        self.assertNotIn("fornitore-takit-meteo-meteo", login)
        self.assertIn("- !KeyOf fornitore-takit-pannello-admin", login.split("authentik_outposts.outpost")[1])
        # i dati restano, e il risultato lo dice
        self.assertTrue(os.path.isfile(os.path.join(dati, "quaderno.txt")))
        self.assertIn("✔ Meteo è disinstallato", testo)
        self.assertIn(f"I suoi dati restano sul server, in {dati}", testo)
        # e si puo' rimettere: la pagina torna nel login, senza la riga che la toglie
        codice, testo = self.fai("meteo", "installa")
        self.assertEqual(codice, 0, testo)
        login = self.leggi("login/takit-pagine-protette.yaml")
        self.assertIn("- !KeyOf fornitore-takit-meteo-meteo", login)
        self.assertNotIn('state: absent\n    identifiers:\n      slug: "takit-meteo-meteo"', login)
        self.assertTrue(os.path.isfile(os.path.join(dati, "quaderno.txt")))

    def test_non_si_toglie_un_modulo_che_serve_a_un_altro_installato(self):
        for mid in ("meteo", "sopra"):
            codice, testo = self.fai(mid, "installa")
            self.assertEqual(codice, 0, testo)
        prima = len(self.chiamate())
        codice, testo = self.fai("meteo", "disinstalla")
        self.assertEqual(codice, 2)
        self.assertIn("Meteo serve a: Sopra. Prima vanno disinstallati quelli.", testo)
        self.assertEqual(len(self.chiamate()), prima)
        self.assertEqual(self.fai("sopra", "disinstalla")[0], 0)
        self.assertEqual(self.fai("meteo", "disinstalla")[0], 0)
        self.assertEqual(sorted(lib.leggi_installati(self.imp)), ["identita", "ingresso"])

    def test_se_docker_non_riesce_il_modulo_resta_installato(self):
        self.assertEqual(self.fai("meteo", "installa")[0], 0)
        open(self.guasto, "w").close()
        codice, testo = self.fai("meteo", "disinstalla")
        self.assertEqual(codice, 1)
        self.assertIn("Il modulo risulta ancora installato", testo)
        self.assertIn("meteo", lib.leggi_installati(self.imp))
        self.assertIn("meteo.esempio.org", self.leggi("Caddyfile"))

    def test_i_dati_rimasti_di_un_aggiuntivo_tolto_si_cancellano(self):
        dati = os.path.join(self.imp.dati, "meteo")
        # un modulo necessario no; uno aggiuntivo installato nemmeno: prima si disinstalla
        codice, testo = self.fai("identita", "cancella-dati")
        self.assertEqual(codice, 2)
        self.assertIn("è un modulo necessario: i suoi dati non si cancellano", testo)
        self.assertEqual(self.fai("meteo", "installa")[0], 0)
        os.makedirs(os.path.join(dati, "dentro"), exist_ok=True)
        with open(os.path.join(dati, "dentro", "quaderno.txt"), "w") as f:
            f.write("x" * 3000)
        codice, testo = self.fai("meteo", "cancella-dati")
        self.assertEqual(codice, 2)
        self.assertIn("Meteo è installato: prima va disinstallato", testo)
        self.assertEqual(self.fai("meteo", "disinstalla")[0], 0)
        # se Docker vede ancora i suoi contenitori non si tocca niente
        open(self.guasto + "-contenitori", "w").close()
        codice, testo = self.fai("meteo", "cancella-dati")
        self.assertEqual(codice, 1)
        self.assertIn("i contenitori di Meteo ci sono ancora", testo)
        self.assertTrue(os.path.isfile(os.path.join(dati, "dentro", "quaderno.txt")))
        os.unlink(self.guasto + "-contenitori")
        codice, testo = self.fai("meteo", "cancella-dati")
        self.assertEqual(codice, 0, testo)
        self.assertFalse(os.path.exists(dati))
        self.assertIn("✔ Dati di Meteo cancellati (2 KB)", testo)
        self.assertIn("Restano i suoi segreti e i dati scritti all'installazione", testo)
        codice, testo = self.fai("meteo", "cancella-dati")
        self.assertEqual(codice, 0)
        self.assertIn("Nulla da eliminare", testo)
        # una cartella che e' un collegamento verso fuori dai dati non si segue
        fuori = finto.cartella_temporanea(self)
        with open(os.path.join(fuori, "importante.txt"), "w") as f:
            f.write("non toccare")
        os.symlink(fuori, dati)
        codice, testo = self.fai("meteo", "cancella-dati")
        self.assertEqual(codice, 2)
        self.assertIn("non è una cartella dei dati dello stack: non la tocco", testo)
        self.assertTrue(os.path.isfile(os.path.join(fuori, "importante.txt")))

    def test_dalla_console_si_cancellano_solo_i_dati_rimasti_di_un_aggiuntivo_tolto(self):
        sys.path.insert(0, os.path.join(RADICE, "console"))
        import takit_console as c
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d), exist_ok=True)
        dati = os.path.join(self.imp.dati, "meteo")
        os.makedirs(dati, exist_ok=True)
        with open(os.path.join(dati, "quaderno.txt"), "w") as f:
            f.write("y" * 5000)
        c.cmd_lavora(self.imp)
        per_id = {m["id"]: m for m in c.leggi_json(self.imp.p(*c.STATO))["moduli"]}
        self.assertEqual(per_id["meteo"]["sistema"]["dati_rimasti"], 5000)
        self.assertEqual(per_id["sopra"]["sistema"]["dati_rimasti"], 0)        # non ha lasciato niente
        self.assertEqual(per_id["identita"]["sistema"]["dati_rimasti"], 0)     # installato, e necessario
        servizio = c.Servizio(self.imp)
        for mid in ("identita", "sopra"):
            codice, risposta = servizio.azione({"modulo": mid, "azione": "sistema-cancella-dati"}, "anna")
            self.assertEqual(codice, 409, risposta)
        codice, risposta = servizio.azione({"modulo": "meteo", "azione": "sistema-cancella-dati"}, "anna")
        self.assertEqual(codice, 200, risposta)
        c.cmd_lavora(self.imp)
        esito = servizio.esito(risposta["id"])[1]
        self.assertEqual((esito["codice"], esito["nome"]), (0, "Meteo: Elimina i dati residui"), esito["uscita"])
        self.assertFalse(os.path.exists(dati))
        per_id = {m["id"]: m for m in c.leggi_json(self.imp.p(*c.STATO))["moduli"]}
        self.assertEqual(per_id["meteo"]["sistema"]["dati_rimasti"], 0)

    def test_le_righe_che_tolgono_una_pagina_ci_sono_solo_per_gli_aggiuntivi(self):
        """Un modulo necessario non ancora installato non e' un modulo tolto: nel file del login non compare."""
        login = self.leggi("login/takit-pagine-protette.yaml")
        self.assertEqual(login.count("state: absent"), 2, login)         # applicazione e fornitore del solo "meteo"
        self.assertIn('slug: "takit-meteo-meteo"', login)
        # senza sapere che cosa e' installato (la preparazione "di tutto") non si toglie niente
        s = lib.carica_stack(self.imp)
        self.assertEqual(motore.pagine_tolte(s, self.imp, None), [])
        self.assertEqual([p["sigla"] for p in motore.pagine_tolte(s, self.imp, {"ingresso", "identita", "pannello"})], ["takit-meteo-meteo"])

    def test_dalla_console_il_pulsante_c_e_solo_per_gli_aggiuntivi_installati(self):
        sys.path.insert(0, os.path.join(RADICE, "console"))
        import takit_console as c
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d))
        c.cmd_lavora(self.imp)
        per_id = {m["id"]: m for m in c.leggi_json(self.imp.p(*c.STATO))["moduli"]}
        self.assertEqual({k: v["classe"] for k, v in per_id.items()},
                         {"meteo": "aggiuntivo", "sopra": "aggiuntivo", "ingresso": "necessario", "identita": "necessario",
                          "dopo": "necessario", "pannello": "sistema"})
        servizio = c.Servizio(self.imp)
        for mid in ("identita", "meteo"):            # uno necessario, e uno aggiuntivo che non e' installato
            codice, risposta = servizio.azione({"modulo": mid, "azione": "sistema-disinstalla"}, "anna")
            self.assertEqual(codice, 409, risposta)
            self.assertIn("solo i moduli aggiuntivi installati", risposta["errore"])
        codice, risposta = servizio.azione({"modulo": "meteo", "azione": "sistema-installa"}, "anna")
        self.assertEqual(codice, 200, risposta)
        c.cmd_lavora(self.imp)
        codice, risposta = servizio.azione({"modulo": "meteo", "azione": "sistema-disinstalla"}, "anna")
        self.assertEqual(codice, 200, risposta)
        c.cmd_lavora(self.imp)
        esito = servizio.esito(risposta["id"])[1]
        self.assertEqual((esito["codice"], esito["nome"]), (0, "Meteo: Disinstalla"), "USCITA: " + esito["uscita"])
        per_id = {m["id"]: m for m in c.leggi_json(self.imp.p(*c.STATO))["moduli"]}
        self.assertFalse(per_id["meteo"]["sistema"]["installato"])
        # chi lavora non si fida della pagina: una richiesta scritta a mano per un modulo necessario viene rifiutata
        rifiuto = c.esegui_lavoro(self.imp, {"tipo": "azione", "id": "0123456789abcdef", "utente": "anna", "modulo": "identita",
                                             "azione": "sistema-disinstalla", "ora": 1})
        self.assertEqual(rifiuto["codice"], 2)
        self.assertIn("è un modulo necessario", rifiuto["uscita"])
        self.assertIn("identita", lib.leggi_installati(self.imp))


NOME_SERVER = "takserver.prova.esempio.org"


def autorita_finta(cartella, radice, intermedia, server=NOME_SERVER):
    """Quello che gli script del pacchetto lasciano in certs/files: qui fatto con openssl, in piccolo.
    Con intermedia vuota e' la situazione di prima: tutto firmato dalla radice."""
    os.makedirs(cartella)

    def openssl(*argomenti):
        r = subprocess.run(["openssl", *argomenti], cwd=cartella, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr

    chiave = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes")
    openssl("req", "-new", "-x509", *chiave, "-keyout", "root-ca-do-not-share.key", "-out", "root-ca.pem", "-days", "30",
            "-subj", f"/C=IT/O=Prova/CN={radice}", "-addext", "basicConstraints=critical,CA:TRUE")
    firma, chiave_firma = "root-ca.pem", "root-ca-do-not-share.key"
    if intermedia:
        with open(os.path.join(cartella, "est.cnf"), "w") as f:
            f.write("basicConstraints=critical,CA:TRUE\n")
        openssl("req", "-new", *chiave, "-keyout", f"{intermedia}.key", "-out", "i.csr", "-subj", f"/C=IT/O=Prova/CN={intermedia}")
        openssl("x509", "-req", "-in", "i.csr", "-CA", "root-ca.pem", "-CAkey", "root-ca-do-not-share.key", "-out", f"{intermedia}.pem",
                "-days", "20", "-set_serial", "2", "-extfile", "est.cnf")
        firma, chiave_firma = f"{intermedia}.pem", f"{intermedia}.key"
        for nome in (f"truststore-{intermedia}.jks", f"{intermedia}-signing.jks"):
            with open(os.path.join(cartella, nome), "w") as f:
                f.write("deposito finto\n")
    openssl("req", "-new", *chiave, "-keyout", "admin.key", "-out", "a.csr", "-subj", "/C=IT/O=Prova/CN=admin")
    openssl("x509", "-req", "-in", "a.csr", "-CA", firma, "-CAkey", chiave_firma, "-out", "admin.pem", "-days", "10", "-set_serial", "3")
    shutil.copy(os.path.join(cartella, firma), os.path.join(cartella, "ca.pem"))
    for nome in (server + ".jks", "truststore-root.jks"):
        with open(os.path.join(cartella, nome), "w") as f:
            f.write("deposito finto\n")


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class SoloGliErrori(Banco):
    """"Mostra solo gli errori" (alfa.33): le righe di errore delle ultime 24 ore, dall'uscita dei contenitori e dai file
    di registro che la scheda nomina (formato 12)."""

    def setUp(self):
        finti = finto.cartella_temporanea(self)
        self.uscita, self.chiamate_docker = os.path.join(finti, "uscita.txt"), os.path.join(finti, "chiamate.txt")
        with open(os.path.join(finti, "docker"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {self.chiamate_docker}\ncase "$*" in *" logs "*) cat {self.uscita} 2>/dev/null ;; esac\nexit 0\n')
        os.chmod(os.path.join(finti, "docker"), 0o755)
        self.in_piu = {"docker": os.path.join(finti, "docker")}
        self.prepara(moduli_in_piu={"tak": finto.modulo("tak", formato=12, stato="pronto", segreti=["TAK_UNO"],
                                                        servizi={"file": "servizi/compose.yaml", "registri": ["logs/server-*.log"]})},
                     grezzi_in_piu={"moduli/tak/servizi/compose.yaml": COMPOSE.format(nome="tak", segreto="TAK_UNO")})
        self.registri = os.path.join(self.imp.dati, "tak", "logs")
        os.makedirs(self.registri)

    @staticmethod
    def ora(ore_fa, formato="%Y-%m-%dT%H:%M:%S.123456789Z"):
        import time
        return time.strftime(formato, time.gmtime(time.time() - ore_fa * 3600))

    def test_errori_dei_contenitori_e_dei_file_raccolti_e_contati(self):
        with open(self.uscita, "w") as f:
            f.write(f"takit-tak-server-1  | {self.ora(2)} INFO partito\n"
                    f"takit-tak-server-1  | {self.ora(2)} ERROR collegamento al database perso dopo 120 ms\n"
                    f"takit-tak-server-1  | {self.ora(1)} ERROR collegamento al database perso dopo 340 ms\n"
                    f"takit-tak-db-1  | {self.ora(30)} FATAL troppo vecchio: ieri l'altro\n"
                    f'takit-tak-db-1  | {self.ora(1)} {{"level": "info", "error": null, "msg": "tutto bene"}}\n')
        tak = self.ora(0.5, "%Y-%m-%d-%H:%M:%S.520")
        with open(os.path.join(self.registri, "server-api.log"), "w") as f:
            f.write(f"{self.ora(3, '%Y-%m-%d-%H:%M:%S.100')} [main] INFO avviato\n"
                    f"{tak} [main] ERROR o.s.b.d.LoggingFailureAnalysisReporter -\n"
                    "APPLICATION FAILED TO START\n"
                    "Caused by: java.security.InvalidAlgorithmParameterException: the trustAnchors parameter must be non-empty\n"
                    "\tat java.base/sun.security.validator.PKIXValidator.<init>(PKIXValidator.java:104)\n")
        # un collegamento che porta fuori dai dati del modulo non si legge
        fuori = os.path.join(finto.cartella_temporanea(self), "server-altro.log")
        with open(fuori, "w") as f:
            f.write(f"{tak} [main] ERROR segreto fuori\n")
        os.symlink(fuori, os.path.join(self.registri, "server-link.log"))
        codice, testo = self.fai("tak", "errori")
        self.assertEqual(codice, 0, testo)
        self.assertIn("== Errori di Tak nelle ultime 24 ore", testo)
        self.assertIn("Letti: uscita dei contenitori, server-api.log.", testo)
        self.assertIn("takit-tak-server-1 (×2): ERROR collegamento al database perso dopo 340 ms", testo)
        self.assertIn("server-api.log: [main] ERROR o.s.b.d.LoggingFailureAnalysisReporter -", testo)
        self.assertIn("server-api.log: Caused by: java.security.InvalidAlgorithmParameterException: the trustAnchors", testo)
        for non in ("troppo vecchio", "tutto bene", "PKIXValidator", "partito", "avviato", "segreto fuori"):
            self.assertNotIn(non, testo)
        self.assertIn("4 righe di errore in 24 ore, 3 diverse. Le più recenti sono in fondo.", testo)
        # nell'ordine: le piu' recenti in fondo
        self.assertLess(testo.index("perso dopo 340 ms"), testo.index("Caused by"))
        with open(self.chiamate_docker) as f:
            self.assertIn("logs --since 24h --no-color --timestamps", f.read())

    def test_senza_errori_lo_dice(self):
        with open(self.uscita, "w") as f:
            f.write(f"takit-tak-server-1  | {self.ora(1)} INFO tutto a posto\n")
        codice, testo = self.fai("tak", "errori")
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Nessun errore nelle ultime 24 ore.", testo)

    def test_la_console_ha_il_pulsante_per_ogni_modulo_con_i_servizi(self):
        sys.path.insert(0, os.path.join(RADICE, "console"))
        import takit_console as c
        self.assertEqual(c.AZIONI_DI_SISTEMA["sistema-errori"], "Mostra solo gli errori")
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        self.assertIn('riga(x,"Mostra solo gli errori","Le righe di errore delle ultime 24 ore, con quante volte si sono ripetute.","errori","attenzione");', pagina)
        self.assertIn('if(siCancella)filaAzione(x,m,{id:"sistema-cancella-dati",nome:"Elimina i dati residui",', pagina)


class PreparazioneDelTakServer(unittest.TestCase):
    """I file che preparano il TAK Server, con un Docker finto e un pacchetto finto fatto come quello vero.
    Gli script veri del pacchetto qui non ci sono: il Docker finto lascia i certificati che loro lascerebbero."""

    def setUp(self):
        import zipfile
        base = finto.cartella_temporanea(self)
        self.dati, self.segreti = os.path.join(base, "dati"), os.path.join(base, "segreti.env")
        self.registro, self.fatti = os.path.join(base, "docker.txt"), os.path.join(base, "fatti")
        os.makedirs(os.path.join(self.dati, "nucleo-tak", "pacchetto"))
        self.pacchetto = os.path.join(self.dati, "nucleo-tak", "pacchetto", "takserver-docker-hardened-9.9-RELEASE-1.zip")
        cima = "takserver-docker-hardened-9.9-RELEASE-1/"
        with zipfile.ZipFile(self.pacchetto, "w") as z:
            for nome, testo in (("docker/Dockerfile.ca", "FROM x"), ("docker/Dockerfile.hardened-takserver", "FROM x"),
                                ("docker/Dockerfile.hardened-takserver-db", "FROM x"), ("tak/configureInDocker.sh", "#!/bin/sh"),
                                ("tak/certs/cert-metadata.sh", "COUNTRY=US\nSTATE=${STATE}\n"),
                                ("tak/CoreConfig.example.xml", ESEMPIO)):
                z.writestr(cima + nome, testo)
        with open(self.segreti, "w") as f:
            f.write("TAK_DB_PASSWORD=segreto-del-database\nTAK_CERT_PASSWORD=segreto-dei-certificati\n"
                    "TAK_SERVIZI_PASSWORD=segreto-dei-servizi\n")
        self.docker = os.path.join(base, "docker")
        self.scrivi_docker()
        self.aperto = os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto")
        self.files = os.path.join(self.aperto, "tak", "certs", "files")
        self.risposte = dict(RISPOSTE)
        self.pubblici = os.path.join(self.dati, "ingresso", "caddy", "caddy", "certificates")
        self.in_piu = {}

    def scrivi_docker(self, in_piu=""):
        """Fa finta: segna le chiamate (con l'ambiente che conta), "cp" lascia i certificati preparati dalla prova."""
        with open(self.docker, "w") as f:
            f.write(f"""#!/bin/sh
echo "$@" >> {self.registro}
{in_piu}
case "$1" in
  build) echo "buildkit=$DOCKER_BUILDKIT" >> {self.registro} ;;
  run) case "$*" in
         *importkeystore*) echo "ambiente di keytool: P=${{P:+c-e}}" >> {self.registro}
           echo deposito > {self.dati}/nucleo-tak/pacchetto-aperto/tak/certs/files/letsencrypt-server-cert.jks.nuovo ;;
         *'./makeCert.sh client "$NOME"'*)   # lo script del pacchetto lascerebbe certificato e chiave, protetta dalla password dei certificati
           echo "ambiente del certificato: NOME=$NOME STATE=$STATE ORGANIZATION=$ORGANIZATION CAPASS=${{CAPASS:+c-e}}" >> {self.registro}
           [ -f {self.dati}/makecert-rotto ] && exit 14
           openssl req -x509 -newkey rsa:2048 -keyout {self.dati}/nucleo-tak/pacchetto-aperto/tak/certs/files/$NOME.key \
             -passout env:CAPASS -out {self.dati}/nucleo-tak/pacchetto-aperto/tak/certs/files/$NOME.pem -days 3 \
             -subj "/CN=$NOME" >/dev/null 2>&1 || exit 14 ;;
         *) echo "ambiente: CA_NAME=$CA_NAME INTERMEDIA=$INTERMEDIA STATE=$STATE CITY=$CITY ORGANIZATION=$ORGANIZATION UNIT=$ORGANIZATIONAL_UNIT CAPASS=${{CAPASS:+c-e}}" >> {self.registro} ;;
       esac ;;
  cp) mkdir -p "$3"; cp -r {self.fatti}/. "$3/" ;;
  exec) case "$*" in
          *usermod*) echo "ambiente di usermod: U=$U P=${{P:+c-e}}" >> {self.registro} ;;
          *takit-servizi.pem*) [ -f {self.dati}/certmod-rotto ] && exit 1 ;;
        esac ;;
  inspect) [ -f {self.dati}/server-acceso ] && echo true || exit 1 ;;
  image) exit 1 ;;
esac
exit 0
""")
        os.chmod(self.docker, 0o755)

    def ambiente(self):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": self.dati, "TAKIT_SEGRETI": self.segreti,
                    "TAKIT_PACCHETTO": self.pacchetto, "TAKIT_DOCKER": self.docker, "TAKIT_DOMINIO": "prova.esempio.org",
                    "TAKIT_CERTIFICATI_PUBBLICI": self.pubblici, "TAKIT_ATTESA_CERTIFICATO": "1"}
        ambiente.update({"TAKIT_RISPOSTA_" + k: v for k, v in self.risposte.items()})
        ambiente.update(self.in_piu)
        return ambiente

    def prepara(self, radice="prova-radice", intermedia="prova-intermedia"):
        shutil.rmtree(self.fatti, ignore_errors=True)
        autorita_finta(self.fatti, radice, intermedia)
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "nucleo-tak", "servizi", "prepara.sh")],
                              env=self.ambiente(), capture_output=True, text=True)

    def rifai(self):
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "nucleo-tak", "azioni", "rifai-certificati.sh")],
                              env=self.ambiente(), capture_output=True, text=True)

    def docker_chiamato(self):
        try:
            with open(self.registro) as f:
                return f.read()
        except OSError:
            return ""

    def configurazione(self):
        with open(os.path.join(self.aperto, "tak", "CoreConfig.xml")) as f:
            return f.read()

    def test_crea_autorita_e_certificati_con_i_comandi_della_guida_e_i_dati_dell_amministratore(self):
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        chiamate = self.docker_chiamato()
        # Appendice B: il paese va scritto nel file; gli altri dati arrivano al contenitore
        with open(os.path.join(self.aperto, "tak", "certs", "cert-metadata.sh")) as f:
            self.assertIn("COUNTRY=IT\n", f.read())
        for pezzo in ("-f docker/Dockerfile.ca --build-arg ARG_CA_NAME=prova-radice --build-arg ARG_STATE=Lombardia "
                      "--build-arg ARG_CITY=Varese --build-arg ARG_ORGANIZATIONAL_UNIT=Unita 1 .",
                      "run --name takit-tak-ca --entrypoint /bin/bash -e CAPASS -e CA_NAME -e INTERMEDIA -e STATE -e CITY ",
                      "ambiente: CA_NAME=prova-radice INTERMEDIA=prova-intermedia STATE=Lombardia CITY=Varese "
                      "ORGANIZATION=Ente di Prova UNIT=Unita 1 CAPASS=c-e"):
            self.assertIn(pezzo, chiamate)
        self.assertIn("-e ORGANIZATIONAL_UNIT -e NOME_SERVER takit/tak-ca:corrente", chiamate)
        self.assertIn("con il nome takserver.prova.esempio.org", r.stdout)       # il certificato del server porta il nome pubblico
        # i comandi della guida, in quest'ordine: radice, intermedia, server, amministratore
        ordine = [chiamate.index(x) for x in ('./makeRootCa.sh --ca-name "$CA_NAME"', 'echo y | ./makeCert.sh ca "$INTERMEDIA"',
                                              './makeCert.sh server "$NOME_SERVER"', "./makeCert.sh client admin")]
        self.assertEqual(ordine, sorted(ordine))
        self.assertNotIn("makeCert.sh client user", chiamate)       # nessun certificato di prova che nessuno ha chiesto
        self.assertIn('radice "prova-radice"', r.stdout)
        self.assertIn('intermedia "prova-intermedia"', r.stdout)
        for segreto in ("segreto-del-database", "segreto-dei-certificati"):
            self.assertNotIn(segreto, r.stdout + r.stderr + chiamate, "un segreto e' finito sullo schermo o sulla riga di comando")

    def test_la_configurazione_segue_la_guida(self):
        self.assertEqual(self.prepara().returncode, 0)
        testo = self.configurazione()
        self.assertIn('password="segreto-del-database"', testo)
        self.assertNotIn("atakatak", testo)
        # Appendice B: deposito del server e deposito delle autorita' di cui fidarsi (qui quello dell'intermedia)
        self.assertIn('keystoreFile="/opt/tak/certs/files/takserver.prova.esempio.org.jks" keystorePass="segreto-dei-certificati"', testo)
        self.assertIn('<connector port="8446" clientAuth="false" _name="cert_https"/>', testo)     # la preparazione non lo tocca
        self.assertIn('truststoreFile="/opt/tak/certs/files/truststore-prova-intermedia.jks"', testo)
        self.assertIn('<!-- <tls truststoreFile="certs/vecchio/truststore-root.jks"/> -->', testo)      # i commenti non si toccano
        # la federazione (dal 20/11/2026): il server federato si presenta con il deposito che c'e' sul disco, quello con
        # il nome pubblico; il deposito delle autorita' della federazione resta il suo
        federazione = testo[testo.index("<federation-server"):testo.index("</federation-server>")]
        self.assertIn('keystoreFile="certs/files/takserver.prova.esempio.org.jks" keystorePass="segreto-dei-certificati"', federazione)
        self.assertIn('truststoreFile="certs/files/fed-truststore.jks" truststorePass="segreto-dei-certificati"', federazione)
        self.assertIn('<!-- <tls keystoreFile="certs/TAKServer.jks" truststoreFile="certs/fed-truststore.jks"/> -->', testo)
        self.assertNotIn("enableFederation", testo)        # accenderla e' un pulsante della pagina Federazione
        # Appendice C: il server firma con il deposito dell'intermedia, e nei certificati mette ente e unita'
        self.assertEqual(testo.count('<certificateSigning CA="TAKServer">'), 1)
        for pezzo in ('<nameEntry name="O" value="Ente di Prova"/>', '<nameEntry name="OU" value="Unita 1"/>',
                      'keystoreFile="certs/files/prova-intermedia-signing.jks" keystorePass="segreto-dei-certificati"',
                      'signatureAlg="SHA256WithRSA"'):
            self.assertIn(pezzo, testo)
        from xml.dom import minidom
        minidom.parseString(testo.encode("utf-8"))
        self.assertTrue(os.access(os.path.join(self.aperto, "tak", "configureInDocker.sh"), os.X_OK))
        self.assertTrue(os.path.isdir(os.path.join(self.aperto, "tak", "logs")))

    def test_costruisce_le_due_immagini_con_buildkit(self):
        self.assertEqual(self.prepara().returncode, 0)
        chiamate = self.docker_chiamato()
        for pezzo in ("build --progress=plain -t takit/tak-db:", "-f docker/Dockerfile.hardened-takserver-db .",
                      "-f docker/Dockerfile.hardened-takserver .",
                      "tag takit/takserver:takserver-docker-hardened-9.9-RELEASE-1 takit/takserver:corrente"):
            self.assertIn(pezzo, chiamate)
        self.assertEqual(chiamate.count("buildkit=1"), 3)

    def test_rilanciato_non_rifa_i_certificati_e_non_cambia_la_configurazione(self):
        self.prepara()
        prima = self.configurazione()
        os.unlink(self.registro)
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("non vengono rifatti", r.stdout)
        self.assertNotIn("Sono stati creati con altri dati", r.stdout)
        self.assertNotIn("Dockerfile.ca", self.docker_chiamato())
        self.assertEqual(self.configurazione(), prima)

    def test_senza_i_dati_dell_autorita_non_tocca_nulla(self):
        for manca, storto in (("RADICE", None), ("ORGANIZZAZIONE", None), ("PAESE", "it"), ("CITTA", "Varese/Como"),
                              ("INTERMEDIA", "prova-radice"), ("INTERMEDIA", "takserver"), ("RADICE", "abc")):
            with self.subTest(manca=manca, storto=storto):
                self.risposte = dict(RISPOSTE)
                if storto is None:
                    del self.risposte[manca]
                else:
                    self.risposte[manca] = storto
                r = self.prepara()
                self.assertEqual(r.returncode, 1)
                self.assertIn("ERRORE:", r.stdout)
                self.assertFalse(os.path.exists(self.aperto))
                self.assertNotIn("build ", self.docker_chiamato())

    def test_un_certificato_del_server_con_il_nome_di_prima_resta_e_lo_dice(self):
        self.assertEqual(self.prepara().returncode, 0)
        os.rename(os.path.join(self.files, NOME_SERVER + ".jks"), os.path.join(self.files, "takserver.jks"))
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('porta il nome "takserver" e non takserver.prova.esempio.org', r.stdout)
        self.assertIn('keystoreFile="/opt/tak/certs/files/takserver.jks"', self.configurazione())    # segue quello che c'e'

    # ---- il certificato pubblico sulla porta dell'arruolamento (guida, Appendice E)

    def certificato_dell_ingresso(self, giorni="40"):
        """Quello che l'ingresso lascia quando ha ottenuto il certificato pubblico: catena e chiave."""
        cartella = os.path.join(self.pubblici, "acme-v02.api.letsencrypt.org-directory", NOME_SERVER)
        os.makedirs(cartella, exist_ok=True)
        r = subprocess.run(["openssl", "req", "-new", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                            "-keyout", NOME_SERVER + ".key", "-out", NOME_SERVER + ".crt", "-days", giorni,
                            "-subj", "/CN=" + NOME_SERVER], cwd=cartella, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def arruolamento(self):
        """Le due funzioni che il passo dopo l'accensione chiama per il certificato pubblico."""
        comandi = ('source "$1/comune.sh"; source "$1/arruolamento.sh"; certificato_dell_arruolamento || exit 1; '
                   'scrivi_il_connettore_dell_arruolamento || exit 1; echo "cambiati: [$LE_CAMBIATO] [$CONNETTORE_CAMBIATO]"')
        return subprocess.run(["bash", "-c", comandi, "prova", os.path.join(RADICE, "moduli", "nucleo-tak", "servizi")],
                              env=self.ambiente(), capture_output=True, text=True)

    def test_il_certificato_pubblico_va_sulla_porta_dell_arruolamento_e_solo_li(self):
        self.assertEqual(self.prepara().returncode, 0)
        self.certificato_dell_ingresso()
        os.unlink(self.registro)
        r = self.arruolamento()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("cambiati: [si] [si]", r.stdout)
        testo, chiamate = self.configurazione(), self.docker_chiamato()
        # come nella guida: il deposito sul connettore 8446
        self.assertIn('<connector port="8446" clientAuth="false" _name="cert_https" keystore="JKS" '
                      'keystoreFile="certs/files/letsencrypt-server-cert.jks" keystorePass="segreto-dei-certificati"/>', testo)
        self.assertIn('<!-- <connector port="8446" _name="vecchio"/> -->', testo)
        self.assertIn('<connector port="8443" _name="https"/>', testo)
        # e mai nella voce <tls> ne' tra le autorita' di cui fidarsi
        self.assertEqual(testo.count("letsencrypt"), 1)
        self.assertIn("truststore-prova-intermedia.jks", testo)
        self.assertTrue(os.path.isfile(os.path.join(self.files, "letsencrypt-server-cert.jks")))
        self.assertFalse(os.path.exists(os.path.join(self.files, "letsencrypt-server-cert.p12")))    # il passaggio intermedio non resta
        self.assertIn("run --rm --network none --user 0:0 --entrypoint /bin/bash -e P -v " + self.files + ":/lavoro "
                      "takit/takserver:corrente -c", chiamate)
        self.assertIn('-deststoretype JKS -deststorepass:env P', chiamate)
        self.assertIn("ambiente di keytool: P=c-e", chiamate)
        self.assertNotIn("segreto-dei-certificati", r.stdout + r.stderr + chiamate)
        # rilanciato non rifa' nulla; quando l'ingresso rinnova il certificato, si'
        r = self.arruolamento()
        self.assertIn("gia' a posto", r.stdout)
        self.assertIn("cambiati: [] []", r.stdout)
        self.certificato_dell_ingresso(giorni="80")
        self.assertIn("cambiati: [si] []", self.arruolamento().stdout)

    def test_senza_certificato_pubblico_lo_dice_e_non_tocca_la_configurazione(self):
        self.assertEqual(self.prepara().returncode, 0)
        prima = self.configurazione()
        r = self.arruolamento()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("non c'e' ancora", r.stdout)
        self.assertIn("Il nome takserver.prova.esempio.org non esiste", r.stdout)
        self.assertIn("cambiati: [] []", r.stdout)
        self.assertEqual(self.configurazione(), prima)

    def con_il_server(self, file, acceso=True, porta=None, **in_piu):
        """Lancia un file del modulo con un server cifrato finto al posto della porta 8443 del TAK Server (o, se e' data,
        con la porta di un server finto). Restituisce il risultato e, in ordine, le chiamate a Docker che contano.
        Dalla alfa.30 una porta che si apre soltanto non basta: il TAK Server deve cominciare un collegamento cifrato."""
        ambiente = dict(dict(self.ambiente(), TAKIT_PORTA_DEL_SERVER=str(porta or finto.server_tls(self)), TAKIT_ATTESA_RIAVVIO="0",
                             TAKIT_ATTESA_PARTI="0", TAKIT_ATTESA_SERVIZI="0.3"), **in_piu)
        segno = os.path.join(self.dati, "server-acceso")
        if acceso:
            with open(segno, "w") as f:
                f.write("")
        elif os.path.exists(segno):
            os.unlink(segno)
        if os.path.exists(self.registro):
            os.unlink(self.registro)
        r = subprocess.run(["bash", os.path.join(RADICE, "moduli", "nucleo-tak", *file)],
                           env=ambiente, capture_output=True, text=True)
        # in ordine: il contenitore di keytool, il riavvio, la registrazione dell'amministratore.
        # (Il certificato per gli altri moduli, che viene dopo, ha le sue prove: qui non si conta.)
        return r, [nome for riga in self.docker_chiamato().splitlines()
                   for inizio, nome in (("run --rm ", "run keytool"), ("restart ", "restart"), ("exec takit-", "exec certmod"))
                   if riga.startswith(inizio) and "-e CAPASS" not in riga and "takit-servizi.pem" not in riga
                   and " psql " not in riga]        # le domande al database sul suo diario (alfa.54): prova_database_tak

    def dopo(self, **in_piu):
        """Il passo dopo l'accensione."""
        return self.con_il_server(("servizi", "dopo.sh"), **in_piu)

    def pubblico(self, di_notte=False, **altro):
        """Il pulsante "Aggiorna il certificato pubblico dell'arruolamento": a mano, o dal giro di notte."""
        return self.con_il_server(("azioni", "certificato-pubblico.sh"), **({"TAKIT_DI_NOTTE": "1"} if di_notte else {}), **altro)

    def test_di_notte_il_certificato_rinnovato_arriva_al_server_che_riparte(self):
        self.assertEqual(self.prepara().returncode, 0)
        self.certificato_dell_ingresso()
        r, chiamate = self.dopo()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # una notte qualunque: niente di nuovo, non dice niente e non tocca niente
        r, chiamate = self.pubblico(di_notte=True)
        self.assertEqual((r.returncode, r.stdout, chiamate), (0, "", []), r.stderr)
        # l'ingresso ha rinnovato: deposito nuovo, un riavvio, e lo dice
        self.certificato_dell_ingresso(giorni="80")
        r, chiamate = self.pubblico(di_notte=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(chiamate, ["run keytool", "restart"])
        self.assertIn("✔ Certificato pubblico nuovo sulla porta dell'arruolamento", r.stdout)
        self.assertIn("ripartito", r.stdout)
        self.assertNotIn("segreto-dei-certificati", r.stdout + r.stderr)
        # la notte dopo e' di nuovo tutto fermo
        r, chiamate = self.pubblico(di_notte=True)
        self.assertEqual((r.returncode, r.stdout, chiamate), (0, "", []))

    def test_premuto_a_mano_il_pulsante_del_certificato_pubblico_risponde_sempre(self):
        self.assertEqual(self.prepara().returncode, 0)
        r, chiamate = self.pubblico()                          # l'ingresso non ha ancora il certificato
        self.assertEqual(r.returncode, 1)
        self.assertIn("non c'e' ancora", r.stdout)
        self.assertEqual(chiamate, [])
        self.certificato_dell_ingresso()
        r, chiamate = self.pubblico()
        self.assertEqual((r.returncode, chiamate), (0, ["run keytool", "restart"]), r.stdout + r.stderr)
        r, chiamate = self.pubblico()
        self.assertEqual((r.returncode, chiamate), (0, []))
        self.assertIn("gia' il piu' recente", r.stdout)
        r, chiamate = self.pubblico(acceso=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("non e' acceso", r.stdout)

    def test_di_notte_non_si_lamenta_di_quello_che_e_spento_o_non_c_e_mai_stato(self):
        self.assertEqual(self.prepara().returncode, 0)
        r, chiamate = self.pubblico(di_notte=True)             # un server senza nome pubblico: nessun certificato, mai
        self.assertEqual((r.returncode, r.stdout, chiamate), (0, "", []), r.stderr)
        self.certificato_dell_ingresso()
        r, chiamate = self.pubblico(di_notte=True, acceso=False)     # spento apposta: non lo si riaccende
        self.assertEqual((r.returncode, r.stdout, chiamate), (0, "", []), r.stderr)

    def test_un_certificato_pubblico_che_l_ingresso_non_rinnova_fa_rumore_anche_di_notte(self):
        self.assertEqual(self.prepara().returncode, 0)
        self.certificato_dell_ingresso(giorni="90")
        self.assertEqual(self.dopo()[0].returncode, 0)
        cartella = os.path.join(self.pubblici, "acme-v02.api.letsencrypt.org-directory", NOME_SERVER)
        # lo stesso certificato, guardato quando gli restano 10 giorni su 90: l'ingresso avrebbe dovuto rinnovarlo da venti
        orologio = os.path.join(self.dati, "bin")
        os.makedirs(orologio)
        with open(os.path.join(orologio, "date"), "w") as f:
            f.write('#!/bin/bash\nif [ "$*" = "+%s" ]; then echo $(( $(/bin/date +%s) + 80 * 86400 )); else exec /bin/date "$@"; fi\n')
        os.chmod(os.path.join(orologio, "date"), 0o755)
        r, chiamate = self.pubblico(di_notte=True, PATH=orologio + os.pathsep + os.environ["PATH"])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("l'ingresso non l'ha ancora rinnovato", r.stdout)
        self.assertEqual(chiamate, [])
        self.assertTrue(os.path.isdir(cartella))

    def test_dopo_l_accensione_il_server_riparte_solo_se_il_certificato_pubblico_e_cambiato(self):
        self.assertEqual(self.prepara().returncode, 0)
        # senza certificato pubblico: nessun riavvio, e l'installazione riesce lo stesso
        r, chiamate = self.dopo()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("non c'e' ancora", r.stdout)
        self.assertEqual(chiamate, ["exec certmod"])
        # dalla alfa.54 guarda anche come il database tratta il suo diario; se il database non lo dice va avanti lo stesso
        self.assertIn("== Diario del database", r.stdout)
        self.assertIn("exec takit-nucleo-tak-db-1 psql -U postgres -d postgres -AXqtc show archive_mode", self.docker_chiamato())
        self.assertLess(r.stdout.index("== Diario del database"), r.stdout.index("== Amministratore"))
        # arriva il certificato: deposito, un riavvio, poi l'amministratore
        self.certificato_dell_ingresso()
        r, chiamate = self.dopo()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(chiamate, ["run keytool", "restart", "exec certmod"])
        self.assertLess(r.stdout.index("== Avvio del TAK Server"), r.stdout.index("== Certificato pubblico"))   # prima lo si lascia partire
        self.assertIn('keystoreFile="certs/files/letsencrypt-server-cert.jks"', self.configurazione())
        # tutto a posto: non si riavvia piu'
        r, chiamate = self.dopo()
        self.assertEqual(chiamate, ["exec certmod"])
        # chi ha appena rifatto i certificati chiede comunque un riavvio, uno solo
        r, chiamate = self.dopo(TAKIT_RIAVVIA="si")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(chiamate, ["restart", "exec certmod"])
        self.assertNotIn("segreto-dei-certificati", r.stdout + r.stderr)

    # ---- il certificato di amministratore per gli altri moduli dello stack (interfaccia "tak-api")

    def per_i_servizi(self, nome=""):
        return os.path.join(self.dati, "nucleo-tak", "per-i-servizi", nome)

    def apre(self, file, password):
        return subprocess.run(["openssl", "pkcs12", "-in", file, "-passin", "env:P", "-noout"], capture_output=True,
                              env={"PATH": os.environ["PATH"], "P": password}).returncode == 0

    def test_dopo_l_accensione_gli_altri_moduli_trovano_un_certificato_tutto_loro(self):
        self.assertEqual(self.prepara().returncode, 0)
        r, _ = self.dopo()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLess(r.stdout.index("== Amministratore"), r.stdout.index("== Certificato per gli altri moduli"))
        chiamate = self.docker_chiamato()
        # creato dallo script ufficiale, nel contenitore dei certificati, sulla cartella dei certificati del server
        self.assertIn(f"-v {self.files}:/tak/certs/files takit/tak-ca:corrente", chiamate)
        self.assertIn('./makeCert.sh client "$NOME"', chiamate)
        self.assertIn("ambiente del certificato: NOME=takit-servizi STATE=Lombardia ORGANIZATION=Ente di Prova CAPASS=c-e", chiamate)
        # registrato come amministratore con il comando della guida
        self.assertIn("java -jar utils/UserManager.jar certmod -A certs/files/takit-servizi.pem", chiamate)
        # la copia per gli altri moduli si apre con la sua password, non con quella dei certificati del server
        copia = self.per_i_servizi("takit-servizi.p12")
        self.assertTrue(self.apre(copia, "segreto-dei-servizi"))
        self.assertFalse(self.apre(copia, "segreto-dei-certificati"))
        with open(os.path.join(self.files, "ca.pem"), "rb") as f, open(self.per_i_servizi("ca.pem"), "rb") as g:
            self.assertEqual(f.read(), g.read())
        for nome in ("takit-servizi.p12", "ca.pem"):
            self.assertEqual(stat.S_IMODE(os.stat(self.per_i_servizi(nome)).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.per_i_servizi()).st_mode), 0o700)
        for segreto in ("segreto-dei-servizi", "segreto-dei-certificati"):
            self.assertNotIn(segreto, r.stdout + r.stderr + chiamate)
        # una seconda volta: non si rifa' nulla, si registra soltanto di nuovo
        prima = os.stat(copia).st_mtime_ns
        r, _ = self.dopo()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("la copia e' gia' a posto", r.stdout)
        self.assertNotIn("makeCert.sh", self.docker_chiamato())
        self.assertEqual(os.stat(copia).st_mtime_ns, prima)

    def test_con_il_certificato_dei_moduli_si_fa_al_tak_server_la_prima_domanda(self):
        import http.server
        import ssl
        import threading
        self.assertEqual(self.prepara().returncode, 0)
        # un TAK Server finto, con un certificato firmato dall'intermedia: risponde la sua versione, con calma
        def openssl(*argomenti):
            r = subprocess.run(["openssl", *argomenti], cwd=self.files, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        openssl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", "finto.key",
                "-out", "finto.csr", "-subj", "/CN=un-altro-nome")
        openssl("x509", "-req", "-in", "finto.csr", "-CA", "prova-intermedia.pem", "-CAkey", "prova-intermedia.key", "-out", "finto.pem",
                "-days", "2", "-set_serial", "9")
        with open(os.path.join(self.files, "root-ca.pem")) as f, open(os.path.join(self.files, "ca.pem"), "a") as g:
            g.write(f.read())                                     # come quello vero: intermedia e radice
        prova = self
        self.codice = 200

        class Tak(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                prova.chiesto = self.path
                self.send_response(prova.codice)
                self.end_headers()
                self.wfile.write(b"5.8-RELEASE-103")

            def log_message(self, *a):
                pass

        contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contesto.load_cert_chain(os.path.join(self.files, "finto.pem"), os.path.join(self.files, "finto.key"))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Tak)
        server.socket = contesto.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        r, _ = self.con_il_server(("servizi", "dopo.sh"), porta=server.server_address[1], TAKIT_ATTESA_SERVIZI="20")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"✔ il TAK Server risponde a quel certificato \(versione 5\.8-RELEASE-103, risposta in \d+ secondi\)")
        self.assertEqual(self.chiesto, "/Marti/api/version")
        # un rifiuto si dice, ma non ferma l'installazione del TAK Server
        self.codice = 403
        r, _ = self.con_il_server(("servizi", "dopo.sh"), porta=server.server_address[1], TAKIT_ATTESA_SERVIZI="20")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("! Il TAK Server non accetta il certificato per gli altri moduli (risposta 403)", r.stdout)
        # una porta dove nessuno parla cifrato, o chiusa: lo dice e va avanti (e' il caso di tutte le altre prove)
        r, _ = self.dopo()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("! Non riesco a entrare nel TAK Server con il certificato per gli altri moduli: il collegamento cifrato non riesce", r.stdout)
        self.assertNotIn("segreto-dei-certificati", r.stdout + r.stderr)

    def test_se_cambia_la_password_o_il_certificato_la_copia_per_gli_altri_moduli_si_rifa(self):
        self.assertEqual(self.prepara().returncode, 0)
        self.assertEqual(self.dopo()[0].returncode, 0)
        copia = self.per_i_servizi("takit-servizi.p12")
        # la password dei moduli e' cambiata
        with open(self.segreti) as f:
            testo = f.read()
        with open(self.segreti, "w") as f:
            f.write(testo.replace("segreto-dei-servizi", "un-altro-segreto"))
        r, _ = self.dopo()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.apre(copia, "un-altro-segreto"))
        self.assertIn("premi \"Aggiorna l'installazione\" nella sua pagina", r.stdout)     # il portale deve prendere quello nuovo
        # i certificati sono stati rifatti: quello di prima non c'e' piu', se ne fa un altro e la copia lo segue
        with open(self.per_i_servizi("takit-servizi.sha256")) as f:
            impronta = f.read()
        for nome in ("takit-servizi.pem", "takit-servizi.key"):
            os.unlink(os.path.join(self.files, nome))
        r, _ = self.dopo()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(self.per_i_servizi("takit-servizi.sha256")) as f:
            self.assertNotEqual(f.read(), impronta)
        self.assertTrue(self.apre(copia, "un-altro-segreto"))

    def test_i_guasti_del_certificato_per_gli_altri_moduli_si_dicono(self):
        self.assertEqual(self.prepara().returncode, 0)
        for segno, atteso in (("makecert-rotto", "lo script del pacchetto non ha creato il certificato"),
                              ("certmod-rotto", "non sono riuscito a registrare il certificato per gli altri moduli")):
            with open(os.path.join(self.dati, segno), "w") as f:
                f.write("")
            r, _ = self.dopo()
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn(atteso, r.stdout)
            self.assertFalse(os.path.exists(self.per_i_servizi("takit-servizi.p12")))
            os.unlink(os.path.join(self.dati, segno))
        # senza il segreto non si fa nulla, e si dice come rimediare
        with open(self.segreti) as f:
            testo = f.read()
        with open(self.segreti, "w") as f:
            f.write(testo.replace("TAK_SERVIZI_PASSWORD=segreto-dei-servizi\n", ""))
        r, _ = self.dopo()
        self.assertEqual(r.returncode, 1)
        self.assertIn("manca TAK_SERVIZI_PASSWORD", r.stdout)

    def test_l_intermedia_non_puo_chiamarsi_come_il_certificato_dei_moduli(self):
        self.risposte["INTERMEDIA"] = "takit-servizi"
        r = self.prepara(intermedia="takit-servizi")
        self.assertEqual(r.returncode, 1)
        self.assertIn("e' un nome che il TAK Server usa gia'", r.stdout)

    # ---- utenti e gruppi dall'elenco (LDAP) del login

    def con_l_elenco(self):
        """Su questo server c'e' un login installato che offre l'elenco, e il suo segreto."""
        with open(self.segreti, "a") as f:
            f.write("LDAP_SERVIZIO_PASSWORD=segreto-dell-elenco\n")
        self.in_piu = {"TAKIT_INTERFACCE_PRONTE": "accesso-protetto https ldap oidc"}

    def test_senza_un_login_utenti_e_gruppi_restano_quelli_del_tak_server(self):
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("non c'e' un login con l'elenco", r.stdout)
        testo = self.configurazione()
        self.assertIn("    <auth>\n", testo)
        self.assertNotIn("takit-elenco", testo)

    def test_con_il_login_il_tak_server_legge_utenti_e_gruppi_dall_elenco(self):
        self.con_l_elenco()
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("da adesso il TAK Server li legge dall'elenco del login", r.stdout)
        testo = self.configurazione()
        # nome e password si controllano sull'elenco; il resto della voce <auth> resta com'era
        self.assertIn('<auth default="ldap" x509groups="true" x509addAnonymous="false" x509useGroupCache="true" '
                      'x509useGroupCacheDefaultActive="true" x509checkRevocation="true">', testo)
        self.assertIn('<File location="UserAuthenticationFile.xml"/>', testo)
        self.assertIn("<!-- Example OpenLDAP -->", testo)
        # la voce dell'elenco, come nell'esempio ufficiale (indirizzo, nome utente, intervallo, stile DS) piu' l'utente di servizio
        voce = [x for x in testo.split("\n") if x.strip().startswith("<ldap ")]
        self.assertEqual(len(voce), 1)
        for pezzo in ('url="ldap://takit-elenco:3389"', 'userstring="cn={username},ou=users,dc=takldap"', 'updateinterval="60"',
                      'style="DS"', 'groupprefix="cn=tak_"', 'groupNameExtractorRegex="cn=tak_(.*?)(?:,|$)"',
                      'serviceAccountDN="cn=adm_ldapservice,ou=users,dc=takldap"', 'serviceAccountCredential="segreto-dell-elenco"',
                      'dnAttributeName="DN"', 'nameAttr="CN"',
                      'groupBaseRDN="ou=groups,dc=takldap"', 'userBaseRDN="ou=users,dc=takldap"'):
            self.assertIn(pezzo, voce[0])
        # per lo schema del file l'elenco viene prima della voce <File>
        self.assertLess(testo.index("<ldap url="), testo.index("<File location="))
        self.assertNotIn("segreto-dell-elenco", r.stdout + r.stderr)
        # a server spento non serve segnare un riavvio; rilanciata, non cambia nulla
        self.assertFalse(os.path.exists(os.path.join(self.dati, "nucleo-tak", "da-riavviare")))
        r = self.prepara()
        self.assertIn("utenti e gruppi: dall'elenco del login", r.stdout)
        self.assertEqual(self.configurazione(), testo)

    def test_se_la_configurazione_cambia_a_server_acceso_il_passo_dopo_lo_riavvia_una_volta(self):
        self.assertEqual(self.prepara().returncode, 0)             # installato quando il login non c'era
        with open(os.path.join(self.dati, "server-acceso"), "w") as f:
            f.write("")
        self.con_l_elenco()
        self.assertEqual(self.prepara().returncode, 0)             # "Aggiorna l'installazione", adesso che il login c'e'
        segno = os.path.join(self.dati, "nucleo-tak", "da-riavviare")
        self.assertTrue(os.path.exists(segno))
        r, chiamate = self.dopo()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([x for x in chiamate if x == "restart"], ["restart"])
        self.assertFalse(os.path.exists(segno))
        self.assertIn("il TAK Server raggiunge l'elenco del login", r.stdout)
        self.assertIn("exec takit-nucleo-tak-server-1 bash -c (exec 3<>/dev/tcp/takit-elenco/3389)", self.docker_chiamato())
        r, chiamate = self.dopo()                                   # la volta dopo non c'e' piu' niente da rileggere
        self.assertNotIn("restart", chiamate)

    def test_la_federazione_con_il_deposito_di_prima_si_corregge_e_il_server_riparte_una_volta(self):
        """Un TAK Server installato prima della alfa.25: nella federazione c'e' ancora takserver.jks del file di esempio.
        "Aggiorna l'installazione" a server acceso lo corregge e lascia il segno per ripartire."""
        self.assertEqual(self.prepara().returncode, 0)
        configurazione = os.path.join(self.aperto, "tak", "CoreConfig.xml")
        with open(configurazione) as f:
            testo = f.read()
        nome = "takserver.prova.esempio.org.jks"
        inizio = testo.index("<federation-server")
        testo = testo[:inizio] + testo[inizio:].replace(f"certs/files/{nome}", "certs/files/takserver.jks", 1)
        with open(configurazione, "w") as f:
            f.write(testo)
        with open(os.path.join(self.dati, "server-acceso"), "w") as f:
            f.write("")
        self.assertEqual(self.prepara().returncode, 0)
        self.assertIn(f'keystoreFile="certs/files/{nome}"', self.configurazione()[self.configurazione().index("<federation-server"):])
        self.assertTrue(os.path.exists(os.path.join(self.dati, "nucleo-tak", "da-riavviare")))
        os.unlink(os.path.join(self.dati, "nucleo-tak", "da-riavviare"))
        self.assertEqual(self.prepara().returncode, 0)          # niente da cambiare: niente da far ripartire
        self.assertFalse(os.path.exists(os.path.join(self.dati, "nucleo-tak", "da-riavviare")))

    def test_dove_c_e_l_elenco_il_pulsante_dell_utente_dice_dove_si_creano_gli_utenti(self):
        self.con_l_elenco()
        self.assertEqual(self.prepara().returncode, 0)
        with open(os.path.join(self.dati, "server-acceso"), "w") as f:
            f.write("")
        os.unlink(self.registro)
        r = self.utente("mario-rossi\nCima-Rosa-Vento-2026!\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("utenti e password stanno nel login", r.stdout)
        self.assertIn("li gestisce il portale", r.stdout)
        self.assertNotIn("usermod", self.docker_chiamato())

    def utente(self, ingresso):
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "nucleo-tak", "azioni", "utente.sh")],
                              input=ingresso, env=self.ambiente(), capture_output=True, text=True)

    def test_un_utente_per_l_arruolamento_si_crea_con_il_comando_della_guida(self):
        self.assertEqual(self.prepara().returncode, 0)
        r = self.utente("mario-rossi\nUna-Password-Lunga-42\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("non e' acceso", r.stdout)
        with open(os.path.join(self.dati, "server-acceso"), "w") as f:
            f.write("")
        os.unlink(self.registro)
        for ingresso, perche in (("mario-rossi\ncorta-1A\n", "almeno 15 caratteri"), ("mario-rossi\ntuttaminuscola-senza-cifre\n", "almeno 15"),
                                 ("mario-rossi\nSenzaNessunSegno12345\n", "una cifra e un segno"),
                                 ("mario-rossi\nCon Solo Uno Spazio 12345\n", "I segni che accetta"),
                                 ("due parole\nUna-Password-Lunga-42\n", "nome utente"), ("", "nome utente")):
            r = self.utente(ingresso)
            self.assertEqual(r.returncode, 1, ingresso)
            self.assertIn(perche, r.stdout)
        self.assertNotIn("usermod", self.docker_chiamato())
        r = self.utente("mario-rossi\nUna-Password-Lunga-42\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        chiamate = self.docker_chiamato()
        self.assertIn('java -jar utils/UserManager.jar usermod -p "$P" "$U"', chiamate)
        self.assertIn("ambiente di usermod: U=mario-rossi P=c-e", chiamate)
        self.assertNotIn("Una-Password-Lunga-42", r.stdout + r.stderr + chiamate)
        self.assertIn("takserver.prova.esempio.org", r.stdout)
        self.assertIn("certificato pubblico per l'arruolamento non c'e' ancora", r.stdout)

    def test_i_certificati_fatti_con_altri_dati_restano_e_lo_dice(self):
        self.assertEqual(self.prepara().returncode, 0)
        prima = self.configurazione()
        self.risposte["RADICE"], self.risposte["INTERMEDIA"] = "altra-radice", "altra-intermedia"
        os.unlink(self.registro)
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('Sono stati creati con altri dati: radice "prova-radice", intermedia "prova-intermedia".', r.stdout)
        self.assertIn("Rifai autorita' e certificati", r.stdout)
        self.assertNotIn("Dockerfile.ca", self.docker_chiamato())
        self.assertEqual(self.configurazione(), prima)       # la configurazione segue quello che c'e' sul disco

    def test_se_gli_script_del_pacchetto_non_fanno_l_intermedia_si_ferma(self):
        r = self.prepara(intermedia="")         # come farebbe un pacchetto i cui script si comportano diversamente
        self.assertEqual(r.returncode, 1)
        self.assertIn("non sono quelli attesi", r.stdout)
        self.assertNotIn("Dockerfile.hardened", self.docker_chiamato())

    def test_se_una_costruzione_fallisce_si_vede_il_motivo_e_non_tutto_il_resto(self):
        self.scrivi_docker('[ "$1" = build ] && { for i in $(seq 1 3000); do echo "riga di costruzione $i"; done; '
                           'echo "Error: pacchetto introvabile"; exit 1; }')
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Error: pacchetto introvabile", r.stdout)
        self.assertNotIn("riga di costruzione 100\n", r.stdout)
        self.assertLess(r.stdout.count("\n"), 70)
        with open(os.path.join(self.dati, "nucleo-tak", "costruzione", "certificati.log")) as f:
            self.assertIn("riga di costruzione 1\n", f.read())

    def test_senza_il_costruttore_nuovo_si_ferma_subito_e_dice_come_metterlo(self):
        self.scrivi_docker('[ "$1" = buildx ] && exit 1')      # un Docker senza "buildx", come quello del primo server di prova
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("apt-get install -y docker-buildx", r.stdout)
        self.assertNotIn("build ", self.docker_chiamato(), "senza il costruttore giusto non deve costruire niente")
        self.assertFalse(os.path.exists(self.aperto), "si deve fermare prima di toccare qualsiasi cosa")

    def test_senza_segreti_si_ferma(self):
        with open(self.segreti, "w") as f:
            f.write("TAK_DB_PASSWORD=solo-questo\n")
        self.assertEqual(self.prepara().returncode, 1)
        self.assertFalse(os.path.exists(self.aperto))
        with open(self.segreti, "w") as f:
            f.write("TAK_DB_PASSWORD=uno-qualsiasi\nTAK_CERT_PASSWORD=un-altro-ancora\n")
        self.assertEqual(self.prepara().returncode, 0)

    def test_un_pacchetto_caricato_diverso_non_cambia_quello_in_uso(self):
        # passare a un pacchetto nuovo lo fa il pulsante "Aggiorna il TAK Server al pacchetto caricato" (azioni/pacchetto.py):
        # la preparazione resta con il pacchetto in uso e le sue immagini, e lo dice
        self.assertEqual(self.prepara().returncode, 0)
        with open(os.path.join(self.aperto, ".pacchetto"), "w") as f:
            f.write("takserver-docker-hardened-9.8-RELEASE-7\n")
        os.unlink(self.registro)
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pacchetto takserver-docker-hardened-9.8-RELEASE-7 gia' aperto", r.stdout)
        self.assertIn("caricato un altro pacchetto (takserver-docker-hardened-9.9-RELEASE-1)", r.stdout)
        self.assertIn("\"Aggiorna il TAK Server al pacchetto caricato\"", r.stdout)
        chiamate = self.docker_chiamato()
        self.assertIn("-t takit/takserver:takserver-docker-hardened-9.8-RELEASE-7 -f docker/Dockerfile.hardened-takserver .",
                      chiamate)
        self.assertIn("tag takit/tak-db:takserver-docker-hardened-9.8-RELEASE-7 takit/tak-db:corrente", chiamate)
        self.assertNotIn("9.9-RELEASE-1", chiamate)
        # un pacchetto ricostruito (immagini rifatte con gli aggiornamenti di sicurezza) ha un'etichetta sua
        with open(os.path.join(self.aperto, ".etichetta"), "w") as f:
            f.write("takserver-docker-hardened-9.8-RELEASE-7-r20261121090000\n")
        os.unlink(self.registro)
        self.assertEqual(self.prepara().returncode, 0)
        self.assertIn("tag takit/takserver:takserver-docker-hardened-9.8-RELEASE-7-r20261121090000 takit/takserver:corrente",
                      self.docker_chiamato())
        # col pacchetto gia' aperto, quello caricato non serve
        self.in_piu = {"TAKIT_PACCHETTO": ""}
        self.assertEqual(self.prepara().returncode, 0)

    def test_un_aggiornamento_del_pacchetto_interrotto_nello_scambio_non_si_tocca(self):
        self.assertEqual(self.prepara().returncode, 0)
        diario = os.path.join(self.dati, "nucleo-tak", "aggiornamento.json")
        with open(diario, "w") as f:
            f.write('{"fase": "avvio"}')
        # con la cartella in uso al suo posto si prepara quella (lo fa anche l'aggiornamento, per accendere)
        self.assertEqual(self.prepara().returncode, 0)
        # senza, verrebbe riaperta da capo, con certificati nuovi: no
        os.rename(self.aperto, os.path.join(self.dati, "nucleo-tak", "pacchetto-nuovo"))
        r = self.prepara()
        self.assertEqual(r.returncode, 1)
        self.assertIn("si e' interrotto a meta'", r.stdout)
        self.assertIn("\"Torna al pacchetto di prima\"", r.stdout)
        self.assertFalse(os.path.exists(self.aperto))
        # lo stesso con il pacchetto di prima messo da parte e il diario gia' tolto
        os.unlink(diario)
        os.makedirs(os.path.join(self.dati, "nucleo-tak", "prima", "pacchetto"))
        self.assertEqual(self.prepara().returncode, 1)
        self.assertFalse(os.path.exists(self.aperto))

    def test_rifare_i_certificati_mette_da_parte_quelli_di_prima_e_aggiorna_la_configurazione(self):
        # la situazione del primo server di prova: una radice sola, nessuna intermedia, dati mai chiesti
        self.assertEqual(self.prepara().returncode, 0)
        shutil.rmtree(self.files)
        autorita_finta(self.files, "takit-ca", "", server="takserver")
        shutil.rmtree(self.fatti)
        autorita_finta(self.fatti, "prova-radice", "prova-intermedia")
        os.unlink(self.registro)
        r = self.rifai()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('messi da parte (radice "takit-ca", nessuna intermedia)', r.stdout)
        vecchi = os.path.join(self.dati, "nucleo-tak", "certificati-di-prima")
        self.assertEqual(len(os.listdir(vecchi)), 1)
        self.assertTrue(os.path.isfile(os.path.join(vecchi, os.listdir(vecchi)[0], "root-ca.pem")))
        self.assertTrue(os.path.isfile(os.path.join(self.files, "prova-intermedia-signing.jks")))
        testo = self.configurazione()
        self.assertIn("truststore-prova-intermedia.jks", testo)
        self.assertIn('keystoreFile="/opt/tak/certs/files/takserver.prova.esempio.org.jks"', testo)
        self.assertEqual(testo.count('<certificateSigning CA="TAKServer">'), 1)
        self.assertIn("deve rifare l'arruolamento", r.stdout)
        self.assertNotIn("segreto-dei-certificati", r.stdout + r.stderr + self.docker_chiamato())

    def test_se_rifare_i_certificati_non_riesce_tornano_quelli_di_prima(self):
        self.assertEqual(self.prepara().returncode, 0)
        prima = sorted(os.listdir(self.files))
        self.scrivi_docker('[ "$1" = run ] && { echo "gli script si sono fermati"; exit 12; }')
        self.risposte["INTERMEDIA"] = "altra-intermedia"
        r = self.rifai()
        self.assertEqual(r.returncode, 1)
        self.assertIn("gli script si sono fermati", r.stdout)
        self.assertIn("Certificati precedenti ripristinati", r.stdout)
        self.assertEqual(sorted(os.listdir(self.files)), prima)
        self.assertIn("truststore-prova-intermedia.jks", self.configurazione())


if __name__ == "__main__":
    unittest.main()


class ServiziDiSistema(Banco):
    """Formato 8: un modulo i cui servizi sono del server (unita' di systemd), installati e tolti dai suoi file. Lo
    stack li accende, li spegne, li riavvia e ne legge il registro con systemd; Docker non c'entra."""

    def setUp(self):
        self.con_la_radio()

    def con_la_radio(self, indirizzi_in_piu=()):
        self.docker_finto()
        finti = os.path.dirname(self.registro)
        self.sistema, self.spenta = os.path.join(finti, "systemctl.txt"), os.path.join(finti, "spenta")
        for nome, corpo in (("systemctl", f'echo "systemctl $@" >> {self.sistema}\n'
                                          f'[ "$1" = "is-active" ] && [ -f {self.spenta} ] && exit 3\nexit 0'),
                            ("journalctl", f'echo "journalctl $@" >> {self.sistema}\necho riga del diario\nexit 0')):
            with open(os.path.join(finti, nome), "w") as f:
                f.write("#!/bin/sh\n" + corpo + "\n")
            os.chmod(os.path.join(finti, nome), 0o755)
        for nome in ("SYSTEMCTL", "JOURNALCTL"):
            vecchio = getattr(motore, nome)
            setattr(motore, nome, os.path.join(finti, nome.lower()))
            self.addCleanup(setattr, motore, nome, vecchio)
        self.lavori = os.path.join(finti, "lavori.txt")
        installa = (f'#!/bin/sh\necho "installa $RADIO_VERSIONE $TAKIT_IMPIANTO" >> {self.lavori}\n'
                    f'[ -f {finti}/guasto-$RADIO_VERSIONE ] && {{ echo "ERRORE: versione rotta"; exit 1; }}\nexit 0\n')
        togli = f'#!/bin/sh\necho "togli" >> {self.lavori}\necho "  copia messa da parte"\nexit 0\n'
        self.finti = finti
        self.prepara(
            moduli_in_piu={"radio": finto.modulo(
                "radio", formato=8, stato="pronto", richiede=["identita"], usa=["https"],
                servizi={"sistema": ["radio.service", "radio.path"], "prepara": "servizi/installa.sh", "togli": "servizi/togli.sh"},
                versione={"variabile": "RADIO_VERSIONE", "provata": "1.0.0", "novita": {"github": "prova/radio"}},
                indirizzi=[{"tipo": "sottodominio", "valore": "radio", "accesso": "login-amministratori", "porta_locale": 19400},
                           *indirizzi_in_piu])},
            grezzi_in_piu={"moduli/radio/servizi/installa.sh": installa, "moduli/radio/servizi/togli.sh": togli},
            aggiuntivi=["radio"])
        os.makedirs(self.imp.lavoro)
        with open(self.imp.segreti, "a") as f:
            f.write("IDENTITA_DATO=dato-dall-amministratore\n")
        for mid in ("ingresso", "identita"):
            codice, testo = self.fai(mid, "installa")
            self.assertEqual(codice, 0, testo)

    def righe(self, file):
        try:
            with open(file) as f:
                return f.read().strip().split("\n")
        except OSError:
            return []

    def leggi(self, nome):
        with open(os.path.join(self.esce, nome), encoding="utf-8") as f:
            return f.read()

    def test_installa_con_il_suo_file_e_accende_con_systemd(self):
        docker_prima = len(self.chiamate())
        codice, testo = self.fai("radio", "installa")
        self.assertEqual(codice, 0, testo)
        self.assertEqual(self.righe(self.lavori), [f"installa 1.0.0 {self.file}"])
        self.assertEqual(self.righe(self.sistema), ["systemctl enable --now radio.service radio.path",
                                                    "systemctl is-active --quiet radio.service",
                                                    "systemctl is-active --quiet radio.path"])
        self.assertFalse(any("radio" in r for r in self.chiamate()[docker_prima:]))
        # A Docker si chiede una cosa sola: far ripartire l'ingresso, nominando il suo file con "-f". Senza "-f" Docker
        # Compose prende il progetto dai contenitori accesi e li riavvia tutti: e' successo fino alla alfa.51 a ogni
        # installazione della rete radio (laboratorio, 26/11/2026: tutto riavviato a meta' di un ripristino).
        nuove = self.chiamate()[docker_prima:]
        self.assertEqual(len(nuove), 1, nuove)
        self.assertRegex(nuove[0], r" --env-file \S+/ambiente\.env -f \S+/moduli/ingresso/servizi/compose\.yaml restart$")
        self.assertTrue(lib.leggi_installati(self.imp)["radio"]["acceso"])
        self.assertIn("radio.esempio.org {", self.leggi("Caddyfile"))
        self.assertIn("https://radio.esempio.org", self.leggi("login/takit-pagine-protette.yaml"))
        s = lib.carica_stack(self.imp)
        _, dentro, _ = motore.comando_compose(s, self.imp, self.esce)
        self.assertNotIn("radio", dentro)
        self.assertIn("identita", dentro)

    def test_se_non_si_accende_lo_dice(self):
        open(self.spenta, "w").close()
        codice, testo = self.fai("radio", "installa")
        self.assertEqual(codice, 1)
        self.assertIn("non si avviano: radio.service, radio.path", testo)
        self.assertNotIn("radio", lib.leggi_installati(self.imp))

    def test_registro_spegni_riavvia(self):
        self.assertEqual(self.fai("radio", "installa")[0], 0)
        codice, testo = self.fai("radio", "registro")
        self.assertEqual(codice, 0, testo)
        self.assertIn("journalctl --no-pager -n 80 -o short-iso -u radio.service -u radio.path", self.righe(self.sistema))
        self.assertEqual(self.fai("radio", "spegni")[0], 0)
        self.assertEqual(self.righe(self.sistema)[-1], "systemctl disable --now radio.service radio.path")
        self.assertFalse(lib.leggi_installati(self.imp)["radio"]["acceso"])
        self.assertEqual(self.fai("radio", "riavvia")[0], 0)
        self.assertEqual(self.righe(self.sistema)[-1], "systemctl restart radio.service radio.path")
        self.assertTrue(lib.leggi_installati(self.imp)["radio"]["acceso"])

    def trovata(self, versione):
        lib.scrivi_json(self.imp.p("aggiornamenti.json"), {"moduli": {"radio": {"ultima": versione, "nuova": True}}}, 0o644)
        # (23/11/2026) si installano solo le versioni compatibili: qui come se la prova sulla copia fosse passata
        aggiornamenti.scrivi_la_prova(self.imp, "radio", versione, "compatibile", "prova finta",
                                      lib.carica_stack(self.imp).cartella_di["radio"])

    def test_aggiorna_e_se_non_riesce_rimette_quella_di_prima(self):
        self.assertEqual(self.fai("radio", "installa")[0], 0)
        self.trovata("1.1.0")
        codice, testo = self.fai("radio", "aggiorna")
        self.assertEqual(codice, 0, testo)
        self.assertEqual(lib.leggi_json(self.imp.p("versioni.json"))["radio"], "1.1.0")
        self.assertEqual(self.righe(self.lavori)[-1], f"installa 1.1.0 {self.file}")
        open(os.path.join(self.finti, "guasto-1.2.0"), "w").close()
        self.trovata("1.2.0")
        codice, testo = self.fai("radio", "aggiorna")
        self.assertEqual(codice, 1)
        self.assertEqual(self.righe(self.lavori)[-2:], [f"installa 1.2.0 {self.file}", f"installa 1.1.0 {self.file}"])
        self.assertEqual(lib.leggi_json(self.imp.p("versioni.json"))["radio"], "1.1.0")
        self.assertIn("è stata ripristinata la versione 1.1.0, che è in funzione", testo)

    def test_disinstalla_con_il_suo_file_e_non_con_docker(self):
        self.assertEqual(self.fai("radio", "installa")[0], 0)
        docker_prima = len(self.chiamate())
        codice, testo = self.fai("radio", "disinstalla")
        self.assertEqual(codice, 0, testo)
        self.assertEqual(self.righe(self.lavori)[-1], "togli")
        self.assertIn("Che cosa resta sul server lo dice", testo)
        self.assertFalse(any("rm" in r.split() for r in self.chiamate()[docker_prima:]))
        self.assertNotIn("radio", lib.leggi_installati(self.imp))
        self.assertNotIn("radio.esempio.org {", self.leggi("Caddyfile"))


class PagineDiUnElenco(Banco):
    """Formato 8, voce "sottodomini": il modulo installato scrive un elenco (la rete radio: i suoi gateway) e lo stack
    pubblica radio-NOME per ognuno, dietro al login, verso la porta del server scritta nell'elenco (il tunnel)."""

    ELENCO = {"tipo": "sottodomini", "valore": "radio-*", "accesso": "login-amministratori", "elenco": "pagine.json"}
    con_la_radio, righe, leggi = ServiziDiSistema.con_la_radio, ServiziDiSistema.righe, ServiziDiSistema.leggi

    def setUp(self):
        self.con_la_radio([self.ELENCO])
        codice, testo = self.fai("radio", "installa")
        self.assertEqual(codice, 0, testo)

    def elenco(self, pagine, formato=1):
        lib.scrivi_json(os.path.join(self.imp.dati, "radio", "pagine.json"), {"formato": formato, "pagine": pagine}, 0o600)

    def blocco(self, ospite):
        testo = self.leggi("Caddyfile")
        self.assertIn(f"\n{ospite} {{\n", testo)
        return testo.split(f"\n{ospite} {{\n")[1].split("\n}\n")[0]

    def test_un_indirizzo_per_ogni_voce_dell_elenco(self):
        self.assertNotIn("radio-", self.leggi("Caddyfile"))           # niente elenco: niente pagine
        self.elenco([{"nome": "casa", "porta": 19443}, {"nome": "rifugio-2", "porta": 19444},
                     # scartate: nome non valido, porta non valida, doppione, non un oggetto
                     {"nome": "Casa", "porta": 19445}, {"nome": "x_y", "porta": 19446}, {"nome": "basso", "porta": 80},
                     {"nome": "vero", "porta": True}, {"nome": "testo", "porta": "19447"}, {"nome": "casa", "porta": 19448},
                     "radio-tre", {"nome": "-meno", "porta": 19449}])
        prima = len(self.chiamate())
        codice, testo = self.lancia("indirizzi")
        self.assertEqual(codice, 0, testo)
        self.assertIn("radio-casa.esempio.org", testo)
        self.assertIn("2 dagli elenchi dei moduli", testo)
        # l'ingresso riparte (solo lui) per leggere il file nuovo
        nuove = self.chiamate()[prima:]
        self.assertEqual(len(nuove), 1)
        self.assertTrue(nuove[0].startswith("compose --project-name takit"), nuove)
        self.assertTrue(nuove[0].endswith("moduli/ingresso/servizi/compose.yaml restart"), nuove)
        caddy = self.leggi("Caddyfile")
        self.assertEqual(re.findall(r"^(radio-[a-z0-9-]+)\.esempio\.org \{$", caddy, re.M), ["radio-casa", "radio-rifugio-2"])
        b = self.blocco("radio-casa.esempio.org")
        togli, chiedi, manda = (b.index(x) for x in ("request_header -X-Authentik-Username",
                                                      "forward_auth http://127.0.0.1:9000",
                                                      "reverse_proxy https://127.0.0.1:19443 {"))
        self.assertLess(togli, chiedi)
        self.assertLess(chiedi, manda)
        # verso l'apparato fuori dal server: solo il nome di chi e' entrato, niente cookie ne' credenziali
        self.assertIn("\t\t\tcopy_headers X-Authentik-Username\n", b)
        self.assertNotIn("X-Authentik-Jwt\n", b.split("forward_auth")[1])
        for riga in ("\t\t\theader_up -Cookie\n", "\t\t\theader_up -Authorization\n", "\t\t\t\ttls_insecure_skip_verify\n",
                     "\t\t\t\tdial_timeout 5s\n", "\thandle_errors {\n"):
            self.assertIn(riga, b)
        self.assertIn('respond @giu "radio-casa.esempio.org non risponde adesso', b)
        # il login le conosce, solo per gli amministratori, ma non le mette nella pagina iniziale
        login = self.leggi("login/takit-pagine-protette.yaml")
        for pezzo in ('name: "takit-radio-radio-casa"', 'external_host: "https://radio-casa.esempio.org"',
                      'slug: "takit-radio-radio-casa"', 'name: "Radio: casa"', 'meta_launch_url: "blank://blank"',
                      "target: !KeyOf applicazione-takit-radio-radio-casa", "        - !KeyOf fornitore-takit-radio-radio-casa\n",
                      "        - !KeyOf fornitore-takit-radio-radio-rifugio-2\n"):
            self.assertIn(pezzo, login)
        self.assertIn('meta_launch_url: "https://radio.esempio.org/"', login)     # la pagina del modulo resta com'era
        self.assertNotIn("state: absent", login.split("radio-casa")[1])

    def test_un_gateway_tolto_esce_anche_dal_login_e_ci_resta_fuori(self):
        self.elenco([{"nome": "casa", "porta": 19443}, {"nome": "rifugio", "porta": 19444}])
        self.assertEqual(self.lancia("indirizzi")[0], 0)
        self.elenco([{"nome": "casa", "porta": 19443}])
        codice, testo = self.lancia("indirizzi")
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("radio-rifugio", self.leggi("Caddyfile"))
        login = self.leggi("login/takit-pagine-protette.yaml")
        via = login.split("takit-radio-radio-rifugio non c'e' piu'")[1]
        self.assertIn('  - model: authentik_core.application\n    state: absent\n    identifiers:\n      slug: "takit-radio-radio-rifugio"', via)
        self.assertIn('  - model: authentik_providers_proxy.proxyprovider\n    state: absent\n    identifiers:\n'
                      '      name: "takit-radio-radio-rifugio"', via)
        self.assertNotIn("fornitore-takit-radio-radio-rifugio", login)
        with open(os.path.join(self.esce, "login", motore.FILE_PAGINE_ELENCATE)) as f:
            self.assertEqual(json.load(f), {"formato": 1, "pubblicate": ["takit-radio-radio-casa"],
                                            "tolte": ["takit-radio-radio-rifugio"]})
        # se Authentik era fermo, la toglie alla prossima lettura: la voce resta
        self.assertEqual(self.lancia("indirizzi")[0], 0)
        self.assertIn("takit-radio-radio-rifugio non c'e' piu'", self.leggi("login/takit-pagine-protette.yaml"))
        # e se il gateway torna, torna anche la sua pagina
        self.elenco([{"nome": "casa", "porta": 19443}, {"nome": "rifugio", "porta": 19445}])
        self.assertEqual(self.lancia("indirizzi")[0], 0)
        login = self.leggi("login/takit-pagine-protette.yaml")
        self.assertIn("        - !KeyOf fornitore-takit-radio-radio-rifugio\n", login)
        self.assertNotIn("state: absent\n    identifiers:\n      slug: \"takit-radio-radio-rifugio\"", login)
        self.assertIn("reverse_proxy https://127.0.0.1:19445 {", self.blocco("radio-rifugio.esempio.org"))

    def test_le_tolte_tenute_sono_al_massimo_50(self):
        self.elenco([{"nome": f"g{i}", "porta": 20000 + i} for i in range(50)])
        self.assertEqual(self.lancia("indirizzi")[0], 0)
        self.elenco([{"nome": f"h{i}", "porta": 21000 + i} for i in range(50)])
        self.assertEqual(self.lancia("indirizzi")[0], 0)
        self.elenco([])
        self.assertEqual(self.lancia("indirizzi")[0], 0)
        with open(os.path.join(self.esce, "login", motore.FILE_PAGINE_ELENCATE)) as f:
            tolte = json.load(f)["tolte"]
        self.assertEqual(len(tolte), motore.TOLTE_TENUTE)
        self.assertEqual(tolte[0], "takit-radio-radio-h0")         # restano le ultime

    def test_elenchi_che_non_si_possono_leggere(self):
        s = lib.carica_stack(self.imp)
        solo = {"ingresso", "identita", "radio"}
        self.assertEqual(motore.pagine_elencate(s, self.imp, solo), [])           # non c'e'
        self.elenco([{"nome": "casa", "porta": 19443}], formato=2)
        self.assertEqual(motore.pagine_elencate(s, self.imp, solo), [])           # formato sconosciuto
        with open(os.path.join(self.imp.dati, "radio", "pagine.json"), "w") as f:
            f.write("{non e' json")
        self.assertEqual(motore.pagine_elencate(s, self.imp, solo), [])
        self.elenco([{"nome": f"g{i}", "porta": 20000 + i} for i in range(80)])
        self.assertEqual(len(motore.pagine_elencate(s, self.imp, solo)), motore.ELENCO_MAX)
        self.assertEqual(motore.pagine_elencate(s, self.imp, {"ingresso", "identita"}), [])   # modulo non installato

    def test_disinstallato_il_modulo_le_sue_pagine_escono(self):
        self.elenco([{"nome": "casa", "porta": 19443}])
        self.assertEqual(self.lancia("indirizzi")[0], 0)
        codice, testo = self.fai("radio", "disinstalla")
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("radio-casa", self.leggi("Caddyfile"))
        self.assertIn("takit-radio-radio-casa non c'e' piu'", self.leggi("login/takit-pagine-protette.yaml"))

    def test_se_l_ingresso_non_riparte_lo_dice(self):
        self.elenco([{"nome": "casa", "porta": 19443}])
        open(self.guasto, "w").close()
        codice, testo = self.lancia("indirizzi")
        self.assertEqual(codice, 1)
        self.assertIn("l'ingresso non è ripartito", testo)
