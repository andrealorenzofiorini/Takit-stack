"""I nomi delle pagine (20/11/2026, Andrea: "caddy dovrebbe mostrare tutti gli indirizzi degli altri moduli, eventualmente
modificabili"): la voce "nomi" dell'impianto, l'ingresso e il login che la seguono, il pulsante "Cambia il nome di una
pagina" dell'ingresso (con un motore finto, un DNS finto e risposte finte) e quello che la console mostra."""
import json
import os
import subprocess
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402

PROGRAMMA = os.path.join(RADICE, "moduli", "ingresso", "azioni", "indirizzi.py")
DOMINIO = "lab.prova.example"
QUESTO = "192.0.2.10"
INSTALLATI = ("ingresso", "identita", "nucleo-tak", "portale")

# Il motore finto: annota come e' stato chiamato e fa rispondere i nomi come farebbe l'ingresso vero. Con --prova il nome
# in prova risponde la sua riga (salvo FINTO_SENZA_CERTIFICATO); senza, ogni pagina rinominata risponde al nome scelto e
# il suo nome di fabbrica porta li'. Con FINTO_SBAGLIA=parola esce con 1 quando la parola e' tra gli argomenti.
MOTORE_FINTO = r'''
import json, os, sys
a = sys.argv[1:]
with open(os.environ["FINTO_REGISTRO"], "a") as f:
    f.write(" ".join(a) + "\n")
print("== Indirizzi dei moduli")
if os.environ.get("FINTO_SBAGLIA") and os.environ["FINTO_SBAGLIA"] in a:
    print("ERRORE: finto")
    sys.exit(1)
imp = json.load(open(a[a.index("--impianto") + 1]))
dominio, nomi = imp["dominio"], imp.get("nomi", {})
r = {dominio: [200, "takit: ingresso acceso", ""]}
for chiave in ("sistema/admin", "portale/takportal", "flussi/flussi"):
    fabbrica = chiave.split("/")[1]
    if chiave in nomi:
        r[f"{nomi[chiave]}.{dominio}"] = [302, "", f"https://authentik.{dominio}/"]
        r[f"{fabbrica}.{dominio}"] = [308, "", f"https://{nomi[chiave]}.{dominio}/"]
    else:
        r[f"{fabbrica}.{dominio}"] = [302, "", f"https://authentik.{dominio}/"]
if "--prova" in a and not os.environ.get("FINTO_SENZA_CERTIFICATO"):
    r[a[a.index("--prova") + 1]] = [200, "takit: nome nuovo in prova", ""]
json.dump(r, open(os.environ["TAKIT_PROVA_RISPOSTE"], "w"))
print("  ✔ ingresso e login riscritti")
'''


def impianto_vero(prova, **in_piu):
    """Un impianto con le schede vere di questo repository, il profilo centrale e quattro moduli installati."""
    base = finto.cartella_temporanea(prova)
    d = {"formato": 1, "profilo": "centrale", "dominio": DOMINIO, "radice": RADICE,
         "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
         "dati": os.path.join(base, "dati"), "motore": os.path.join(base, "motore")}
    d.update(in_piu)
    file = os.path.join(base, "impianto.json")
    lib.scrivi_json(file, d)
    lib.scrivi(d["segreti"], "TAK_CERT_PASSWORD=segreto-di-prova-1234\n", 0o600)
    lib.scrivi_json(os.path.join(d["lavoro"], "installati.json"), {m: {"quando": 1, "acceso": True} for m in INSTALLATI})
    return file, base


class NomiNellImpianto(unittest.TestCase):
    def leggi(self, nomi):
        file, _ = impianto_vero(self, nomi=nomi)
        return lib.leggi_impianto(file)

    def test_si_scrivono_solo_le_pagine_che_si_possono_rinominare(self):
        imp = self.leggi({"sistema/admin": "console", "portale/takportal": "takportal"})
        self.assertEqual(imp.nomi, {"sistema/admin": "console"})        # il nome di fabbrica non e' un nome scelto
        for sbagliati in ({"identita/authentik": "accedi"}, {"nucleo-tak/takserver": "tak"}, {"sistema/admin": "Console"},
                          {"sistema/admin": "con.sole"}, {"sistema/admin": "c"}, {"sistema/admin": "a--b"},
                          {"sistema/admin": "console-"}, {"sistema/admin": "uno", "flussi/flussi": "uno"}, ["console"]):
            with self.assertRaises(ValueError, msg=sbagliati):
                self.leggi(sbagliati)

    def test_il_nome_di_una_pagina_e_quello_scelto_o_quello_della_scheda(self):
        imp = self.leggi({"sistema/admin": "console", "flussi/flussi": "editor"})
        self.assertEqual(lib.nome_della_pagina(imp, "sistema", "admin"), "console")
        self.assertEqual(lib.nome_della_pagina(imp, "portale", "takportal"), "takportal")
        self.assertEqual(lib.nome_della_pagina(imp, "identita", "authentik"), "authentik")
        self.assertEqual(lib.pagina_del_modulo(imp, "flussi"), f"editor.{DOMINIO}")
        self.assertEqual(lib.pagina_del_modulo(imp, "portale"), f"takportal.{DOMINIO}")
        self.assertEqual(lib.pagina_del_modulo(imp, "nucleo-tak"), "")
        self.assertEqual(lib.indirizzo_della_console(imp), f"https://console.{DOMINIO}/")
        # i file dei moduli lo ricevono, quelli degli altri no
        self.assertEqual(lib.ambiente_azione(imp, "flussi", RADICE, "prova")["TAKIT_PAGINA"], f"editor.{DOMINIO}")
        self.assertNotIn("TAKIT_PAGINA", lib.ambiente_azione(imp, "nucleo-tak", RADICE, "prova"))


class IngressoELogin(unittest.TestCase):
    SOLO = set(INSTALLATI) | {"sistema"}

    def test_la_pagina_risponde_al_nome_scelto_e_quello_di_fabbrica_porta_li(self):
        file, _ = impianto_vero(self, nomi={"sistema/admin": "console"})
        imp = lib.leggi_impianto(file)
        s = lib.carica_stack(imp)
        testo, note = motore.caddyfile(s, imp, self.SOLO)
        blocco = testo.split(f"\nconsole.{DOMINIO} {{\n", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("reverse_proxy 127.0.0.1:19391", blocco)
        self.assertIn("forward_auth", blocco)
        self.assertIn(f"admin.{DOMINIO} {{\n\tredir https://console.{DOMINIO}{{uri}} 308\n}}", testo)
        self.assertEqual(testo.count(f"\nadmin.{DOMINIO} {{"), 1)
        self.assertIn(f"takportal.{DOMINIO} {{", testo)                 # le altre restano come sono
        self.assertEqual(note, [n for n in note if "già usato" not in n])
        # nel login e' la stessa applicazione (stessa sigla), con l'indirizzo nuovo
        pagine = {p["sigla"]: p["indirizzo"] for p in motore.pagine_protette(s, imp, self.SOLO)}
        self.assertEqual(pagine["takit-console-admin"], f"https://console.{DOMINIO}")
        self.assertEqual(pagine["takit-portale-takportal"], f"https://takportal.{DOMINIO}")

    def test_un_nome_in_prova_risponde_una_riga_e_un_nome_non_si_scrive_mai_due_volte(self):
        file, _ = impianto_vero(self)
        imp = lib.leggi_impianto(file)
        s = lib.carica_stack(imp)
        testo, _ = motore.caddyfile(s, imp, self.SOLO, prova=f"pannello.{DOMINIO}")
        self.assertIn(f'pannello.{DOMINIO} {{\n\trespond "{motore.RIGA_DELLA_PROVA}" 200\n}}', testo)
        testo, note = motore.caddyfile(s, imp, self.SOLO, prova=f"admin.{DOMINIO}")
        self.assertEqual(testo.count(f"\nadmin.{DOMINIO} {{"), 1)     # due blocchi uguali fermerebbero l'ingresso intero
        self.assertTrue(any("già usato" in n for n in note))
        # il pulsante riconosce la riga che scrive il motore
        import importlib.util
        spec = importlib.util.spec_from_file_location("indirizzi_del_pulsante", PROGRAMMA)
        pulsante = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pulsante)
        self.assertEqual(pulsante.RIGA_DELLA_PROVA, motore.RIGA_DELLA_PROVA)

    def test_il_motore_prova_solo_nomi_del_dominio(self):
        file, _ = impianto_vero(self)
        r = subprocess.run([sys.executable, os.path.join(RADICE, "strumenti", "motore.py"), "indirizzi", "--impianto", file,
                            "--prova", "pannello.altro.example"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"finisce con .{DOMINIO}", r.stdout)


class CambiaIlNome(unittest.TestCase):
    def setUp(self):
        self.file, base = impianto_vero(self)
        self.registro = os.path.join(base, "motore.txt")
        self.risposte = os.path.join(base, "risposte.json")
        self.motore = os.path.join(base, "motore.py")
        lib.scrivi(self.motore, MOTORE_FINTO, 0o644)
        self.dns = {DOMINIO: [QUESTO], f"admin.{DOMINIO}": [QUESTO], f"takportal.{DOMINIO}": [QUESTO],
                    f"console.{DOMINIO}": [QUESTO], f"portale.{DOMINIO}": [QUESTO]}
        # all'inizio l'ingresso risponde come il motore lo lascia senza nomi scelti
        subprocess.run([sys.executable, self.motore, "indirizzi", "--impianto", self.file], capture_output=True,
                       env=self.ambiente(), check=True)
        os.unlink(self.registro)

    def ambiente(self, **in_piu):
        e = dict(os.environ, TAKIT_PROVA_MOTORE=self.motore, TAKIT_PROVA_RISPOSTE=self.risposte, FINTO_REGISTRO=self.registro,
                 TAKIT_PROVA_DNS=json.dumps(self.dns), TAKIT_PROVA_ATTESA="0.3", TAKIT_IMPIANTO=self.file)
        e.update(in_piu)
        return e

    def cambia(self, pagina, nuovo, **in_piu):
        return subprocess.run([sys.executable, PROGRAMMA, "cambia", "--impianto", self.file], input=f"{pagina}\n{nuovo}\n",
                              capture_output=True, text=True, env=self.ambiente(**in_piu), timeout=60)

    def chiamate(self):
        if not os.path.exists(self.registro):
            return []
        with open(self.registro) as f:
            return [r.replace(f" --impianto {self.file}", "") for r in f.read().splitlines()]

    def breve(self, r):
        return r.stdout.split("== In breve", 1)[-1]

    def test_la_console_cambia_nome_dopo_averlo_provato(self):
        r = self.cambia("admin", "Console")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(lib.leggi_impianto(self.file).nomi, {"sistema/admin": "console"})
        self.assertEqual(self.chiamate(), [f"indirizzi --prova console.{DOMINIO}", "indirizzi"])
        self.assertIn(f"✔ console.{DOMINIO} arriva a questo server e ha il suo certificato", r.stdout)
        self.assertIn(f"✔ admin.{DOMINIO} porta a console.{DOMINIO}", r.stdout)
        breve = self.breve(r)
        self.assertIn(f"✔ La pagina Sistema adesso si chiama console.{DOMINIO}. Il nome admin.{DOMINIO} resta e porta lì.", breve)
        self.assertIn(f"Questa console adesso si apre da https://console.{DOMINIO}/", breve)
        self.assertNotIn("!", breve)
        # di nuovo, con il nome intero: e' gia' cosi'
        r = self.cambia("console", f"https://console.{DOMINIO}/")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("niente da cambiare", self.breve(r))

    def test_un_nome_che_non_ha_il_certificato_non_cambia_nulla(self):
        r = self.cambia("admin", "console", FINTO_SENZA_CERTIFICATO="1")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(lib.leggi_impianto(self.file).nomi, {})
        self.assertEqual(self.chiamate(), [f"indirizzi --prova console.{DOMINIO}", "indirizzi"])   # e poi rimesso com'era
        self.assertIn("ingresso e login sono tornati come prima", r.stdout)
        self.assertIn(f"non ha risposto con un certificato valido (non risponde)", self.breve(r))
        self.assertIn(f"Il nome della pagina resta admin.{DOMINIO}", self.breve(r))

    def test_se_l_ingresso_non_riparte_con_il_nome_nuovo_torna_quello_di_prima(self):
        with open(self.registro, "w"):
            pass
        # il motore va con --prova, poi sbaglia quando deve scrivere il nome vero: "indirizzi" senza --prova
        motore_due = self.motore + ".due.py"
        lib.scrivi(motore_due, MOTORE_FINTO.replace('if os.environ.get("FINTO_SBAGLIA")',
                                                    'if "--prova" not in a and json.load(open(a[a.index("--impianto") + 1])).get("nomi") and os.environ.get("FINTO_SBAGLIA")'), 0o644)
        r = self.cambia("admin", "console", TAKIT_PROVA_MOTORE=motore_due, FINTO_SBAGLIA="indirizzi")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(lib.leggi_impianto(self.file).nomi, {})
        self.assertIn("ho rimesso quello di prima", self.breve(r))

    def test_il_portale_riscrive_le_sue_impostazioni(self):
        r = self.cambia(f"takportal.{DOMINIO}", "portale")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.chiamate(), [f"indirizzi --prova portale.{DOMINIO}", "indirizzi",
                                           "modulo --fai installa --modulo portale"])
        self.assertIn(f"✔ il portale scrive portale.{DOMINIO} nelle sue email", r.stdout)
        self.assertNotIn("Questa console", self.breve(r))
        # le impostazioni non riscritte: il nome cambia lo stesso, e si dice che cosa premere
        self.dns[f"takportal-nuovo.{DOMINIO}"] = [QUESTO]
        r = self.cambia("portale", "takportal-nuovo", FINTO_SBAGLIA="portale", TAKIT_PROVA_DNS=json.dumps(self.dns))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(lib.leggi_impianto(self.file).nomi, {"portale/takportal": "takportal-nuovo"})
        self.assertIn("Aggiorna l'installazione", self.breve(r))
        self.assertIn(f"portale.{DOMINIO} non porta più a nessuna pagina", self.breve(r))

    def test_torna_al_nome_di_fabbrica_senza_prova(self):
        self.assertEqual(self.cambia("admin", "console").returncode, 0)
        os.unlink(self.registro)
        r = self.cambia("console", "admin")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(lib.leggi_impianto(self.file).nomi, {})
        self.assertEqual(self.chiamate(), ["indirizzi"])               # il nome di fabbrica ha gia' il suo certificato
        self.assertIn(f"✔ La pagina Sistema adesso si chiama admin.{DOMINIO}.", self.breve(r))
        self.assertIn(f"console.{DOMINIO} non porta più a nessuna pagina", self.breve(r))
        with open(self.file) as f:
            self.assertNotIn("nomi", json.load(f))

    def test_il_nome_deve_esserci_nel_dns_e_portare_qui(self):
        r = self.cambia("admin", "pannello")
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"pannello.{DOMINIO} non c'è nel DNS", self.breve(r))
        self.assertIn(f"un record A verso {QUESTO}", self.breve(r))
        self.dns[f"pannello.{DOMINIO}"] = ["198.51.100.7"]
        r = self.cambia("admin", "pannello", TAKIT_PROVA_DNS=json.dumps(self.dns))
        self.assertIn(f"porta a 198.51.100.7, ma questo server è {QUESTO}", self.breve(r))
        self.assertEqual(self.chiamate(), [])                          # l'ingresso non si tocca
        self.assertEqual(lib.leggi_impianto(self.file).nomi, {})

    def test_i_nomi_fissi_e_quelli_che_non_si_possono_prendere(self):
        casi = [("authentik", "accedi", "ICARO"), ("takserver", "tak", "arruolamento di tutti"),
                ("meshtastic", "radio", "mesh2tak"), ("meshtastic-cima", "radio", "gateway"),
                ("boh", "nuovo", "nessuna pagina che si chiama \"boh\""),
                ("flussi", "editor", "Flussi di dati (Node-RED) non è installato"),
                ("admin", "Con Sole", "non va bene come nome"), ("admin", "a.b", "non va bene come nome"),
                ("admin", "authentik", "è già di un'altra pagina"), ("admin", "map", "è già di un'altra pagina"),
                ("admin", "takportal", "è già di un'altra pagina"), ("admin", "meshtastic-uno", "gateway della rete radio")]
        for pagina, nuovo, detto in casi:
            r = self.cambia(pagina, nuovo)
            self.assertEqual(r.returncode, 1, (pagina, nuovo, r.stdout))
            self.assertIn(detto, self.breve(r), (pagina, nuovo))
        self.assertEqual(self.chiamate(), [])
        self.assertEqual(lib.leggi_impianto(self.file).nomi, {})


class Ripristino(unittest.TestCase):
    def test_i_nomi_del_backup_non_tornano_da_soli_ma_si_dicono(self):
        import ripristino
        file, base = impianto_vero(self)
        dentro = os.path.join(base, "backup")
        with open(file) as f:
            d = json.load(f)
        lib.scrivi_json(os.path.join(dentro, "impianto", "impianto.json"), dict(d, nomi={"sistema/admin": "console"}))
        piano = ripristino.Piano("takit-20261120-120000", dentro, {})
        piano.moduli = ["ingresso"]
        imp = lib.leggi_impianto(file)
        detto = "\n".join(ripristino.rimetti_le_impostazioni(lib.carica_stack(imp), file, imp, piano))
        self.assertEqual(lib.leggi_impianto(file).nomi, {})
        self.assertIn("console al posto di admin", detto)
        self.assertIn("\"Cambia\" sulla riga della pagina", detto)
        # quelli scelti su questo server restano
        lib.scrivi_json(file, dict(d, nomi={"flussi/flussi": "editor"}))
        imp = lib.leggi_impianto(file)
        detto = "\n".join(ripristino.rimetti_le_impostazioni(lib.carica_stack(imp), file, imp, piano))
        self.assertEqual(lib.leggi_impianto(file).nomi, {"flussi/flussi": "editor"})
        self.assertNotIn("nomi scelti", detto)


class NellaConsole(unittest.TestCase):
    def test_lo_stato_dice_nomi_fissi_e_nomi_scelti(self):
        import takit_console as c
        file, _ = impianto_vero(self, nomi={"flussi/flussi": "editor"})
        imp = lib.leggi_impianto(file)
        s = lib.carica_stack(imp)
        di = {mid: [c._indirizzo(imp, mid, s.moduli[mid], i) for i in s.moduli[mid]["indirizzi"]] for mid in s.moduli}
        flussi = di["flussi"][0]
        self.assertEqual((flussi["mostra"], flussi["valore"], flussi["nome"], flussi["cambiabile"], flussi["pagina"]),
                         (f"editor.{DOMINIO}", "flussi", "editor", True, True))
        self.assertEqual(c._apri(imp, s.moduli["flussi"])["url"], f"https://editor.{DOMINIO}/")
        tak = next(i for i in di["nucleo-tak"] if i["tipo"] == "sottodominio")
        self.assertEqual((tak["cambiabile"], tak["pagina"]), (False, False))
        self.assertIn("arruolamento", tak["perche_fisso"])
        self.assertIn("ICARO", di["identita"][0]["perche_fisso"])
        self.assertEqual(di["mappa-web"][0]["pagina"], False)          # non ha ancora la sua porta: non e' pubblicata
        self.assertEqual(next(i for i in di["nucleo-tak"] if i["tipo"] == "porta")["mostra"], "porta 8089")
        self.assertEqual(c.indirizzo_della_console(imp), f"https://admin.{DOMINIO}/")


if __name__ == "__main__":
    unittest.main()
